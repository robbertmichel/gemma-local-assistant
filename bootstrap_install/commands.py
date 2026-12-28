"""Bounded Git processes with private per-attempt logs and owned-group cleanup."""

import os
from pathlib import Path
import signal
import subprocess
import tempfile


class TransferError(RuntimeError):
    """Git transport/check failed with a retained private per-attempt log."""


def validate_timeout(timeout):
    if type(timeout) not in (int,float) or not 0<timeout<=600:
        raise ValueError('Choose a finite Git timeout of at most 600 seconds')


def git(arguments,store,ssh_command,timeout=120):
    validate_timeout(timeout)
    store=Path(store)
    environment={key:value for key,value in os.environ.items() if not key.startswith('GIT_')}
    environment.update(GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null',
                       GIT_TERMINAL_PROMPT='0',GIT_SSH_COMMAND=ssh_command,
                       GIT_SSH_VARIANT='ssh',GIT_TEMPLATE_DIR=str(store/'empty-template'))
    (store/'empty-template').mkdir(mode=0o700,exist_ok=True)
    command=['git','-c','core.hooksPath=/dev/null','-c','protocol.allow=never',
             '-c','protocol.ssh.allow=always','-c','core.fsmonitor=false',*arguments]
    with tempfile.NamedTemporaryFile(prefix='git-',suffix='.out',dir=store) as output:
        with tempfile.NamedTemporaryFile(prefix='git-',suffix='.log',dir=store,delete=False) as error:
            process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=output,stderr=error,
                                     env=environment,start_new_session=True)
            try:code=process.wait(timeout=timeout)
            except BaseException:
                try:os.killpg(process.pid,signal.SIGTERM)
                except ProcessLookupError:pass
                try:process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    try:os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    process.wait()
                # The Git parent can exit before a stubborn SSH descendant.
                try:os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                raise
            if code:raise TransferError('Git transfer/check failed; retained private log: '+error.name)
        output.seek(0);body=output.read(16*1024**2+1)
        if len(body)>16*1024**2:raise ValueError('Git metadata exceeds the bootstrap inspection limit')
        return body
