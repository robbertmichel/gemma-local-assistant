"""Model-free elapsed-clock diagnostics; never reinterpret archived timings."""

import argparse
import json
import math
from pathlib import Path
import time


def sample() -> dict:
    # ggml_time_us uses CLOCK_MONOTONIC on our pinned POSIX builds. CPython
    # uses mach_absolute_time on these Macs; record both rather than equate them.
    return {'active_ns': time.monotonic_ns(), 'realtime_ns': time.time_ns(),
            'native_clock_ns': time.clock_gettime_ns(time.CLOCK_MONOTONIC)}


def elapsed(before: dict, after: dict) -> dict:
    names = {'active_ns', 'realtime_ns', 'native_clock_ns'}
    for value in (before, after):
        if (type(value) is not dict or set(value) != names
                or any(type(v) is not int or not 0 <= v < 2**63 for v in value.values())):
            raise ValueError('Three exact nonnegative nanosecond counters required')
    delta = {name: (after[name]-before[name])/1_000_000 for name in names}
    if any(v < 0 or not math.isfinite(v) for v in delta.values()):
        raise ValueError('Clock moved backwards or interval overflowed')
    return {'active_ms': delta['active_ns'], 'realtime_ms': delta['realtime_ns'],
            'native_clock_ms': delta['native_clock_ns'],
            'native_minus_active_ms': delta['native_clock_ns']-delta['active_ns'],
            'realtime_minus_active_ms': delta['realtime_ns']-delta['active_ns']}


def reconcile(interval: dict, server_ms: float) -> dict:
    def bounded(value):
        return (type(value) in (int, float) and -1e13 <= value <= 1e13
                and math.isfinite(value))
    if not bounded(server_ms) or server_ms < 0:
        raise ValueError('Finite nonnegative native elapsed time required')
    required = {'active_ms', 'realtime_ms', 'native_clock_ms',
                'native_minus_active_ms', 'realtime_minus_active_ms'}
    if (type(interval) is not dict or set(interval) != required
            or any(not bounded(v) for v in interval.values())
            or any(interval[k] < 0 for k in ('active_ms', 'realtime_ms', 'native_clock_ms'))):
        raise ValueError('Validated elapsed interval required')
    for key, clock in (('native_minus_active_ms', 'native_clock_ms'),
                       ('realtime_minus_active_ms', 'realtime_ms')):
        if not math.isclose(interval[key], interval[clock]-interval['active_ms'], abs_tol=1e-6):
            raise ValueError('Inconsistent clock differences')
    window = interval['native_clock_ms']
    tolerance = max(25, window*.05)
    gap = abs(interval['native_minus_active_ms'])
    return {'native_fits_client_window': server_ms <= window+tolerance,
            'client_clocks_agree': gap <= tolerance,
            'calendar_wait_qualified': (server_ms <= window+tolerance
                and gap <= tolerance
                and abs(interval['realtime_minus_active_ms']) <= tolerance),
            'tolerance_ms': tolerance}


def probe() -> dict:
    before = sample()
    time.sleep(.25)
    idle = elapsed(before, sample())
    before = sample()
    limit = time.process_time()+.05
    while time.process_time() < limit:
        pass
    busy = elapsed(before, sample())
    return {'version': 1, 'scope': 'Model-free current clock-rate check, not historical reconciliation',
            'python_monotonic': time.get_clock_info('monotonic').implementation,
            'native_clock': 'clock_gettime(CLOCK_MONOTONIC)', 'idle': idle, 'busy': busy,
            'idle_gate': reconcile(idle, 0), 'busy_gate': reconcile(busy, 0),
            'historical_waits_recovered': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with args.output.open('x') as out:
        json.dump(probe(), out, indent=2, allow_nan=False)
        out.write('\n')
