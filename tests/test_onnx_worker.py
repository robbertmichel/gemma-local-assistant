"""Isolated ONNX protocol rejects bad requests without generating or playing audio."""

import base64
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from voice.onnx_worker import response, serve


class OnnxWorkerTest(unittest.TestCase):
    def request(self, **changes):
        return dict(text='A short test.', voice='af_bella', lang_code='a', speed=1.1,
                    return_audio=True) | changes

    def test_exact_voice_language_speed_and_encoded_result(self):
        engine=Mock();engine.create.return_value=('samples',24000)
        for voice,code,language in [('af_bella','a','en-us'),('af_heart','a','en-us'),('bf_emma','b','en-gb')]:
            with self.subTest(voice=voice),patch('voice.audio_pcm.wav_audio',return_value=b'WAV') as encode:
                request=self.request(voice=voice,lang_code=code);before=request.copy()
                actual=response(engine,request)
                self.assertEqual(actual,{'ok':True,'audio':base64.b64encode(b'WAV').decode()})
                engine.create.assert_called_with('A short test.',voice=voice,speed=1.1,lang=language)
                encode.assert_called_with(['samples'],24000)
                self.assertEqual(request,before)

    def test_speed_boundaries_are_accepted(self):
        engine=Mock();engine.create.return_value=('samples',24000)
        with patch('voice.audio_pcm.wav_audio',return_value=b'WAV'):
            for speed in (.8,1.6):
                response(engine,self.request(speed=speed))
                self.assertEqual(engine.create.call_args.kwargs['speed'],speed)

    def test_empty_text_does_not_synthesize(self):
        engine=Mock()
        self.assertEqual(response(engine,self.request(text=' \n ')),{'ok':True,'audio':''})
        engine.create.assert_not_called()

    def test_invalid_shapes_types_ranges_and_unknown_fields(self):
        engine=Mock()
        cases=[None,[],{},self.request(extra=1)]
        for key,values in {'text':[None,False,'x'*32769], 'voice':['unknown',False,[]],
                           'lang_code':['b',False], 'speed':[False,None,'1.1',float('nan'),float('inf'),.79,1.61],
                           'return_audio':[False,1,'true']}.items():
            cases.extend(self.request(**{key:value}) for value in values)
        for value in cases:
            with self.subTest(value=repr(value)[:100]),self.assertRaises(ValueError):response(engine,value)
        engine.create.assert_not_called()

    def test_errors_are_reported_then_valid_request_recovers_and_close_is_exact(self):
        engine=Mock();engine.voices=SimpleNamespace(close=Mock())
        source=io.StringIO('{bad}\n'+json.dumps(self.request(text=''))+'\n{"close":true}\n'+json.dumps(self.request())+'\n')
        output=io.StringIO();serve(engine,source,output)
        values=[json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(values[0],{'ready':True});self.assertIs(values[1]['ok'],False)
        self.assertEqual(values[2],{'ok':True,'audio':''});self.assertEqual(len(values),3)
        engine.create.assert_not_called();engine.voices.close.assert_called_once()

    def test_duplicate_keys_and_invalid_close_do_not_synthesize(self):
        engine=Mock();engine.voices=SimpleNamespace(close=Mock());output=io.StringIO()
        source=io.StringIO('{"text":"a","text":"b"}\n{"close":1}\n{"close":true,"text":"a"}\n')
        serve(engine,source,output)
        values=[json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(len(values),4);self.assertTrue(all(v['ok'] is False for v in values[1:]))
        engine.create.assert_not_called();engine.voices.close.assert_called_once()

    def test_oversized_line_stops_without_interpreting_following_payload(self):
        engine=Mock();engine.voices=SimpleNamespace(close=Mock());output=io.StringIO()
        serve(engine,io.StringIO(' '*65537+'\n'+json.dumps(self.request())+'\n'),output)
        values=output.getvalue().splitlines();self.assertEqual(len(values),2)
        engine.create.assert_not_called();engine.voices.close.assert_called_once()
