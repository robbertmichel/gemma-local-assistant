"""Precision/cache selection is explicit; unit checks never start a model."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from contextlib import ExitStack

from benchmarks import dory_precision_probe as probe


class DoryPrecisionProbeTest(unittest.TestCase):
    def test_explicit_precision_and_cache_keep_base_command_independent(self):
        source=['binary','--model','original','--override-kv','original-cache',
                '--ctx-size','4096','--reasoning','off']
        original=source.copy()
        manifest=json.loads((probe.ROOT/'benchmarks/dory2-provenance.json').read_text())
        with patch.object(probe,'selected',return_value=(None,None,source)):
            for precision,key in [('bf16','official'),('q5','local_q5')]:
                for cache in ('last_loop','per_loop'):
                    with self.subTest(precision=precision,cache=cache):
                        asset,sha,size,cmd=probe.configuration(precision,cache)
                        self.assertEqual(asset.name,manifest[key]['file'])
                        self.assertEqual(sha,manifest[key]['sha256'])
                        self.assertEqual(size,manifest[key]['size'])
                        self.assertEqual(cmd[cmd.index('--override-kv')+1],
                            'dory2.num_loops=int:4,dory2.recurrent_kv_cache_mode=str:'+cache)
                        self.assertEqual(cmd[cmd.index('--reasoning')+1],'off')
                        cmd.append('changed');self.assertEqual(source,original)

    def test_unknown_wrong_type_and_version_one_selections_refused(self):
        for precision,cache in [('dory1','last_loop'),('BF16','last_loop'),(True,'last_loop'),
                (None,'last_loop'),('bf16',False),('q5','unknown'),('q5',[])]:
            with self.subTest(precision=precision,cache=cache),self.assertRaises(ValueError):
                probe.configuration(precision,cache)

    def test_existing_evidence_and_resident_models_are_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            output=Path(temporary)/'result.json';output.write_text('earlier evidence')
            with self.assertRaises(ValueError):probe.run('bf16','last_loop',output)
            self.assertEqual(output.read_text(),'earlier evidence');output.unlink()
            with patch('inference_backends.routing.resident',return_value={'pid':1}), \
                    patch.object(probe.gemma,'ensure_server') as start, \
                    self.assertRaises(RuntimeError):
                try:probe.run('bf16','last_loop',output)
                finally:start.assert_not_called()
            self.assertFalse(output.exists())

    def test_bad_asset_rejected_before_loading_through_full_nocache_verifier(self):
        from model_integrity import model_sha256
        for size in (3, 4):
            with self.subTest(declared_size=size), tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);asset=root/'model.gguf';asset.write_bytes(b'abc')
                output=root/'result.json'
                with patch('inference_backends.routing.resident',return_value=None), \
                     patch.object(probe.gemma,'_healthy',return_value=False), \
                     patch.object(probe,'configuration',return_value=(asset,'0'*64,size,['fake'])), \
                     patch.object(probe,'model_sha256',wraps=model_sha256,create=True) as verify, \
                     patch.object(probe,'Runtime') as runtime:
                    with self.assertRaisesRegex(ValueError,'precision asset changed'):
                        probe.run('bf16','last_loop',output)
                    runtime.assert_not_called()
                    if size==3:verify.assert_called_once_with(asset)
                    else:verify.assert_not_called()
                self.assertEqual(asset.read_bytes(),b'abc')
                self.assertFalse(output.exists())

    def test_stop_uses_isolated_chat_and_restores_router_on_success_and_failure(self):
        import benchmarks.inference_cases as cases
        daily_chat=probe.gemma.chat
        for fail in (False,True):
            with self.subTest(stop_fails=fail), tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);asset=root/'model.gguf';asset.write_bytes(b'abc')
                output=root/'result.json';runtime=MagicMock()
                runtime.__enter__.return_value=runtime
                runtime.reason=None;runtime.summary.return_value={}
                runtime.start.return_value={};runtime.stop.return_value={'exited':True}
                job=MagicMock()
                def create_job():
                    self.assertIs(probe.gemma.chat,probe.gemma._chat)
                    return job
                def busy(*args,**kwargs):
                    self.assertIs(probe.gemma.chat,probe.gemma._chat)
                    return [{'is_processing':True}]
                def stop(*args,**kwargs):
                    self.assertIs(probe.gemma.chat,probe.gemma._chat)
                    if fail:raise RuntimeError('synthetic Stop failure')
                    return {'settled':True}
                with ExitStack() as stack:
                    for target,name,kwargs in (
                        ('inference_backends.routing','resident',{'return_value':None}),
                        (probe.gemma,'_healthy',{'return_value':False}),
                        (probe,'configuration',{'return_value':(asset,'verified',3,['fake'])}),
                        (probe,'model_sha256',{'return_value':'verified'}),
                        (probe,'Runtime',{'return_value':runtime}),
                        (probe,'collect',{'return_value':{'finish_reason':'stop','answer':'READY','private_reasoning_characters':0}}),
                        (cases,'Job',{'side_effect':create_job}),
                        (cases,'wait_busy',{'side_effect':busy}),
                        (cases,'stop_job',{'side_effect':stop})):
                        if isinstance(target,str):stack.enter_context(patch(target+'.'+name,**kwargs))
                        else:stack.enter_context(patch.object(target,name,**kwargs))
                    if fail:
                        with self.assertRaisesRegex(RuntimeError,'synthetic Stop failure'):
                            probe.run('bf16','last_loop',output)
                    else:probe.run('bf16','last_loop',output)
                self.assertIs(probe.gemma.chat,daily_chat)
                job.cancelled.set.assert_called_once()
                job.thread.join.assert_called_once_with(timeout=5)
                runtime.stop.assert_called_once()
                self.assertEqual(asset.read_bytes(),b'abc')
                self.assertEqual(json.loads(output.read_text())['status'],'failed' if fail else 'complete')
