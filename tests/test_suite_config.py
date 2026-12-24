"""Standard unit discovery isolates settings; optional direct checks keep theirs."""

import os
from pathlib import Path
import subprocess
import sys
import unittest

import gemma_config


class SuiteConfigTest(unittest.TestCase):
    def test_standard_discovery_uses_synthetic_defaults_not_owner_policy(self):
        path=gemma_config.config_path()
        self.assertEqual(path.name,'synthetic.ini')
        self.assertTrue(path.parent.name.startswith('gemma-unit-config-'))
        self.assertFalse(path.exists())
        self.assertEqual(gemma_config.setting('chat','work_backend'),'')

    def test_direct_optional_entry_keeps_explicit_configuration(self):
        environment=dict(os.environ,GEMMA_CONFIG='/synthetic/direct-fixture.ini')
        code='import os,tests;print(os.environ["GEMMA_CONFIG"])'
        result=subprocess.check_output([sys.executable,'-c',code],env=environment,text=True,timeout=15)
        self.assertEqual(result.strip(),'/synthetic/direct-fixture.ini')
