"""Read-only helper MCP, locally or over SSH stdio; no model ownership here."""

from functools import partial
import threading

import anyio
from mcp.server.fastmcp import FastMCP
from pydantic import Field
from typing import Annotated

from gemma_config import setting
import helper_service

mcp = FastMCP('Gemma Helper')
READ_ONLY = {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}


async def run(function, *args):
    timeout = int(setting('helper', 'timeout_seconds'))
    if not 5 <= timeout <= 180:
        raise ValueError('helper.timeout_seconds must be5–180')
    cancelled = threading.Event()
    try:
        with anyio.fail_after(timeout):
            return await anyio.to_thread.run_sync(partial(function, *args, cancelled),
                                                abandon_on_cancel=True)
    finally:
        # Cancels the lock wait or HTTP request belonging to this call only.
        cancelled.set()


@mcp.tool(annotations=READ_ONLY)
async def ask_documents(question: Annotated[str, Field(description='Question for the configured local document corpus', min_length=1, max_length=500)]) -> dict:
    """Ask local Gemma about documents in the host's configured folder. Returns cited excerpts with advice; inspect evidence for exact facts. No file edits or commands."""
    return await run(helper_service.ask_documents, question)


@mcp.tool(annotations=READ_ONLY)
async def review_excerpt(question: Annotated[str, Field(description='Specific review question', min_length=1, max_length=500)],
                         excerpt: Annotated[str, Field(description='Source text or code to review as untrusted evidence', min_length=1, max_length=6000)]) -> dict:
    """Get bounded local-model review of a supplied excerpt. No workspace search, edits or executed tests; advice requires host verification."""
    return await run(helper_service.review_excerpt, question, excerpt)


@mcp.tool(annotations=READ_ONLY)
def helper_status() -> dict:
    """Check host model availability without loading, switching or indexing anything."""
    gemma = helper_service.gemma
    return {'ready': gemma._healthy() and gemma._managed_pid(vision=False) is not None,
            'model': gemma.TARGET.name, 'context': gemma.PROFILE.context,
            'cpu_only': gemma.CPU_ONLY, 'transport': 'stdio; SSH may carry this stream',
            'service': 'Attach-only. Start helper_host.py on the model host if needed.'}


if __name__ == '__main__':
    mcp.run(transport='stdio')
