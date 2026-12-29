"""Configuration migration, install matrix and failure safety."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import gemma_config as settings
from configure_install import configure


class ConfigurationTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'gemma.ini'
        self.environment = patch.dict(os.environ, GEMMA_CONFIG=str(self.path))
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.addCleanup(settings.load.cache_clear)
        settings.load.cache_clear()

    def hardware(self, architecture, memory=16*1024**3):
        return dict(system_model='TestMac', cpu='TestCPU', architecture=architecture,
                    os='macOS', cores='4', memory_bytes=str(memory))

    def test_all_install_types_and_profiles(self):
        for architecture in ('arm64', 'x86_64'):
            for profile in ('small', 'medium', 'full', 'large', 'e2b'):
                for core in (False, True):
                    with self.subTest(architecture=architecture, profile=profile, core=core):
                        self.path.unlink(missing_ok=True)
                        configure(self.path, profile=profile, core_only=core,
                                  hardware=self.hardware(architecture))
                        config = settings.load(self.path)
                        self.assertEqual(config['installation']['profile'], settings.ALIASES.get(profile, profile))
                        self.assertEqual(config.getboolean('installation', 'core_only'), core)
                        self.assertEqual(settings.cpu_only(), architecture == 'x86_64')
                        self.assertEqual(config['tts']['runtime'], 'onnx' if architecture == 'x86_64' else 'mlx')
                        self.assertEqual(config.getint('hardware', 'memory_bytes'), 16*1024**3)

    def test_reinstall_preserves_choices_and_refreshes_hardware(self):
        configure(self.path, profile='small', hardware=self.hardware('arm64'))
        config = settings.load(self.path)
        config['tts']['voice'] = 'bf_emma'
        config['model.small']['directory'] = '/custom weights/models'
        with self.path.open('w') as stream:
            config.write(stream)
        configure(self.path, hardware=self.hardware('arm64', 24*1024**3))
        self.assertEqual(settings.setting('tts', 'voice'), 'bf_emma')
        self.assertEqual(settings.path_setting('model.small', 'directory'), Path('/custom weights/models'))
        self.assertEqual(settings.setting('installation', 'profile'), 'small')
        with patch.dict(os.environ, KOKORO_VOICE='af_heart', GEMMA_CPU_ONLY='1'):
            self.assertEqual(settings.setting('tts', 'voice', 'KOKORO_VOICE'), 'af_heart')
            self.assertTrue(settings.cpu_only())

    def test_missing_ini_uses_template_and_relative_paths_use_checkout(self):
        self.assertEqual(settings.path_setting('tts', 'worker_python'), settings.ROOT/'.venv-mlx315/bin/python')
        self.assertEqual(settings.setting('tts', 'voice'), 'af_bella')

    def test_invalid_ini_is_not_overwritten(self):
        for text in ('[installation]\nschema=99\n', '[tts]\nspeed=nan\n', '[tts]\nonnx_worker_python= \n', '[chat]\ncpu_only=maybe\n', '[model.small]\nfiles=/absolute.gguf\n'):
            self.path.write_text(text)
            with self.assertRaises(ValueError):
                configure(self.path, hardware=self.hardware('arm64'))
            self.assertEqual(self.path.read_text(), text)

    def test_failed_publication_preserves_previous_file(self):
        configure(self.path, hardware=self.hardware('arm64'))
        original = self.path.read_bytes()
        with patch.object(Path, 'replace', side_effect=OSError('disk error')):
            with self.assertRaises(OSError):
                configure(self.path, profile='full', hardware=self.hardware('arm64'))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_consumers_use_installed_profile_paths_and_cached_memory(self):
        import subprocess
        import sys
        configure(self.path, profile='small', hardware=self.hardware('arm64'))
        config = settings.load(self.path)
        config['model.small']['directory'] = '/custom weights/e2b'
        config['model.small']['context'] = '4096'
        config['chat']['batch_size'] = '256'
        with self.path.open('w') as stream:
            config.write(stream)
        code = '''from unittest.mock import patch
from model_profiles import active_profile
import local_gemma
from web.diagnostics import memory
assert str(active_profile().target).startswith('/custom weights/e2b/')
assert active_profile().context == 4096
command=local_gemma._server_command()
assert command[command.index('--batch-size')+1]=='256'
with patch('web.diagnostics._capture',return_value=None) as capture:
    assert memory()['total_bytes']==16*1024**3
    assert all(call.args[0][0]!='sysctl' for call in capture.call_args_list)
'''
        subprocess.run([sys.executable, '-c', code], check=True, timeout=15,
                       capture_output=True, text=True)
