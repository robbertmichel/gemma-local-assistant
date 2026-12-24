"""Disposable destination ownership checks; no SSH or installation."""

import base64
import json
from pathlib import Path
import tempfile
import unittest

from bootstrap_install.manifest import fingerprint
from bootstrap_install.ownership import Ownership


def sample():
    blob=b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20'+bytes(range(32))
    key='ssh-ed25519 '+base64.b64encode(blob).decode()
    return dict(schema=1,host='host.invalid',project='/source',commit='a'*40,
                public_key=key,fingerprint=fingerprint(key),mode='full')


class BootstrapOwnershipTest(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name).resolve()
        self.target=self.root/'destination';self.store=self.root/'private'

    def owner(self,value=None):
        return Ownership(self.store,self.target,value or sample())

    def test_reserved_identity_lock_and_private_receipt(self):
        owner=self.owner()
        with self.assertRaises(RuntimeError):owner.reserve()
        with owner.locked():
            initial=owner.reserve();initial['phase']='changed'
            self.assertEqual(owner.info['phase'],'reserved')
            self.assertEqual(owner.path.stat().st_mode & 0o777,0o600)
            self.assertEqual(self.target.stat().st_mode & 0o777,0o700)
            with self.assertRaises(BlockingIOError):
                with self.owner().locked():pass
            owner.write('cloned')
        with self.owner().locked() as resumed:
            self.assertEqual(resumed.reserve()['phase'],'cloned')
            resumed.assert_owned()
        with self.assertRaises(RuntimeError):owner.write('ready')

    def test_foreign_destination_and_changed_manifest_are_preserved(self):
        self.target.mkdir();work=self.target/'work';work.write_text('keep')
        with self.owner().locked() as owner:
            with self.assertRaises(FileExistsError):owner.reserve()
        self.assertEqual(work.read_text(),'keep')
        work.unlink();self.target.rmdir()
        with self.owner().locked() as owner:owner.reserve()
        with self.owner(dict(sample(),commit='b'*40)).locked() as owner:
            with self.assertRaises(ValueError):owner.reserve()

    def test_replaced_directory_and_symlink_are_not_adopted(self):
        with self.owner().locked() as owner:owner.reserve()
        self.target.rename(self.root/'old');self.target.mkdir()
        with self.owner().locked() as owner:
            with self.assertRaises(ValueError):owner.reserve()
        self.target.rmdir();self.target.symlink_to(self.root/'old',target_is_directory=True)
        with self.assertRaises(ValueError):self.owner()

    def test_state_must_be_separate_private_and_not_symlinked(self):
        for store in (self.target,self.target/'state'):
            with self.assertRaises(ValueError):Ownership(store,self.target,sample())
        self.store.mkdir(mode=0o755)
        with self.assertRaises(ValueError):
            with self.owner().locked():pass
        self.store.rmdir();self.store.symlink_to(self.root)
        with self.assertRaises(ValueError):self.owner()

    def test_receipt_rejects_malformed_types_duplicates_and_unknown_fields(self):
        with self.owner().locked() as owner:
            valid=owner.reserve();receipt=owner.path
            for field,bad in [('schema',True),('schema',1.0),('device',True),
                    ('inode',0),('inode',True),('phase',[]),('phase','installed'),
                    ('destination','/elsewhere'),('manifest_sha256','wrong')]:
                receipt.write_text(json.dumps(dict(valid,**{field:bad})))
                with self.subTest(field=field,bad=bad),self.assertRaises(ValueError):owner.read()
            for body in ('','x'*8193,'{"schema":1,"schema":1}',
                         json.dumps(dict(valid,extra=True)),json.dumps(valid).replace('"schema": 1','"schema": NaN')):
                receipt.write_text(body)
                with self.assertRaises(ValueError):owner.read()
            receipt.write_text(json.dumps(valid))
            for phase in ([],True,None,'installed'):
                with self.assertRaises(ValueError):owner.write(phase)
            receipt.unlink();receipt.symlink_to(self.root/'foreign')
            with self.assertRaises(ValueError):owner.read()
            with self.assertRaises(ValueError):owner.write('ready')

    def test_missing_owned_directory_can_be_reserved_again_without_adopting_files(self):
        with self.owner().locked() as owner:
            owner.reserve();self.target.rmdir();owner.reserve()
            owner.assert_owned()
            self.assertEqual(owner.info['phase'],'reserved')
