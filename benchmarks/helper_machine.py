"""Bounded qualification attached to this computer's existing model only."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import signal
import threading
import time

import local_gemma as gemma
from gemma_config import setting
from benchmarks.helper_smoke import prepare, trial, gates
from benchmarks.inference_runtime import footprint, swap_bytes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase', choices=('lookup', 'controls'), default='lookup')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise RuntimeError('Preserve previous results; choose a fresh output')
    output.parent.mkdir(parents=True, exist_ok=True)
    pid = gemma._managed_pid(vision=False)
    if pid is None or not gemma._healthy():
        blocked = {'status':'blocked', 'reason':'Local text model inactive',
                   'model':gemma.TARGET.name, 'phase':args.phase}
        output.write_text(json.dumps(blocked,indent=2)+'\n')
        print(json.dumps(blocked))
        return 2
    report = {'status':'running', 'scope':'Attached local-model test; existing model never stopped',
              'model':gemma.TARGET.name, 'context':gemma.PROFILE.context,
              'cpu_only':gemma.CPU_ONLY, 'ram_bytes':int(setting('hardware','memory_bytes')),
              'tts_runtime':setting('tts','runtime'), 'voice':setting('tts','voice'),
              'phase':args.phase, 'swap_before':swap_bytes(), 'model_pid':pid,
              'peak_model_rss':0, 'peak_model_charged':0, 'peak_client_rss':0}
    began = time.monotonic()
    finished = threading.Event()
    def monitor():
        while not finished.wait(.2):
            try:
                memory = footprint(pid)
                report['peak_model_rss'] = max(report['peak_model_rss'],memory.get('rss_bytes',0))
                report['peak_model_charged'] = max(report['peak_model_charged'],memory.get('charged_bytes',0))
                report['peak_client_rss'] = max(report['peak_client_rss'],footprint(os.getpid()).get('rss_bytes',0))
                report['swap_peak'] = max(report.get('swap_peak',report['swap_before']),swap_bytes())
                if report['swap_peak'] > report['swap_before']+256*1024**2 or time.monotonic()-began>165:
                    report['guard'] = 'host swap growth >256MiB or165s deadline'
                    os.kill(os.getpid(),signal.SIGINT)
                    return
            except Exception as exc:
                report['monitor_error'] = type(exc).__name__
                return
    watcher = threading.Thread(target=monitor,daemon=True)
    watcher.start()
    try:
        config = prepare()
        if args.phase == 'lookup':
            asyncio.run(asyncio.wait_for(trial(config,report),150))
            report['gates'] = gates(report)
        else:
            from benchmarks.helper_controls import trial as controls
            asyncio.run(asyncio.wait_for(controls(config,report),150))
        report['status'] = 'passed' if all(report['gates'].values()) else 'failed'
    except BaseException as exc:
        report['status'] = 'failed'
        report['error_type'] = type(exc).__name__
        def causes(error):
            children = getattr(error, 'exceptions', ())
            return [item for child in children for item in causes(child)] if children else [
                {'type':type(error).__name__, 'message':str(error)[:1000]}]
        report['error_causes'] = causes(exc)[:8]
    finally:
        finished.set();watcher.join(timeout=3)
        report['elapsed_seconds'] = time.monotonic()-began
        report['swap_after'] = swap_bytes()
        report['same_model_alive'] = gemma._managed_pid(vision=False)==pid and gemma._healthy()
        if report.get('guard') or report.get('monitor_error') or not report['same_model_alive']:
            report['status'] = 'failed'
        output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({key:report.get(key) for key in ('status','model','phase','elapsed_seconds','gates','error_type','guard','same_model_alive')}))
    return 0 if report['status']=='passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
