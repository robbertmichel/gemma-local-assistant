"""Bound cancellation by terminating an isolated candidate process, not SDK API."""

import json
from pathlib import Path
import selectors
import subprocess
import time

from benchmarks.decision_trial import ROOT
from voice.worker_protocol import read_ready


def run():
    with (ROOT/'.native-runtime/decision-maker/cancel.log').open('w') as log:
        process=subprocess.Popen(['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network*)',
            str(ROOT/'.native-runtime/decision-maker/venv/bin/python'),'-m','benchmarks.decision_service'],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True,bufsize=1)
    try:
        read_ready(process.stdout,timeout=45)
        process.stdin.write(json.dumps({'prompt':'Explain this supplied content: '+'library closes at six '*3000})+'\n')
        process.stdin.flush()
        time.sleep(.005)
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout,selectors.EVENT_READ)
            response_available=bool(selector.select(0))
        began=time.perf_counter();process.terminate();process.wait(timeout=5)
        return dict(status='passed',termination_ms=(time.perf_counter()-began)*1000,
            response_available_at_stop=response_available,exitcode=process.returncode,
            limits='Owned process-isolation Stop after submission, not cooperative SDK cancellation or per-token timing.')
    finally:
        if process.poll() is None: process.kill();process.wait(timeout=5)
        process.stdin.close();process.stdout.close()


if __name__=='__main__':
    path=ROOT/'benchmarks/decision-cancel.json'
    if path.exists(): raise RuntimeError('Preserve prior cancellation result')
    path.write_text(json.dumps(run(),indent=2)+'\n')
