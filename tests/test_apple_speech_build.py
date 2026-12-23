"""A failed speech rebuild must preserve the complete working app bundle."""

from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from voice import build_apple_speech as build


class SpeechBuildPublicationTests(unittest.TestCase):
    def test_signing_failure_keeps_installed_binary_and_metadata(self):
        for fail_at in ('compile', 'sign', 'verify'):
            with self.subTest(fail_at=fail_at), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                bundle = root/'.native-runtime/Gemma Speech.app'
                executable = bundle/'Contents/MacOS/GemmaSpeech'
                executable.parent.mkdir(parents=True)
                executable.write_bytes(b'working executable')
                metadata = bundle/'Contents/Info.plist'
                metadata.write_bytes(b'working metadata')
                def command(args, **kwargs):
                    if args[:2] == ['xcrun', 'swiftc']:
                        if fail_at == 'compile':
                            raise subprocess.CalledProcessError(1, args)
                        Path(args[args.index('-o')+1]).write_bytes(b'new executable')
                    if args[0] == 'codesign' and (
                            '--force' in args if fail_at == 'sign' else '--verify' in args):
                        raise subprocess.CalledProcessError(1, args)
                with patch.multiple(build, ROOT=root, BUNDLE=bundle, EXECUTABLE=executable), \
                        patch.object(build.platform, 'system', return_value='Darwin'), \
                        patch.object(build.platform, 'machine', return_value='arm64'), \
                        patch.object(build.subprocess, 'run', side_effect=command):
                    with self.assertRaises(subprocess.CalledProcessError):
                        build.build()
                self.assertEqual(executable.read_bytes(), b'working executable')
                self.assertEqual(metadata.read_bytes(), b'working metadata')

    def test_publication_failure_restores_old_bundle_or_retains_recovery_copy(self):
        for rollback_fails in (False, True):
            with self.subTest(rollback_fails=rollback_fails), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                bundle = root/'.native-runtime/Gemma Speech.app'
                executable = bundle/'Contents/MacOS/GemmaSpeech'
                executable.parent.mkdir(parents=True)
                executable.write_bytes(b'working executable')
                def candidate(path, runtime):
                    path.mkdir()
                    (path/'verified').write_bytes(b'new candidate')
                original_replace = build.os.replace
                def replace(source, destination):
                    if destination == bundle and (source.name == bundle.name or rollback_fails):
                        raise OSError('injected publication failure')
                    original_replace(source, destination)
                with patch.multiple(build, ROOT=root, BUNDLE=bundle, EXECUTABLE=executable), \
                        patch.object(build, '_build_candidate', side_effect=candidate), \
                        patch.object(build.os, 'replace', side_effect=replace):
                    with self.assertRaises((OSError, RuntimeError)):
                        build.build()
                backups = list(bundle.parent.glob('.speech-previous-*.app'))
                if rollback_fails:
                    self.assertFalse(bundle.exists())
                    self.assertEqual(len(backups), 1)
                    recovered = backups[0]/'Contents/MacOS/GemmaSpeech'
                    self.assertEqual(recovered.read_bytes(), b'working executable')
                else:
                    self.assertEqual(executable.read_bytes(), b'working executable')
                    self.assertEqual(backups, [])
                self.assertEqual(list(bundle.parent.glob('speech-install-*')), [])

    def test_verified_candidate_replaces_bundle_without_leaving_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = root/'.native-runtime/Gemma Speech.app'
            executable = bundle/'Contents/MacOS/GemmaSpeech'
            executable.parent.mkdir(parents=True)
            executable.write_bytes(b'previous')
            def candidate(path, runtime):
                binary = path/'Contents/MacOS/GemmaSpeech'
                binary.parent.mkdir(parents=True)
                binary.write_bytes(b'verified candidate')
                self.assertEqual(executable.read_bytes(), b'previous')
            with patch.multiple(build, ROOT=root, BUNDLE=bundle, EXECUTABLE=executable), \
                    patch.object(build, '_build_candidate', side_effect=candidate):
                self.assertEqual(build.build(), executable)
            self.assertEqual(executable.read_bytes(), b'verified candidate')
            self.assertEqual(list(bundle.parent.iterdir()), [bundle])

    def test_failed_first_install_leaves_no_partial_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = root/'.native-runtime/Gemma Speech.app'
            with patch.multiple(build, ROOT=root, BUNDLE=bundle), \
                    patch.object(build, '_build_candidate', side_effect=RuntimeError('compile failure')):
                with self.assertRaisesRegex(RuntimeError, 'compile failure'):
                    build.build()
            self.assertFalse(bundle.exists())
            self.assertEqual(list(bundle.parent.iterdir()), [])

    def test_non_directory_and_symlink_destinations_are_preserved(self):
        for kind in ('file', 'symlink'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                bundle = root/'unexpected.app'
                target = root/'target'
                target.write_bytes(b'preserved target')
                if kind == 'file':
                    bundle.write_bytes(b'preserved file')
                else:
                    bundle.symlink_to(target)
                with patch.multiple(build, ROOT=root, BUNDLE=bundle), \
                        patch.object(build, '_build_candidate') as compile_candidate:
                    with self.assertRaisesRegex(RuntimeError, 'regular app directory'):
                        build.build()
                    compile_candidate.assert_not_called()
                self.assertEqual(target.read_bytes(), b'preserved target')
                if kind == 'file':
                    self.assertEqual(bundle.read_bytes(), b'preserved file')
                else:
                    self.assertTrue(bundle.is_symlink())

    def test_interrupted_publication_restores_working_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = root/'.native-runtime/Gemma Speech.app'
            bundle.mkdir(parents=True)
            (bundle/'working').write_bytes(b'old working app')
            def candidate(path, runtime):
                path.mkdir()
            original_replace = build.os.replace
            def replace(source, destination):
                if destination == bundle and source.name == bundle.name:
                    raise KeyboardInterrupt('owner interrupted publication')
                original_replace(source, destination)
            with patch.multiple(build, ROOT=root, BUNDLE=bundle), \
                    patch.object(build, '_build_candidate', side_effect=candidate), \
                    patch.object(build.os, 'replace', side_effect=replace):
                with self.assertRaises(KeyboardInterrupt):
                    build.build()
            self.assertEqual((bundle/'working').read_bytes(), b'old working app')
            self.assertEqual(list(bundle.parent.iterdir()), [bundle])
