"""Private asynchronous proposal jobs; model text never executes as code."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from uuid import uuid4

from programmer_config import ROOT, settings
from programmer_receipts import receipt, state

STORE = ROOT/'.native-runtime/programmer'


def atomic(path, value):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, allow_nan=False)
            stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def directory(identifier):
    if type(identifier) is not str or re.fullmatch('[0-9a-f]{32}', identifier) is None:
        raise ValueError('Use the job ID returned by submit')
    path = STORE/identifier
    if STORE.is_symlink() or path.is_symlink() or not path.is_dir() or path.stat().st_mode & 0o077:
        raise ValueError('Unknown or non-private programmer job')
    return path


def read(path):
    if path.is_symlink() or path.stat().st_mode & 0o077 or path.stat().st_size > 65536:
        raise ValueError('Invalid private job artifact')
    from tool_arguments import copy_object
    return copy_object(path.read_text())


def submit(task, request_id=''):
    if type(task) is not str or not task.strip() or len(task.encode()) > 9000:
        raise ValueError('Task must contain 1–9000 UTF-8 bytes; no truncation')
    if type(request_id) is not str or (request_id and re.fullmatch('[0-9a-f]{32}', request_id) is None):
        raise ValueError('Submission ID must be empty or 32 lowercase hexadecimal characters')
    config = settings()  # Disabled/missing/unqualified fails before creating a job.
    STORE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if STORE.is_symlink() or STORE.stat().st_mode & 0o077:
        raise ValueError('Programmer job store must be private')
    identifier = request_id or uuid4().hex; path = STORE/identifier
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        path = directory(identifier)
        previous = read(path/'request.json')
        if (set(previous) not in ({'task', 'response_seconds', 'output_tokens'},
                                {'task', 'response_seconds', 'output_tokens', 'reasoning_effort'})
                or type(previous['task']) is not str or previous['task'] != task):
            raise ValueError('Submission ID already belongs to another request')
        if type(previous.get('reasoning_effort', 'none')) is not str or previous.get('reasoning_effort', 'none') not in ('none', 'low'):
            raise ValueError('Invalid saved reasoning mode')
        # A repeated ID returns existing state; it never creates another controller.
        return status(identifier)
    atomic(path/'request.json', dict(task=task, response_seconds=config['response_seconds'],
                                    output_tokens=config['output_tokens'],
                                    reasoning_effort=config.get('reasoning_effort', 'none')))
    atomic(path/'state.json', dict(job_id=identifier, status='submitted', model=config['model']))
    try:
        with (path/'controller.log').open('x') as log:
            os.chmod(path/'controller.log', 0o600)
            child = subprocess.Popen([sys.executable, str(ROOT/'programmer_work.py'), '--job', identifier],
                cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True)
        atomic(path/'process.json', dict(pid=child.pid))
    except BaseException:
        atomic(path/'state.json', dict(job_id=identifier, status='failed', error_type='LaunchFailed'))
        raise
    return dict(job_id=identifier, status='submitted', model=config['model'],
                trust='Proposal only. No project edits, tests or commands are executed.')


def status(identifier):
    path = directory(identifier)
    if (path/'result.json').exists():
        return receipt(read(path/'result.json'), identifier)
    row = state(read(path/'state.json'), identifier)
    if (path/'process.json').exists():
        process_record = read(path/'process.json')
        pid = process_record.get('pid')
        if set(process_record) != {'pid'} or type(pid) is not int or pid <= 0:
            raise ValueError('Invalid job process identity')
        process = subprocess.run(['/bin/ps', '-p', str(pid), '-o', 'args='], capture_output=True, text=True)
        if process.returncode or 'programmer_work.py' not in process.stdout or identifier not in process.stdout:
            # Recheck after ps: the controller may have just published its result.
            if (path/'result.json').exists():
                return receipt(read(path/'result.json'), identifier)
            return dict(job_id=identifier, status='failed', error_type='ControllerExited',
                        cleanup_confirmed=False, original_state_restored=False)
    return row


def cancel(identifier):
    path = directory(identifier)
    if not (path/'result.json').exists():
        atomic(path/'cancel.json', {'requested': True})
    return dict(status(identifier), cancellation_requested=True)


def handle(action, task='', job_id='', cancelled=None, *, request_id=''):
    if cancelled is not None and cancelled.is_set():
        raise InterruptedError('Programmer call cancelled before dispatch')
    if any(type(value) is not str for value in (action, task, job_id, request_id)):
        raise ValueError('Programmer arguments must be exact strings')
    if action == 'submit' and not job_id:
        result = submit(task, request_id)
    elif action in ('status', 'cancel') and not task and not request_id:
        result = status(job_id) if action == 'status' else cancel(job_id)
    else:
        raise ValueError('Use submit with task only, or status/cancel with job_id only')
    from programmer_config import pinned
    result.setdefault('model', pinned()['weights']['repository']+':UD-Q4_K_M')
    return result
