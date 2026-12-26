"""Private portable app fixtures; no desktop launch, SSH or installer execution."""

import base64
import contextlib
import io
import json
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from bootstrap_install import bundle,launch,manifest
from bootstrap_install.bundle_assets import EXECUTABLE,FILES,MODULES

FACTS=dict(system='Darwin',architecture='arm64',memory_bytes=8*1024**3)


class BootstrapBundleTest(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name).resolve()/'source';self.root.mkdir()
        self.git('init','-b','main')
        for name in ('install_arm.sh','Install_intel.sh','gemma.ini.example'):
            (self.root/name).write_text('Synthetic source\n')
        (self.root/'.gitignore').write_text('.native-runtime/\n')
        package=self.root/'bootstrap_install';package.mkdir()
        actual=Path(__file__).resolve().parents[1]/'bootstrap_install'
        for name in MODULES:(package/name).write_bytes((actual/name).read_bytes())
        self.git('add','.');self.git('commit','-m','Synthetic fixture')
        key='ssh-ed25519 '+base64.b64encode(b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20'+bytes(range(32))).decode()
        self.source=dict(schema=1,host='host.invalid',project=str(self.root),
                commit=self.git('rev-parse','HEAD'),public_key=key,fingerprint=manifest.fingerprint(key),mode='full')
        self.metadata=self.root/'.native-runtime/gemma-bootstrap.json'
        self.metadata.parent.mkdir();self.metadata.write_text(json.dumps(self.source))
        self.output=self.metadata.parent/"Gemma ' $(literal).app"

    def git(self,*arguments):
        return subprocess.check_output(['git','-C',str(self.root),'-c','user.name=Synthetic',
            '-c','user.email=synthetic@example.invalid','-c','commit.gpgsign=false',
            '-c','core.hooksPath=/dev/null',*arguments],stderr=subprocess.PIPE,text=True).strip()

    def build(self):return bundle.build(self.root,self.metadata,self.output)

    def test_exact_pinned_private_payload_plist_and_shell_syntax(self):
        self.assertEqual(self.build(),self.output)
        self.assertEqual(bundle.verify(self.output),self.source)
        self.assertEqual(self.output.stat().st_mode&0o777,0o700)
        info=plistlib.loads((self.output/'Contents/Info.plist').read_bytes())
        self.assertEqual(info['CFBundleExecutable'],'GemmaBootstrap')
        self.assertEqual(info['CFBundlePackageType'],'APPL')
        self.assertIn('NSLocalNetworkUsageDescription',info)
        for name in FILES:
            expected=0o700 if name==EXECUTABLE or name.endswith('.sh') else 0o600
            self.assertEqual((self.output/name).stat().st_mode&0o777,expected)
        for name in (EXECUTABLE,'Contents/Resources/run-bootstrap.sh'):
            subprocess.run(['/bin/sh','-n',str(self.output/name)],check=True)
        self.assertEqual(self.git('status','--porcelain'),'')

    def test_existing_public_symlink_dirty_and_wrong_version_are_preserved(self):
        self.build();before=(self.output/'Contents/Resources/payload.json').read_bytes()
        with self.assertRaises(FileExistsError):self.build()
        self.assertEqual((self.output/'Contents/Resources/payload.json').read_bytes(),before)
        with self.assertRaises(ValueError):bundle.build(self.root,self.metadata,self.root/'public.app')
        link=self.output.with_name('link.app');link.symlink_to(self.output,target_is_directory=True)
        with self.assertRaises(FileExistsError):bundle.build(self.root,self.metadata,link)
        self.metadata.write_text(json.dumps(dict(self.source,commit='b'*40)))
        with self.assertRaises(ValueError):bundle.build(self.root,self.metadata,self.output.with_name('new.app'))
        self.metadata.write_text(json.dumps(self.source))
        (self.root/'install_arm.sh').write_text('Changed work')
        with self.assertRaises(ValueError):bundle.build(self.root,self.metadata,self.output.with_name('new.app'))
        self.assertFalse(self.output.with_name('new.app').exists())

    def test_changed_missing_and_symlinked_payloads_fail_closed(self):
        self.build();path=self.output/'Contents/Resources/bootstrap_install/manifest.py'
        original=path.read_bytes();path.write_bytes(original+b'\n# changed\n')
        with self.assertRaises(ValueError):bundle.verify(self.output)
        path.unlink()
        with self.assertRaises(ValueError):bundle.verify(self.output)
        outside=self.root.parent/'outside.py';outside.write_bytes(original);path.symlink_to(outside)
        with self.assertRaises(ValueError):bundle.verify(self.output)

    def test_receipt_rejects_bad_types_unknown_entries_and_duplicates(self):
        self.build();path=self.output/'Contents/Resources/payload.json';valid=json.loads(path.read_text())
        invalid=[dict(valid,schema=True),dict(valid,schema=1.0),dict(valid,files=[]),
                 dict(valid,extra=True),dict(valid,source_commit='main'),
                 dict(valid,files=dict(valid['files'],**{'../outside':'a'*64}))]
        for value in invalid:
            path.write_text(json.dumps(value))
            with self.assertRaises(ValueError):bundle.verify(self.output)
        for text in ('{"schema":1,"schema":1}','x'*16385,'{"schema":NaN}'):
            path.write_text(text)
            with self.assertRaises(ValueError):bundle.verify(self.output)

    def test_no_fetch_without_exact_consent_and_no_files_created(self):
        self.build();home=self.root.parent/'home'
        for answers in (['','no'],['','yes'],['',''],['']):
            iterator=iter(answers)
            def ask(_):
                try:return next(iterator)
                except StopIteration:raise EOFError
            with patch.object(launch,'fetch') as transfer:
                result=launch.run(self.output,ask=ask,tell=lambda _:None,facts=FACTS,home=home)
            self.assertEqual(result,{'stage':'declined'});transfer.assert_not_called()
            self.assertFalse(home.exists())

    def test_approved_literal_destination_stays_data_and_installer_is_not_started(self):
        self.build();home=self.root.parent/'home'
        target=home/"$(literal) ' destination";answers=iter([str(target),'COPY'])
        expected={'stage':'source-ready','installer_started':False}
        with patch.object(launch,'fetch',return_value=expected) as transfer:
            result=launch.run(self.output,ask=lambda _:next(answers),tell=lambda _:None,facts=FACTS,home=home)
        self.assertEqual(result,expected)
        arguments,keywords=transfer.call_args
        self.assertEqual(arguments[0],self.source);self.assertEqual(arguments[1],target)
        self.assertTrue(arguments[2].is_relative_to(home/'Library/Application Support/Gemma Bootstrap'))
        self.assertEqual(keywords,{'approved':True});self.assertFalse(home.exists())

    def test_bad_destination_or_hardware_never_fetches(self):
        self.build();home=self.root.parent/'home'
        for destination,facts in [('relative',FACTS),('',dict(FACTS,memory_bytes=True)),
                                  ('/a/../outside',FACTS),('/bad\npath',FACTS)]:
            answers=iter([destination,'COPY'])
            with patch.object(launch,'fetch') as transfer,self.assertRaises(ValueError):
                launch.run(self.output,ask=lambda _:next(answers),tell=lambda _:None,facts=facts,home=home)
            transfer.assert_not_called();self.assertFalse(home.exists())

    def test_bundled_portable_entry_declines_without_writing_bundle_or_checkout(self):
        self.build();resources=self.output/'Contents/Resources'
        before={str(p.relative_to(resources)):p.read_bytes() for p in resources.rglob('*') if p.is_file()}
        code=('from bootstrap_install import __main__,launch; '
              '__main__.hardware=lambda: '+repr(FACTS)+'; raise SystemExit(launch.main())')
        result=subprocess.run(['/usr/bin/python3','-B','-c',code],
                cwd=resources,input='\nNO\n',text=True,capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('Source copy not approved',result.stdout)
        self.assertEqual(before,{str(p.relative_to(resources)):p.read_bytes() for p in resources.rglob('*') if p.is_file()})

    def test_cli_build_calls_only_git_and_never_opens_app_or_installer(self):
        from bootstrap_install import __main__ as cli
        original=subprocess.Popen;commands=[]
        def spawn(arguments,*args,**kwargs):
            self.assertEqual(arguments[0],'git');commands.append(arguments)
            return original(arguments,*args,**kwargs)
        with patch.object(cli,'ROOT',self.root),patch.object(subprocess,'Popen',side_effect=spawn), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.main(['--bundle',str(self.metadata),'--output',str(self.output)]),0)
        self.assertTrue(commands);self.assertIn('No app launched',output.getvalue())
        self.assertNotIn('host.invalid',output.getvalue())
        self.assertFalse((self.root/'gemma.ini').exists())
