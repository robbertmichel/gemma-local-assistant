"""Small Whisper selection and one-request native model lifetime."""

import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import zlib

from gemma_config import setting
from voice.build_native_checker import SMALL_EXECUTABLE, SMALL_MODEL


def configured_backend() -> str:
    value = setting('asr', 'small_backend', 'GEMMA_WHISPER_SMALL_BACKEND')
    if value not in {'cpp', 'python'}:
        raise ValueError('GEMMA_WHISPER_SMALL_BACKEND must be cpp or python')
    return value


def available() -> bool:
    try:
        return all(path.is_file() and path.stat().st_size > 0 for path in (SMALL_EXECUTABLE, SMALL_MODEL)) and os.access(SMALL_EXECUTABLE, os.X_OK)
    except OSError:
        return False


def checked_result(payload: dict) -> dict:
    if not isinstance(payload, dict) or payload.get('model') != 'small' or not isinstance(payload.get('segments'), list):
        raise ValueError('Invalid native small transcription result')
    segments = []
    for item in payload['segments']:
        if not isinstance(item, dict) or not isinstance(item.get('text'), str):
            raise ValueError('Invalid native small segment')
        text = item['text']
        silence, logprob = item.get('no_speech_prob'), item.get('avg_text_logprob')
        for value in (silence, logprob):
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise ValueError('Invalid native small confidence')
        if silence is not None and not 0 <= silence <= 1 or logprob is not None and logprob > 0:
            raise ValueError('Native small confidence out of range')
        if re.fullmatch(r'\s*\[(?:BLANK_AUDIO|SILENCE|MUSIC)\]\s*', text, re.I):
            text = ''
        encoded = text.encode()
        segments.append(dict(text=text, no_speech_prob=silence, avg_logprob=logprob,
            compression_ratio=len(encoded)/len(zlib.compress(encoded))))
    return dict(text=''.join(row['text'] for row in segments).strip(), segments=segments,
        backend='whisper.cpp-small', confidence_policy='native-text-logprob-v1',
        helper_peak_rss_bytes=payload.get('peak_rss_bytes'),
        timings={key:payload[key] for key in ('model_load_ms', 'decode_ms') if key in payload})


class NativeSmall:
    loads_per_request = True

    def __init__(self):
        if not available():
            raise RuntimeError('Native Whisper small is missing. Rerun installation or set GEMMA_WHISPER_SMALL_BACKEND=python explicitly.')

    def transcribe(self, audio, *, fp16=False, temperature=0.0,
                   initial_prompt=None, condition_on_previous_text=False,
                   language=None, verbose=None) -> dict:
        if fp16 or temperature != 0 or condition_on_previous_text:
            raise ValueError('Native small uses CPU greedy decoding without previous context')
        if initial_prompt not in (None, '', 'Hey Gemma. Bye Gemma.'):
            raise ValueError('Native small supports only the qualified wake vocabulary prompt')
        locale = language or 'auto'
        if not re.fullmatch(r'auto|[a-z]{2,3}', locale):
            raise ValueError('Choose an ISO Whisper language or auto')
        began = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix='gemma-native-small-') as name:
            pcm = Path(name)/'input.f32'
            self._normalize(audio, pcm)
            normalized = time.perf_counter()
            try:
                reply = subprocess.run([str(SMALL_EXECUTABLE), str(SMALL_MODEL), str(pcm),
                    locale, 'wake' if initial_prompt else 'dictation'],
                    capture_output=True, text=True, check=True,
                    timeout=max(1, 120-(normalized-began)))
            except (OSError, subprocess.SubprocessError) as exc:
                raise RuntimeError('Native Whisper small could not finish. Check the recording and rerun voice installation if the problem persists.') from exc
            result = checked_result(json.loads(reply.stdout))
        result['timings'].update(normalize_ms=(normalized-began)*1000,
            helper_ms=(time.perf_counter()-normalized)*1000,
            total_ms=(time.perf_counter()-began)*1000)
        return result

    @staticmethod
    def _normalize(audio, pcm: Path) -> None:
        if isinstance(audio, (str, Path)):
            ffmpeg = shutil.which('ffmpeg')
            if not ffmpeg:
                raise RuntimeError('FFmpeg is missing; rerun installation')
            subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-i', str(audio), '-t', '601',
                '-ar', '16000', '-ac', '1', '-f', 'f32le', '-c:a', 'pcm_f32le', str(pcm)],
                capture_output=True, check=True, timeout=30)
        else:
            import numpy as np
            samples = np.asarray(audio, dtype='<f4')
            if samples.ndim != 1 or not 0 < samples.size <= 16000*600:
                raise ValueError('Native small requires mono16kHz audio up to ten minutes')
            samples.tofile(pcm)


def load_transcriber(model_size: str = 'small'):
    if configured_backend() == 'cpp':
        if model_size != 'small':
            raise ValueError('Native speech uses small; select the explicit Python override for other sizes')
        return NativeSmall()
    weights = Path.home()/f'.cache/whisper/{model_size}.pt'
    if not weights.is_file():
        raise RuntimeError(f'Cached Whisper {model_size} weights are missing; rerun installation')
    import whisper
    return whisper.load_model(str(weights), device='cpu')
