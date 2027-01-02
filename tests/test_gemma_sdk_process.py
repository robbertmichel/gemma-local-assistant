"""The SDK process must import without host-only app dependencies."""
import subprocess
import sys
import unittest


class GemmaSDKProcessTest(unittest.TestCase):
    def test_worker_does_not_import_app_controller_dependencies(self):
        source='''import builtins,sys
original=builtins.__import__
def checked(name,*args,**kwargs):
 if name.split('.')[0] in ('ollama','local_gemma','programmer_runtime'):
  raise ImportError('Host dependency forbidden in SDK process')
 return original(name,*args,**kwargs)
builtins.__import__=checked
import benchmarks.gemma_sdk_server
assert 'local_gemma' not in sys.modules
'''
        row=subprocess.run([sys.executable,'-c',source],capture_output=True,timeout=15)
        self.assertEqual(row.returncode,0,row.stderr.decode())
