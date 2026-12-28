"""Labelled, model-free replay; no real speech/wake or physical-stop claims."""

import unittest
from unittest.mock import patch

from voice.room_session import RoomSession


class RoomSessionTests(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.room=RoomSession(clock=lambda:self.now)

    def test_explicit_consent_off_and_no_implicit_unmute(self):
        for value in (False, None, 1, 'yes'):
            with self.assertRaises(ValueError): self.room.start(consent=value)
        self.assertIsNone(self.room.receive('Hey Gemma',directed=True))
        self.room.start(consent=True)
        self.room.mute(); self.room.interrupt()
        self.assertEqual(self.room.mode,'muted')
        self.assertIsNone(self.room.receive('Hey Gemma',directed=True))
        self.assertEqual(self.room.context(),())

    def test_ordinary_quoted_own_voice_and_overlap_favour_silence(self):
        self.room.start(consent=True)
        self.assertIsNone(self.room.receive('Gemma was mentioned.'))
        for labels in ({'quoted':True},{'own_voice':True},{'overlap':True}):
            self.assertIsNone(self.room.receive('Hey Gemma',directed=True,**labels))
        self.assertEqual(self.room.context(),('Gemma was mentioned.',))

    def test_expiry_exact_boundary_invalidates_pending_request(self):
        self.room.start(consent=True)
        request=self.room.receive('What was said?',directed=True)
        self.now=159.999
        self.assertTrue(self.room.accepts(request.token))
        self.now=160
        self.assertEqual(self.room.tick()['entries'],0)
        self.assertFalse(self.room.accepts(request.token))
        self.assertFalse(self.room.finish_text(request.token))
        self.assertEqual(self.room.context(),())

    def test_entry_and_character_caps_expose_truncation(self):
        self.room.start(consent=True)
        for i in range(100): self.room.receive('line '+str(i))
        self.assertEqual(len(self.room.context()),64)
        self.assertEqual(self.room.context()[0],'line 36')
        self.assertTrue(self.room.status()['context_truncated'])
        self.room.start(consent=True)
        for i in range(10): self.room.receive(str(i)*1000)
        self.assertEqual(self.room.status()['characters'],8000)
        request=self.room.receive('Check context.',directed=True)
        self.assertTrue(request.context_truncated)
        self.assertLessEqual(sum(map(len,request.context)),8000)

    def test_request_identity_rejects_stale_and_cross_session_results(self):
        self.room.start(consent=True)
        old=self.room.receive('First?',directed=True)
        self.assertTrue(self.room.interrupt()['cancel_reply'])
        new=self.room.receive('Second?',directed=True)
        other=RoomSession(clock=lambda:self.now); other.start(consent=True)
        foreign=other.receive('Other?',directed=True)
        for token in (None,object(),old.token,foreign.token):
            self.assertFalse(self.room.finish_text(token))
        self.assertTrue(self.room.accepts(new.token))
        self.assertTrue(self.room.finish_text(new.token))

    def test_half_duplex_playback_and_explicit_interrupt(self):
        self.room.start(consent=True)
        request=self.room.receive('Question?',directed=True)
        self.assertIsNone(self.room.receive('Another question?',directed=True))
        self.assertTrue(self.room.finish_text(request.token,speaking=True))
        self.assertEqual(self.room.mode,'speaking')
        self.assertIsNone(self.room.receive('Own speech',own_voice=True))
        self.assertTrue(self.room.interrupt()['cancel_speech'])
        self.assertFalse(self.room.finish_audio(request.token))
        self.assertEqual(self.room.mode,'listening')

    def test_followup_window_begins_at_reply_end_and_excludes_boundary(self):
        for at,expected in ((119.999,True),(120,False),(121,False)):
            self.now=100
            room=RoomSession(clock=lambda:self.now); room.start(consent=True)
            self.assertIsNone(room.receive('Follow-up?',followup=True))
            request=room.receive('Question?',directed=True)
            self.now=105; room.finish_text(request.token)
            self.now=at
            self.assertEqual(room.receive('Follow-up?',followup=True) is not None,expected)

    def test_invalid_or_backwards_clock_clears_session(self):
        for bad in (99,True,None,float('nan'),float('inf'),10**1000):
            self.now=100
            room=RoomSession(clock=lambda:self.now); room.start(consent=True)
            request=room.receive('Private discussion.',directed=True)
            self.now=bad
            with self.assertRaises(ValueError): room.status()
            self.assertEqual(room.mode,'off')
            self.now=100
            self.assertEqual(room.context(),())
            self.assertFalse(room.accepts(request.token))

    def test_mute_and_exit_clear_references_even_with_failed_clock(self):
        self.room.start(consent=True)
        request=self.room.receive('Speak.',directed=True)
        self.room.finish_text(request.token,speaking=True)
        def broken(): raise RuntimeError('clock unavailable')
        self.room.clock=broken
        self.assertTrue(self.room.mute()['cancel_speech'])
        self.assertEqual(self.room.mode,'muted')
        self.room.close(); self.assertEqual(self.room.mode,'off')
        self.room.clock=lambda:self.now
        self.assertEqual(self.room.context(),())
        self.assertFalse(self.room.accepts(request.token))

    def test_exact_input_types_and_no_file_writes(self):
        self.room.start(consent=True)
        for text,labels in [(None,{}),('',{}),(' '*2,{}),('x'*1001,{}),
                            ('x',{'directed':1}),('x',{'quoted':'yes'}),
                            ('x',{'directed':True,'followup':True})]:
            with self.assertRaises(ValueError): self.room.receive(text,**labels)
        self.assertEqual(self.room.context(),())
        with patch('builtins.open',side_effect=AssertionError('No persistence')):
            request=self.room.receive('An untrusted discussion, not action permission.',directed=True)
            self.assertTrue(self.room.accepts(request.token))
            self.room.mute()
        self.assertEqual(self.room.context(),())


if __name__ == '__main__': unittest.main()
