"""Strict bounded JSON objects for model-to-tool arguments; standard library only."""

import json
import math

MAX_BYTES = 65536
MAX_DEPTH = 32
MAX_NODES = 10000


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON argument key')
        result[key] = value
    return result


def _constant(value):
    raise ValueError('Non-finite JSON argument value')


def _check(value, depth=0, budget=None):
    budget = [MAX_NODES, MAX_BYTES] if budget is None else budget
    budget[0] -= 1
    if depth > MAX_DEPTH or budget[0] < 0:
        raise ValueError('Tool argument nesting or size limit exceeded')
    kind = type(value)
    if kind is str:
        if len(value) > MAX_BYTES:
            raise ValueError('Tool arguments exceed 64 KiB')
        budget[1] -= len(value.encode('utf-8'))
    elif kind is float:
        if not math.isfinite(value):
            raise ValueError('Non-finite JSON argument value')
        budget[1] -= len(repr(value))
    elif kind in (int, bool, type(None)):
        budget[1] -= len(str(value))
    elif kind in (dict, list):
        if len(value) > MAX_NODES:
            raise ValueError('Too many tool argument values')
        if kind is dict:
            if any(type(key) is not str for key in value):
                raise ValueError('JSON argument keys must be strings')
            for key in value:
                _check(key, depth+1, budget)
            children = value.values()
        else:
            children = value
        for child in children:
            _check(child, depth+1, budget)
    else:
        raise ValueError('Tool arguments must contain JSON values only')
    if budget[1] < 0:
        raise ValueError('Tool arguments exceed 64 KiB')


def copy_object(arguments):
    """Return an independent JSON object or reject malformed/unbounded input."""
    text = arguments if type(arguments) is str else None
    if text is not None:
        if len(text) > MAX_BYTES or len(text.encode('utf-8')) > MAX_BYTES:
            raise ValueError('Tool arguments exceed 64 KiB')
        try:
            arguments = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
        except RecursionError as error:
            raise ValueError('Tool argument nesting limit exceeded') from error
    if type(arguments) is not dict:
        raise ValueError('Tool arguments must be a JSON object')
    _check(arguments)
    encoded = json.dumps(arguments, allow_nan=False, ensure_ascii=True)
    if len(encoded) > MAX_BYTES:
        raise ValueError('Tool arguments exceed 64 KiB')
    return json.loads(encoded) if text is None else arguments
