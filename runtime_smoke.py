"""Short install-time validation using the selected model, without downloads."""

import json
import platform
from pathlib import Path
import time

import local_gemma as gemma
from benchmarks.inference_cases import Job, recover, stop_job, wait_busy
from benchmarks.inference_runtime import ROOT, Runtime

RESULT = ROOT / '.native-runtime/install-smoke.json'


def announce(message: str) -> None:
    print(message, flush=True)


def log_tail(path: Path) -> str:
    """Keep startup diagnostics bounded even when native logs are large."""
    try:
        with path.open('rb') as stream:
            stream.seek(0, 2)
            stream.seek(max(0, stream.tell()-16*1024))
            return '\n'.join(stream.read(16*1024).decode(errors='replace').splitlines()[-32:])
    except OSError:
        return ''


def preflight() -> None:
    for target in dict.fromkeys([gemma.TARGET, *(profile.target for profile in gemma.PROFILES.values())]):
        if gemma._managed_pid(target) is not None:
            raise RuntimeError('Quit Gemma before testing; rerun runtime_smoke.py afterward.')
    if gemma.MMPROJ is None or not gemma.MMPROJ.is_file():
        raise RuntimeError('Selected profile needs its vision projector; rerun installation.')


def exercise(runtime) -> dict:
    results = {}
    announce('Smoke test: loading the selected chat model...')
    results['initial_load'] = runtime.start()
    announce('Smoke test: generating, pressing Stop, then checking recovery...')
    job = Job()
    try:
        before = wait_busy(runtime, job, min_decoded=1, timeout=120)
        results['stop'] = stop_job(runtime, job, before, timeout=30)
        if results['stop']['watcher_left']:
            raise RuntimeError('Cancellation watcher did not exit')
        results['recovery'] = recover()
    finally:
        job.cancelled.set()
        job.thread.join(timeout=5)
        if job.thread.is_alive():
            raise RuntimeError('Smoke client did not exit')
    announce('Smoke test: switching to vision mode and back to chat...')
    previous = gemma._process
    bundled = gemma.TARGET == gemma.backend_selection.target()
    results['vision_load'] = runtime.start(vision=True)
    if bundled and (gemma._process is not previous or previous.poll() is not None):
        raise RuntimeError('Bundled vision worker was not reused')
    if not bundled and previous.poll() is None:
        raise RuntimeError('Previous chat server did not exit')
    previous = gemma._process
    results['text_load'] = runtime.start()
    if bundled and (gemma._process is not previous or previous.poll() is not None):
        raise RuntimeError('Bundled chat worker was not reused')
    if not bundled and previous.poll() is None:
        raise RuntimeError('Previous vision server did not exit')
    results['switch_recovery'] = recover()
    results['shutdown'] = runtime.stop()
    if not results['shutdown']['exited']:
        raise RuntimeError('Smoke server did not exit')
    return results


def main() -> int:
    announce('Running local model Stop/switch smoke test. Expected wait: 1–3 minutes; slower computers may take longer.')
    announce('This validates this computer and records timings. It does not train or change model weights.')
    began = time.perf_counter()
    report = dict(status='failed', model=str(gemma.TARGET), cpu_only=gemma.CPU_ONLY,
                  hardware=platform.machine(), system=platform.platform())
    runtime = None
    code = 1
    try:
        preflight()
        runtime = Runtime(http_timeout=30)
        with runtime:
            report['checks'] = exercise(runtime)
        if runtime.reason:
            raise RuntimeError(runtime.reason)
        report['status'] = 'passed'
        code = 0
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
        announce(f"Smoke test FAILED: {report['error']}")
    finally:
        report['elapsed_seconds'] = round(time.perf_counter() - began, 3)
        if runtime is not None:
            report['resources'] = runtime.summary()
            if code:
                reason = report['resources'].get('guard_stop_reason')
                if reason: announce(f'Resource guard stopped this test: {reason}')
                source = report['resources'].get('log')
                tail = log_tail(ROOT/source) if source else ''
                if tail:
                    report['server_log_tail'] = tail
                    announce('Last native server messages:\n'+tail)
        RESULT.parent.mkdir(parents=True, exist_ok=True)
        temporary = RESULT.with_suffix('.tmp')
        temporary.write_text(json.dumps(report, indent=2) + '\n')
        temporary.replace(RESULT)
        announce(f'Smoke test results: {RESULT}')
    if code == 0:
        announce(f"Smoke test PASSED in {report['elapsed_seconds']:.1f} seconds.")
    return code


if __name__ == '__main__':
    raise SystemExit(main())
