"""Explicit advisory delegation; only programmer jobs may load an on-demand worker."""

import json

import anyio
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client

from configure_helper import connection, stdio_environment
from gemma_config import setting
from helper_config import directory


def selected_peer(identifier: str) -> dict:
    own = setting('helper', 'client_id')
    own_address = setting('helper', 'client_address')
    rows = [row for row in directory() if row['id'] == identifier
            and row['id'] != own and row['address'] != own_address]
    if len(rows) != 1 or not rows[0].get('project'):
        raise ValueError('Select a registered peer with a checkout; use local for this computer')
    return rows[0]


def unpack(result) -> dict:
    if result.isError:
        raise RuntimeError('Selected peer declined the request; no fallback was attempted')
    value = result.structuredContent
    if value is None:
        value = json.loads(next(block.text for block in result.content if block.type == 'text'))
    if not isinstance(value, dict) or len(json.dumps(value)) > 65536:
        raise RuntimeError('Invalid or oversized peer response')
    return value


async def request(session, name: str, arguments: dict, timeout: int) -> dict:
    # Each call has its own session, so this SDK request ID cannot race another call.
    identifier = session._request_id
    try:
        with anyio.fail_after(timeout):
            return unpack(await session.call_tool(name, arguments))
    except BaseException:
        # Cancelling an SDK waiter alone does not deliver MCP cancellation.
        with anyio.CancelScope(shield=True):
            with anyio.move_on_after(1):
                try:
                    await session.send_notification(types.ClientNotification(types.CancelledNotification(
                        params=types.CancelledNotificationParams(
                            requestId=identifier, reason='Peer caller stopped or timed out'))))
                    # Keep the reader alive until the peer processes the notification.
                    await session.send_ping()
                except Exception:
                    pass
        raise


async def delegate(identifier: str, name: str, arguments: dict) -> dict:
    if name not in {'ask_documents', 'review_excerpt', 'programming_job'}:
        raise ValueError('Only document, excerpt and explicit programmer jobs may be delegated')
    row = selected_peer(identifier)
    settings = connection(row['address'], row['project'])
    timeout = int(setting('helper', 'timeout_seconds'))
    if not 5 <= timeout <= 180:
        raise ValueError('helper.timeout_seconds must be5–180')
    failure = None
    try:
        async with stdio_client(StdioServerParameters(
                command=settings['command'], args=settings['args'],
                cwd=settings.get('cwd'), env=stdio_environment())) as (read, write):
            async with ClientSession(read, write) as session:
                try:
                    with anyio.fail_after(15):
                        await session.initialize()
                    status = await request(session, 'helper_status', {}, 10)
                    if name != 'programming_job' and not status.get('ready'):
                        raise RuntimeError('Selected peer model is inactive; start its local helper host')
                    # Omit peer_id: destination always runs its own local model.
                    result = await request(session, name, arguments, timeout)
                    actual_model = result.get('model', status['model'])
                    if not isinstance(actual_model, str) or not actual_model.strip() or len(actual_model)>200:
                        raise RuntimeError('Invalid peer model identity')
                    answer = {'peer_id': identifier, 'model': actual_model, 'result': result}
                except BaseException as exc:
                    # Close SDK task groups normally before re-raising cancellation.
                    failure = exc
    except Exception:
        if failure is not None and not isinstance(failure, Exception):
            raise failure
        raise RuntimeError('Selected peer unavailable or request failed; no model fallback attempted') from None
    if failure is not None:
        if not isinstance(failure, Exception):
            raise failure
        raise RuntimeError('Selected peer unavailable or request failed; no model fallback attempted') from None
    return answer
