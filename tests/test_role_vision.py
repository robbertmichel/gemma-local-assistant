import base64
import json
from pathlib import Path
import tempfile
import unittest
from benchmarks.role_vision_bundle import freeze,load,request
from benchmarks.role_vision_runtime import command


class RoleVisionTests(unittest.TestCase):
    def test_real_rendered_inputs_sdk_request_and_frozen_source_hashes(self):
        import pymupdf
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'bundle';data=freeze(path)
            self.assertEqual(len(data['cases']),4)
            self.assertEqual(load(path),data)
            with pymupdf.open(path/'synthetic.pdf') as doc:
                self.assertEqual(doc.page_count,2)
            query=request(data['cases'][-1],path)
            self.assertNotIn('expected_json',query)
            parts=query['messages'][-1]['content']
            self.assertEqual(len(parts),3)
            for part in parts[1:]:
                raw=base64.b64decode(part['image_url']['url'].split(',',1)[1])
                self.assertTrue(raw.startswith(b'\x89PNG'))
                pix=pymupdf.Pixmap(raw)
                self.assertEqual((pix.width,pix.height),(640,480))
            with (path/'chart.png').open('ab') as stream:
                stream.write(b'changed')
            with self.assertRaises(ValueError):
                load(path)

    def test_explicit_local_projector_preserves_offline_budget_and_default_draft(self):
        config=dict(variant='qwen',package='/synthetic/package',model='synthetic/qwen',
            model_file='/synthetic/model.gguf',draft_directory='/synthetic/draft',
            projector='/synthetic/projector.gguf',effort='none')
        args=command(config,18000)
        self.assertIn('--mmproj',args)
        self.assertIn('--model-dir',args)
        self.assertIn('--offline',args)
        self.assertNotIn('--language-only',args)
        self.assertNotIn('--revision',args)
        self.assertEqual(args[args.index('--host')+1],'127.0.0.1')
        self.assertEqual(args[args.index('--max-memory')+1],str(9*1024**3))
        self.assertEqual(args[args.index('--verify-rows')+1],'auto')
        for value in (True,0,'9G',-1,25*1024**3):
            with self.assertRaises(ValueError):
                command(dict(config,metal_budget_bytes=value),18000)
        with self.assertRaises(ValueError):
            command(dict(config,variant='dory2'),18000)


if __name__=='__main__':
    unittest.main()
