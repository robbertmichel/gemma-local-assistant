"""Render a private Bella currency sample without playback; external guard required."""

import argparse
import base64
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import time
import wave

from gemma_config import setting
from voice.retention import _POOL, release_idle
from web.chat import SpeechQueue

DISPLAYED = 'Nora paid €17.50, not €70. The refund is -€1.01.'
SPOKEN = 'Nora paid 17 euros and 50 cents, not 70 euros. The refund is minus 1 euro and 1 cent.'


def run():
    from voice.speech_text import prepare_for_speech
    assert prepare_for_speech(DISPLAYED) == SPOKEN
    target = Path('.native-runtime/euro-speech-v1.wav')
    if target.exists():
        raise FileExistsError('Archive the existing private euro speech sample before repeating')
    target.parent.mkdir(exist_ok=True)
    audio, errors = [], []
    queue = SpeechQueue('af_bella', True, 1.1, on_audio=audio.append, on_error=errors.append)
    began = time.monotonic()
    engine = None
    try:
        with redirect_stdout(io.StringIO()):
            queue.add(DISPLAYED)
            queue.close()
        assert len(audio) == 1 and not errors, errors
        engine = queue.engine.engine
        data = base64.b64decode(audio[0], validate=True)
        with wave.open(io.BytesIO(data), 'rb') as wav:
            shape = [wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()]
            pcm = wav.readframes(shape[3])
        assert shape[:3] == [1, 2, 24000] and shape[3] > 0
        assert any(pcm), 'Silent audio fixture'
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(data)
        return {'status': 'passed', 'displayed': DISPLAYED, 'spoken': SPOKEN,
                'voice': 'af_bella', 'speed': 1.1, 'runtime': setting('tts', 'runtime', 'KOKORO_RUNTIME'),
                'elapsed_seconds': round(time.monotonic() - began, 3), 'wav_shape': shape,
                'audio_seconds': shape[3] / shape[2], 'wav_sha256': hashlib.sha256(data).hexdigest(),
                'private_audio_mode_600': target.stat().st_mode & 0o777 == 0o600,
                'limits': 'Valid actual Kokoro WAV and speech-input order; audible pronunciation requires owner listening. No playback, training or model/default changes.'}
    finally:
        queue.close()
        release_idle()
        assert _POOL.idle is None and _POOL.active is None
        if engine is not None:
            assert engine.engine is None if engine.onnx else engine.worker.poll() is not None


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', choices=('run',), default='run')
    parser.parse_args()
    print(json.dumps(run()))
