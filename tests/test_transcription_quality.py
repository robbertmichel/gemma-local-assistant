"""Wake mode must fail closed on unreliable Whisper segment metadata."""

import unittest
from voice.transcription import wake_text


class WakeQualityTest(unittest.TestCase):
    def test_confident_speech_is_preserved(self):
        self.assertEqual(wake_text({"segments": [self.segment()]}), "Hey Gemma")

    @staticmethod
    def segment(**changes):
        return {"text": "Hey Gemma", "no_speech_prob": 0.1,
                "avg_logprob": -0.2, "compression_ratio": 1.0, **changes}

    def test_uncertain_or_missing_metadata_cannot_activate(self):
        for change in ({"no_speech_prob": 0.6}, {"avg_logprob": -1.01},
                       {"compression_ratio": 2.41}, {"avg_logprob": float("nan")},
                       {"no_speech_prob": None}):
            with self.subTest(change=change):
                self.assertEqual(wake_text({"segments": [self.segment(**change)]}), "")
        self.assertEqual(wake_text({"text": "Hey Gemma"}), "")

    def test_segment_order_and_input_are_preserved(self):
        first = self.segment(text="Hey Gemma,")
        second = self.segment(text="tell me the time")
        self.assertEqual(wake_text({"segments": [first, second]}),
                         "Hey Gemma, tell me the time")
        self.assertEqual(first["text"], "Hey Gemma,")

    def test_uncertain_negation_or_amount_cannot_be_removed_from_a_command(self):
        for uncertain in ('do not','seventeen euros','only invoice B'):
            data={'segments':[self.segment(text='Hey Gemma,'),
                self.segment(text=uncertain,avg_logprob=-1.1),
                self.segment(text='delete the invoice')]}
            self.assertEqual(wake_text(data),'')
            self.assertEqual(data['segments'][1]['text'],uncertain)

    def test_boolean_and_out_of_range_metadata_reject_the_utterance(self):
        for field,value in [('no_speech_prob',False),('avg_logprob',True),
                            ('compression_ratio',True),('no_speech_prob',-.1),
                            ('no_speech_prob',1.1),('avg_logprob',.1),
                            ('compression_ratio',0),('compression_ratio',-1)]:
            with self.subTest(field=field,value=value):
                self.assertEqual(wake_text({'segments':[self.segment(**{field:value})]}),'')

    def test_malformed_result_or_segment_fails_closed(self):
        for result in (None,[],{'segments':None},{'segments':'text'},
                       {'segments':[None]},{'segments':[{'text':17}]},
                       {'segments':[self.segment(),{}]}):
            with self.subTest(result=result): self.assertEqual(wake_text(result),'')

    def test_valid_threshold_boundaries_and_empty_segments_are_preserved(self):
        data={'segments':[{'text':' '},self.segment(no_speech_prob=.5999,
              avg_logprob=-1.0,compression_ratio=2.4)]}
        self.assertEqual(wake_text(data),'Hey Gemma')
        self.assertEqual(wake_text({'segments':[]}), '')
        class NumericFloat(float): pass
        self.assertEqual(wake_text({'segments':[self.segment(no_speech_prob=NumericFloat(.1))]}),'Hey Gemma')
        for field in ('no_speech_prob','avg_logprob','compression_ratio'):
            for value in (float('inf'),float('-inf'),10**1000,-10**1000):
                self.assertEqual(wake_text({'segments':[self.segment(**{field:value})]}),'')
