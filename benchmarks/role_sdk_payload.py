"""Translate optional wire fields to the installed SDK's explicit request API."""

import json

from benchmarks.role_probe import payload as common_payload
from inference_backends.litert_requests import chat


def payload(case, model, effort, tokens):
    if effort != 'none':
        raise ValueError('This installed SDK comparison is explicitly thinking off')
    body = json.loads(common_payload(case, model, effort, tokens))
    # SDK usage is emitted without stream_options; its thinking switch is the
    # already-present chat_template_kwargs, not reasoning_effort.
    del body['stream_options']
    del body['reasoning_effort']
    chat(body)
    return json.dumps(body, allow_nan=False).encode()
