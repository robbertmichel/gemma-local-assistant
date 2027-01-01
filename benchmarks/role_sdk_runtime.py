"""SDK compatibility: use its verified configured ID, not absent /v1/models."""

from contextlib import contextmanager
import time

from benchmarks.coding_comparison_v2 import coding_configured
from benchmarks.inference_runtime import Runtime
from benchmarks.litert_app_runtime import ASSET


@contextmanager
def running(config, output):
    if config['variant'] != 'gemma-litert':
        raise ValueError('This compatibility path is only for the installed SDK')
    with coding_configured('litert'), Runtime(http_timeout=30, deadline_seconds=3500) as engine:
        start = engine.start()
        def settle():
            deadline = time.monotonic()+15
            while time.monotonic() < deadline:
                slots = engine.get('/slots')
                if type(slots) is list and all(not row['is_processing'] for row in slots):
                    return
                time.sleep(.1)
            raise RuntimeError('SDK request failed to settle')
        yield dict(base=engine.base, key='', model=ASSET.name, effort='none',
                   load_seconds=start['ready_ms']/1000,
                   pid=engine.snapshot()['pid'], settle=settle,
                   busy=lambda: any(row['is_processing'] for row in engine.get('/slots')),
                   context=16384, engine=engine)
