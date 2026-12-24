"""Private preparation in disposable Git fixtures; no real machine settings/keys."""

import base64
from contextlib import redirect_stdout,redirect_stderr
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from bootstrap_install import __main__ as cli,manifest,prepare


class BootstrapPreparationTest(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name)/'source checkout';self.root.mkdir()
        self.git('init','-b','main')
        for name in ('install_arm.sh','Install_intel.sh','gemma.ini.example'):
            (self.root/name).write_text('Synthetic committed source\n')
        (self.root/'.gitignore').write_text('.native-runtime/\n')
        self.git('add','.');self.git('commit','-m','Synthetic fixture')
        blob=b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20'+bytes(range(32))
        self.key=Path(self.temporary.name)/'host.pub'
        self.key.write_text('ssh-ed25519 '+base64.b64encode(blob).decode('ascii')+' synthetic comment\n')
        self.output=self.root/'.native-runtime/bootstrap/gemma-bootstrap.json'

    def git(self,*arguments):
        return subprocess.check_output(['git','-C',str(self.root),'-c','user.name=Fixture',
            '-c','user.email=fixture@example.invalid','-c','commit.gpgsign=false',
            '-c','core.hooksPath=/dev/null',*arguments],stderr=subprocess.PIPE,text=True).strip()

    def test_prepared_metadata_is_private_pinned_and_contains_only_public_material(self):
        path=prepare.prepare(self.root,self.output,'owner@host.invalid',public_key=self.key)
        value=manifest.read(path)
        self.assertEqual(value['commit'],self.git('rev-parse','HEAD'))
        self.assertEqual(value['project'],str(self.root.resolve()))
        self.assertEqual(value['public_key'],self.key.read_text().split(' synthetic')[0])
        self.assertEqual(set(value),manifest.FIELDS)
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        self.assertEqual(self.git('status','--porcelain'),'')

    def test_output_never_overwrites_or_follows_symlinks_or_leaves_private_store(self):
        prepare.prepare(self.root,self.output,'host.invalid',public_key=self.key)
        before=self.output.read_bytes()
        with self.assertRaises(FileExistsError):prepare.prepare(self.root,self.output,'host.invalid',public_key=self.key)
        self.assertEqual(self.output.read_bytes(),before)
        target=self.output.with_name('target.json');link=self.output.with_name('link.json');link.symlink_to(target)
        with self.assertRaises(FileExistsError):prepare.write_private(self.root,link,{})
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError):prepare.write_private(self.root,self.root/'public.json',{})
        with self.assertRaises(ValueError):prepare.prepare(self.root,target,'host.invalid',public_key=self.key.with_suffix(''))

    def test_dirty_source_or_committed_private_file_stops_preparation(self):
        script=self.root/'install_arm.sh';original=script.read_text();script.write_text('Uncommitted change')
        with self.assertRaises(ValueError):prepare.prepare(self.root,self.output,'host.invalid',public_key=self.key)
        script.write_text(original)
        for name in ('Gemma.ini','SSH_HOST_ED25519_KEY','web/data/synthetic.json'):
            path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text('Synthetic private settings')
            self.git('add','-f',name);self.git('commit','-m','Deliberately invalid fixture')
            with self.subTest(name=name),self.assertRaisesRegex(ValueError,'private/runtime'):
                prepare.prepare(self.root,self.output,'host.invalid',public_key=self.key)
            self.git('rm',name);self.git('commit','-m','Remove invalid fixture')
        self.assertFalse(self.output.exists())

    def test_cli_writes_plan_only_and_preserves_existing_destination(self):
        prepare.prepare(self.root,self.output,'host.invalid',public_key=self.key)
        planned=self.output.with_name('plan.json');target=self.root/'new-client'
        arguments=['--plan',str(self.output),'--destination',str(target),'--output',str(planned)]
        facts={'system':'Darwin','architecture':'arm64','memory_bytes':16*1024**3}
        with patch.object(cli,'ROOT',self.root),patch.object(cli,'hardware',return_value=facts), \
                patch.object(subprocess,'run') as command,redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(cli.main(arguments),0)
            command.assert_not_called()
            self.assertIn('plan only',stdout.getvalue())
            self.assertNotIn('host.invalid',stdout.getvalue())
            self.assertEqual(json.loads(planned.read_text())['profile'],'medium')
            self.assertFalse(target.exists())
            target.mkdir();(target/'keep.txt').write_text('User work')
            arguments[-1]=str(planned.with_name('second.json'))
            with redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as error:cli.main(arguments)
            self.assertEqual(error.exception.code,2)
            self.assertEqual((target/'keep.txt').read_text(),'User work')
            self.assertFalse(planned.with_name('second.json').exists())
            command.assert_not_called()
