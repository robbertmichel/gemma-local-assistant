"""Model-free publication receipts; no microphone, codec or playback qualification."""

from dataclasses import FrozenInstanceError
import unittest
from voice.room_session import RoomSession


class RoomCommitTests(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.room=RoomSession(clock=lambda:self.now)
        self.room.start(consent=True)

    def speaking(self):
        request=self.room.receive('Question?',directed=True)
        self.assertTrue(self.room.finish_text(request.token,speaking=True))
        return request

    def test_only_published_audio_enters_next_immutable_invitation(self):
        request=self.room.receive('Question?',directed=True)
        self.assertEqual(request.committed,())
        self.assertFalse(self.room.commit_audio(request.token,0,'Generated but not published'))
        self.room.finish_text(request.token,speaking=True)
        self.assertTrue(self.room.commit_audio(request.token,0,'Published first.'))
        self.assertEqual(request.committed,())
        self.room.finish_audio(request.token)
        next_request=self.room.receive('Follow-up?',directed=True)
        self.assertEqual([x.text for x in next_request.committed],['Published first.'])
        with self.assertRaises(FrozenInstanceError):next_request.committed[0].text='Changed'
        self.room.finish_text(next_request.token,speaking=True)
        self.room.commit_audio(next_request.token,0,'Published second.')
        self.assertEqual(len(next_request.committed),1)
        self.assertEqual(len(self.room.committed_audio()),2)

    def test_order_duplicate_and_foreign_receipts_do_not_mutate_history(self):
        request=self.speaking()
        self.assertTrue(self.room.commit_audio(request.token,0,'First'))
        before=self.room.committed_audio()
        for token,sequence in ((request.token,0),(request.token,2),(object(),1),(None,1)):
            with self.subTest(sequence=sequence):
                self.assertFalse(self.room.commit_audio(token,sequence,'Rejected'))
                self.assertEqual(self.room.committed_audio(),before)
        self.assertTrue(self.room.commit_audio(request.token,1,'Second'))

    def test_stop_keeps_already_published_history_but_rejects_late_output(self):
        request=self.speaking();self.room.commit_audio(request.token,0,'Already heard')
        self.assertTrue(self.room.interrupt()['cancel_speech'])
        self.assertFalse(self.room.commit_audio(request.token,1,'Late'))
        next_request=self.speaking()
        self.assertFalse(self.room.commit_audio(request.token,1,'Old request'))
        self.assertTrue(self.room.commit_audio(next_request.token,0,'New request'))
        self.assertEqual([x.text for x in self.room.committed_audio()],['Already heard','New request'])

    def test_receipt_identity_and_history_expire_at_exact_boundaries(self):
        request=self.speaking();self.now=110
        self.room.commit_audio(request.token,0,'Published')
        self.now=160
        self.assertFalse(self.room.commit_audio(request.token,1,'Expired request'))
        self.now=169.999
        self.assertEqual(len(self.room.committed_audio()),1)
        self.now=170
        self.assertEqual(self.room.committed_audio(),())
        self.assertEqual(self.room.status()['characters'],0)

    def test_user_and_published_history_share_existing_memory_caps(self):
        request=self.speaking()
        for sequence in range(100):self.assertTrue(self.room.commit_audio(request.token,sequence,'chunk'))
        self.assertLessEqual(len(self.room.context())+len(self.room.committed_audio()),64)
        for sequence in range(100,110):self.assertTrue(self.room.commit_audio(request.token,sequence,'x'*1000))
        size=sum(map(len,self.room.context()))+sum(len(x.text) for x in self.room.committed_audio())
        self.assertEqual(self.room.status()['characters'],size)
        self.assertLessEqual(size,8000)
        self.assertTrue(self.room.status()['context_truncated'])

    def test_bad_receipt_types_and_bounds_fail_without_publishing(self):
        request=self.speaking()
        for sequence,text in ((True,'text'),(-1,'text'),(1.0,'text'),(0,None),(0,False),
                              (0,''),(0,'   '),(0,'x'*1001)):
            with self.subTest(sequence=sequence,text_type=type(text).__name__):
                with self.assertRaises(ValueError):self.room.commit_audio(request.token,sequence,text)
                self.assertEqual(self.room.committed_audio(),())
        self.assertTrue(self.room.commit_audio(request.token,0,'Valid'))

    def test_mute_exit_and_new_consent_clear_published_history(self):
        for operation in ('mute','close','start'):
            self.room.start(consent=True)
            request=self.speaking();self.room.commit_audio(request.token,0,'Private output')
            if operation=='start':self.room.start(consent=True)
            else:getattr(self.room,operation)()
            self.assertEqual(self.room.committed_audio(),())
            self.assertFalse(self.room.commit_audio(request.token,1,'Late'))

    def test_clock_rollback_clears_publication_history_and_request(self):
        request=self.speaking();self.room.commit_audio(request.token,0,'Published')
        self.now=99
        with self.assertRaises(ValueError):self.room.committed_audio()
        self.now=100
        self.assertEqual(self.room.mode,'off')
        self.assertEqual(self.room.committed_audio(),())
        self.assertFalse(self.room.commit_audio(request.token,1,'Late'))
