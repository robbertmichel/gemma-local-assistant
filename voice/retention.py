"""One exclusive Kokoro lease; retain idle weights only on configured16GiB+ hosts."""

import atexit
import threading

from gemma_config import config_path, load, setting
from voice.speed import DEFAULT_SPEED, speech_speed


def warm_enabled() -> bool:
    policy = setting('tts', 'keep_warm')
    return policy == 'on' or (policy == 'auto' and
        load(config_path()).getint('hardware', 'memory_bytes') >= 16*1024**3)


class VoicePool:
    def __init__(self):
        self.condition = threading.Condition()
        self.active = None
        self.idle = None
        self.key = None
        self.discard = False

    def acquire(self, factory, key, *, voice, speed, cancelled=None):
        with self.condition:
            while self.active is not None:
                _check_cancelled(cancelled)
                self.condition.wait(0.05)
            _check_cancelled(cancelled)
            if self.idle is not None and (self.key != key or not warm_enabled() or
                    (getattr(self.idle, 'worker', None) is not None and self.idle.worker.poll() is not None)):
                old, self.idle = self.idle, None
                _dispose(old)
            engine, self.idle = self.idle, None
            try:
                if engine is None:
                    engine = factory(voice=voice, speed=speed, cancelled=cancelled)
                _check_cancelled(cancelled)
                reader = getattr(engine, 'response_reader', None)
                if reader is not None:
                    reader.cancelled = cancelled
            except BaseException:
                if engine is not None:
                    _dispose(engine)
                raise
            self.key, self.discard = key, False
            lease = VoiceLease(self, engine, cancelled)
            self.active = lease
            return lease

    def release(self, lease, discard):
        with self.condition:
            if self.active is not lease:
                return
            try:
                if discard or self.discard or not warm_enabled():
                    _dispose(lease.engine)
                else:
                    reader = getattr(lease.engine, 'response_reader', None)
                    if reader is not None:
                        reader.cancelled = None
                    self.idle = lease.engine
            finally:
                self.active = None
                self.condition.notify_all()

    def release_idle(self):
        """Free idle weights; an active non-preemptive job discards on return."""
        with self.condition:
            self.discard = True
            engine, self.idle = self.idle, None
            if engine is not None:
                _dispose(engine)


def _dispose(engine):
    try:
        engine.close()
    except BaseException:
        engine.stop()
        raise


def _check_cancelled(cancelled):
    if cancelled is not None and cancelled.is_set():
        raise InterruptedError('Speech request cancelled')


_POOL = VoicePool()


def acquire_voice(*, voice=None, speed=DEFAULT_SPEED, cancelled=None):
    from voice_engine import KokoroVoice
    voice = voice or setting('tts', 'voice', 'KOKORO_VOICE')
    speed = speech_speed(speed)
    key = (KokoroVoice, voice, speed, setting('tts', 'runtime', 'KOKORO_RUNTIME'),
           *(setting('tts', key) for key in ('worker_python', 'onnx_worker_python', 'mlx_model', 'onnx_model', 'onnx_voices')))
    return _POOL.acquire(KokoroVoice, key, voice=voice, speed=speed, cancelled=cancelled)


def release_idle():
    _POOL.release_idle()


atexit.register(release_idle)


class VoiceLease:
    """Closed/stopped requests cannot touch an engine leased to a newer request."""

    def __init__(self, pool, engine, cancelled):
        self.pool, self.engine, self.cancelled = pool, engine, cancelled
        self.lock = threading.Lock()
        self.operations = 0
        self.closed = self.discard = self.released = False

    def _finish(self):
        # Called with lease lock held; return only after synthesis/Stop finish.
        if self.closed and not self.operations and not self.released:
            self.released = True
            self.pool.release(self, self.discard or
                              (self.cancelled is not None and self.cancelled.is_set()))

    def speak(self, text, return_audio=False):
        with self.lock:
            if self.closed:
                raise InterruptedError('Speech lease is closed')
            _check_cancelled(self.cancelled)
            if self.operations:
                raise RuntimeError('Speech lease already has an active operation')
            self.operations += 1
        try:
            result = self.engine.speak(text, return_audio=return_audio)
            _check_cancelled(self.cancelled)
            with self.lock:
                if self.discard:
                    raise InterruptedError('Speech lease stopped')
            return result
        except BaseException:
            with self.lock:
                self.closed = self.discard = True
            raise
        finally:
            with self.lock:
                self.operations -= 1
                self._finish()

    def close(self):
        with self.lock:
            self.closed = True
            self._finish()

    def stop(self):
        with self.lock:
            if self.released or self.discard:
                return
            self.closed = self.discard = True
            self.operations += 1
        try:
            self.engine.stop()
        finally:
            with self.lock:
                self.operations -= 1
                self._finish()
