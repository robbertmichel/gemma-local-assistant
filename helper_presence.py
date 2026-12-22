"""Bounded background presence checks for intermittent private INI peers."""

from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import threading
import time

from configure_helper import connection
from helper_config import directory

_lock = threading.Lock()
_updated = 0.0
_running = False
_snapshot = {'servers': [], 'unavailable': 0, 'checking': True}


def local_status() -> dict:
    import local_gemma as gemma
    return {'available': True, 'ready': gemma._healthy() and gemma._managed_pid(vision=False) is not None,
            'model': gemma.TARGET.name, 'context': gemma.PROFILE.context}


def probe(peer: dict) -> dict:
    pending = not peer.get('project')
    try:
        settings = connection(peer['address'], peer.get('project') or '/')
    except (ValueError,KeyError):
        return {'id':peer.get('id','invalid'),'available':False}
    arguments = settings['args']
    arguments = ['ConnectTimeout=3' if value=='ConnectTimeout=10' else value for value in arguments]
    arguments[-1] = arguments[-1].removesuffix('-m web.gemma_helper_mcp_server') + (
        '-c '+"'import json;from helper_presence import local_status;print(json.dumps(local_status()))'")
    if pending: arguments[-1]='/usr/bin/true'
    try:
        process = subprocess.run([settings['command'], *arguments], capture_output=True, text=True, timeout=5)
        if process.returncode or len(process.stdout)>4096: raise ValueError('No verified response')
        if pending:
            return {'id':peer['id'],'label':peer.get('label','Gemma computer'),
                    'available':True,'ready':False,'setup_pending':True}
        result = json.loads(process.stdout)
        if (not isinstance(result, dict) or result.get('available') is not True
                or not isinstance(result.get('ready'), bool)):
            raise ValueError('Invalid presence response')
        model, context = result.get('model'), result.get('context')
        if (not isinstance(model, str) or not model.strip() or len(model)>256
                or type(context) is not int or context<=0):
            raise ValueError('Invalid presence model or context')
        return {'id':peer['id'], 'label':peer.get('label','Gemma computer'),
                **{key:result[key] for key in ('available','ready','model','context')}}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {'id':peer['id'], 'available':False}


def _refresh() -> None:
    global _snapshot, _updated, _running
    try:
        from gemma_config import setting
        own = setting('helper','client_id')
        peers = [row for row in directory() if row['id']!=own][:8]
        with ThreadPoolExecutor(max_workers=4) as pool:
            rows = list(pool.map(probe,peers))
        servers = [{'id':'local', 'label':'This computer', **local_status()}]
        servers += [row for row in rows if row['available']]
        value = {'servers':servers, 'unavailable':sum(not row['available'] for row in rows), 'checking':False}
        with _lock: _snapshot=value;_updated=time.monotonic()
    except Exception:
        with _lock: _snapshot={'servers':[], 'unavailable':0, 'checking':False, 'error':'Server discovery unavailable'}
    finally:
        with _lock: _running=False


def snapshot(force: bool = False) -> dict:
    global _running
    with _lock:
        elapsed = time.monotonic()-_updated
        if not _running and (elapsed>=20 or (force and elapsed>=3)):
            _running=True
            threading.Thread(target=_refresh,name='gemma-peer-presence',daemon=True).start()
        return dict(_snapshot,checking=_running)
