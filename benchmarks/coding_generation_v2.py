"""Matched thinking-off stream collection, retaining incomplete code privately."""

import json
import threading
import time
from urllib.request import Request

from model_transport import open_cancellable, cancellable_response
from benchmarks.programming_trial import quiet
from benchmarks.qat_e2b import cpu_total

SAMPLING = {'temperature': 0, 'top_k': 64, 'top_p': .95, 'seed': 42,
            'min_p': 0, 'repeat_penalty': 1.0, 'cache_prompt': False}


def collect(runtime, *, prompt, response_seconds, max_tokens, thinking=False, on_fragment=None):
    if thinking is not False:
        raise ValueError('This comparison only permits thinking off')
    if type(prompt) is not str or not prompt.strip() or len(prompt.encode('utf-8')) > 10000:
        raise ValueError('Conservative 10,000-byte prompt cap; never truncate a repair')
    if any(type(value) is not int or not 1 <= value <= cap
           for value, cap in ((response_seconds, 600), (max_tokens, 12288))):
        raise ValueError('Invalid exact integer generation budget')
    payload = dict(SAMPLING, messages=[{'role': 'user', 'content': prompt}], stream=True,
                   max_tokens=max_tokens, chat_template_kwargs={'enable_thinking': False})
    request = Request(runtime.base+'/v1/chat/completions', data=json.dumps(payload).encode(),
                      headers={'Content-Type': 'application/json'})
    cancelled = threading.Event()
    timer = threading.Timer(response_seconds, cancelled.set)
    row = {'answer': '', 'finish_reason': None, 'tool_calls': [],
           'private_reasoning_characters': 0, 'native': {}, 'first_content_ms': None}
    began = time.monotonic(); before = runtime.snapshot(); timer.start()
    try:
        with open_cancellable(request, timeout=600, cancelled=cancelled) as response, \
             cancellable_response(response, cancelled):
            for line in response:
                if cancelled.is_set():
                    raise InterruptedError('Response budget reached')
                if not line.startswith(b'data: '):
                    continue
                if line.strip() == b'data: [DONE]':
                    break
                frame = json.loads(line[6:])
                if 'error' in frame:
                    raise RuntimeError('Model stream reported an error')
                for key in ('timings', 'usage'):
                    if key in frame:
                        row['native'][key] = frame[key]
                for choice in frame.get('choices', []):
                    delta = choice.get('delta', {})
                    text = delta.get('content') or ''
                    if text and row['first_content_ms'] is None:
                        row['first_content_ms'] = (time.monotonic()-began)*1000
                    row['answer'] += text
                    row['private_reasoning_characters'] += len(delta.get('reasoning_content') or delta.get('reasoning') or '')
                    row['tool_calls'].extend(delta.get('tool_calls') or [])
                    row['finish_reason'] = choice.get('finish_reason') or row['finish_reason']
                    if on_fragment is not None:
                        on_fragment({'text': text, 'finish_reason': choice.get('finish_reason'),
                                     'reasoning_characters': len(delta.get('reasoning_content') or delta.get('reasoning') or ''),
                                     'tool_calls': delta.get('tool_calls') or []})
                if len(row['answer']) > 12000:
                    cancelled.set(); row['generation_status'] = 'output_char_limit'; break
    except InterruptedError:
        row['generation_status'] = 'response_deadline'
    except Exception as error:
        row['generation_status'] = type(error).__name__
    finally:
        timer.cancel(); timer.join(1)
        if row.get('generation_status'):
            row['finish_reason'] = None
        row['wall_ms'] = (time.monotonic()-began)*1000
        row['response_budget_seconds'] = response_seconds
        after = runtime.snapshot()['process']
        row['native_cpu_seconds'] = cpu_total(after)-cpu_total(before['process']) if after and before['process'] else None
    try:
        quiet(runtime)
    except Exception as error:
        row['settlement_error'] = type(error).__name__; row['finish_reason'] = None
    return row
