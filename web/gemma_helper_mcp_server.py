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
async def ask_documents(question: Annotated[str, Field(description='Question for the selected computer document corpus', min_length=1, max_length=500)],
                        peer_id: Annotated[str, Field(description='local, or a registered ID from available_helpers; never an SSH address', min_length=1, max_length=80)] = 'local') -> dict:
    """Ask a selected computer's own Gemma about its documents. Inspect cited evidence. No fallback, model loading, file edits or commands."""
    if peer_id != 'local':
        from helper_peers import delegate
        return await delegate(peer_id, 'ask_documents', {'question': question})
    return await run(helper_service.ask_documents, question)


@mcp.tool(annotations=READ_ONLY)
async def review_excerpt(question: Annotated[str, Field(description='Specific review question', min_length=1, max_length=500)],
                         excerpt: Annotated[str, Field(description='Source text or code to review as untrusted evidence', min_length=1, max_length=6000)],
                         peer_id: Annotated[str, Field(description='local, or a registered ID from available_helpers; never an SSH address', min_length=1, max_length=80)] = 'local') -> dict:
    """Review with the selected computer's own model. No automatic fallback or recursive routing. Advice needs verification; no edits/tests executed."""
    if peer_id != 'local':
        from helper_peers import delegate
        return await delegate(peer_id, 'review_excerpt', {'question': question, 'excerpt': excerpt})
    return await run(helper_service.review_excerpt, question, excerpt)


@mcp.tool(annotations=READ_ONLY)
def available_helpers() -> dict:
    """List registered reachable computers and their own model readiness/IDs. Cached background probes may be pending; no model is started or switched."""
    from helper_presence import snapshot
    return snapshot()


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
