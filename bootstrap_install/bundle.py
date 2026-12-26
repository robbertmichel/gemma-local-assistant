"""Build a private source-only .app preview; never launches or installs it."""

import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess

from .bundle_assets import EXECUTABLE,FILES,MODULES,SCRIPT_FILES
from .manifest import _unique,read
from .plan import _path
from .prepare import _git,_source


def _write(path,body,mode=0o600):
    path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(descriptor,'wb') as stream:stream.write(body)


def build(root,metadata,output):
    root=Path(root).resolve();output=Path(_path(str(Path(output).absolute())))
    if output.exists() or output.is_symlink():raise FileExistsError('Keep earlier bundles; choose a fresh .app output')
    output=output.resolve()
    if output.suffix!='.app' or not output.is_relative_to(root/'.native-runtime'):
        raise ValueError('Choose a private .app output inside this checkout .native-runtime')
    source=read(metadata);commit=_source(root)
    if source['commit']!=commit:raise ValueError('Prepare fresh metadata from this exact committed source first')
    bodies={}
    for name in MODULES:
        path='bootstrap_install/'+name;entry=_git(root,'ls-tree',commit,'--',path)
        if not entry.startswith(('100644 blob ','100755 blob ')):
            raise ValueError('Bootstrap payload must contain committed regular Python modules')
        size=int(_git(root,'cat-file','-s',commit+':'+path))
        if not 0<size<=1024**2:raise ValueError('Unexpected bootstrap module size')
        bodies['Contents/Resources/'+path]=subprocess.check_output(
            ['git','-C',str(root),'show',commit+':'+path],timeout=10)
    bodies.update({path:text.encode() for path,text in SCRIPT_FILES.items()})
    bodies['Contents/Resources/gemma-bootstrap.json']=(json.dumps(source,sort_keys=True)+'\n').encode()
    bodies['Contents/Info.plist']=plistlib.dumps(dict(CFBundleExecutable='GemmaBootstrap',
            CFBundleIdentifier='local.gemma.source-bootstrap',CFBundleName='Gemma Source Setup',
            CFBundlePackageType='APPL',CFBundleVersion='1',CFBundleShortVersionString='0.1',
            NSLocalNetworkUsageDescription='Copy the pinned Gemma source from your first Mac over SSH.'))
    output.parent.mkdir(parents=True,mode=0o700,exist_ok=True);output.mkdir(mode=0o700)
    # Publish the executable last; a failed build stays inspectable and is never adopted.
    for path in FILES:
        if path!=EXECUTABLE:_write(output/path,bodies[path],0o700 if path.endswith('.sh') else 0o600)
    receipt=dict(schema=1,source_commit=commit,files={path:hashlib.sha256(bodies[path]).hexdigest() for path in FILES})
    _write(output/'Contents/Resources/payload.json',(json.dumps(receipt,sort_keys=True)+'\n').encode())
    _write(output/EXECUTABLE,bodies[EXECUTABLE],0o700)
    verify(output)
    return output


def _bounded_regular(root,path,limit):
    candidate=root/path
    for member in (candidate,*candidate.parents):
        if member==root:break
        if member.is_symlink():raise ValueError('Bundle payload must not follow symlinks')
    if not candidate.is_file() or not 0<candidate.stat().st_size<=limit:
        raise ValueError('Bundle payload is missing or oversized')
    with candidate.open('rb') as stream:body=stream.read(limit+1)
    if len(body)>limit:raise ValueError('Bundle payload exceeds its size limit')
    return body


def verify(bundle):
    root=Path(bundle)
    if root.is_symlink():raise ValueError('Bundle must not be a symlink')
    root=root.resolve()
    body=_bounded_regular(root,'Contents/Resources/payload.json',16384)
    def constant(_):raise ValueError('Invalid payload receipt number')
    receipt=json.loads(body,object_pairs_hook=_unique,parse_constant=constant)
    if (type(receipt) is not dict or set(receipt)!={'schema','source_commit','files'}
            or type(receipt['schema']) is not int or receipt['schema']!=1
            or type(receipt['source_commit']) is not str
            or not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})',receipt['source_commit'])
            or type(receipt['files']) is not dict or set(receipt['files'])!=set(FILES)):
        raise ValueError('Invalid bundle payload inventory')
    for path,digest in receipt['files'].items():
        if type(digest) is not str or not re.fullmatch('[0-9a-f]{64}',digest):
            raise ValueError('Invalid bundle payload hash')
        if hashlib.sha256(_bounded_regular(root,path,1024**2)).hexdigest()!=digest:
            raise ValueError('Bundle payload changed; rebuild from the first Mac')
    source=read(root/'Contents/Resources/gemma-bootstrap.json')
    if source['commit']!=receipt['source_commit']:
        raise ValueError('Bundle source and payload versions differ')
    return source
