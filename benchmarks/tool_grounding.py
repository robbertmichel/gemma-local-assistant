"""Opt-in own-model grounding trial; synthetic same-stat source revisions only."""

import argparse
import json
import os
from pathlib import Path
import re
import threading
import time
from unittest.mock import patch

import helper_service as helper
import local_gemma as gemma
from benchmarks.inference_runtime import footprint
from benchmarks.qat_e2b import cpu_total
from web import document_search as search


def run(output):
    root = Path.cwd().resolve()
    if not output.resolve().is_relative_to(root/'.native-runtime') or output.exists():
        raise ValueError('Use fresh private output; preserve earlier trials')
    pid = gemma._managed_pid(vision=False)
    if pid is None or not gemma._healthy():
        raise RuntimeError('Leave this computer\'s own text model running first')
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = output.parent/'documents'; folder.mkdir(mode=0o700)
    source = folder/'facts.md'; source.write_text('[Page 7]\nNora paid 17 euros.\n'); source.chmod(0o600)
    original = source.stat()
    report = {'status': 'running', 'model': gemma.TARGET.name, 'thinking': False, 'cases': [],
              'acceptance': 'Answer current amount and cite S1/page 7; same-stat edit changes source hash; preserve native PID'}
    def save():
        output.write_text(json.dumps(report, indent=2)+'\n'); output.chmod(0o600)
    save()
    try:
        with (patch.object(search, 'FOLDER', folder), patch.object(search, 'DB', output.parent/'index.sqlite'),
              patch('gemma_config.path_setting', side_effect=lambda _, key: folder if key=='documents' else output.parent/'index.sqlite')):
            for expected, excluded in ((17, 70), (70, 17)):
                if expected == 70:
                    source.write_text('[Page 7]\nNora paid 70 euros.\n')
                    os.utime(source, ns=(original.st_atime_ns, original.st_mtime_ns))
                stop = threading.Event(); timer = threading.Timer(90, stop.set)
                before = footprint(pid); began = time.monotonic(); timer.start()
                row = {'expected': expected, 'passed': False}; report['cases'].append(row)
                try:
                    result = helper.ask_documents('How many euros did Nora pay? Cite the source ID.', stop)
                    row['result'] = result
                    answer = result['answer']; evidence = result['sources']
                    row['passed'] = bool(re.search(r'\b'+str(expected)+r'\b', answer)
                        and not re.search(r'\b'+str(excluded)+r'\b', answer)
                        and 'S1' in answer and len(evidence)==1 and evidence[0]['page']==7)
                finally:
                    timer.cancel(); row['seconds'] = time.monotonic()-began
                    row['native_cpu_seconds'] = cpu_total(footprint(pid))-cpu_total(before)
                    save()
                if not row['passed']:
                    raise ValueError('Native answer failed declared amount/citation oracle')
            if report['cases'][0]['result']['sources'][0]['source_sha256'] == report['cases'][1]['result']['sources'][0]['source_sha256']:
                raise ValueError('Revised source reused its old identity')
        report['status'] = 'passed'
    except Exception as error:
        report.update(status='failed', error_type=type(error).__name__, error=str(error)); raise
    finally:
        report['model_pid_preserved'] = gemma._managed_pid(vision=False)==pid
        report['native_ready'] = gemma._healthy(); save()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output)
