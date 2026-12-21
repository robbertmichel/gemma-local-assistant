"""Dory isolation, bounded settings and asset integrity before native loading."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from benchmarks import dory_trial as trial


class DoryTrialTest(unittest.TestCase):
    def test_cpu_plan_keeps_loop_policy_and_network_private(self):
        plan=trial.command(Path('/synthetic/model.gguf'),4,'last_loop',4096,cpu=True)
        for flag,value in [('--host','127.0.0.1'),('--parallel','1'),('--gpu-layers','0'),
                           ('--ctx-size','4096'),('--cache-ram','0'),('--flash-attn','off')]:
            self.assertEqual(plan[plan.index(flag)+1],value)
        self.assertIn('dory.num_loops=int:4,dory.recurrent_kv_cache_mode=str:last_loop',plan)
        self.assertIn('--no-context-shift',plan)
        self.assertFalse(any('draft' in x or 'mmproj' in x for x in plan))
        for loops,mode,context in [(8,'per_loop',4096),(2,'unknown',4096),(2,'per_loop',8192)]:
            with self.assertRaises(ValueError):
                trial.command(Path('/synthetic/model.gguf'),loops,mode,context,cpu=False)

    def test_checksum_rejects_modified_asset_and_backend_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            asset=Path(directory)/'model.gguf';asset.write_bytes(b'fixture')
            manifest=Path(directory)/'provenance.json'
            value={'backend_revision':trial.REVISION,'size':7,
                   'sha256':hashlib.sha256(b'fixture').hexdigest()}
            manifest.write_text(json.dumps(value))
            with patch.object(trial,'PROVENANCE',manifest):
                self.assertEqual(trial.verify_asset(asset),value)
                asset.write_bytes(b'changed')
                with self.assertRaisesRegex(RuntimeError,'checksum'):
                    trial.verify_asset(asset)
                value['backend_revision']='unqualified';manifest.write_text(json.dumps(value))
                with self.assertRaisesRegex(RuntimeError,'backend provenance'):
                    trial.verify_asset(asset)

    def test_hidden_output_is_allowed_only_when_thinking_was_requested(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'report.json'
            for thinking in (False,True):
                report={'groups':[]}
                with patch.object(trial,'Runtime') as runtime,patch.object(trial,'probe') as probe:
                    native=runtime.return_value.__enter__.return_value
                    native.start.return_value={};native.stop.return_value={};native.summary.return_value={}
                    native.snapshot.return_value={'process':{'user_cpu_seconds':0,'system_cpu_seconds':0}}
                    probe.return_value={'answer':'READY','hidden_reasoning':'SYNTHETIC_PRIVATE',
                        'finish_reason':'stop','tool_calls':[],'wall_ms':1}
                    trial.group('dory',Path(directory)/'model.gguf',2,'per_loop',0,
                        report,path,quick=True,thinking=thinking)
                row=report['groups'][0]['rows'][0]
                self.assertEqual(row['passed'],thinking)
                self.assertEqual(row['fenced_content_passed'],thinking)
                self.assertTrue(row['hidden_tokens_or_text_present'])

    def test_guard_after_last_answer_stops_before_another_setting_can_load(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'report.json';report={'groups':[]}
            with patch.object(trial,'Runtime') as runtime,patch.object(trial,'probe') as probe:
                native=runtime.return_value.__enter__.return_value
                native.start.return_value={};native.stop.return_value={}
                native.summary.return_value={'guard_stop_reason':'late swap guard'}
                native.snapshot.return_value={'process':{'user_cpu_seconds':0,'system_cpu_seconds':0}}
                probe.return_value={'answer':'READY','hidden_reasoning':'','finish_reason':'stop',
                                    'tool_calls':[],'wall_ms':1}
                with self.assertRaisesRegex(RuntimeError,'late swap guard'):
                    trial.group('dory',Path(directory)/'model.gguf',2,'per_loop',0,
                        report,path,quick=True,thinking=False)
            saved=json.loads(path.read_text())['groups'][0]
            self.assertEqual(saved['status'],'failed')
            self.assertEqual(saved['error'],'late swap guard')
            self.assertEqual(len(saved['rows']),1)
