"""Explicitly approved source transfer only; never runs installers or enrols keys."""

import os
from pathlib import Path
import shlex

from .commands import git,validate_timeout
from .manifest import validate
from .ownership import Ownership
from .plan import installation
from .prepare import audit_paths


def _trust(path,line):
    if path.is_symlink():raise ValueError('Pinned trust file must not be a symlink')
    if path.exists():
        if path.stat().st_mode & 0o077 or path.read_bytes()!=line.encode('ascii'):
            raise ValueError('Existing bootstrap trust does not match the pinned public key')
        return
    descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(descriptor,'w') as stream:stream.write(line)


def fetch(manifest,destination,store,facts,approved=False,timeout=120):
    if approved is not True:raise ValueError('Source transfer requires explicit approval')
    validate_timeout(timeout)
    source=validate(manifest);owner=Ownership(store,destination,source)
    trust=owner.store/('known-hosts-'+owner.signature)
    plan=installation(source,str(owner.destination),str(trust),facts)
    ssh=shlex.split(plan['git_environment']['GIT_SSH_COMMAND'])
    ssh[ssh.index('BatchMode=no')]='BatchMode=yes'
    ssh_command=shlex.join(ssh)
    with owner.locked():
        _trust(trust,plan['known_hosts_line']);owner.reserve()
        def run(*args):
            owner.assert_owned()
            return git(list(args),owner.store,ssh_command,timeout)
        def local(*args):return run('-C',str(owner.destination),*args)
        try:
            _checkout(source,owner,plan,run,local)
            owner.write('ready')
        except BaseException:
            owner.write('failed')
            raise
    return {'stage':'source-ready','commit':source['commit'],'destination':str(owner.destination),
            'profile':plan['profile'],'installer_started':False,'keys_enrolled':False}


def _checkout(source,owner,plan,run,local):
    target=owner.destination;entries=list(target.iterdir())
    if not entries:
        run(*plan['clone'][3:]);owner.write('cloned')
    else:
        metadata=target/'.git'
        if metadata.is_symlink() or not metadata.is_dir():
            raise ValueError('Partial destination contains unowned work; files are preserved')
        if local('rev-parse','--show-toplevel').decode().strip()!=str(target):
            raise ValueError('Destination is not the expected Git checkout')
        if local('remote','get-url','origin').decode().strip()!=plan['clone'][-2]:
            raise ValueError('Destination origin changed; files are preserved')
        if any(path.name!='.git' for path in entries):
            if local('rev-parse','HEAD').decode().strip()!=source['commit']:
                raise ValueError('Destination revision changed; files are preserved')
            if local('status','--porcelain','--untracked-files=all','--ignored'):
                raise ValueError('Destination contains local work; files are preserved')
            _inspect(source,local)
            return
        local('fetch','--no-recurse-submodules','origin','main')
    _inspect(source,local)
    if any(path.name!='.git' for path in target.iterdir()):
        raise ValueError('Destination changed during transfer; files are preserved')
    local(*plan['checkout'][3:])


def _inspect(source,local):
    if local('cat-file','-t',source['commit']).strip()!=b'commit':
        raise ValueError('Pinned object is not a Git commit')
    records=local('ls-tree','-r','-z',source['commit']).split(b'\0')
    names=[]
    for record in filter(None,records):
        metadata,name=record.split(b'\t',1)
        if metadata.split()[0] not in {b'100644',b'100755'}:
            raise ValueError('Bootstrap source must contain regular tracked files only')
        names.append(name.decode('utf-8'))
    audit_paths(names)
