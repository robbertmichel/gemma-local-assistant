"""Stop must reach vision review and suppress image publication afterward."""

from contextlib import nullcontext
from pathlib import Path
import tempfile
import threading
from unittest.mock import Mock, patch
import unittest

from web import image_generation as images


class ImageReviewCancellationTest(unittest.TestCase):
    def test_review_passes_the_same_stop_event_to_model_transport(self):
        event=threading.Event()
        with patch.object(images,'read_image_attachment',return_value=b'image'), \
             patch.object(images.ollama,'chat',return_value={'message':{'content':'PASS'}}) as chat:
            self.assertEqual(images.review_image(Path('test.png'),'square','square',cancelled=event),'PASS')
            self.assertIs(chat.call_args.kwargs['cancelled'],event)
            self.assertFalse(event.is_set())

    def test_stop_during_review_removes_output_and_does_not_publish_success(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);worker=root/'worker';worker.touch()
            event=threading.Event();events=[];lock=threading.Lock()
            def launch(command,**kwargs):
                Path(command[command.index('--output')+1]).write_bytes(b'image')
                return Mock(poll=Mock(return_value=0),returncode=0)
            def review(**kwargs):
                self.assertIs(kwargs.get('cancelled'),event)
                event.set()
                raise InterruptedError('Stopped during vision review')
            with patch.multiple(images,ROOT=root,IMAGES=root/'images',CACHE=root/'cache',
                                WORKER=worker,_generation_lock=lock), \
                 patch.object(images,'compose_prompt',return_value='A blue square.'), \
                 patch.object(images,'read_image_attachment',return_value=b'image'), \
                 patch.object(images.ollama,'exclusive_model_runtime',return_value=nullcontext()), \
                 patch.object(images.ollama,'stop_server'), \
                 patch.object(images.ollama,'chat',side_effect=review), \
                 patch.object(images.subprocess,'Popen',side_effect=launch):
                with self.assertRaises(InterruptedError):
                    images.generate_image('blue square',[],events.append,event)
            self.assertFalse(any(x['type'] in {'generated_image','token'} for x in events))
            self.assertFalse(list((root/'images').iterdir()))
            self.assertTrue(lock.acquire(blocking=False))
            lock.release()
