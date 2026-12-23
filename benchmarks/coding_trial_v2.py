"""Public-only repair; first/final held-out scores run after all generation ends."""

import json
from pathlib import Path
import time

from benchmarks.coding_eval_v2 import evaluate


def complete(row):
    return (type(row) is dict and type(row.get('answer')) is str
            and 0 < len(row['answer']) <= 12000 and row.get('finish_reason') == 'stop'
            and row.get('tool_calls') in (None, [])
            and type(row.get('private_reasoning_characters', 0)) is int
            and row.get('private_reasoning_characters', 0) == 0
            and not row.get('hidden_reasoning') and not row.get('reasoning_content')
            and not row.get('reasoning'))


def solve(bundle_directory, identifier, arm, generator, output, *, checker=evaluate,
          budget=300, response_seconds=120, max_tokens=3072, clock=time.monotonic):
    from benchmarks.coding_bundle_v2 import load, private_json
    if arm not in ('implementation', 'seeded_repair'):
        raise ValueError('Unknown coding arm')
    for value, maximum in ((budget, 1800), (response_seconds, 600), (max_tokens, 12288)):
        if type(value) is not int or not 1 <= value <= maximum:
            raise ValueError('Invalid exact integer trial budget')
    began = clock(); deadline = began+budget
    bundle = load(bundle_directory)
    if checker is evaluate and bundle['manifest']['preflight_checker'] != 'sandbox-v2':
        raise ValueError('Real scoring requires real sandbox reference/seed preflight')
    case = next((row for row in bundle['public'] if row['id'] == identifier), None)
    if case is None:
        raise ValueError('Unknown frozen task')
    output = Path(output); output.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {'version': 2, 'id': identifier, 'arm': arm, 'thinking': False,
              'sandbox_checker': checker is evaluate,
              'fixture_preflight_checker': bundle['manifest']['preflight_checker'],
              'attempt_limit': 3, 'budget_seconds': budget, 'response_seconds': response_seconds,
              'max_tokens': max_tokens, 'attempts': [], 'seed_baseline': None,
              'heldout': {'status': 'unscored', 'passed': False}, 'passed': False}
    base = case['prompt']+'\nPublic checks:\n'+json.dumps(case['tests'])
    feedback = ''
    if arm == 'seeded_repair':
        seed = bundle['seeds'][identifier]
        baseline = checker(seed, case)
        report['seed_baseline'] = baseline
        private_json(output/'seed-baseline.json', baseline)
        if baseline.get('status') != 'complete' or baseline.get('passed') is not False:
            raise ValueError('Seed must reproducibly fail a public check')
        feedback = repair_feedback(seed, baseline)
    for number in range(1, 4):
        remaining = int(deadline-clock())
        if remaining < 1:
            break
        row = {'attempt': number, 'complete': False}
        report['attempts'].append(row)
        prompt = base+feedback
        private_json(output/f'prompt-{number}.json', {'prompt': prompt})
        try:
            generated = generator(prompt=prompt, response_seconds=min(response_seconds, remaining),
                                  max_tokens=max_tokens, thinking=False)
            from tool_arguments import copy_object
            generated = copy_object(generated)
        except Exception as error:
            row['generation_error'] = type(error).__name__
            private_json(output/f'attempt-{number}.json', row)
            break
        row['generation'] = generated
        row['complete'] = complete(generated)
        if row['complete']:
            row['public'] = checker(generated['answer'], case)
        else:
            row['public'] = {'status': 'incomplete', 'passed': False}
        private_json(output/f'attempt-{number}.json', row)
        if not row['complete'] or row['public']['passed'] is True:
            break
        feedback = repair_feedback(generated['answer'], row['public'])
    final = report['attempts'][-1] if report['attempts'] else None
    try:
        load(bundle_directory)
    except ValueError:
        private_json(output/'blocked.json', {'status': 'fixture_changed', 'passed': False})
        raise
    if final and final['complete']:
        report['heldout'] = checker(final['generation']['answer'],
                                    dict(case, tests=bundle['heldout'][identifier]))
    report['passed'] = bool(final and final.get('public', {}).get('passed') is True
                            and report['heldout']['passed'] is True)
    first = report['attempts'][0] if report['attempts'] else None
    report['first_heldout'] = {'status': 'unscored', 'passed': False}
    if first and first['complete']:
        report['first_heldout'] = (json.loads(json.dumps(report['heldout'])) if first is final else
            checker(first['generation']['answer'], dict(case, tests=bundle['heldout'][identifier])))
    first_pass = bool(first and first.get('public', {}).get('passed') is True
                      and report['first_heldout']['passed'] is True)
    report['first_implementation_correct'] = first_pass if arm == 'implementation' else None
    report['first_repair_correct'] = first_pass if arm == 'seeded_repair' else None
    report['outcome'] = ('passed' if report['passed'] else 'incomplete' if not final or not final['complete']
                         else 'heldout_failed' if final['public']['passed'] is True else 'exhausted')
    report['elapsed_seconds'] = clock()-began
    private_json(output/'result.json', report)
    return report


def repair_feedback(answer, result):
    failures = [row for row in result.get('checks', []) if row['passed'] is not True][:4]
    diagnostic = {'status': result['status'], 'failures': failures}
    if 'error' in result:
        diagnostic['error'] = result['error']
    return ('\nRepair your previous function using ONLY this public evidence. '
            'Briefly name the public failure and correction in a code comment if needed; '
            'return the complete function only. No tests or commands.\nPrevious function:\n'+
            answer+'\nExpected versus actual public outcome:\n'+json.dumps(diagnostic))
