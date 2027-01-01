import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from benchmarks import role_context_worker
from benchmarks.role_memory_worker import adjusted,run,running
from benchmarks.coding_bundle_v2 import digest


class RoleMemoryTests(unittest.TestCase):
    def test_only_owned_metal_argument_changes_without_mutating_command(self):
        command=['python','launcher.py','serve','--model','synthetic/mistral','--language-only',
                 '--max-memory',str(9*1024**3),'--max-context','8192','--verify-rows','auto']
        original=list(command);new,changed=adjusted(command,'synthetic/mistral',21*1024**3//2)
        self.assertTrue(changed);self.assertEqual(command,original)
        self.assertEqual([(i,a,b) for i,(a,b) in enumerate(zip(command,new)) if a!=b],
                         [(7,str(9*1024**3),str(21*1024**3//2))])
        self.assertEqual(adjusted(['ps','-p','123'],'synthetic/mistral',9*1024**3),(['ps','-p','123'],False))
        with self.assertRaises(ValueError):adjusted(command,'another/model',9*1024**3)
        for value in (True,0,'10.5G',12*1024**3):
            with self.assertRaises(ValueError):adjusted(command,'synthetic/mistral',value)

    def test_non_mistral_cannot_start_a_worker(self):
        with patch('subprocess.Popen') as popen,self.assertRaises(ValueError):
            with running(dict(variant='qwen'),None):pass
        popen.assert_not_called()

    def test_host_adapter_is_restored_when_worker_raises(self):
        original=role_context_worker.running
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'config.json'
            path.write_text(json.dumps(dict(variant='mistral',metal_budget_bytes=9*1024**3,
                additional_sources={'benchmarks/role_memory_worker.py':digest(Path('benchmarks/role_memory_worker.py'))})))
            with patch.object(role_context_worker,'run',side_effect=RuntimeError('synthetic worker failure')):
                with self.assertRaisesRegex(RuntimeError,'synthetic worker failure'):run(path,Path(name)/'output')
        self.assertIs(role_context_worker.running,original)


if __name__=='__main__':unittest.main()
