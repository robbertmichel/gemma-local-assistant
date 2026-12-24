"""Atomic backend changes preserve private settings and fail before writes."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configure_chat_backend as configure
import gemma_config


class ConfigureBackendTest(unittest.TestCase):
    def test_select_and_rollback_preserve_every_other_value(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);path=root/'gemma.ini';asset=root/'gemma-4-12B-it-gpu.litertlm'
            python=root/'python';python.touch();asset.write_bytes(b'synthetic model')
            config=gemma_config.load(path)
            config['hardware'].update(architecture='arm64',memory_bytes=str(24*1024**3))
            config['litert'].update(python=str(python),model=str(asset))
            config['helper']['ssh_host']='synthetic-peer.example'
            with path.open('w') as stream:config.write(stream)
            gemma_config.load.cache_clear();before=gemma_config.load(path)
            values={name:dict(before[name]) for name in before.sections()}
            pinned={'file':asset.name,'bytes':asset.stat().st_size,
                    'sha256':hashlib.sha256(asset.read_bytes()).hexdigest()}
            manifest=json.loads((Path(__file__).parents[1]/'benchmarks/litert-provenance.json').read_text())
            expected={row['name']:row['version'] for row in manifest['packages']
                      if row['name'] in ('litert-lm-nightly','coreai-core','litert-lm-api-nightly')}
            with patch.object(configure,'pinned_model',return_value=pinned), \
                 patch.object(configure.subprocess,'check_output',return_value=json.dumps(expected)):
                configure.configure(path,'litert')
            self.assertEqual(before['chat']['backend'],'llama')
            after=gemma_config.load(path)
            self.assertEqual(after['chat']['backend'],'litert')
            for section,items in values.items():
                for key,value in items.items():
                    if (section,key)!=('chat','backend'):self.assertEqual(after[section][key],value)
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            configure.configure(path,'llama')
            self.assertEqual(gemma_config.load(path)['chat']['backend'],'llama')
            with patch.object(configure,'pinned_model',return_value=pinned), \
                 patch.object(configure.subprocess,'check_output',return_value=json.dumps(expected)):
                configure.configure(path,'llama','litert')
            hybrid=gemma_config.load(path)
            self.assertEqual(hybrid['chat']['backend'],'llama')
            self.assertEqual(hybrid['chat']['work_backend'],'litert')
            for section,items in values.items():
                for key,value in items.items():
                    if (section,key) not in {('chat','backend'),('chat','work_backend')}:
                        self.assertEqual(hybrid[section][key],value)
            with patch.object(configure,'pinned_model',side_effect=AssertionError('Rollback must not need SDK')):
                configure.configure(path,'llama','')
            self.assertEqual(gemma_config.load(path)['chat']['work_backend'],'')
            gemma_config.load.cache_clear()

    def test_unsupported_selection_and_missing_assets_leave_original_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'gemma.ini';path.write_text('[installation]\nprofile=small\n')
            before=path.read_bytes()
            for backend in ('unknown','litert'):
                with self.assertRaises(ValueError):configure.configure(path,backend)
                self.assertEqual(path.read_bytes(),before)
            self.assertFalse(any(path.parent.glob('tmp*')))
            gemma_config.load.cache_clear()

    def test_core_and_full_reinstalls_preserve_selection_until_profile_changes(self):
        from configure_install import configure as reinstall
        for core_only in (True,False):
            with self.subTest(core_only=core_only),tempfile.TemporaryDirectory() as temporary:
                path=Path(temporary)/'gemma.ini'
                config=gemma_config.load(path)
                facts={'system_model':'synthetic','cpu':'synthetic','architecture':'arm64',
                    'memory_bytes':str(24*1024**3),'os':'synthetic','cores':'8'}
                config['hardware'].update(facts);config['chat']['backend']='litert'
                with path.open('w') as stream:config.write(stream)
                gemma_config.load.cache_clear()
                reinstall(path,profile='medium',core_only=core_only,hardware=facts)
                self.assertEqual(gemma_config.load(path)['chat']['backend'],'litert')
                reinstall(path,profile='small',core_only=core_only,hardware=facts)
                self.assertEqual(gemma_config.load(path)['chat']['backend'],'llama')
                self.assertEqual(gemma_config.load(path)['installation']['profile'],'small')
                gemma_config.load.cache_clear()

    def test_latest_private_values_are_loaded_after_lock_not_reused_from_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'gemma.ini';path.write_text('[tts]\nvoice=bf_emma\n')
            cached=gemma_config.load(path)
            path.write_text('[tts]\nvoice=af_heart\n')
            configure.configure(path,'llama','')
            self.assertEqual(gemma_config.load(path)['tts']['voice'],'af_heart')
            self.assertEqual(cached['tts']['voice'],'bf_emma')
            gemma_config.load.cache_clear()
