"""Current-model MTP ablation; controller/outer host guard required.

Fixed literal/reference-AST controls are not an executed programming score or
an end-to-end voice benchmark. No generated code is executed.
"""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import signal
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.inference_runtime import Runtime, footprint
from benchmarks.model_probe import probe

CASES = [
    {'id': 'spoken-copy', 'prompt': 'Return exactly this sentence pair, without quotes or Markdown:\nMina paid seventeen euros, not seventy. The windows are closed, not open.',
     'expected_text': 'Mina paid seventeen euros, not seventy. The windows are closed, not open.'},
    {'id': 'small-edit', 'prompt': 'Change only the timeout default to 5; keep the body unchanged. Return only the function, no Markdown:\ndef fetch(url, timeout=3):\n    return get(url, timeout=timeout)',
     'expected_code': 'def fetch(url, timeout=5):\n    return get(url, timeout=timeout)'},
    {'id': 'new-code', 'prompt': 'Write double_values(values), returning a new list with every value multiplied by 2 using one list comprehension. Use value as comprehension variable. Return only the function, no imports or Markdown.',
     'expected_code': 'def double_values(values):\n    return [value * 2 for value in values]'},
]
ORDER = (True, False, False, True, True, False, False, True)
SAMPLING = {'max_tokens': 96, 'temperature': 0, 'seed': 42, 'cache_prompt': True,
            'chat_template_kwargs': {'enable_thinking': False}}


def reference_match(case, answer):
    if (type(case) is not dict or not isinstance(answer, str)
            or ('expected_text' in case) == ('expected_code' in case)):
        return False
    if 'expected_text' in case:
        return answer.strip() == case['expected_text']
    try:
        return ast.dump(ast.parse(answer.strip())) == ast.dump(ast.parse(case['expected_code']))
    except (SyntaxError, ValueError, TypeError):
        return False


def controls(case, row):
    names = ('complete_thinking_off', 'literal_or_reference_ast_match', 'fence_stripped_diagnostic_match')
    if type(row) is not dict or not isinstance(row.get('answer'), str):
        return dict.fromkeys(names, False)
    answer = row['answer']
    stripped = answer.strip()
    lines = stripped.splitlines()
    if len(lines) >= 3 and lines[0] in ('```', '```python') and lines[-1] == '```':
        stripped = '\n'.join(lines[1:-1])
    complete = (row.get('finish_reason') == 'stop' and row.get('hidden_reasoning') == ''
                and row.get('tool_calls') == [])
    return {'complete_thinking_off': complete,
            'literal_or_reference_ast_match': bool(complete and reference_match(case, answer)),
            'fence_stripped_diagnostic_match': bool(complete and reference_match(case, stripped))}


def run(output):
    if output.exists():
        raise FileExistsError('Preserve earlier MTP results')
    if not gemma.DRAFT or not gemma.DRAFT.is_file():
        raise ValueError('This installed profile has no drafter to compare; do not download one here')
    if any(gemma._managed_pid(profile.target) for profile in gemma.PROFILES.values()):
        raise RuntimeError('Release the model through the exclusive job controller first')
    original_draft = gemma.DRAFT
    fixture = json.dumps(CASES, sort_keys=True).encode()
    report = {'status': 'running', 'model': gemma.TARGET.name, 'context': gemma.PROFILE.context,
        'batch_size': gemma.setting('chat', 'batch_size'),
        'ubatch_size': gemma.setting('chat', 'ubatch_size'),
        'cache_ram': gemma.setting('chat', 'cache_ram'), 'cpu_only': gemma.CPU_ONLY,
        'fixture_sha256': hashlib.sha256(fixture).hexdigest(), 'sampling': SAMPLING,
        'scope': 'ABBAABBA, four fresh processes per MTP mode, three fixed controls twice per process. Same target/context/batch/cache; repeated prompt caching enabled. AST/literal checks only, no code execution or voice/audio qualification. No default change.',
        'groups': []}
    def save():
        output.write_text(json.dumps(report, indent=2)+'\n')
        output.chmod(0o600)
    save()
    try:
        for index, enabled in enumerate(ORDER):
            group = {'index': index, 'mtp_enabled': enabled, 'rows': []}
            report['groups'].append(group)
            runtime = Runtime(http_timeout=5)
            try:
                with patch.object(gemma, 'DRAFT', original_draft if enabled else None), runtime:
                    flags = gemma._server_command()
                    assert ('--spec-type' in flags) == enabled
                    group['load'] = runtime.start()
                    save()
                    for case in CASES:
                        payload = dict(case, messages=[
                            {'role': 'system', 'content': 'Follow the requested output format precisely. Return only the requested content.'},
                            {'role': 'user', 'content': case['prompt']}])
                        for repeat in range(2):
                            before = footprint(gemma._process.pid)
                            row = probe(runtime.base, payload, sampling=SAMPLING)
                            after = footprint(gemma._process.pid)
                            cpu = {key: after[key]-before[key] for key in ('user_cpu_seconds', 'system_cpu_seconds')}
                            assert all(value >= 0 for value in cpu.values()), 'CPU counter reset'
                            row.update(repeat=repeat, cpu_counter_delta=cpu, checks=controls(case, row))
                            group['rows'].append(row)
                            save()
                if runtime.reason:
                    raise RuntimeError(runtime.reason)
                group['status'] = 'complete'
            finally:
                group['resources'] = runtime.summary()
                save()
        report['status'] = 'complete'
    except BaseException as error:
        report.update(status='failed', error=type(error).__name__+': '+str(error))
        raise
    finally:
        save()


if __name__ == '__main__':
    def interrupted(*args):
        raise KeyboardInterrupt('MTP comparison interrupted by resource guard')
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output)
