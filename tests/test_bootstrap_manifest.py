"""Portable bootstrap metadata and plan checks; no SSH connection or installation."""

import base64
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

from bootstrap_install import manifest,plan


def sample():
    blob=b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20'+bytes(range(32))
    key='ssh-ed25519 '+base64.b64encode(blob).decode('ascii')
    return {'schema':1,'host':'owner@host.invalid','project':'/a checkout/$(literal)',
            'commit':'a'*40,'public_key':key,'fingerprint':manifest.fingerprint(key),'mode':'full'}


class BootstrapManifestTest(unittest.TestCase):
    def test_strict_schema_types_paths_and_public_key_binding(self):
        value=sample();before=json.dumps(value,sort_keys=True)
        copied=manifest.validate(value);copied['host']='other.invalid'
        self.assertEqual(json.dumps(value,sort_keys=True),before)
        invalid=[None,[],{},dict(value,password='secret'),dict(value,private_key='secret')]
        for field,bad in [('schema',True),('schema',1.0),('schema',2),('host',['host']),
                ('host','-oProxyCommand=bad'),('host','user@host;command'),('project','relative'),
                ('project','/a/../secret'),('project','/a\ncommand'),('commit','main'),
                ('commit','a'*39),('fingerprint','SHA256:wrong'),('mode',['full']),
                ('public_key','-----BEGIN OPENSSH PRIVATE KEY-----'),
                ('public_key',value['public_key']+' comment')]:
            invalid.append(dict(value,**{field:bad}))
        for candidate in invalid:
            with self.subTest(candidate=candidate),self.assertRaises(ValueError):manifest.validate(candidate)
        self.assertEqual(manifest.validate(dict(value,commit='b'*64))['commit'],'b'*64)

    def test_file_limits_duplicate_keys_and_nonfinite_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'gemma-bootstrap.json';value=sample()
            path.write_text(json.dumps(value));self.assertEqual(manifest.read(path),value)
            for body in ('','x'*8193,'{"schema":1,"schema":1}',
                    json.dumps(value).replace('"schema": 1','"schema": NaN')):
                path.write_text(body)
                with self.assertRaises(ValueError):manifest.read(path)

    @unittest.skipUnless(shutil.which('ssh-keygen'),'OpenSSH fingerprint tool unavailable')
    def test_public_fingerprint_interoperates_with_openssh(self):
        value=sample()
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'synthetic.pub';path.write_text(value['public_key']+'\n')
            result=subprocess.run(['ssh-keygen','-lf',str(path)],capture_output=True,text=True,timeout=5)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(result.stdout.split()[1],value['fingerprint'])

    def test_destination_profile_and_installer_selection(self):
        value=sample()
        for architecture,memory,profile,script in [('arm64',8,'small','install_arm.sh'),
                ('arm64',16,'medium','install_arm.sh'),('arm64',32,'medium','install_arm.sh'),
                ('x86_64',32,'small','Install_intel.sh')]:
            facts={'system':'Darwin','architecture':architecture,'memory_bytes':memory*1024**3}
            result=plan.installation(value,'/new checkout','/private/known_hosts',facts)
            self.assertEqual(result['profile'],profile)
            self.assertEqual(Path(result['installer'][1]).name,script)
            self.assertEqual(result['stage'],'plan-only');self.assertTrue(result['owner_approval_required'])

    def test_bad_facts_unknown_fields_memory_and_core_intel_are_rejected(self):
        value=sample();facts={'system':'Darwin','architecture':'arm64','memory_bytes':16*1024**3}
        invalid=[None,[],dict(facts,extra=1),dict(facts,system='Linux'),dict(facts,system=True),
                 dict(facts,architecture=['arm64']),dict(facts,architecture='unknown')]
        invalid += [dict(facts,memory_bytes=amount) for amount in (True,0,-1,7*1024**3,16.0,2**63)]
        for candidate in invalid:
            with self.subTest(candidate=candidate),self.assertRaises(ValueError):
                plan.installation(value,'/new','/private/known_hosts',candidate)
        core=dict(value,mode='core')
        self.assertIn('--core-only',plan.installation(core,'/new','/trust',facts)['installer'])
        with self.assertRaises(ValueError):
            plan.installation(core,'/new','/trust',dict(facts,architecture='x86_64'))
        for destination,trust in [('/new','/new/known_hosts'),('relative','/trust'),
                ('/new/../other','/trust'),('/new','/trust\ncommand')]:
            with self.assertRaises(ValueError):plan.installation(value,destination,trust,facts)

    def test_plans_quote_paths_pin_host_trust_and_do_not_mutate_or_execute(self):
        from urllib.parse import unquote,urlsplit
        value=sample();before=json.dumps(value,sort_keys=True)
        facts={'system':'Darwin','architecture':'arm64','memory_bytes':16*1024**3}
        with tempfile.TemporaryDirectory() as temporary:
            destination=str(Path(temporary)/'new checkout/$(literal)')
            trust=str(Path(temporary)/'trust directory/known_hosts')
            result=plan.installation(value,destination,trust,facts)
            self.assertFalse(Path(destination).exists());self.assertFalse(Path(trust).exists())
            self.assertEqual(unquote(urlsplit(result['clone'][-2]).path),value['project'])
            self.assertEqual(result['clone'][-1],destination)
            arguments=shlex.split(result['git_environment']['GIT_SSH_COMMAND'])
            for option in ('StrictHostKeyChecking=yes','ForwardAgent=no','ControlPath=none',
                    'GlobalKnownHostsFile=/dev/null','UserKnownHostsFile='+trust):
                self.assertIn(option,arguments)
            self.assertTrue(result['known_hosts_line'].endswith(value['public_key']+'\n'))
            self.assertIn(value['commit'],result['checkout'])
            result['installer'].append('changed')
            self.assertNotIn('changed',plan.installation(value,destination,trust,facts)['installer'])
        self.assertEqual(json.dumps(value,sort_keys=True),before)
