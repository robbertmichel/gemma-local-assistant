"""Exclusive reuse, stale cancellation and non-preemptive ONNX cleanup."""

from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from configure_install import configure
from voice import retention


class FakeVoice:
    def __init__(self, **kwargs):
        self.options = kwargs
        self.response_reader = SimpleNamespace(cancelled=kwargs['cancelled'])
        self.worker = None
        self.closes = self.stops = 0
        self.entered, self.finish = threading.Event(), None
        self.failure = None

    def speak(self, text, return_audio=False):
        self.entered.set()
        if self.finish is not None and not self.finish.wait(3):
            raise TimeoutError('test did not release synthesis')
        if self.failure:
            raise self.failure
        return text if return_audio else None

    def close(self):
        self.closes += 1

    def stop(self):
        self.stops += 1
        # Like ONNX, this intentionally does not interrupt an active call.


class VoiceRetentionTest(unittest.TestCase):
    def setUp(self):
        self.pool = retention.VoicePool()
        self.warm = patch.object(retention, 'warm_enabled', return_value=True)
        self.warm.start()
        self.addCleanup(self.warm.stop)
        self.addCleanup(self.pool.release_idle)
        self.created = []

    def factory(self, **kwargs):
        result = FakeVoice(**kwargs)
        self.created.append(result)
        return result

    def acquire(self, key='same', cancelled=None):
        return self.pool.acquire(self.factory, key, voice='af_bella', speed=1.2, cancelled=cancelled)

    def test_reuse_rebinds_request_and_stale_stop_is_harmless(self):
        first_event, second_event = threading.Event(), threading.Event()
        first = self.acquire(cancelled=first_event)
        engine = first.engine
        first.speak('one')
        first.close()
        self.assertIsNone(engine.response_reader.cancelled)
        second = self.acquire(cancelled=second_event)
        self.assertIs(second.engine, engine)
        self.assertIs(engine.response_reader.cancelled, second_event)
        first_event.set()
        first.stop()
        self.assertEqual(second.speak('two', True), 'two')
        second.close()
        self.assertEqual((len(self.created), engine.stops, engine.closes), (1, 0, 0))

    def test_small_memory_reuses_within_reply_then_releases(self):
        with patch.object(retention, 'warm_enabled', return_value=False):
            first = self.acquire()
            first.speak('one'); first.speak('two')
            self.assertEqual(len(self.created), 1)
            first.close()
            self.assertEqual(first.engine.closes, 1)
            second = self.acquire()
            self.assertIsNot(first.engine, second.engine)
            second.close()
            self.assertIsNone(self.pool.idle)

    def test_voice_speed_backend_or_path_key_change_discards_old(self):
        for key in ('bella', 'emma', 'speed', 'onnx', 'new-path'):
            lease = self.acquire(key)
            lease.close()
        self.assertEqual([engine.closes for engine in self.created], [1, 1, 1, 1, 0])

    def test_failure_and_stop_force_recreation(self):
        first = self.acquire()
        first.engine.failure = RuntimeError('synthesis failed')
        with self.assertRaises(RuntimeError): first.speak('one')
        first.close()
        second = self.acquire()
        second.stop(); second.close()
        third = self.acquire()
        third.close()
        self.assertEqual(len(self.created), 3)
        self.assertEqual([engine.closes for engine in self.created], [1, 1, 0])

    def test_waiting_checkout_cancels_without_touching_current_owner(self):
        first = self.acquire()
        cancelled, done = threading.Event(), threading.Event()
        errors = []
        def wait():
            try:
                self.acquire(cancelled=cancelled)
            except BaseException as exc:
                errors.append(exc)
            finally:
                done.set()
        thread = threading.Thread(target=wait)
        thread.start()
        cancelled.set()
        self.assertTrue(done.wait(1))
        thread.join(1)
        self.assertIsInstance(errors[0], InterruptedError)
        self.assertEqual(first.engine.stops, 0)
        first.close()

    def test_stop_does_not_release_nonpreemptive_onnx_early(self):
        lease = self.acquire()
        engine = lease.engine
        engine.finish = threading.Event()
        errors = []
        def synthesize():
            try: lease.speak('one')
            except BaseException as exc: errors.append(exc)
        thread = threading.Thread(target=synthesize)
        thread.start()
        try:
            self.assertTrue(engine.entered.wait(1))
            lease.stop(); lease.close()
            self.assertIs(self.pool.active, lease)
            self.assertEqual(engine.closes, 0)
        finally:
            engine.finish.set()
            thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertIsInstance(errors[0], InterruptedError)
        self.assertIsNone(self.pool.active)
        self.assertEqual(engine.closes, 1)
        next_lease = self.acquire()
        self.assertIsNot(next_lease.engine, engine)
        next_lease.close()

    def test_handoff_releases_idle_and_marks_busy_for_discard(self):
        first = self.acquire(); first.close()
        self.pool.release_idle()
        self.assertEqual(first.engine.closes, 1)
        second = self.acquire()
        self.pool.release_idle()
        self.assertEqual(second.engine.closes, 0)
        second.close()
        self.assertEqual(second.engine.closes, 1)
        self.assertIsNone(self.pool.idle)

    def test_factory_failure_and_dead_idle_worker_do_not_block_recovery(self):
        with self.assertRaises(RuntimeError):
            self.pool.acquire(lambda **_: (_ for _ in ()).throw(RuntimeError('startup')),
                              'same', voice='af_bella', speed=1.2)
        first = self.acquire(); first.close()
        first.engine.worker = SimpleNamespace(poll=lambda: 1)
        second = self.acquire()
        self.assertIsNot(first.engine, second.engine)
        self.assertEqual(first.engine.closes, 1)
        second.close()


class MemoryPolicyTest(unittest.TestCase):
    def test_all_architectures_and_memory_boundaries_use_ini_only(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'gemma.ini'
            with patch.dict('os.environ', GEMMA_CONFIG=str(path)):
                for architecture in ('arm64', 'x86_64'):
                    for memory in (0, 8*1024**3, 16*1024**3-1, 16*1024**3, 24*1024**3):
                        configure(path, hardware=dict(architecture=architecture,
                            system_model='test', cpu='test', cores='4', os='test', memory_bytes=str(memory)))
                        with patch('subprocess.Popen', side_effect=AssertionError('runtime hardware probe')):
                            self.assertEqual(retention.warm_enabled(), memory >= 16*1024**3)
                path.unlink()
                retention.load.cache_clear()
                self.assertFalse(retention.warm_enabled())


class SpeechIntegrationTest(unittest.TestCase):
    def test_browser_replies_share_worker_and_old_queue_cannot_stop_new_reply(self):
        from web.chat import SpeechQueue
        pool = retention.VoicePool()
        created = []
        def factory(**kwargs):
            engine = FakeVoice(**kwargs); created.append(engine); return engine
        with patch.object(retention, '_POOL', pool), \
             patch.object(retention, 'warm_enabled', return_value=True), \
             patch('voice_engine.KokoroVoice', side_effect=factory):
            try:
                audio = []
                first = SpeechQueue('af_bella', True, on_audio=audio.append)
                first.add('First reply.'); first.close()
                second = SpeechQueue('af_bella', True, on_audio=audio.append)
                second._load_engine()
                first.cancel()
                second.add('Second reply.'); second.close()
                self.assertEqual(audio, ['First reply.', 'Second reply.'])
                self.assertEqual(len(created), 1)
                self.assertEqual(created[0].stops, 0)
            finally:
                pool.release_idle()
        self.assertEqual(created[0].closes, 1)

    def test_cli_small_memory_holds_one_engine_for_all_reply_chunks(self):
        from voice.speaker import speech_session
        pool, created = retention.VoicePool(), []
        def factory(**kwargs):
            engine = FakeVoice(**kwargs); created.append(engine); return engine
        with patch.object(retention, '_POOL', pool), \
             patch.object(retention, 'warm_enabled', return_value=False), \
             patch('voice_engine.KokoroVoice', side_effect=factory):
            for _ in range(2):
                with speech_session() as speak:
                    speak('First sentence.'); speak('Second sentence.')
                    self.assertEqual(created[-1].closes, 0)
                self.assertEqual(created[-1].closes, 1)
        self.assertEqual(len(created), 2)

    def test_concurrent_checkout_waits_until_old_owner_releases(self):
        pool = retention.VoicePool()
        ready, released = threading.Event(), threading.Event()
        with patch.object(retention, 'warm_enabled', return_value=True):
            first = pool.acquire(FakeVoice, 'same', voice='af_bella', speed=1.2)
            second = []
            def checkout():
                ready.set()
                lease = pool.acquire(FakeVoice, 'same', voice='af_bella', speed=1.2)
                second.append(lease.engine); lease.close(); released.set()
            thread = threading.Thread(target=checkout); thread.start()
            try:
                self.assertTrue(ready.wait(1))
                self.assertFalse(released.wait(0.1))
                first.close()
                self.assertTrue(released.wait(1))
                self.assertIs(second[0], first.engine)
            finally:
                first.close(); thread.join(2); pool.release_idle()


class DisposalFailureTest(unittest.TestCase):
    def test_close_failure_stops_engine_and_frees_lease_for_next_request(self):
        pool = retention.VoicePool()
        class BrokenClose(FakeVoice):
            def close(self): raise OSError('close failed')
        with patch.object(retention, 'warm_enabled', return_value=False):
            lease = pool.acquire(BrokenClose, 'bad', voice='af_bella', speed=1.2)
            with self.assertRaises(OSError): lease.close()
            self.assertEqual(lease.engine.stops, 1)
            self.assertIsNone(pool.active)
            next_lease = pool.acquire(FakeVoice, 'good', voice='af_bella', speed=1.2)
            next_lease.close()
            self.assertEqual(next_lease.engine.closes, 1)
