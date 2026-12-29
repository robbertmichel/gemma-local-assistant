"""Isolated CPU Kokoro worker; keeps NumPy 2 separate from Intel Torch."""

import base64
import contextlib
import json
import sys

from gemma_config import path_setting
from voice.speed import speech_speed


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate speech request key')
        result[key] = value
    return result


def response(engine, request):
    if (type(request) is not dict or set(request) !=
            {'text', 'voice', 'lang_code', 'speed', 'return_audio'}):
        raise ValueError('Invalid speech request fields')
    text, voice = request['text'], request['voice']
    if type(text) is not str or len(text) > 32768:
        raise ValueError('Invalid speech text')
    languages = {'af_bella': 'a', 'af_heart': 'a', 'bf_emma': 'b'}
    if type(voice) is not str or voice not in languages or request['lang_code'] != languages[voice]:
        raise ValueError('Invalid voice or language')
    if type(request['speed']) not in (int, float):
        raise ValueError('Invalid speech speed')
    speed = speech_speed(request['speed'])
    if request['return_audio'] is not True:
        raise ValueError('ONNX worker returns audio; playback belongs to its caller')
    if not text.strip():
        return {'ok': True, 'audio': ''}
    from voice.audio_pcm import wav_audio
    audio, rate = engine.create(text, voice=voice, speed=speed,
                               lang='en-gb' if languages[voice] == 'b' else 'en-us')
    return {'ok': True, 'audio': base64.b64encode(wav_audio([audio], rate)).decode('ascii')}


def serve(engine, source, output):
    def send(value):
        output.write(json.dumps(value)+'\n')
        output.flush()
    send({'ready': True})
    try:
        while line := source.readline(65537):
            try:
                if len(line) > 65536:
                    send({'ok': False, 'error': 'Speech request too long'})
                    break  # Never interpret an oversized line's tail as a new request.
                request = json.loads(line, object_pairs_hook=unique_object)
                if type(request) is dict and set(request) == {'close'} and request['close'] is True:
                    break
                with contextlib.redirect_stdout(sys.stderr):
                    result = response(engine, request)
                send(result)
            except Exception as error:
                send({'ok': False, 'error': str(error)})
    finally:
        archive = getattr(engine, 'voices', None)
        close = getattr(archive, 'close', None)
        if close:
            close()


def main():
    with contextlib.redirect_stdout(sys.stderr):
        from kokoro_onnx import Kokoro
        engine = Kokoro(str(path_setting('tts', 'onnx_model')),
                        str(path_setting('tts', 'onnx_voices')))
    serve(engine, sys.stdin, sys.stdout)


if __name__ == '__main__':
    main()
