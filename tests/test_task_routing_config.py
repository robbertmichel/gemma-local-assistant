"""Hybrid policy requires a qualified M5 and preserves portable installations."""

import copy
from pathlib import Path
import tempfile
import unittest

import gemma_config
from configure_install import configure


class TaskRoutingConfigTest(unittest.TestCase):
    def test_only_qualified_native_conversation_and_litert_work_are_valid(self):
        value=copy.deepcopy(gemma_config.load(Path('/synthetic/missing.ini')))
        value['hardware'].update(architecture='arm64',memory_bytes=str(24*1024**3))
        value['chat'].update(backend='llama',work_backend='litert')
        gemma_config.validate(value)
        for section,key,bad in [('chat','work_backend','unknown'),('chat','backend','litert'),
                ('hardware','architecture','x86_64'),('hardware','memory_bytes',str(8*1024**3)),
                ('installation','profile','small'),('installation','profile','full')]:
            previous=value[section][key]
            with self.subTest(key=key,bad=bad):
                value[section][key]=bad
                with self.assertRaises(ValueError):gemma_config.validate(value)
                value[section][key]=previous

    def test_medium_reinstall_preserves_opt_in_and_other_profiles_clear_it(self):
        facts={'system_model':'synthetic','cpu':'synthetic','architecture':'arm64',
               'memory_bytes':str(24*1024**3),'os':'synthetic','cores':'8'}
        for core in (False,True):
            for profile in ('small','full'):
                with self.subTest(core=core,profile=profile),tempfile.TemporaryDirectory() as name:
                    path=Path(name)/'gemma.ini';value=gemma_config.load(path)
                    value['hardware'].update(facts);value['chat'].update(backend='llama',work_backend='litert')
                    with path.open('w') as stream:value.write(stream)
                    gemma_config.load.cache_clear()
                    configure(path,profile='medium',core_only=core,hardware=facts)
                    self.assertEqual(gemma_config.load(path)['chat']['work_backend'],'litert')
                    configure(path,profile=profile,core_only=core,hardware=facts)
                    self.assertEqual(gemma_config.load(path)['chat']['backend'],'llama')
                    self.assertEqual(gemma_config.load(path)['chat']['work_backend'],'')
                    gemma_config.load.cache_clear()
