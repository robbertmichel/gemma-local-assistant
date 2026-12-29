"""Bounded JSON-schema subset for explicit, thinking-off structured replies."""

import re

from tool_arguments import copy_object

_TYPES = {'object','array','string','number','integer','boolean','null'}


def _accepts(value, kind: str) -> bool:
    return {'object':type(value) is dict, 'array':type(value) is list,
        'string':type(value) is str, 'number':type(value) in (int,float),
        'integer':type(value) is int, 'boolean':type(value) is bool,
        'null':value is None}[kind]


def _walk(node: dict, depth: int, budget: list[int]) -> None:
    budget[0] -= 1
    if type(node) is not dict or depth > 8 or budget[0] < 0:
        raise ValueError('Schema nesting or node budget exceeded')
    kinds = node.get('type')
    kinds = [kinds] if type(kinds) is str else kinds
    if (type(kinds) is not list or not 1 <= len(kinds) <= 2
            or any(type(k) is not str or k not in _TYPES for k in kinds)
            or len(set(kinds)) != len(kinds)):
        raise ValueError('Explicit supported schema type required')
    primary = next((k for k in kinds if k != 'null'), 'null')
    if len(kinds) == 2 and ('null' not in kinds or primary in ('object','array')):
        raise ValueError('Only nullable scalar unions are supported')
    allowed = {'type','description','title'}
    if primary == 'object':
        allowed |= {'properties','required','additionalProperties'}
        properties, required = node.get('properties'), node.get('required')
        if (type(properties) is not dict or len(properties) > 64
                or any(type(k) is not str or not 0 < len(k) <= 128 for k in properties)
                or type(required) is not list or any(type(k) is not str for k in required)
                or len(set(required)) != len(required) or set(required) != set(properties)
                or node.get('additionalProperties') is not False):
            raise ValueError('Strict object must require exactly its declared properties')
        for child in properties.values():
            _walk(child, depth+1, budget)
    elif primary == 'array':
        allowed |= {'items','minItems','maxItems'}
        minimum, maximum = node.get('minItems',0), node.get('maxItems')
        if type(minimum) is not int or type(maximum) is not int or not 0 <= minimum <= maximum <= 128:
            raise ValueError('Array requires explicit bounded maxItems')
        _walk(node.get('items'), depth+1, budget)
    else:
        allowed.add('enum')
        if 'enum' in node:
            choices = node['enum']
            if (type(choices) is not list or not 1 <= len(choices) <= 64
                    or any(not any(_accepts(v,k) for k in kinds) for v in choices)):
                raise ValueError('Invalid scalar enum')
            if any(type(a) is type(b) and a == b for i,a in enumerate(choices) for b in choices[:i]):
                raise ValueError('Duplicate enum value')
    if set(node)-allowed:
        raise ValueError('Unsupported schema keyword')
    for key in ('title','description'):
        if key in node and (type(node[key]) is not str or len(node[key]) > 2048):
            raise ValueError('Invalid schema description')


def schema(response_format: dict) -> dict:
    value = copy_object(response_format)
    if value == {'type':'json_object'}:
        return {'type':'object'}
    if set(value) != {'type','json_schema'} or value['type'] != 'json_schema':
        raise ValueError('Use explicit json_schema response_format')
    definition = value['json_schema']
    if (type(definition) is not dict or set(definition) != {'name','strict','schema'}
            or definition['strict'] is not True or type(definition['name']) is not str
            or re.fullmatch(r'[A-Za-z0-9_-]{1,64}', definition['name']) is None):
        raise ValueError('Named strict JSON schema required')
    result = definition['schema']
    _walk(result, 0, [128])
    if result['type'] != 'object':
        raise ValueError('Root JSON schema must be an object')
    return result


def _check(value, node: dict) -> None:
    kinds = node['type'] if type(node['type']) is list else [node['type']]
    if not any(_accepts(value,k) for k in kinds):
        raise ValueError('Structured response has the wrong type')
    if 'enum' in node and not any(type(value) is type(v) and value == v for v in node['enum']):
        raise ValueError('Structured response is outside its enum')
    if type(value) is dict:
        if node == {'type':'object'}:
            return  # Explicit json_object syntax mode; callers still validate semantics.
        if set(value) != set(node['properties']):
            raise ValueError('Structured response has missing or unknown properties')
        for key, child in node['properties'].items():
            _check(value[key], child)
    if type(value) is list:
        if not node.get('minItems',0) <= len(value) <= node['maxItems']:
            raise ValueError('Structured response is outside its array bounds')
        for child in value:
            _check(child,node['items'])


def validate_result(text: str, definition: dict) -> None:
    _check(copy_object(text),definition)


def options(lm, definition: dict | None) -> tuple[dict,dict]:
    if definition is None:
        return {}, {}
    return ({'constrained_decoding_config':lm.ConstrainedDecodingConfig(
        enable=True,provider=lm.LiteRtLmConstraintProviderType.LL_GUIDANCE)},
        {'response_format':lm.ResponseFormat.json(definition)})
