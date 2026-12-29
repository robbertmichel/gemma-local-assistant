"""Launcher staging must retain alias behaviour and preserve rollback state."""

import json
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

import app_launcher_build as build
import setup_local


class LauncherBuildTests(unittest.TestCase):
    def bundle(self, root):
        bundle = root/'candidate.app'
        resources = bundle/'Contents/Resources'
        resources.mkdir(parents=True)
        (bundle/'Contents/MacOS').mkdir()
        (bundle/'Contents/Info.plist').write_bytes(plistlib.dumps({
            'CFBundleExecutable': 'Voice Assistant', 'PyMainFileNames': ['__boot__']}))
        (resources/'__boot__.py').write_text('original bootstrap')
        return bundle

    def test_internal_python_link_preserves_external_runtime_and_alias_detection(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = self.bundle(root)
            external = root/'installed'
            external.mkdir()
            python, icon = external/'python', external/'icon'
            python.write_bytes(b'installed Python')
            icon.write_bytes(b'icon')
            config = external/'config'
            config.mkdir()
            (config/'Makefile').write_bytes(b'configuration')
            lib = bundle/f'Contents/Resources/lib/python{build.sys.version_info.major}.{build.sys.version_info.minor}'
            lib.mkdir(parents=True)
            (lib/'config').symlink_to(root/'missing')
            (lib/'site.pyc').symlink_to(root/'missing-site')
            (bundle/'Contents/MacOS/python').symlink_to(python)
            (bundle/'Contents/Resources/Gemma.icns').symlink_to(icon)
            def compile_site(source, *, cfile, doraise):
                Path(cfile).write_bytes(b'compiled site')
            with patch.object(build.sysconfig, 'get_config_var', return_value=str(config)), \
                 patch.object(build.py_compile, 'compile', side_effect=compile_site):
                runtime = build.materialize(bundle)
            link = bundle/'Contents/MacOS/python'
            self.assertTrue(link.is_symlink())
            self.assertEqual(link.resolve(), runtime.resolve())
            self.assertEqual(runtime.read_bytes(), b'installed Python')
            self.assertEqual(python.read_bytes(), b'installed Python')
            self.assertEqual(list(p for p in bundle.rglob('*') if p.is_symlink()), [link])
            self.assertEqual((lib/'config/Makefile').read_bytes(), b'configuration')

    def test_failed_or_malformed_embedded_checks_restore_exact_bundle_metadata(self):
        cases = ['not JSON', '{}', '{"bootstrap_ok":1}', '{"bootstrap_ok":false}',
                 '{"bootstrap_ok":true,"unknown":1}', '[]']
        for result in cases:
            with self.subTest(result=result), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                bundle = self.bundle(root)
                info = bundle/'Contents/Info.plist'
                before = info.read_bytes()
                with patch.object(build, 'sign') as sign, patch.object(build, 'run', return_value=result):
                    with self.assertRaises((ValueError, RuntimeError)):
                        build.embedded_check(bundle, root)
                self.assertEqual(info.read_bytes(), before)
                self.assertEqual((bundle/'Contents/Resources/__boot__.py').read_text(), 'original bootstrap')
                self.assertFalse((bundle/'Contents/Resources/__candidate_selftest__.py').exists())
                self.assertEqual(sign.call_args.args[-1], 'final')

    def test_receipt_failure_restores_previous_app(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged, target = root/'stage/candidate.app', root/'dist/Voice Assistant.app'
            staged.mkdir(parents=True)
            target.mkdir(parents=True)
            (staged/'version').write_text('candidate')
            (target/'version').write_text('previous')
            with patch('native_build.record_app_launcher', side_effect=RuntimeError('receipt failed')):
                with self.assertRaisesRegex(RuntimeError, 'receipt failed'):
                    setup_local.publish_app(staged, target, {}, trial=False)
            self.assertEqual((target/'version').read_text(), 'previous')
            self.assertEqual((staged/'version').read_text(), 'candidate')
            self.assertFalse((staged.parent/'previous.app').exists())

    def test_successful_publication_keeps_previous_app_as_rollback(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged, target = root/'stage/candidate.app', root/'dist/Voice Assistant.app'
            staged.mkdir(parents=True)
            target.mkdir(parents=True)
            (staged/'version').write_text('candidate')
            (target/'version').write_text('previous')
            with patch('native_build.record_app_launcher') as record:
                self.assertEqual(setup_local.publish_app(staged, target, {'verified': True}, trial=False), target)
            record.assert_called_once_with(target, {'verified': True})
            self.assertEqual((target/'version').read_text(), 'candidate')
            self.assertEqual((staged.parent/'previous.app/version').read_text(), 'previous')

    def test_trial_refuses_to_replace_an_existing_app(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged, target = root/'candidate.app', root/'existing.app'
            staged.mkdir()
            target.mkdir()
            with self.assertRaisesRegex(RuntimeError, 'Refusing'):
                setup_local.publish_app(staged, target, {}, trial=True)
            self.assertTrue(staged.is_dir())
            self.assertTrue(target.is_dir())

    def test_prepare_rejects_live_bundle_before_mutating(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = self.bundle(root)
            before = (bundle/'Contents/Info.plist').read_bytes()
            with patch.object(build.platform, 'machine', return_value='x86_64'), \
                 patch.object(build.platform, 'system', return_value='Darwin'):
                with self.assertRaisesRegex(ValueError, 'isolated'):
                    build.prepare(bundle, root)
            self.assertEqual((bundle/'Contents/Info.plist').read_bytes(), before)
