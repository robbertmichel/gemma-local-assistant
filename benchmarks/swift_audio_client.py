"""Bounded JSON client and macOS memory snapshots for the audio experiment."""

import ctypes
import json
import os
from pathlib import Path
import queue
import struct
import subprocess
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
HELPER=ROOT/'.native-runtime/audio-player/GemmaAudioPlayer'


def footprint(pid: int) -> dict:
    library=ctypes.CDLL('/usr/lib/libproc.dylib')
    data=ctypes.create_string_buffer(96)
    if library.proc_pid_rusage(pid,0,data): return dict(rss_bytes=0,charged_bytes=0)
    return dict(rss_bytes=struct.unpack_from('Q',data,64)[0],
                charged_bytes=struct.unpack_from('Q',data,72)[0])


def tree_memory() -> dict:
    text=subprocess.check_output(['ps','-axo','pid=,ppid='],text=True,timeout=3)
    parents={int(line.split()[0]):int(line.split()[1]) for line in text.splitlines()}
    selected={os.getpid()}
    while True:
        expanded=selected|{pid for pid,parent in parents.items() if parent in selected}
        if expanded==selected: break
        selected=expanded
    rows={str(pid):footprint(pid) for pid in selected}
    return dict(processes=rows,**{key:sum(row[key] for row in rows.values())
                                for key in ('rss_bytes','charged_bytes')})


class NativePlayer:
    def __init__(self) -> None:
        self.started=time.perf_counter()
        self.log=(ROOT/'.native-runtime/audio-player/benchmark.log').open('w')
        self.process=subprocess.Popen([str(HELPER)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=self.log,text=True,bufsize=1)
        self.messages=queue.Queue();self.events=[];self.sequence=0
        self.reader=threading.Thread(target=self._read,daemon=True);self.reader.start()
        self.ready=self._next(10)
        if self.ready.get('event')!='ready': raise RuntimeError(self.ready)
        self.startup_ms=(time.perf_counter()-self.started)*1000

    def _read(self) -> None:
        try:
            for line in self.process.stdout:
                self.messages.put(json.loads(line))
        finally: self.messages.put(None)

    def _next(self, timeout: float) -> dict:
        value=self.messages.get(timeout=timeout)
        if value is None: raise RuntimeError('Swift player exited; see local benchmark.log')
        return value

    def request(self, command: str, **fields) -> dict:
        self.sequence+=1;number=self.sequence
        started=time.perf_counter()
        self.process.stdin.write(json.dumps(dict(command=command,request=number,**fields))+'\n')
        self.process.stdin.flush()
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            value=self._next(max(.01,deadline-time.monotonic()))
            if value.get('event')=='response' and value.get('request')==number:
                value['roundtrip_ms']=(time.perf_counter()-started)*1000
                return value
            self.events.append(value)
        raise TimeoutError('Swift command deadline')

    def event(self, kind: str, identity: str, timeout: float=3) -> dict:
        for index,value in enumerate(self.events):
            if value.get('event')==kind and value.get('id')==identity: return self.events.pop(index)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            value=self._next(max(.01,deadline-time.monotonic()))
            if value.get('event')==kind and value.get('id')==identity: return value
            self.events.append(value)
        raise TimeoutError('Swift event deadline')

    def close(self) -> None:
        try:
            if self.process.poll() is None: self.request('quit')
        finally:
            if self.process.stdin: self.process.stdin.close()
            try: self.process.wait(timeout=5)
            except subprocess.TimeoutExpired: self.process.kill();self.process.wait()
            self.process.stdout.close();self.reader.join(timeout=1);self.log.close()
