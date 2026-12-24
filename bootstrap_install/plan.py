"""Describe a pinned SSH/Git install without executing it or importing model code."""

import hashlib
from pathlib import PurePosixPath
import shlex
from urllib.parse import quote

from .manifest import validate


def _path(value):
    if (type(value) is not str or not value or len(value)>1024
            or not PurePosixPath(value).is_absolute() or '..' in PurePosixPath(value).parts
            or any(ord(char)<32 or ord(char)==127 for char in value)):
        raise ValueError('Choose an absolute destination/trust path without traversal or control characters')
    return value


def installation(manifest,destination,known_hosts,facts):
    source=validate(manifest)
    destination=_path(destination);known_hosts=_path(known_hosts)
    if PurePosixPath(known_hosts).is_relative_to(PurePosixPath(destination)):
        raise ValueError('Keep the temporary trust file outside the new checkout')
    if type(facts) is not dict or set(facts)!={'system','architecture','memory_bytes'}:
        raise ValueError('Detect destination OS, architecture and physical memory first')
    architecture=facts['architecture'];memory=facts['memory_bytes']
    if type(facts['system']) is not str or facts['system']!='Darwin' or type(architecture) is not str or architecture not in {'arm64','x86_64'}:
        raise ValueError('Bootstrap supports Apple Silicon or Intel macOS destinations')
    if type(memory) is not int or not 8*1024**3<=memory<2**63:
        raise ValueError('Detect at least 8 GiB physical RAM before selecting a local model')
    if architecture=='x86_64' and source['mode']=='core':
        raise ValueError('The Intel installer does not offer a core-only mode')
    profile='medium' if architecture=='arm64' and memory>=16*1024**3 else 'small'
    script='install_arm.sh' if architecture=='arm64' else 'Install_intel.sh'
    installer=['bash',str(PurePosixPath(destination)/script),'--profile',profile]
    if source['mode']=='core':installer.append('--core-only')
    alias='gemma-bootstrap-'+hashlib.sha256(source['public_key'].encode('ascii')).hexdigest()[:16]
    ssh=['/usr/bin/ssh','-T','-o','BatchMode=no','-o','ForwardAgent=no',
         '-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile='+known_hosts,
         '-o','GlobalKnownHostsFile=/dev/null','-o','HostKeyAlias='+alias,
         '-o','ControlMaster=no','-o','ControlPath=none',
         '-o','ConnectTimeout=10','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=2']
    source_url='ssh://'+source['host']+quote(source['project'],safe='/')
    clone=['git','-c','core.hooksPath=/dev/null','clone','--no-checkout',
           '--no-recurse-submodules','--',source_url,destination]
    checkout=['git','-C',destination,'-c','core.hooksPath=/dev/null',
              'checkout','-B','main',source['commit']]
    return {'stage':'plan-only','owner_approval_required':True,'destination':destination,
            'profile':profile,'package_manager':'brew' if architecture=='arm64' else 'port',
            'known_hosts_line':alias+' '+source['public_key']+'\n',
            'git_environment':{'GIT_SSH_COMMAND':shlex.join(ssh)},
            'clone':clone,'checkout':checkout,'installer':installer,
            'host_fingerprint':source['fingerprint']}
