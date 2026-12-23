"""One public-document browser task delegated to the installed local Gemma.

External resource guard required. This is a fixed current-provider readiness
check, not search ranking, browser reuse, model quality or a speed comparison.
"""

import argparse
import hashlib
import json
from pathlib import Path
import signal
import threading
import time
from urllib.request import Request, urlopen

import local_gemma as gemma
from benchmarks.inference_runtime import footprint
from benchmarks.installer_staging import protected_state
from browser_agent.bridge import browse
from browser_agent.public_text import extract_public_text

URL = 'https://docs.python.org/3/library/json.html'
TASK = ('What function encodes a Python object as a JSON string? Answer with its '
        'dotted name only. In evidence, copy one exact snippet of at most twelve '
        'words from this page. Read only this page; do not follow links.')


def normalise(value):
    return ''.join(value.split())


def validate(value, reference):
    import re
    names = ('correct_function', 'exact_name_format',
        'quote_matches_independent_reference_ignoring_whitespace', 'same_source', 'no_planner_actions')
    if (type(value) is not dict or not isinstance(reference, str)
            or value.keys() - {'url', 'answer', 'evidence', 'source_date', 'uncertainty', 'steps'}):
        return dict.fromkeys(names, False)
    answer = value.get('answer')
    evidence = value.get('evidence')
    quotes = (isinstance(evidence, list) and len(evidence) == 1
              and isinstance(evidence[0], str) and bool(evidence[0].strip())
              and len(evidence[0]) <= 160
              and len(evidence[0].split()) <= 12
              and 'json.dumps' in normalise(evidence[0])
              and normalise(evidence[0]) in normalise(reference))
    return {'correct_function': isinstance(answer, str) and bool(
            re.fullmatch(r'`?json\.dumps(?:\(\))?`?\.?', answer.strip())),
        'exact_name_format': isinstance(answer, str) and answer.strip('` \n') == 'json.dumps',
        'quote_matches_independent_reference_ignoring_whitespace': bool(quotes),
        'same_source': value.get('url') == URL,
        'no_planner_actions': value.get('steps') == []}


def run(output):
    if output.exists():
        raise FileExistsError('Preserve earlier provider results')
    before = protected_state()
    pid = gemma._managed_pid(vision=False)
    if not pid or not gemma._healthy():
        raise RuntimeError('Start the installed text service first; no model switching here')
    cancelled = threading.Event()
    timer = threading.Timer(120, cancelled.set)
    started = time.monotonic()
    report = {'status': 'running', 'url': URL, 'task': TASK,
              'model': gemma.TARGET.name, 'native_before': footprint(pid)}
    timer.start()
    try:
        with urlopen(Request(URL, headers={'User-Agent': 'GemmaReadiness/1.0'}), timeout=25) as response:
            data = response.read(2_000_001)
        if len(data) > 2_000_000:
            raise RuntimeError('Reference exceeds fixed byte budget')
        reference = extract_public_text(data.decode('utf-8'), limit=18000)
        report['reference_sha256'] = hashlib.sha256(data).hexdigest()
        with gemma.exclusive_model_runtime(cancelled=cancelled):
            report['result'] = browse(URL, TASK, cancelled=cancelled)
        checks = validate(report['result'], reference)
        report['checks'] = checks
        # Exact-name formatting is reported separately from grounding/readiness.
        if not all(value for name, value in checks.items() if name != 'exact_name_format'):
            raise AssertionError('Provider answer/evidence validation failed')
        report['status'] = 'complete'
    except BaseException as error:
        report.update(status='failed', error=type(error).__name__+': '+str(error))
        raise
    finally:
        timer.cancel()
        report.update(elapsed_seconds=time.monotonic()-started,
            installed_state_preserved=protected_state() == before,
            model_pid_preserved=gemma._managed_pid(vision=False) == pid,
            native_after=footprint(pid), deadline_reached=cancelled.is_set())
        if not report['installed_state_preserved'] or not report['model_pid_preserved']:
            report.update(status='failed', error='Protected state/model changed')
        output.write_text(json.dumps(report, indent=2)+'\n')
        output.chmod(0o600)
    if report['status'] != 'complete':
        raise RuntimeError(report['error'])


if __name__ == '__main__':
    def interrupted(*args):
        raise KeyboardInterrupt('Provider check interrupted by guard')
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output)
