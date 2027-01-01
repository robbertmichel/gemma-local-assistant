"""Bounded background presence checks for intermittent private INI peers."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
import tempfile
import threading
import time

from configure_helper import connection
from helper_config import directory

_lock = threading.Lock()
_updated = 0.0
_running = False
_snapshot = {'servers': [], 'unavailable': 0, 'checking': True}


def saved_servers() -> list[dict]:
    from gemma_config import setting
    own = setting('helper', 'client_id')
    rows = directory()
    label = next((row.get('label') for row in rows if row['id'] == own), None)
    return [{'id': 'local', 'label': label or 'This computer', 'checking': True}] + [
        {'id': row['id'], 'label': row.get('label') or 'Gemma computer', 'checking': True}
        for row in rows if row['id'] != own][:8]


def _unavailable(peer: dict, reason: str) -> dict:
    return {'id': peer.get('id', 'invalid'), 'available': False, 'ready': False, 'status': reason}


def _ssh_failure(stderr: str) -> str:
    if 'connect to host' in stderr and 'Operation not permitted' in stderr:
        return 'network_blocked'
    if 'No route to host' in stderr or 'Network is unreachable' in stderr:
        return 'network_unreachable'
    if 'Traceback' in stderr:
        return 'helper_unavailable'
    if 'Permission denied' in stderr:
        return 'ssh_auth'
    if 'Host key verification failed' in stderr:
        return 'ssh_trust'
    if 'Could not resolve hostname' in stderr:
        return 'address_unavailable'
    if 'Connection refused' in stderr:
        return 'ssh_unavailable'
    if 'Traceback' in stderr or 'No such file' in stderr:
        return 'helper_unavailable'
    return 'unavailable'


def _record_status(value: dict) -> None:
    """Keep a private per-process receipt for GUI-only network failures."""
    from gemma_config import ROOT
    store = ROOT / '.native-runtime' / 'gemma-helper'
    temporary = None
    try:
        store.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', dir=store, delete=False) as stream:
            temporary = stream.name
            json.dump(dict(value, checked_at=time.time()), stream)
        os.replace(temporary, store / f'presence-{os.getpid()}.json')
    except (OSError, TypeError, ValueError):
        pass  # Diagnostics must not change availability or block the chat UI.
    finally:
        if temporary is not None:
            try: os.unlink(temporary)
            except OSError: pass


def local_status() -> dict:
    import local_gemma as gemma
    from gemma_config import setting
    from inference_backends.routing import resident
    info=resident(gemma)
    return {'available': True, 'ready': gemma._healthy() and info is not None,
            'model': info['model'] if info else gemma.TARGET.name,
            'context': info['context'] if info else gemma.PROFILE.context,
            'backend': info['backend'] if info else None,
            'programmer_enabled': setting('programmer','enabled').lower() in {'true','1','yes','on'}}


def probe(peer: dict, *, diagnostics: dict | None = None,tcp_diagnostic: bool=False) -> dict:
    pending = not peer.get('project')
    try:
        settings = connection(peer['address'], peer.get('project') or '/')
    except (ValueError,KeyError):
        return _unavailable(peer, 'invalid_connection')
    def note(**fields):
        if diagnostics is not None:
            diagnostics[peer['id']] = {'program':settings['command'], **fields}
    arguments = settings['args']
    arguments = ['ConnectTimeout=3' if value=='ConnectTimeout=10' else value for value in arguments]
    arguments[-1] = arguments[-1].removesuffix('-m web.gemma_helper_mcp_server') + (
        '-c '+"'import json;from helper_presence import local_status;print(json.dumps(local_status()))'")
    if pending: arguments[-1]='/usr/bin/true'
    try:
        process = subprocess.run([settings['command'], *arguments], capture_output=True, text=True, timeout=5)
        detail={'returncode':process.returncode,'stderr':process.stderr[:2048]}
        if (tcp_diagnostic and diagnostics is not None and process.returncode
                and _ssh_failure(process.stderr) in {'network_blocked','network_unreachable'}):
            from helper_network_diagnostics import connection_check
            detail['tcp_comparison']=connection_check(settings['command'],arguments)
        note(**detail)
        if process.returncode:
            return _unavailable(peer, _ssh_failure(process.stderr))
        if len(process.stdout)>4096: raise ValueError('No verified response')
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
                **{key:result[key] for key in ('available','ready','model','context')},
                'programmer_enabled':result.get('programmer_enabled') is True}
    except subprocess.TimeoutExpired as error:
        note(error_type=type(error).__name__)
        return _unavailable(peer, 'timeout')
    except (ValueError, RecursionError):
        return _unavailable(peer, 'invalid_response')
    except (OSError, subprocess.SubprocessError) as error:
        note(error_type=type(error).__name__, errno=getattr(error,'errno',None), detail=str(error)[:2048])
        return _unavailable(peer, 'unavailable')


def _refresh(diagnose_network: bool=False) -> None:
    global _snapshot, _updated, _running
    known, value, diagnostics = [], None, {}
    try:
        from gemma_config import setting
        own = setting('helper','client_id')
        known = saved_servers()
        peers = [row for row in directory() if row['id']!=own][:8]
        with ThreadPoolExecutor(max_workers=4) as pool:
            options={'tcp_diagnostic':True} if diagnose_network else {}
            rows = list(pool.map(lambda peer:probe(peer,diagnostics=diagnostics,**options),peers))
        servers = [{'id':'local', 'label':known[0]['label'], **local_status()}]
        for peer, result in zip(peers, rows):
            row = {'id':peer['id'], 'label':peer.get('label') or 'Gemma computer',
                   'available':False, 'ready':False}
            row.update({key:result[key] for key in ('available','ready','model','context','setup_pending','status','programmer_enabled')
                        if key in result})
            servers.append(row)
        value = {'servers':servers, 'unavailable':sum(not row['available'] for row in rows), 'checking':False}
        with _lock: _snapshot=value;_updated=time.monotonic()
    except Exception:
        with _lock:
            known = known or _snapshot.get('servers', [])
            value = {'servers':[{'id':row['id'], 'label':row['label'],
                         'available':False, 'ready':False, 'status':'check_failed'} for row in known],
                         'unavailable':0, 'checking':False, 'error':'Server discovery unavailable'}
            _snapshot = value
            _updated = time.monotonic()
    finally:
        if value is not None:
            _record_status(dict(value, diagnostics=diagnostics))
        with _lock: _running=False


def snapshot(force: bool = False) -> dict:
    global _running
    try:
        known = saved_servers()
    except Exception:
        known = None
    with _lock:
        elapsed = time.monotonic()-_updated
        if not _running and (elapsed>=20 or (force and elapsed>=3)):
            _running=True
            threading.Thread(target=_refresh,args=(force,),name='gemma-peer-presence',daemon=True).start()
        previous = {row['id']:row for row in _snapshot.get('servers', [])}
        rows = [dict(previous.get(row['id'], row), id=row['id'], label=row['label'])
                for row in known] if known is not None else [dict(row) for row in previous.values()]
        return dict(_snapshot, servers=rows, checking=_running)
