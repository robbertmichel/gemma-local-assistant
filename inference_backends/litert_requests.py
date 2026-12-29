"""Validate loopback requests before any vendor conversation is created."""

import json
import math

DEFAULT_OUTPUT_TOKENS = 12288


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate request key')
        result[key] = value
    return result


def decode(body):
    def reject_constant(value):
        raise ValueError('Non-finite request value')
    def finite_float(value):
        result = float(value)
        if not math.isfinite(result):
            raise ValueError('Non-finite request value')
        return result
    value = json.loads(body, object_pairs_hook=unique_object, parse_constant=reject_constant,
                       parse_float=finite_float)
    if type(value) is not dict:
        raise ValueError('Expected request object')
    return value


def chat(payload):
    allowed = {'messages', 'model', 'stream', 'max_tokens', 'temperature', 'tools',
               'top_k', 'top_p', 'seed', 'min_p', 'repeat_penalty', 'cache_prompt',
               'chat_template_kwargs', 'response_format'}
    if set(payload)-allowed:
        raise ValueError('Unknown chat request field')
    messages = payload.get('messages')
    if type(messages) is not list or not 1 <= len(messages) <= 128:
        raise ValueError('Messages required')
    for message in messages:
        if (type(message) is not dict or message.get('role') not in ('system','user','assistant','tool')
                or type(message.get('content', '')) not in (str, list)):
            raise ValueError('Invalid message')
        if type(message.get('content')) is list:
            for part in message['content']:
                if type(part) is not dict or part.get('type') not in ('text','image_url','image'):
                    raise ValueError('Unsupported content part')
                if part['type'] == 'text' and type(part.get('text')) is not str:
                    raise ValueError('Text content required')
    from inference_backends.litert_protocol import wire_messages
    try:
        wire_messages(messages)
    except (ValueError,TypeError,KeyError,AttributeError) as error:
        raise ValueError('Invalid message or tool-result identity') from error
    maximum = payload.get('max_tokens', DEFAULT_OUTPUT_TOKENS)
    if type(maximum) is not int or not 1 <= maximum <= 12288:
        raise ValueError('Invalid output budget')
    if type(payload.get('stream', False)) is not bool:
        raise ValueError('Invalid streaming flag')
    temperature = payload.get('temperature', 1)
    if type(temperature) not in (int,float) or not math.isfinite(temperature) or not 0 <= temperature <= 2:
        raise ValueError('Invalid temperature')
    thinking = payload.get('chat_template_kwargs', {'enable_thinking':False})
    if (type(thinking) is not dict or set(thinking) != {'enable_thinking'}
            or type(thinking['enable_thinking']) is not bool):
        raise ValueError('Invalid thinking settings')
    tools = payload.get('tools', [])
    if type(tools) is not list or len(tools) > 40:
        raise ValueError('Invalid tool batch')
    names = set()
    for tool in tools:
        function = tool.get('function') if type(tool) is dict else None
        name = function.get('name') if type(function) is dict else None
        if type(name) is not str or not 0 < len(name) <= 128 or name in names:
            raise ValueError('Invalid or duplicate tool name')
        names.add(name)
    if 'response_format' in payload:
        from inference_backends.litert_constraints import schema
        schema(payload['response_format'])
        if tools or thinking['enable_thinking']:
            raise ValueError('Structured replies require tools absent and thinking off')
    # Sampler controls outside these qualified settings are never silently ignored.
    for key, expected in {'top_k':64,'top_p':.95,'seed':42,'min_p':0,'repeat_penalty':1}.items():
        if key in payload and (type(payload[key]) not in (int,float) or payload[key] != expected):
            raise ValueError('Unsupported sampler setting: '+key)
    if 'cache_prompt' in payload and type(payload['cache_prompt']) is not bool:
        raise ValueError('Invalid cache flag')
    return payload
