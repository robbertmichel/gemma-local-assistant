"""Synthetic input/scoring boundaries; no model, microphone or playback."""

import base64
import io
import unittest
import wave

from benchmarks import native_audio_trial as trial


def wav(*,frames=16000,rate=16000,channels=1,width=2):
    out=io.BytesIO()
    with wave.open(out,'wb') as stream:
        stream.setnchannels(channels);stream.setsampwidth(width);stream.setframerate(rate)
        stream.writeframes(bytes(frames*channels*width))
    return out.getvalue()


class NativeAudioTrialTest(unittest.TestCase):
    def test_exact_pcm_payload_and_reference_independence(self):
        data=wav();message=trial.audio_message(data)
        self.assertEqual(message['role'],'user')
        self.assertEqual(base64.b64decode(message['content'][0]['input_audio']['data']),data)
        self.assertEqual(message['content'][1],{'type':'text','text':trial.PROMPT})
        message['content'].clear()
        self.assertEqual(len(trial.audio_message(data)['content']),2)
        self.assertNotIn(trial.REFERENCE,str(trial.audio_message(data)))

    def test_empty_truncated_nonwav_and_wrong_types_rejected(self):
        for data in (None,True,bytearray(wav()),b'',bytes(44),wav(frames=0),wav()[:-2]):
            with self.subTest(kind=type(data).__name__),self.assertRaises(ValueError):
                trial.audio_message(data)

    def test_sample_format_duration_and_size_boundaries(self):
        for data in (wav(rate=24000),wav(channels=2),wav(width=4),
                     wav(frames=30*16000+1),bytes(1024**2+1)):
            with self.assertRaises(ValueError):trial.audio_message(data)
        trial.audio_message(wav(frames=1));trial.audio_message(wav(frames=30*16000))

    def test_normalization_preserves_names_negation_and_wrong_amounts(self):
        self.assertEqual(trial.normalized(trial.REFERENCE),trial.normalized(
            'NORA paid 17 euros, not 70. The windows are closed, not open!'))
        for changed in (trial.REFERENCE.replace('Nora','Nova'),
                        trial.REFERENCE.replace('not seventy','seventy'),
                        trial.REFERENCE.replace('seventeen','thirteen'),
                        trial.REFERENCE.replace('paid','P8')):
            self.assertNotEqual(trial.normalized(changed),trial.normalized(trial.REFERENCE))
        with self.assertRaises(ValueError):trial.normalized(None)

    def test_incomplete_reasoning_and_tools_never_pass(self):
        valid={'answer':'SILENCE','finish_reason':'stop','hidden_reasoning':'','tool_calls':[]}
        self.assertEqual(trial.assess(valid,'SILENCE'),
                         {'complete':True,'raw_exact':True,'normalized_exact':True})
        for update in ({'finish_reason':'length'},{'finish_reason':None},
                       {'hidden_reasoning':'x'},{'tool_calls':[{'id':'x'}]}):
            self.assertFalse(trial.assess(dict(valid,**update),'SILENCE')['normalized_exact'])
        with self.assertRaises(ValueError):trial.assess(dict(valid,answer=None),'SILENCE')
