"""One preregistered text phase; answers retained, no hidden feedback supplied."""

import argparse
import json
import os
from pathlib import Path
import signal
import threading
import time

from benchmarks.coding_bundle_v2 import private_json
from benchmarks.role_bundle import load
from benchmarks.role_probe import completed, probe
from benchmarks.role_runtime import running
from benchmarks.splash_worker import cpu_tree


def run(config_path, output):
    os.umask(0o077)
    config = json.loads(config_path.read_text())
    bundle = load(config['bundle'])
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = dict(status='failed', variant=config['variant'], cases=[], repeats=[],
                  fixture_hashes=bundle['manifest']['files'],
                  source_hashes=bundle['manifest']['sources'],
                  expected_answers_supplied_to_model=False)
    began = time.monotonic()
    try:
        with running(config, output) as runtime:
            report.update(load_seconds=runtime['load_seconds'], context=runtime['context'],
                          reasoning_effort=runtime['effort'])
            number = 0
            def generate(case, *, seconds=120, tokens=1024, cancel=None):
                nonlocal number
                index = number; number += 1
                before = cpu_tree(runtime['pid'])
                row = probe(runtime['base'], case, runtime['model'], runtime['effort'],
                            key=runtime['key'], seconds=seconds, tokens=tokens, cancel=cancel)
                try:
                    runtime['settle']()
                    after = cpu_tree(runtime['pid'])
                    row['server_tree_cpu_seconds'] = after['cpu_seconds']-before['cpu_seconds']
                    if runtime['effort'] == 'none' and row['reasoning_characters']:
                        row.update(error_type='UnexpectedReasoning', finish_reason=None)
                except BaseException as error:
                    row.update(settlement_error=type(error).__name__, finish_reason=None)
                    raise
                finally:
                    private_json(output/f'generation-{index:03d}.json', row)
                return row
            ready = dict(id='ready', messages=[dict(role='user', content='Reply with only READY.')])
            report['ready'] = generate(ready, tokens=256)
            if not completed(report['ready']) or report['ready']['answer'].strip() != 'READY':
                raise RuntimeError('Readiness control failed before qualification')
            for case in bundle['cases']:
                load(config['bundle'])
                row = generate(case)
                report['cases'].append(row)
                private_json(output/f'progress-{len(report["cases"]):02d}.json', report)
                print(config['variant'], case['id'], row['finish_reason'], flush=True)
            for repeat in range(2):
                for case in bundle['cases'][:3]:
                    row = generate(case); row['repeat'] = repeat
                    report['repeats'].append(row)
            cancelled = threading.Event(); monitor_done = threading.Event()
            observed = dict(active=False)
            def interrupt_active():
                while not monitor_done.wait(.05):
                    try:
                        active = runtime['busy']()
                    except (OSError, ValueError):
                        continue
                    if active:
                        observed['active'] = True
                        if not monitor_done.wait(.3):
                            observed['cancelled_at'] = time.monotonic()
                            cancelled.set()
                        return
            monitor = threading.Thread(target=interrupt_active, daemon=True); monitor.start()
            try:
                report['stop'] = generate(dict(id='stop', messages=[dict(role='user',
                    content='Write a long numbered list of programming tips.')]),
                    seconds=60, tokens=4096, cancel=cancelled)
            finally:
                monitor_done.set(); monitor.join(2)
            report['stop_active_observed'] = observed['active']
            report['stop_settled'] = observed['active'] and cancelled.is_set()
            report['stop_to_idle_seconds'] = (time.monotonic()-observed['cancelled_at']
                if 'cancelled_at' in observed else None)
            report['recovery'] = generate(ready, tokens=256)
            if not report['stop_settled'] or not completed(report['recovery']) \
                    or report['recovery']['answer'].strip() != 'READY':
                raise RuntimeError('Stop/recovery not verified')
            report['status'] = 'complete'
    except BaseException as error:
        report.update(error_type=type(error).__name__, error=str(error)[:250])
        raise
    finally:
        report['elapsed_seconds'] = time.monotonic()-began
        private_json(output/'result.json', report)


if __name__ == '__main__':
    def interrupted(*_):
        raise InterruptedError('Resource observer stopped the role worker')
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    run(args.config, args.output)
