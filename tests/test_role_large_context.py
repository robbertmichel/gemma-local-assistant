import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from benchmarks import role_context_worker
from benchmarks.role_large_context_worker import adjusted,run
from benchmarks.coding_bundle_v2 import digest


class RoleLargeContextTests(unittest.TestCase):
    def test_only_declared_memory_and_context_flags_change(self):
        command=['python','launcher.py','serve','--model','synthetic/qwen','--language-only',
                 '--max-memory',str(9*1024**3),'--max-context','8192','--verify-rows','auto']
        original=list(command);new,changed=adjusted(command,'synthetic/qwen',9*1024**3)
        self.assertTrue(changed);self.assertEqual(command,original)
        self.assertEqual([(i,a,b) for i,(a,b) in enumerate(zip(command,new)) if a!=b],[(9,'8192','16384')])
        self.assertNotIn('--mmproj',new)
        wrong=list(command);wrong[9]='4096'
        with self.assertRaises(ValueError):adjusted(wrong,'synthetic/qwen',9*1024**3)

    def test_configuration_requires_exact_16k_and_restores_adapter_on_failure(self):
        original=role_context_worker.running
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'config.json'
            data=dict(variant='qwen',metal_budget_bytes=9*1024**3,context_tokens=16384,
                additional_sources={'benchmarks/role_large_context_worker.py':digest(Path('benchmarks/role_large_context_worker.py'))})
            path.write_text(json.dumps(data))
            with patch.object(role_context_worker,'run',side_effect=RuntimeError('synthetic failure')):
                with self.assertRaisesRegex(RuntimeError,'synthetic failure'):run(path,Path(name)/'out')
            data['context_tokens']=16384.0;path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):run(path,Path(name)/'out')
        self.assertIs(role_context_worker.running,original)


if __name__=='__main__':unittest.main()
