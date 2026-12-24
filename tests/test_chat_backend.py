"""Optional backend selection must preserve Native and exact worker ownership."""

import copy
from pathlib import Path
import shlex
import tempfile
import unittest
from unittest.mock import patch

import gemma_config
from inference_backends import selection


class ChatBackendTest(unittest.TestCase):
    def config(self):
        value = gemma_config.load(Path('/nonexistent-fixture.ini'))
        result = type(value)(interpolation=None)
        result.read_dict({name:dict(value[name]) for name in value.sections()})
        return result

    def test_existing_installs_remain_native_without_vendor_import(self):
        sentinel = object()
        with patch.object(selection,'setting',return_value='llama'):
            self.assertIs(selection.profile(sentinel),sentinel)
        self.assertEqual(self.config()['chat']['backend'],'llama')
        with patch.object(selection,'setting',return_value='litert'),patch.object(selection,'cpu_only',return_value=True):
            with self.assertRaisesRegex(ValueError,'CPU-only'):
                selection.profile(sentinel)

    def test_unsupported_profiles_cpu_memory_and_context_fail_closed(self):
        valid = self.config();valid['chat']['backend']='litert'
        valid['hardware'].update(architecture='arm64',memory_bytes=str(24*1024**3))
        gemma_config.validate(valid)
        for section,key,value in [('installation','profile','small'),('installation','profile','full'),
            ('chat','cpu_only','true'),('hardware','architecture','x86_64'),
            ('hardware','memory_bytes',str(8*1024**3)),('model.medium','context','8192')]:
            bad=copy.deepcopy(valid);bad[section][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                gemma_config.validate(bad)

    def test_only_exact_worker_asset_port_and_options_are_owned(self):
        with tempfile.TemporaryDirectory() as temporary:
            interpreter=Path(temporary)/'python';interpreter.touch()
            asset=Path(temporary)/'gemma-4-12B-it-gpu.litertlm';asset.touch()
            def path(section,key):return interpreter if key=='python' else asset
            with patch.object(selection,'path_setting',side_effect=path):
                command=selection.command()
                self.assertTrue(selection.owns(shlex.join(command),asset))
                self.assertFalse(selection.owns(shlex.join(command),asset,port=12345))
                for bad in [command+['--model','other'], command[:-1],
                            [command[0],'-m','unrelated',*command[3:]]]:
                    self.assertFalse(selection.owns(shlex.join(bad),asset))
                command[command.index('--port')+1]='12345'
                self.assertTrue(selection.owns(shlex.join(command),asset,port=12345))
                interpreter.unlink()
                with self.assertRaisesRegex(RuntimeError,'missing'):
                    selection.command()

    def test_macos_framework_launcher_is_limited_to_the_configured_framework(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);framework=root/'Python.framework/Versions/3.12'
            interpreter=framework/'bin/python3.12';interpreter.parent.mkdir(parents=True);interpreter.touch()
            launcher=framework/'Resources/Python.app/Contents/MacOS/Python'
            launcher.parent.mkdir(parents=True);launcher.touch()
            asset=root/'gemma-4-12B-it-gpu.litertlm';asset.touch()
            def path(section,key):return interpreter if key=='python' else asset
            with patch.object(selection,'path_setting',side_effect=path):
                command=selection.command();command[0]=str(launcher)
                self.assertTrue(selection.owns(shlex.join(command),asset))
                command[0]=str(root/'Other.framework/Resources/Python.app/Contents/MacOS/Python')
                self.assertFalse(selection.owns(shlex.join(command),asset))
