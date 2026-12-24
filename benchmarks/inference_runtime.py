"""Private endpoint/files plus a swap/deadline guard for real app-path tests."""

import ctypes
from functools import lru_cache
import json
from pathlib import Path
import socket
import struct
import threading
import time
from unittest.mock import patch
from urllib.request import urlopen
from uuid import uuid4

import local_gemma as gemma

ROOT=Path(__file__).resolve().parents[1]


def swap_bytes() -> int:
    buffer=ctypes.create_string_buffer(32);size=ctypes.c_size_t(32)
    if ctypes.CDLL(None).sysctlbyname(b'vm.swapusage',buffer,ctypes.byref(size),None,0):
        raise OSError('Cannot read host swap guard')
    return struct.unpack_from('Q',buffer,16)[0]


@lru_cache(maxsize=1)
def cpu_tick_seconds() -> float:
    # proc_pid_rusage CPU counters use Mach ticks (not nanoseconds on Apple Silicon).
    ratio=(ctypes.c_uint32*2)()
    if ctypes.CDLL('/usr/lib/libSystem.B.dylib').mach_timebase_info(ctypes.byref(ratio)) or not ratio[1]:
        raise OSError('Cannot read CPU clock units')
    return ratio[0]/ratio[1]/1_000_000_000


def footprint(pid: int) -> dict:
    buffer=ctypes.create_string_buffer(96)
    if ctypes.CDLL('/usr/lib/libproc.dylib').proc_pid_rusage(pid,0,buffer): return {}
    return dict(rss_bytes=struct.unpack_from('Q',buffer,64)[0],
        charged_bytes=struct.unpack_from('Q',buffer,72)[0],
        user_cpu_seconds=struct.unpack_from('Q',buffer,16)[0]*cpu_tick_seconds(),
        system_cpu_seconds=struct.unpack_from('Q',buffer,24)[0]*cpu_tick_seconds())


class Runtime:
    def __init__(self,batch=None,cache_ram=None,*,http_timeout=3,deadline_seconds=600):
        if not 1<=deadline_seconds<=3600:raise ValueError('Runtime deadline must be 1–3600 seconds')
        self.deadline_seconds=deadline_seconds
        self.batch=batch;self.cache_ram=cache_ram;self.http_timeout=http_timeout
        self.store=ROOT/'.native-runtime/inference-cancel'/uuid4().hex
        self.store.mkdir(parents=True)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));self.port=sock.getsockname()[1]
        self.base=f'http://127.0.0.1:{self.port}'
        self.swap_before=swap_bytes();self.swap_peak=self.swap_before
        self.peak_rss=self.peak_charged=0
        self.reason=None;self.finished=threading.Event()

    def __enter__(self):
        original=gemma._server_command
        def command(*,vision=False):
            if self.reason: raise RuntimeError(self.reason)
            result=original(vision=vision)
            result[result.index('--port')+1]=str(self.port)
            if self.batch is not None:
                for flag in ('--batch-size','--ubatch-size'):
                    if flag in result:
                        position=result.index(flag);del result[position:position+2]
                result+=['--batch-size',str(self.batch),'--ubatch-size',str(min(512,self.batch))]
            if self.cache_ram is not None:
                if '--cache-ram' in result:
                    position=result.index('--cache-ram');del result[position:position+2]
                result+=['--cache-ram',str(self.cache_ram)]
            return result+['--metrics','--slots']
        self.patch=patch.multiple(gemma,BASE=self.base,PID_FILE=self.store/'server.pid',
            LOG_FILE=self.store/'server.log',_lock=threading.RLock(),_runtime_locked=False,
            _process=None,_detach_shared_worker=False,_server_command=command)
        self.patch.start();self.started=time.monotonic()
        self.guard=threading.Thread(target=self._guard,name='inference-resource-guard',daemon=True)
        self.guard.start()
        return self

    def _guard(self):
        while not self.finished.wait(.05):
            self.swap_peak=max(self.swap_peak,swap_bytes())
            process=gemma._process
            if process and process.poll() is None:
                memory=footprint(process.pid)
                self.peak_rss=max(self.peak_rss,memory.get('rss_bytes',0))
                self.peak_charged=max(self.peak_charged,memory.get('charged_bytes',0))
            if self.swap_peak-self.swap_before>256*1024**2: self.reason='Host swap grew >256MiB'
            if time.monotonic()-self.started>self.deadline_seconds:
                self.reason=f'{self.deadline_seconds}-second deadline'
            if self.reason:
                if process and process.poll() is None: process.kill()
                return

    def get(self,path: str):
        with urlopen(self.base+path,timeout=self.http_timeout) as response: return json.load(response)

    def snapshot(self) -> dict:
        process=gemma._process
        return dict(pid=process.pid if process else None,
            process=footprint(process.pid) if process else {},host_swap_bytes=swap_bytes())

    def start(self,*,vision=False,cancelled=None) -> dict:
        began=time.perf_counter()
        try:
            gemma.ensure_server(vision=vision,cancelled=cancelled)
        except Exception as exc:
            if self.reason: raise RuntimeError(self.reason) from exc
            raise
        if self.reason: raise RuntimeError(self.reason)
        return dict(ready_ms=(time.perf_counter()-began)*1000,**self.snapshot())

    def stop(self) -> dict:
        process=gemma._process;began=time.perf_counter();gemma.stop_server()
        return dict(stop_ms=(time.perf_counter()-began)*1000,
            exited=process is None or process.poll() is not None,**self.snapshot())

    def __exit__(self,*_):
        try:
            self.stop()
        finally:
            process=gemma._process
            if process and process.poll() is None: process.kill();process.wait(timeout=10)
            self.finished.set();self.guard.join(timeout=2)
            self.patch.stop()

    def summary(self) -> dict:
        return dict(log=str((self.store/'server.log').relative_to(ROOT)),
            peak_server_rss_bytes=self.peak_rss,peak_server_charged_bytes=self.peak_charged,
            host_swap_before=self.swap_before,host_swap_peak=self.swap_peak,
            host_swap_after=swap_bytes(),guard_stop_reason=self.reason,
            deadline_seconds=self.deadline_seconds)
