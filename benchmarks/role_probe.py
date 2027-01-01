"""Bounded multi-provider text/tool probe; no tools or external actions execute."""

import json
import threading
import time
from urllib.request import Request

from model_transport import open_cancellable, cancellable_response


def tool_delta(calls, fragment):
    if type(fragment) is not dict:
        raise ValueError('Malformed tool fragment')
    index = fragment.get('index', 0)
    if type(index) is not int or not 0 <= index < 4:
        raise ValueError('Invalid tool index')
    row = dict(calls.get(index, dict(id='', name='', arguments='')))
    function = fragment.get('function', {})
    if type(function) is not dict:
        raise ValueError('Malformed tool function')
    for key, value, limit in (('id', fragment.get('id'), 128),
                              ('name', function.get('name'), 128),
                              ('arguments', function.get('arguments'), 16384)):
        if value is not None:
            if type(value) is not str or len(row[key])+len(value) > limit:
                raise ValueError('Invalid or over-budget tool field')
            row[key] += value
    calls[index] = row


def payload(case, model, effort, tokens):
    if effort not in ('none', 'low') or type(tokens) is not int or not 1 <= tokens <= 6144:
        raise ValueError('Use declared reasoning/output policies')
    body = dict(model=model, messages=case['messages'], stream=True,
                stream_options={'include_usage': True}, max_tokens=tokens,
                temperature=0, seed=42, reasoning_effort=effort)
    if effort == 'none':
        body['chat_template_kwargs'] = {'enable_thinking': False}
    for field in ('tools', 'tool_choice', 'response_format'):
        if field in case:
            body[field] = case[field]
    data = json.dumps(body, allow_nan=False).encode()
    if len(data) > 128*1024:
        raise ValueError('Prompt budget exceeded; never truncate')
    return data


def probe(base, case, model, effort, *, key='', seconds=120, tokens=1024, cancel=None):
    if type(seconds) is not int or not 1 <= seconds <= 600:
        raise ValueError('Use an exact integer response deadline')
    headers = {'Content-Type': 'application/json'}
    if key:
        headers['Authorization'] = 'Bearer '+key
    request = Request(base+'/v1/chat/completions', data=payload(case, model, effort, tokens),
                      headers=headers)
    event = cancel if cancel is not None else threading.Event()
    timer = threading.Timer(seconds, event.set)
    row = dict(id=case['id'], answer='', reasoning_characters=0, finish_reason=None,
               first_content_or_tool_ms=None, tool_calls=[], reasoning_effort=effort)
    calls = {}; began = time.monotonic(); timer.start()
    try:
        with open_cancellable(request, timeout=600, cancelled=event) as response, \
             cancellable_response(response, event):
            for line in response:
                if event.is_set():
                    raise InterruptedError('Response deadline or cancellation')
                if not line.startswith(b'data: '):
                    continue
                if line.strip() == b'data: [DONE]':
                    break
                consume(row, calls, json.loads(line[6:]), (time.monotonic()-began)*1000)
                if len(row['answer']) > 24000:
                    raise ValueError('Output budget exceeded')
    except Exception as error:
        row.update(error_type=type(error).__name__, finish_reason=None)
    finally:
        timer.cancel(); timer.join(1)
        row['tool_calls'] = [calls[i] for i in sorted(calls)]
        row['wall_seconds'] = time.monotonic()-began
    return row


def consume(row, calls, raw, elapsed_ms):
    if type(raw) is not dict or 'error' in raw or type(raw.get('choices', [])) is not list:
        raise ValueError('Malformed or failed stream frame')
    if 'usage' in raw:
        row['usage'] = raw['usage']
    for choice in raw.get('choices', []):
        if type(choice) is not dict or type(choice.get('delta', {})) is not dict:
            raise ValueError('Malformed stream choice')
        delta = choice.get('delta', {})
        text = delta.get('content')
        text = '' if text is None else text
        reasoning = delta.get('reasoning_content')
        if reasoning is None:
            reasoning = delta.get('reasoning')
        reasoning = '' if reasoning is None else reasoning
        fragments = delta.get('tool_calls')
        fragments = [] if fragments is None else fragments
        if type(text) is not str or type(reasoning) is not str or type(fragments) is not list:
            raise ValueError('Malformed content or tool stream')
        if (text or fragments) and row['first_content_or_tool_ms'] is None:
            row['first_content_or_tool_ms'] = elapsed_ms
        row['answer'] += text
        row['reasoning_characters'] += len(reasoning)
        for fragment in fragments:
            tool_delta(calls, fragment)
        finish = choice.get('finish_reason')
        if finish is not None:
            if type(finish) is not str:
                raise ValueError('Invalid finish reason')
            row['finish_reason'] = finish


def completed(row, *, tools=False):
    if row.get('error_type') or row.get('finish_reason') not in ('stop', 'tool_calls'):
        return False
    calls = row.get('tool_calls') or []
    if tools:
        return bool(calls and len({c['id'] for c in calls}) == len(calls)
                    and all(c['id'] and c['name'] and c['arguments'] for c in calls))
    return bool(type(row.get('answer')) is str and row['answer'] and not calls
                and row['finish_reason'] == 'stop')
