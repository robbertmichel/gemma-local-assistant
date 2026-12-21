"""Failed native small installation must preserve the previous good binary."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from voice import build_native_checker as build


class NativeSmallBuildTest(unittest.TestCase):
    def test_failed_compile_or_wrong_architecture_preserves_previous_build(self):
        for failure in ('compile','architecture'):
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as name:
                root=Path(name);libraries=root/'libraries';libraries.mkdir()
                (libraries/'libwhisper.dylib').write_bytes(b'library')
                executable=root/'small'/'helper';executable.parent.mkdir()
                executable.write_bytes(b'previous good binary')
                candidates=[]
                def output(command,**kwargs):
                    if command[0]=='git': return build.REVISION
                    if command[0]=='lipo': return 'x86_64'
                    if '--find' in command: return '/usr/bin/clang++'
                    return '/SDK'
                def execute(command,**kwargs):
                    if '-o' not in command: return
                    self.assertIn('-DGEMMA_WHISPER_SMALL',command)
                    staged=Path(command[-1]);candidates.append(staged)
                    staged.write_bytes(b'incomplete candidate')
                    if failure=='compile': raise RuntimeError('compile failed')
                with patch.object(build,'SMALL_EXECUTABLE',executable), \
                     patch.object(build,'LIBRARIES',libraries), \
                     patch.object(build.platform,'machine',return_value='arm64'), \
                     patch.object(build.subprocess,'check_output',side_effect=output), \
                     patch.object(build.subprocess,'run',side_effect=execute), \
                     patch('native_build.record') as record:
                    with self.assertRaises(RuntimeError): build.build(model_size='small')
                    record.assert_not_called()
                self.assertEqual(executable.read_bytes(),b'previous good binary')
                self.assertFalse(candidates[0].parent.exists())

    def test_unknown_preparation_never_starts_installation(self):
        with patch.object(build.subprocess,'run') as execute:
            with self.assertRaises(ValueError): build.prepare_dependencies('large')
            execute.assert_not_called()
