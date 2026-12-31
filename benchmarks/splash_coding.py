"""Explicit Splash coding experiment; never selected by normal application routing."""

import json
import threading
import time
from urllib.request import Request

from model_transport import open_cancellable, cancellable_response


def payload(model, prompt, effort, seconds, tokens):
    if type(model) is not str or not model or effort not in ('none', 'low'):
        raise ValueError('Select an explicit model and reasoning policy')
    if type(prompt) is not str or not prompt.strip() or len(prompt.encode()) > 10000:
        raise ValueError('Use a nonempty prompt within 10,000 bytes; never truncate')
    if any(type(n) is not int or not 1 <= n <= cap
           for n, cap in ((seconds, 600), (tokens, 6144))):
        raise ValueError('Use exact integer response budgets')
    return dict(model=model, messages=[dict(role='user', content=prompt)], stream=True,
                stream_options={'include_usage': True}, max_tokens=tokens,
                temperature=0, seed=42, reasoning_effort=effort)


def frame(row, raw, elapsed):
    if type(raw) is not dict or 'error' in raw:
        raise ValueError('Invalid or failed stream frame')
    if 'usage' in raw:
        row['usage'] = raw['usage']
    choices = raw.get('choices', [])
    if type(choices) is not list:
        raise ValueError('Invalid stream choices')
    for choice in choices:
        if type(choice) is not dict or type(choice.get('delta', {})) is not dict:
            raise ValueError('Invalid stream choice')
        delta = choice.get('delta', {})
        text = delta.get('content') or ''
        reasoning = delta.get('reasoning_content') or delta.get('reasoning') or ''
        if type(text) is not str or type(reasoning) is not str:
            raise ValueError('Invalid stream text')
        if text and row['first_content_ms'] is None:
            row['first_content_ms'] = elapsed*1000
        row['answer'] += text
        row['reasoning_characters'] += len(reasoning)
        if delta.get('tool_calls'):
            row['unexpected_tool_calls'] = True
        finish = choice.get('finish_reason')
        if finish is not None:
            if type(finish) is not str:
                raise ValueError('Invalid finish reason')
            row['finish_reason'] = finish


def collect(base, key, model, prompt, effort, *, seconds=600, tokens=4096, cancel=None):
    body = payload(model, prompt, effort, seconds, tokens)
    request = Request(base+'/v1/chat/completions', data=json.dumps(body).encode(),
                      headers={'Content-Type': 'application/json', 'Authorization': 'Bearer '+key})
    event = cancel if cancel is not None else threading.Event()
    timer = threading.Timer(seconds, event.set)
    row = dict(answer='', reasoning_characters=0, first_content_ms=None,
               finish_reason=None, unexpected_tool_calls=False, reasoning_effort=effort)
    began = time.monotonic(); timer.start()
    try:
        with open_cancellable(request, timeout=600, cancelled=event) as response, \
             cancellable_response(response, event):
            for line in response:
                if event.is_set():
                    raise InterruptedError('Cancelled or response deadline')
                if not line.startswith(b'data: '):
                    continue
                if line.strip() == b'data: [DONE]':
                    break
                frame(row, json.loads(line[6:]), time.monotonic()-began)
                if len(row['answer']) > 12000:
                    raise ValueError('Output character budget exceeded')
    except Exception as error:
        row.update(error_type=type(error).__name__, finish_reason=None)
    finally:
        timer.cancel(); timer.join(1)
        row['wall_seconds'] = time.monotonic()-began
    return row


def complete(row):
    return (row.get('finish_reason') == 'stop' and not row.get('error_type')
            and type(row.get('answer')) is str and 0 < len(row['answer']) <= 12000
            and not row.get('unexpected_tool_calls'))


def solve_task(bundle, identifier, arm, generate, output, *, clock=time.monotonic):
    from benchmarks.coding_bundle_v2 import private_json
    from benchmarks.coding_eval_v2 import evaluate
    from benchmarks.coding_trial_v2 import repair_feedback
    from benchmarks.dory_coding_trial import SANDBOX_POLICY
    if arm not in ('implementation', 'seeded_repair'):
        raise ValueError('Choose an explicit coding arm')
    case = next(row for row in bundle['public'] if row['id'] == identifier)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    began = clock(); deadline = began+600
    report = dict(id=identifier, arm=arm, attempts=[], budget_seconds=600,
                  heldout={'status': 'unscored'}, attempt_limit=3)
    base = SANDBOX_POLICY+case['prompt']+'\nPublic checks:\n'+json.dumps(case['tests'])
    feedback = ''
    if arm == 'seeded_repair':
        seed = bundle['seeds'][identifier]
        baseline = evaluate(seed, case)
        report['seed_baseline'] = baseline
        if baseline.get('status') != 'complete' or baseline.get('passed') is not False:
            raise ValueError('Seed must fail a public check before model repair')
        feedback = repair_feedback(seed, baseline)
    for number in range(1, 4):
        remaining = int(deadline-clock())
        if remaining < 1:
            break
        prompt = base+feedback
        private_json(output/f'prompt-{number}.json', {'prompt': prompt})
        generated = generate(prompt, min(600, remaining))
        row = dict(attempt=number, generation=generated, complete=complete(generated))
        row['public'] = (evaluate(generated['answer'], case) if row['complete'] else
                         dict(status='incomplete', passed=False))
        report['attempts'].append(row)
        private_json(output/f'attempt-{number}.json', row)
        if not row['complete'] or row['public']['passed'] is True:
            break
        feedback = repair_feedback(generated['answer'], row['public'])
    report['elapsed_seconds'] = clock()-began
    private_json(output/'result.json', report)
    return report
