"""Real disposable Git via fake local SSH transport; no authentication claim."""

import base64
import importlib
import contextlib
import io
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from bootstrap_install import commands
from bootstrap_install.manifest import fingerprint

transfer=importlib.import_module('bootstrap_install.fetch')
FACTS=dict(system='Darwin',architecture='arm64',memory_bytes=8*1024**3)


class BootstrapFetchTest(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name).resolve()
        self.source=self.root/"source ' $(literal)";self.source.mkdir()
        self.target=self.root/"destination ' $(literal)";self.state=self.root/'private'
        self.git('init','-b','main')
        for name in ('install_arm.sh','Install_intel.sh','gemma.ini.example'):
            (self.source/name).write_text('synthetic source\n')
        self.commit()
        key='ssh-ed25519 '+base64.b64encode(b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20'+bytes(range(32))).decode()
        self.manifest=dict(schema=1,host='host.invalid',project=str(self.source),
                commit=self.git('rev-parse','HEAD').strip(),public_key=key,
                fingerprint=fingerprint(key),mode='full')
        self.transport=self.root/'fake-ssh'
        self.transport.write_text("#!/usr/bin/env python3\nimport os,shlex,sys\n"
                "command=shlex.split(sys.argv[-1])\n"
                "assert command[0]=='git-upload-pack' and len(command)==2\n"
                "os.execv('/usr/bin/git',['git','upload-pack',command[1]])\n")
        self.transport.chmod(0o700)
        fake=shlex.join([str(self.transport)])
        self.transport_patch=patch.object(transfer,'git',
                side_effect=lambda args,store,ssh,timeout:commands.git(args,store,fake,timeout))
        self.transport_patch.start();self.addCleanup(self.transport_patch.stop)

    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.source),'-c','core.hooksPath=/dev/null',
                *args],stderr=subprocess.PIPE,text=True)

    def commit(self):
        self.git('add','--all')
        self.git('-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid',
                 '-c','commit.gpgsign=false','commit','-m','Synthetic fixture')

    def fetch(self,**kwargs):
        return transfer.fetch(self.manifest,self.target,self.state,FACTS,approved=True,**kwargs)

    def test_pinned_source_checkout_and_idempotent_retry(self):
        original=self.manifest['commit']
        (self.source/'later.txt').write_text('later commit');self.commit()
        result=self.fetch()
        self.assertEqual(result['commit'],original)
        self.assertEqual(result['stage'],'source-ready')
        self.assertFalse(result['installer_started']);self.assertFalse(result['keys_enrolled'])
        self.assertFalse((self.target/'later.txt').exists())
        self.assertEqual((self.target/'install_arm.sh').read_text(),'synthetic source\n')
        self.assertEqual(self.fetch(),result)
        self.assertFalse((self.root/'literal').exists())

    def test_approval_is_exact_and_precedes_all_side_effects(self):
        for value in (False,None,1,'yes'):
            with self.assertRaises(ValueError):
                transfer.fetch(self.manifest,self.target,self.state,FACTS,approved=value)
        self.assertFalse(self.target.exists());self.assertFalse(self.state.exists())

    def test_offline_failure_retains_logs_then_resumes(self):
        script=self.transport.read_text()
        self.transport.write_text('#!/bin/sh\nexit 23\n')
        with self.assertRaises(RuntimeError):self.fetch()
        logs={path:path.read_bytes() for path in self.state.glob('*.log')}
        self.assertTrue(any(logs.values()))
        self.transport.write_text(script)
        self.assertEqual(self.fetch()['stage'],'source-ready')
        for path,body in logs.items():self.assertEqual(path.read_bytes(),body)

    def test_clone_interrupted_before_checkout_resumes_owned_git_directory(self):
        original=transfer.git.side_effect
        def interrupted(args,*rest):
            result=original(args,*rest)
            if 'clone' in args:raise RuntimeError('Synthetic interrupted clone acknowledgement')
            return result
        transfer.git.side_effect=interrupted
        with self.assertRaises(RuntimeError):self.fetch()
        self.assertEqual([path.name for path in self.target.iterdir()],['.git'])
        transfer.git.side_effect=original
        self.assertEqual(self.fetch()['stage'],'source-ready')

    def test_local_changes_untracked_and_ignored_work_are_preserved(self):
        self.fetch();work=self.target/'owner.txt';work.write_text('keep')
        with self.assertRaises(ValueError):self.fetch()
        self.assertEqual(work.read_text(),'keep');work.unlink()
        (self.target/'.git/info').mkdir(exist_ok=True)
        (self.target/'.git/info/exclude').write_text('owner.txt\n')
        work.write_text('ignored work')
        with self.assertRaises(ValueError):self.fetch()
        self.assertEqual(work.read_text(),'ignored work');work.unlink()
        tracked=self.target/'install_arm.sh';tracked.write_text('local edit')
        with self.assertRaises(ValueError):self.fetch()
        self.assertEqual(tracked.read_text(),'local edit')

    def test_missing_pin_or_private_tree_never_reaches_checkout(self):
        self.manifest['commit']='b'*40
        with self.assertRaises(RuntimeError):self.fetch()
        self.assertEqual([path.name for path in self.target.iterdir()],['.git'])

    def test_private_and_symlink_tree_entries_are_refused(self):
        for name in ('gemma.ini','escape'):
            with self.subTest(name=name):
                path=self.source/name
                if name=='escape':path.symlink_to('/outside')
                else:path.write_text('synthetic private data')
                self.commit();self.manifest['commit']=self.git('rev-parse','HEAD').strip()
                self.target=self.root/('target-'+name);self.state=self.root/('state-'+name)
                with self.assertRaises(ValueError):self.fetch()
                self.assertEqual([p.name for p in self.target.iterdir()],['.git'])
                path.unlink();self.commit()

    def test_timeout_stops_owned_transport_descendants(self):
        pidfile=self.root/'child-pid';heartbeat=self.root/'heartbeat'
        child=('import signal,time\nfrom pathlib import Path\n'
               'signal.signal(signal.SIGTERM,signal.SIG_IGN)\n'
               'path=Path('+repr(str(heartbeat))+')\n'
               'for count in range(3000):\n path.write_text(str(count));time.sleep(0.02)\n')
        self.transport.write_text('#!/usr/bin/env python3\nimport subprocess,sys,time\n'
                'from pathlib import Path\n'
                'child=subprocess.Popen([sys.executable,"-c",'+repr(child)+'])\n'
                'Path('+repr(str(pidfile))+').write_text(str(child.pid))\n'
                'time.sleep(60)\n')
        with self.assertRaises(subprocess.TimeoutExpired):self.fetch(timeout=1)
        self.assertTrue(pidfile.exists(),'Synthetic transport must start before timeout')
        pid=int(pidfile.read_text())
        try:
            self.assertTrue(heartbeat.exists(),'Synthetic descendant must run before timeout')
            before=heartbeat.read_bytes();time.sleep(0.15)
            self.assertEqual(heartbeat.read_bytes(),before,'Owned descendant survived cancellation')
        finally:
            try:os.kill(pid,signal.SIGKILL)
            except ProcessLookupError:pass

    def test_bad_timeout_or_hardware_has_no_filesystem_side_effects(self):
        for timeout in (True,None,0,-1,601,float('inf'),float('nan')):
            with self.assertRaises(ValueError):self.fetch(timeout=timeout)
        with self.assertRaises(ValueError):
            transfer.fetch(self.manifest,self.target,self.state,dict(FACTS,memory_bytes=True),approved=True)
        self.assertFalse(self.target.exists());self.assertFalse(self.state.exists())

    def test_pinned_trust_and_origin_cannot_change_on_retry(self):
        self.fetch();trust=next(self.state.glob('known-hosts-*'))
        before=trust.read_bytes();trust.write_text('different trust\n')
        with self.assertRaises(ValueError):self.fetch()
        trust.write_bytes(before)
        subprocess.run(['git','-C',str(self.target),'remote','set-url','origin','ssh://other.invalid/source'],check=True)
        with self.assertRaises(ValueError):self.fetch()
        self.assertEqual((self.target/'install_arm.sh').read_text(),'synthetic source\n')

    def test_cli_requires_explicit_approval_and_never_starts_installer(self):
        from bootstrap_install.__main__ import main
        metadata=self.root/'gemma-bootstrap.json';metadata.write_text(json.dumps(self.manifest))
        arguments=['--fetch',str(metadata),'--destination',str(self.target),'--state',str(self.state)]
        with patch('bootstrap_install.__main__.hardware',return_value=FACTS):
            with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):main(arguments)
            self.assertFalse(self.target.exists());self.assertFalse(self.state.exists())
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(arguments+['--approve-source-copy']),0)
            self.assertIn('No installer started',output.getvalue())
        self.assertFalse((self.target/'gemma.ini').exists())
