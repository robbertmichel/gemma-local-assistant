"""Native small must preserve confidence filtering and fail without fallback."""

import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from voice import small_transcription as small
from voice.transcription import wake_text


def payload(**changes):
    segment=dict(text=' Hey Gemma, keep the invoice.',no_speech_prob=.1,avg_text_logprob=-.2)
    segment.update(changes)
    return dict(model='small',segments=[segment],peak_rss_bytes=123)


class NativeSmallTest(unittest.TestCase):
    def test_speech_keeps_confidence_and_order(self):
        value=payload();value['segments'].append(dict(text=' Do not pay thirty euros.',no_speech_prob=.2,avg_text_logprob=-.3))
        result=small.checked_result(value)
        self.assertEqual(wake_text(result),'Hey Gemma, keep the invoice. Do not pay thirty euros.')
        self.assertEqual(result['backend'],'whisper.cpp-small')
        self.assertEqual(result['helper_peak_rss_bytes'],123)

    def test_uncertain_missing_or_repeated_segments_cannot_wake(self):
        for change in ({'no_speech_prob':.6},{'avg_text_logprob':-1.01},
                {'avg_text_logprob':None},{'no_speech_prob':None},
                {'text':' Hey Gemma'*100},{'text':'[BLANK_AUDIO]'}):
            with self.subTest(change=change):
                self.assertEqual(wake_text(small.checked_result(payload(**change))), '')
        result=small.checked_result(payload(text='okay',no_speech_prob=.99))
        self.assertEqual(result['text'],'okay')  # Reviewed dictation retains uncertain text.
        self.assertEqual(wake_text(result),'')

    def test_invalid_payload_or_confidence_is_rejected(self):
        for data in ({'model':'base','segments':[]},{'model':'small','segments':[{}]},
                payload(no_speech_prob=float('nan')),payload(avg_text_logprob=True),
                payload(no_speech_prob=1.1),payload(avg_text_logprob=.1)):
            with self.assertRaises(ValueError): small.checked_result(data)

    def test_missing_native_assets_never_start_python_or_build(self):
        with patch.object(small,'available',return_value=False), \
             patch.object(small.subprocess,'run') as execute, \
             patch.dict('os.environ',{'GEMMA_WHISPER_SMALL_BACKEND':'cpp'}):
            with self.assertRaisesRegex(RuntimeError,'Rerun installation'): small.load_transcriber()
            execute.assert_not_called()

    def test_default_factory_imports_no_inference_framework(self):
        code="""import sys
from unittest.mock import patch
from voice.small_transcription import load_transcriber
with patch('voice.small_transcription.available',return_value=True), patch.dict('os.environ',{'GEMMA_WHISPER_SMALL_BACKEND':'cpp'}):
    value=load_transcriber()
assert value.loads_per_request
assert not {'torch','whisper','mlx'} & set(sys.modules)
"""
        subprocess.run([sys.executable,'-c',code],check=True,capture_output=True,timeout=10)

    def test_array_request_is_bounded_and_temporary_pcm_is_cleaned(self):
        import numpy as np
        captured=[]
        def execute(command,**options):
            captured.append(command)
            self.assertEqual(Path(command[2]).read_bytes(),np.ones(1600,dtype='<f4').tobytes())
            self.assertLessEqual(options['timeout'],120)
            self.assertEqual(command[-1],'wake')
            return subprocess.CompletedProcess(command,0,stdout=json.dumps(payload()),stderr='')
        with patch.object(small,'available',return_value=True),patch.object(small.subprocess,'run',side_effect=execute):
            result=small.NativeSmall().transcribe(np.ones(1600),initial_prompt='Hey Gemma. Bye Gemma.')
        self.assertTrue(wake_text(result))
        self.assertFalse(Path(captured[0][2]).exists())
        with patch.object(small,'available',return_value=True):
            with self.assertRaises(ValueError): small.NativeSmall().transcribe(np.zeros((2,2)))

    def test_explicit_python_override_uses_only_cached_weights(self):
        from unittest.mock import Mock
        whisper=Mock()
        with patch.dict('os.environ',{'GEMMA_WHISPER_SMALL_BACKEND':'python'}), \
             patch.dict(sys.modules,{'whisper':whisper}),patch.object(Path,'is_file',return_value=True):
            small.load_transcriber()
        path=whisper.load_model.call_args.args[0]
        self.assertTrue(Path(path).is_absolute())
        self.assertEqual(Path(path).name,'small.pt')
        self.assertEqual(whisper.load_model.call_args.kwargs,{'device':'cpu'})
        whisper.reset_mock()
        with patch.dict('os.environ',{'GEMMA_WHISPER_SMALL_BACKEND':'python'}), \
             patch.dict(sys.modules,{'whisper':whisper}),patch.object(Path,'is_file',return_value=False):
            with self.assertRaisesRegex(RuntimeError,'Cached Whisper'): small.load_transcriber()
        whisper.load_model.assert_not_called()

    def test_missing_native_route_reports_reinstall_and_status_does_not_claim_residency(self):
        import io
        from web.app import app
        from web import routes_speech
        with patch.dict('os.environ',{'GEMMA_STT_BACKEND':'whisper','GEMMA_WHISPER_SMALL_BACKEND':'cpp'}), \
             patch.object(small,'available',return_value=False), \
             patch.object(routes_speech,'ensure_ffmpeg',return_value=True), \
             patch.object(routes_speech,'_model',None),patch.object(small.subprocess,'run') as execute:
            client=app.test_client()
            response=client.post('/api/transcribe',data={'audio':(io.BytesIO(b'audio'),'test.wav')})
            self.assertEqual(response.status_code,503)
            self.assertIn('Rerun installation',response.json['error'])
            state=client.get('/api/speech/status').json
            self.assertFalse(state['model_loaded'])
            self.assertFalse(state['native_ready'])
            execute.assert_not_called()

    def test_helper_failure_cleans_pcm_and_does_not_retry(self):
        import numpy as np
        for error in ('decode','incompatible'):
            captured=[]
            def fail(command,**options):
                captured.append(command)
                if error=='incompatible': raise OSError('Bad CPU type')
                raise subprocess.CalledProcessError(1,command)
            with self.subTest(error=error),patch.object(small,'available',return_value=True), \
                 patch.object(small.subprocess,'run',side_effect=fail) as execute:
                with self.assertRaisesRegex(RuntimeError,'rerun voice installation'):
                    small.NativeSmall().transcribe(np.ones(1600))
            self.assertEqual(execute.call_count,1)
            self.assertFalse(Path(captured[0][2]).exists())
