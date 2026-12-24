"""Prepare private metadata from committed source; never connects or installs."""

import json
from pathlib import Path
import subprocess

from .manifest import fingerprint,validate


def _git(root,*arguments):
    result=subprocess.run(['git','-C',str(root),*arguments],capture_output=True,timeout=20)
    if result.returncode:raise ValueError('Prepare from a readable committed Git checkout')
    return result.stdout.decode('utf-8').strip()


def audit_paths(names):
    if not {'install_arm.sh','Install_intel.sh','gemma.ini.example'}<=set(names):
        raise ValueError('Pinned source lacks the shared installation entry points')
    private_prefixes=('models/','.native-runtime/','.venv','dist/','build/','Gemma Files/',
                      'web/data/','web/skills/personal-writing/','.ssh/','keys/')
    private_names={'gemma.ini','gemma-bootstrap.json','authorized_keys','known_hosts',
                   'about-me.md','anti-ai-writing-style.md','my-company.md'}
    for name in names:
        path=Path(name);lower=name.casefold();base=path.name.casefold()
        if (lower.startswith(tuple(p.casefold() for p in private_prefixes))
                or lower in {'.codex/config.toml','docs/running-gemma-on-a-mac.md'}
                or base in private_names or base.startswith(('id_ed25519','id_rsa','id_ecdsa','id_dsa','authorized_keys','known_hosts'))
                or (base.startswith('ssh_host_') and '_key' in base)
                or path.suffix.lower() in {'.pem','.key','.ppk','.pub','.gguf','.safetensors','.litertlm'}):
            raise ValueError('Pinned source includes private/runtime material; do not export it')


def _source(root):
    if Path(_git(root,'rev-parse','--show-toplevel')).resolve()!=root:
        raise ValueError('Choose the top-level Gemma source checkout')
    if _git(root,'symbolic-ref','--short','HEAD')!='main':
        raise ValueError('Prepare the shared installer from committed main')
    if _git(root,'diff','--name-only','HEAD','--'):
        raise ValueError('Commit tracked source changes before preparing a bootstrap')
    commit=_git(root,'rev-parse','--verify','HEAD^{commit}')
    names=_git(root,'ls-tree','-r','--name-only','-z',commit).split('\0')
    audit_paths(names)
    return commit


def write_private(root,path,data):
    root=Path(root).resolve();path=Path(path).absolute()
    if path.exists() or path.is_symlink():raise FileExistsError('Keep earlier bootstrap artifacts; choose a fresh output')
    path=path.resolve()
    if not path.is_relative_to(root/'.native-runtime'):
        raise ValueError('Choose a private output inside this checkout .native-runtime')
    path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    with path.open('x') as stream:
        path.chmod(0o600);json.dump(data,stream,indent=2);stream.write('\n')
    return path


def prepare(root,output,host,mode='full',public_key=Path('/etc/ssh/ssh_host_ed25519_key.pub')):
    root=Path(root).resolve();public_key=Path(public_key)
    if public_key.suffix!='.pub':raise ValueError('Select the host public .pub key, never a private key')
    with public_key.open('rb') as stream:body=stream.read(4097)
    if len(body)>4096:raise ValueError('Unexpected public host key size')
    parts=body.decode('ascii').split()
    if len(parts)<2:raise ValueError('Host public key is unavailable')
    key=' '.join(parts[:2])
    value=validate({'schema':1,'host':host,'project':str(root),'commit':_source(root),
                    'public_key':key,'fingerprint':fingerprint(key),'mode':mode})
    return write_private(root,output,value)
