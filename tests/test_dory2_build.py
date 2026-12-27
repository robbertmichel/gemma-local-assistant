"""Dory 2 build boundary checks; no native compilation or model load."""

from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from benchmarks import build_dory2 as build


class Dory2BuildTest(unittest.TestCase):
    def test_explicit_local_architecture_and_bounded_optional_build(self):
        for architecture,metal in [('arm64','ON'),('x86_64','OFF')]:
            args=build.configuration(architecture,'/sdk with spaces',Path('/source'),Path('/build'))
            self.assertIn('-DGGML_METAL='+metal,args)
            self.assertIn('-DCMAKE_OSX_ARCHITECTURES='+architecture,args)
            self.assertIn('-DLLAMA_BUILD_UI=OFF',args)
            self.assertIn('-DLLAMA_CURL=OFF',args)
            self.assertIn('-DLLAMA_OPENSSL=OFF',args)
            args.append('changed')
            self.assertNotIn('changed',build.configuration(architecture,'/sdk','/source','/build'))
        for architecture in ('aarch64','',True,None):
            with self.assertRaises(ValueError):build.configuration(architecture,'/sdk','/source','/build')

    def test_unsupported_host_does_not_run_commands(self):
        with patch.object(build.platform,'system',return_value='Linux'), \
                patch.object(build.subprocess,'check_output') as command:
            with self.assertRaises(RuntimeError):build.build()
        command.assert_not_called()

    def test_foreign_source_origin_preserves_files_and_refuses_build(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);source=root/'.native-runtime/dory2/source'
            (source/'.git').mkdir(parents=True);work=source/'keep';work.write_text('keep')
            with patch.object(build,'ROOT',root),patch.object(build.platform,'system',return_value='Darwin'), \
                    patch.object(build.platform,'machine',return_value='arm64'), \
                    patch.object(build.subprocess,'check_output',return_value='https://other.invalid/repository'), \
                    patch.object(build.subprocess,'run') as command:
                with self.assertRaisesRegex(RuntimeError,'origin'):build.build()
            command.assert_not_called();self.assertEqual(work.read_text(),'keep')

    def test_fresh_repository_fetches_pin_and_registers_both_local_artifacts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);calls=[];heads=iter([False,True])
            def output(args,**kwargs):
                calls.append(args)
                if args[0]=='xcrun':return '/sdk' if '--show-sdk-path' in args else 'Compiler fixture'
                command=args[3:]
                if command[:2]==['remote','get-url']:return build.REPOSITORY
                if command[:1]==['status']:return ''
                if command[:1]==['rev-parse']:
                    if not next(heads):raise subprocess.CalledProcessError(128,args)
                    return build.REVISION
                return ''
            with patch.object(build,'ROOT',root),patch.object(build.platform,'system',return_value='Darwin'), \
                    patch.object(build.platform,'machine',return_value='arm64'), \
                    patch.object(build.subprocess,'check_output',side_effect=output), \
                    patch.object(build.subprocess,'run') as command,patch('native_build.record') as record:
                artifact=build.build()
            self.assertTrue(any('fetch' in args and build.REVISION in args for args in calls))
            self.assertEqual(record.call_count,2)
            self.assertEqual(command.call_args.args[0][-2:],['llama-server','llama-quantize'])
            self.assertEqual(artifact,root/'.native-runtime/dory2/build/bin/llama-server')
