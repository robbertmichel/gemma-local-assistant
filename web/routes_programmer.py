"""Authenticated HTTP bridge to the existing explicit programmer-job helper."""

import asyncio
from functools import lru_cache

from flask import Blueprint, jsonify, request

from web.tool_checks import validate_call

programmer_api = Blueprint('programmer_api', __name__)
MAX_BODY = 65536


@lru_cache(maxsize=1)
def schemas():
    from web.gemma_helper_mcp_server import mcp
    tools = asyncio.run(mcp.list_tools())
    tool = next(tool for tool in tools if tool.name == 'programming_job')
    return {'programming_job': tool.inputSchema}


def dispatch(raw):
    arguments, error = validate_call('programming_job', raw, schemas())
    if error:
        raise ValueError('Invalid programmer arguments')
    from web.gemma_helper_mcp_server import programming_job
    return asyncio.run(programming_job(**arguments))


@programmer_api.post('/api/programmer/jobs')
def job_request():
    # The app's normal owner/session/CSRF/origin checks run before this handler.
    if not request.is_json:
        return jsonify(error='Use application/json for programming requests.'), 415
    if request.content_length is not None and request.content_length > MAX_BODY:
        return jsonify(error='Programming request is too large.'), 413
    raw = request.stream.read(MAX_BODY+1)
    if len(raw) > MAX_BODY:
        return jsonify(error='Programming request is too large.'), 413
    try:
        return jsonify(dispatch(raw.decode('utf-8')))
    except (UnicodeError, ValueError):
        return jsonify(error='Invalid or unsupported programming request. Check the selected computer and job arguments.'), 400
    except (RuntimeError, OSError, TimeoutError):
        # A lost submission reply is ambiguous; never replay it or select another host.
        return jsonify(error='Selected computer unavailable or request failed. Inspect its jobs before retrying a submission.'), 503
