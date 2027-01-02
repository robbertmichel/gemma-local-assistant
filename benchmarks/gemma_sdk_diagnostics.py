"""Isolated LiteRT benchmark diagnostics; production generation is unchanged."""
from contextlib import contextmanager
import json
from pathlib import Path
from unittest.mock import patch

import local_gemma as gemma
from inference_backends.litert_requests import chat
from benchmarks import gemma_thinking
from benchmarks.litert_app_runtime import configured as sdk_scope,ASSET

from benchmarks.gemma_sdk_server import budget_request,stream

MODULE='benchmarks.gemma_sdk_server'
_payload=gemma_thinking.payload


def payload(case,model,effort,tokens):
    value=json.loads(_payload(case,model,effort,tokens))
    del value['stream_options']
    chat(value)
    return json.dumps(value,allow_nan=False).encode()


@contextmanager
def configured(options):
    if (set(options)!={'thinking','context','backend'} or type(options['thinking']) is not bool
            or options['context']!=16384 or type(options['context']) is not int
            or options['backend']!='litert'):
        raise ValueError('Declared 16K SDK thinking pair required')
    with sdk_scope():
        original_command=gemma._server_command;original_managed=gemma._managed_pid
        def command(*,vision=False):
            result=original_command(vision=vision)
            result[result.index('-m')+1]=MODULE
            return result+['--ringbuffers-local-attention']
        def managed(target=None,*,vision=None):
            child=gemma._process
            if (target is None or Path(target)==ASSET) and child is not None and child.poll() is None:
                if type(child.args) is list and MODULE in child.args and str(ASSET) in child.args:
                    try:pid=int(gemma.PID_FILE.read_text().strip())
                    except (OSError,ValueError):return None
                    if pid==child.pid:return pid
            return original_managed(target,vision=vision)
        with patch.multiple(gemma,_server_command=command,_managed_pid=managed), \
             patch.object(gemma_thinking,'payload',payload):yield


