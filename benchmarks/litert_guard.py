"""Bound isolated benchmark time and stop before substantial new swapping."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import time

import psutil


def cleanup_group(process):
    failure = None
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except OSError as error:
        failure = type(error).__name__
    if process.poll() is None:
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            return False, failure or 'CleanupTimeout'
    if failure:
        # Darwin can deny a signal after the group has disappeared. Prove that
        # no live member remains instead of suppressing an ownership failure.
        try:
            listing = subprocess.check_output(['/bin/ps', '-ax', '-o', 'pid=,pgid=,stat='],
                                              text=True, timeout=5)
            for line in listing.splitlines():
                fields = line.split()
                if len(fields) != 3:
                    return False, failure
                if int(fields[1]) == process.pid and not fields[2].startswith('Z'):
                    return False, failure
        except (OSError, ValueError, subprocess.SubprocessError):
            return False, failure
    return True, failure


def run(command, prefix, deadline_seconds=600):
    if type(deadline_seconds) is not int or not 1 <= deadline_seconds <= 3600:
        raise ValueError('Observer deadline must be an integer from 1 to 3600 seconds')
    started=time.monotonic()
    swap_start=psutil.swap_memory().used
    peak_rss=0
    peak_physical=0
    lib=ctypes.CDLL('/usr/lib/libproc.dylib')
    host_before=psutil.virtual_memory()._asdict()
    min_available=host_before['available']
    reason=None
    log=prefix.with_suffix('.log')
    with log.open('w') as stream:
        process=subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT,
                                 start_new_session=True)
    try:
        while process.poll() is None:
            try:
                parent=psutil.Process(process.pid)
                rss=sum(p.memory_info().rss for p in [parent]+parent.children(recursive=True)
                        if p.is_running())
                peak_rss=max(peak_rss,rss)
                footprint=0
                for member in [parent]+parent.children(recursive=True):
                    buffer=ctypes.create_string_buffer(96)
                    if lib.proc_pid_rusage(member.pid,0,buffer)==0:
                        footprint+=struct.unpack_from('Q',buffer,72)[0]
                peak_physical=max(peak_physical,footprint)
            except psutil.Error: pass
            min_available=min(min_available,psutil.virtual_memory().available)
            if time.monotonic()-started>deadline_seconds: reason=f'{deadline_seconds}-second deadline'
            if psutil.swap_memory().used-swap_start>256*1024**2:
                reason='host swap grew by more than 256 MiB'
            if reason:
                os.killpg(process.pid,signal.SIGTERM)
                break
            time.sleep(.1)
        try: process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGKILL)
            process.wait()
    finally:
        # A failed worker may exit before its inference child. Own the entire
        # group through cleanup, including when the group leader has exited.
        cleanup_confirmed, cleanup_error = cleanup_group(process)
        result=dict(command=command, elapsed_s=time.monotonic()-started, deadline_seconds=deadline_seconds,
                    cleanup_confirmed=cleanup_confirmed, cleanup_error=cleanup_error,
                    exitcode=process.returncode, stop_reason=reason,
                    sampled_process_tree_peak_rss_bytes=peak_rss,
                    sampled_process_tree_peak_physical_bytes=peak_physical,
                    whole_host_before=host_before,whole_host_min_available=min_available,
                    whole_host_after=psutil.virtual_memory()._asdict(),
                    host_swap_start_bytes=swap_start,
                    host_swap_end_bytes=psutil.swap_memory().used)
        prefix.with_suffix('.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix',type=Path,required=True)
    parser.add_argument('--deadline-seconds',type=int,default=600)
    parser.add_argument('command',nargs=argparse.REMAINDER)
    args=parser.parse_args()
    command=args.command
    if command[:1]==['--']:command=command[1:]
    if not command:parser.error('a benchmark command is required')
    def interrupted(signum, frame):
        raise KeyboardInterrupt('Benchmark observer stopped')
    signal.signal(signal.SIGTERM, interrupted)
    run(command,args.prefix,args.deadline_seconds)
