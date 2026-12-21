"""Prepare local or SSH Codex MCP connection without installing client models."""

import argparse
import getpass
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import tomllib
from uuid import uuid4, uuid5, NAMESPACE_DNS

from gemma_config import ROOT, setting
from helper_config import address, save

SSH_ENV_VARS = ('SSH_AUTH_SOCK',)


def stdio_environment() -> dict[str, str]:
    """Keep the local agent connection, never copy key material or all environment secrets."""
    return {name: os.environ[name] for name in SSH_ENV_VARS if os.environ.get(name)}


def launcher_settings() -> dict:
    return {'command':str(ROOT/'.venv-app/bin/python'),
            'args':[str(ROOT/'helper_launcher.py')],'cwd':str(ROOT),
            'startup_timeout_sec':30,'tool_timeout_sec':120,
            'env_vars':list(SSH_ENV_VARS)}


def connection(host: str | None = None, remote_root: str | None = None) -> dict:
    if not host:
        return {'command': str(ROOT/'.venv-app/bin/python'),
                'args': ['-m', 'web.gemma_helper_mcp_server'], 'cwd': str(ROOT),
                'startup_timeout_sec': 20, 'tool_timeout_sec': 120,
                'env_vars':list(SSH_ENV_VARS)}
    if not re.fullmatch(r'(?:[A-Za-z0-9_][A-Za-z0-9_.-]*@)?[A-Za-z0-9][A-Za-z0-9_.-]*', host):
        raise ValueError('Use an SSH user@hostname, IP address or configured alias')
    root = Path(remote_root or '')
    if not root.is_absolute() or any(c in str(root) for c in '\n\r\0'):
        raise ValueError('Provide the absolute checkout path on the SSH host')
    remote = (f'cd {shlex.quote(str(root))} && exec '
              f'{shlex.quote(str(root/".venv-app/bin/python"))} -m web.gemma_helper_mcp_server')
    return {'command': shutil.which('ssh') or '/usr/bin/ssh',
            'args': ['-T', '-o', 'BatchMode=yes', '-o', 'ForwardAgent=no', '-o', 'StrictHostKeyChecking=yes',
                     '-o', 'ConnectTimeout=10', '-o', 'ServerAliveInterval=15',
                     '-o', 'ServerAliveCountMax=2', host, remote],
            'startup_timeout_sec': 30, 'tool_timeout_sec': 120,
            'env_vars':list(SSH_ENV_VARS)}


def block(settings: dict) -> str:
    # TOML accepts these JSON-escaped scalar strings and arrays.
    return '[mcp_servers.gemma_helper]\n' + ''.join(
        f'{key} = {json.dumps(value)}\n' for key, value in settings.items())


def register(path: Path, settings: dict, *, replace_owned=False) -> None:
    previous = path.read_text() if path.is_file() else ''
    parsed = tomllib.loads(previous)
    existing = parsed.get('mcp_servers', {}).get('gemma_helper')
    if existing is not None and replace_owned and 'env_vars' in settings:
        names=existing.get('env_vars',[])
        if not isinstance(names,list) or not all(isinstance(name,str) for name in names):
            raise ValueError('Review custom helper environment settings before refreshing')
        settings=dict(settings,env_vars=names+[name for name in settings['env_vars'] if name not in names])
    if existing is not None:
        if existing != settings:
            if not replace_owned or not set(existing)<=set(settings):
                raise ValueError('Gemma helper already configured differently; review that table before changing it')
            pattern=r'(?ms)^\[mcp_servers\.gemma_helper\][ \t]*\n.*?(?=^\[|\Z)'
            updated,count=re.subn(pattern,lambda _:block(settings)+'\n',previous)
            if count!=1: raise ValueError('Review the existing helper table before replacing it')
        else: return
    else: updated = previous.rstrip() + '\n\n' + block(settings)
    tomllib.loads(updated)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(updated)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def announce(interactive: bool = False) -> bool:
    host = setting('helper','ssh_host')
    if not host: return True
    remote_root = setting('helper','ssh_project')
    arguments = connection(host,remote_root)['args'][:-1]
    if interactive:
        arguments = ['BatchMode=no' if a=='BatchMode=yes' else
                     'StrictHostKeyChecking=ask' if a=='StrictHostKeyChecking=yes' else a for a in arguments]
    arguments.append(f'cd {shlex.quote(remote_root)} && exec '
                     f'{shlex.quote(str(Path(remote_root)/".venv-app/bin/python"))} register_helper_client.py')
    data = {'id':setting('helper','client_id'), 'address':setting('helper','client_address'),
            'project':str(ROOT), 'label':socket.gethostname()}
    try:
        result = subprocess.run([shutil.which('ssh') or '/usr/bin/ssh',*arguments],
                                input=json.dumps(data), text=True, capture_output=True,
                                timeout=None if interactive else 60)
        if result.returncode: raise RuntimeError('SSH login/registration not ready')
        response = json.loads(result.stdout)
        if not response.get('registered'): raise RuntimeError('Host did not acknowledge registration')
        save(peers=response.get('peers',[]))
        print('Host accepted the client address; peer directory saved in private gemma.ini.')
        return True
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        print('Connection pending: settings saved locally. Complete SSH login/key authentication, '
              'then rerun configure_helper.py --announce with the host reachable.')
        return False


def setup(args) -> bool:
    interactive = sys.stdin.isatty()
    if not args.ssh_host and not args.local:
        if not interactive:
            print('Optional shared RAG: rerun configure_helper.py --install interactively; no connection assumed.')
            return False
        if input('Use Gemma RAG/review assistance on this or another computer? [y/N] ').strip().lower()!='y':
            return False
        args.local = input('Run the model here, or connect to a host? [local/ssh] ').strip().lower()!='ssh'
    print('Shared RAG uses SSH. On each Mac accepting connections: System Settings > General > '
          'Sharing > Remote Login > Only these users. Leave Full Disk Access OFF. '
          'Use the SSH address shown there; no router port forwarding is required on the same LAN.')
    host = '' if args.local else args.ssh_host or input('Host SSH address (user@host): ').strip()
    root = '' if args.local else args.remote_root or input('Absolute checkout path on the host: ').strip()
    connection(host or None,root or None)
    detected = getpass.getuser()+'@'+socket.getfqdn()
    own = args.client_address or (input(f"This computer's return SSH address [{detected}]: ").strip() or detected
                                 if interactive else detected)
    address(own)
    identifier = setting('helper','client_id') or str(uuid4())
    peers = ([{'id':str(uuid5(NAMESPACE_DNS,host)), 'address':host,'project':root,'label':'Shared Gemma host'}]
             if host else [])
    save({'ssh_host':host,'ssh_project':root,'client_id':identifier,'client_address':own},peers)
    if host: announce(interactive)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ssh-host', help='Authenticated SSH host or alias; omit for this computer')
    parser.add_argument('--remote-root', help='Absolute project checkout path on the model host')
    parser.add_argument('--register', action='store_true', help='Append to this checkout .codex/config.toml')
    parser.add_argument('--install', action='store_true', help='Optional RAG/SSH installation prompts and private INI settings')
    parser.add_argument('--local', action='store_true', help='This computer hosts its own model')
    parser.add_argument('--client-address', help='Return SSH address to register with the host')
    parser.add_argument('--announce', action='store_true', help='Retry private peer registration when the host returns')
    parser.add_argument('--refresh',action='store_true',help='Refresh the generated Codex entry from private INI settings without setup prompts')
    args = parser.parse_args()
    if args.refresh: args.register=True
    if args.install:
        if args.ssh_host and not args.remote_root and not sys.stdin.isatty():
            parser.error('--remote-root is required for unattended SSH setup')
        if not setup(args): return
        args.register = True
    if args.announce: announce(sys.stdin.isatty())
    if args.install or args.announce or args.refresh:
        args.ssh_host = setting('helper','ssh_host') or None
        args.remote_root = setting('helper','ssh_project') or None
    settings = connection(args.ssh_host, args.remote_root)
    if args.register:
        register(ROOT/'.codex/config.toml', launcher_settings(),replace_owned=args.install or args.refresh)
        print('Configured project MCP. Restart the Codex extension/thread to discover Gemma Helper.')
    else:
        print(block(settings))


if __name__ == '__main__':
    main()
