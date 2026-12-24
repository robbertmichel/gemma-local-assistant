"""Private ownership receipts for fresh bootstrap destinations; no implicit adoption."""

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile

from .manifest import validate,_unique
from .plan import _path

FIELDS={'schema','manifest_sha256','destination','device','inode','phase'}
PHASES={'reserved','cloned','ready','failed'}


class Ownership:
    def __init__(self,store,destination,manifest):
        store=Path(_path(str(store)));destination=Path(_path(str(destination)))
        if store.is_symlink() or destination.is_symlink():
            raise ValueError('Bootstrap paths must not be symlinks')
        self.store=store.resolve();self.destination=destination.resolve()
        if self.store.is_relative_to(self.destination) or self.destination.is_relative_to(self.store):
            raise ValueError('Keep bootstrap state separate from the destination')
        encoded=json.dumps(validate(manifest),sort_keys=True,separators=(',',':')).encode()
        self.signature=hashlib.sha256(encoded).hexdigest()
        name=hashlib.sha256(str(self.destination).encode()).hexdigest()
        self.path=self.store/(name+'.json');self.info=None;self._locked=False

    def read(self):
        if self.path.is_symlink():raise ValueError('Bootstrap receipt must not be a symlink')
        if not self.path.exists():return None
        with self.path.open('rb') as stream:body=stream.read(8193)
        if not body or len(body)>8192:raise ValueError('Invalid bootstrap receipt size')
        def constant(_):raise ValueError('Invalid bootstrap receipt number')
        value=json.loads(body,object_pairs_hook=_unique,parse_constant=constant)
        if (type(value) is not dict or set(value)!=FIELDS
                or type(value['schema']) is not int or value['schema']!=1
                or value['manifest_sha256']!=self.signature or value['destination']!=str(self.destination)
                or type(value['device']) is not int or value['device']<0
                or type(value['inode']) is not int or value['inode']<=0
                or type(value['phase']) is not str or value['phase'] not in PHASES):
            raise ValueError('Receipt does not match this bootstrap source and destination')
        return value

    def write(self,phase):
        if not self._locked:raise RuntimeError('Lock bootstrap state before updating it')
        if type(phase) is not str or phase not in PHASES or self.info is None:
            raise ValueError('Invalid bootstrap phase')
        if self.path.is_symlink():raise ValueError('Bootstrap receipt must not be a symlink')
        value=dict(self.info,phase=phase)
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(mode='w',dir=self.store,delete=False) as stream:
                temporary=Path(stream.name);json.dump(value,stream,sort_keys=True)
                stream.flush();os.fsync(stream.fileno())
            temporary.replace(self.path);self.info=value
        finally:
            if temporary is not None:temporary.unlink(missing_ok=True)

    def assert_owned(self):
        if self.info is None or self.destination.is_symlink() or not self.destination.is_dir():
            raise ValueError('The destination is no longer the owned bootstrap directory')
        stat=self.destination.stat()
        if stat.st_dev!=self.info['device'] or stat.st_ino!=self.info['inode']:
            raise ValueError('Destination ownership changed; existing files are preserved')

    def reserve(self):
        if not self._locked:raise RuntimeError('Lock bootstrap state before reserving a destination')
        self.info=self.read()
        if self.destination.is_symlink():raise FileExistsError('Refusing a symlink destination')
        if self.destination.exists():
            if self.info is None:raise FileExistsError('Existing destinations cannot be adopted by bootstrap')
            self.assert_owned()
        else:
            self.destination.parent.mkdir(parents=True,exist_ok=True)
            self.destination.mkdir(mode=0o700)
            stat=self.destination.stat()
            self.info={'schema':1,'manifest_sha256':self.signature,'destination':str(self.destination),
                       'device':stat.st_dev,'inode':stat.st_ino,'phase':'reserved'}
            self.write('reserved')
        return dict(self.info)

    @contextmanager
    def locked(self):
        if self._locked:raise RuntimeError('Bootstrap state is already locked')
        if self.store.is_symlink():raise ValueError('Bootstrap state directory must not be a symlink')
        self.store.mkdir(parents=True,mode=0o700,exist_ok=True)
        if self.store.stat().st_uid!=os.getuid() or self.store.stat().st_mode & 0o077:
            raise ValueError('Bootstrap state must be private to this user (mode 700)')
        descriptor=os.open(self.path.with_suffix('.lock'),os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        with os.fdopen(descriptor,'a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self._locked=True
            try:yield self
            finally:self._locked=False
