"""Private INI connection directory, shared by installer and peer registration."""

import fcntl
from pathlib import Path
import re
import tempfile
from uuid import UUID

from gemma_config import ROOT, config_path, load


def address(value: str) -> str:
    if not re.fullmatch(r'(?:[A-Za-z0-9_][A-Za-z0-9_.-]*@)?[A-Za-z0-9][A-Za-z0-9_.-]*', value):
        raise ValueError('Use an SSH user@hostname, IP address or configured alias')
    return value


def peer(data: dict) -> tuple[str, dict]:
    identifier = str(UUID(data['id']))
    project = str(data.get('project',''))
    if project and (not Path(project).is_absolute() or len(project)>1024 or any(c in project for c in '\n\r\0')):
        raise ValueError('Peer checkout path must be absolute')
    label = str(data.get('label', 'Gemma computer')).strip()
    if not 0<len(label)<=80 or any(c in label for c in '\n\r\0'):
        raise ValueError('Peer label must be1–80 characters')
    return 'helper.peer.'+identifier, {'address':address(data['address']), 'project':project, 'label':label}


def save(fields: dict | None = None, peers: list[dict] | None = None) -> None:
    prepared = [peer(data) for data in peers or []]
    if fields:
        allowed = {'ssh_host','ssh_project','client_id','client_address'}
        if not set(fields)<=allowed: raise ValueError('Unsupported helper connection field')
        for key in ('ssh_host','client_address'):
            if fields.get(key): address(fields[key])
        if fields.get('client_id'): UUID(fields['client_id'])
    store = ROOT/'.native-runtime/gemma-helper'
    store.mkdir(parents=True, exist_ok=True)
    with (store/'ini.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        load.cache_clear()
        config = load(config_path())
        if fields:
            config['helper'].update(fields)
        for section, values in prepared:
            config[section] = values
        path = config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            config.write(stream)
        try: temporary.replace(path)
        finally: temporary.unlink(missing_ok=True)
        load.cache_clear()


def directory() -> list[dict]:
    load.cache_clear()
    config = load(config_path())
    peers = [dict(config[name], id=name.removeprefix('helper.peer.')) for name in config.sections()
             if name.startswith('helper.peer.')]
    return list({row['address']:row for row in peers}.values())
