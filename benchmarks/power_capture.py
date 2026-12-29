"""Bounded administrator-local Apple sampler; project code stays unprivileged."""

import os
from pathlib import Path
import plistlib
import subprocess
import time

SAMPLERS = 'cpu_power,gpu_power,ane_power,battery,thermal'


def command(samples: int = 300) -> list[str]:
    if type(samples) is not int or not 1 <= samples <= 600:
        raise ValueError('Power capture requires 1–600 one-second samples')
    return ['/usr/bin/sudo','-n','/usr/bin/powermetrics','--samplers',SAMPLERS,
            '--buffer-size','0','--sample-rate','1000',
            '--sample-count',str(samples),'--format','plist']


def first_sample(path: Path) -> dict | None:
    if not path.exists():
        return None
    with path.open('rb') as stream:
        data = stream.read(1024*1024)
    if b'\x00' in data:
        document=data.split(b'\x00',1)[0].strip()
    elif b'</plist>' in data:
        # Apple may finish the first XML document before its separator arrives.
        document=data[:data.index(b'</plist>')+len(b'</plist>')].strip()
    else:
        return None
    try:
        value = plistlib.loads(document)
    except (ValueError,plistlib.InvalidFileException) as error:
        raise ValueError('Power sampler did not emit a valid plist') from error
    if type(value) is not dict or not value:
        raise ValueError('Power sampler emitted no sample data')
    return value


class Capture:
    def __init__(self, path: Path, samples: int = 300):
        self.path = path
        self.arguments = command(samples)
        self.samples = samples
        self.process = None
        self.stream = None

    def start(self) -> dict:
        if self.process is not None:
            raise RuntimeError('Power sampler already started')
        descriptor = os.open(self.path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        self.stream = os.fdopen(descriptor,'wb',buffering=0)
        try:
            # Authentication completed before model release; never prompt here.
            self.process = subprocess.Popen(self.arguments,stdout=self.stream)
            deadline = time.monotonic()+60
            while time.monotonic()<deadline:
                sample = first_sample(self.path)
                if sample is not None:
                    return {'first_sample_monotonic':time.monotonic(),
                            'sample_keys':sorted(sample)}
                if self.process.poll() is not None:
                    raise RuntimeError('Power sampler exited before its first sample')
                time.sleep(.2)
            raise TimeoutError('No valid power sample within 60 seconds')
        except BaseException:
            self.finish()
            raise

    def finish(self) -> dict:
        try:
            if self.process is None:
                return {'started':False}
            # Exact owned sudo PID only; it forwards SIGTERM to its sampler child.
            if self.process.poll() is None:
                stopped = subprocess.run(['/usr/bin/sudo','-n','/bin/kill','-TERM',
                    str(self.process.pid)],capture_output=True,timeout=10)
                if stopped.returncode:
                    # No broader kill. The original sampler has a finite sample count.
                    self.process.wait(timeout=self.samples+20)
                else:
                    self.process.wait(timeout=15)
            return {'started':True,'returncode':self.process.returncode,
                    'bounded_samples':self.samples}
        finally:
            if self.stream is not None:
                self.stream.close()
