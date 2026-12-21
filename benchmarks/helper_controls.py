"""M5 helper cancellation/speech controls; shared sessions are a later phase."""

import asyncio
import base64
from contextlib import AsyncExitStack
import io
import json
import time
import wave

from mcp import ClientSession
from mcp.client.stdio import stdio_client

import local_gemma as gemma
from benchmarks.helper_smoke import parameters, unpack
from benchmarks.inference_runtime import footprint


def slots():
    with gemma._request('/slots',timeout=2) as response: return json.load(response)


async def wait_slot(active: bool, timeout=15):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        rows=await asyncio.to_thread(slots)
        if any(row['is_processing'] for row in rows)==active: return rows
        await asyncio.sleep(.02)
    raise TimeoutError('Native slot state was not observed')


async def session(stack,config):
    read,write=await stack.enter_async_context(stdio_client(parameters(config)))
    client=await stack.enter_async_context(ClientSession(read,write))
    await client.initialize()
    return client


async def cancel_active(client,report):
    from mcp import types
    # SDK1.30 task cancellation alone does not emit the MCP notification.
    request_id=client._request_id
    task=asyncio.create_task(client.call_tool('review_excerpt',{
        'question':'Explain each part of this source carefully, retaining all details.',
        'excerpt':'\n'.join(f'def function_{n}(value): return value +{n}' for n in range(100))}))
    try:
        report['slot_before_stop']=await wait_slot(True)
        began=time.perf_counter()
        await client.send_notification(types.ClientNotification(types.CancelledNotification(
            params=types.CancelledNotificationParams(requestId=request_id,reason='Synthetic Stop control'))))
        report['cancel_notification_sent']=True
        task.cancel()
        try:await task
        except asyncio.CancelledError:pass
        report['client_stop_ms']=(time.perf_counter()-began)*1000
        report['slot_after_stop']=await wait_slot(False)
        report['native_idle_after_stop_ms']=(time.perf_counter()-began)*1000
    finally:
        if not task.done():task.cancel()
    report['stop_recovery']=unpack(await client.call_tool('ask_documents',{
        'question':'For invoicealpha, how many euros did Nora pay?'}))


async def voice_overlap(client,report):
    import os
    from voice.retention import acquire_voice,release_idle,warm_enabled,_POOL
    voice=acquire_voice(voice='af_bella',speed=1.2)
    worker=voice.engine.worker
    report['voice_worker_present']=worker is not None
    report['voice_expected_retention']=warm_enabled()
    try:
        await asyncio.to_thread(voice.speak,'Ready.',True)
        speech=asyncio.create_task(asyncio.to_thread(voice.speak,
            'Nora paid thirteen euros, not thirty. The meeting begins at three thirty.',True))
        report['voice_overlap_answer']=unpack(await client.call_tool('ask_documents',{
            'question':'For invoicealpha, how many euros did Nora pay?'}))
        encoded=await speech
        with wave.open(io.BytesIO(base64.b64decode(encoded,validate=True)),'rb') as wav:
            report['voice_shape']=[wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getnframes()]
        report['voice_memory']=footprint(worker.pid if worker is not None else os.getpid())
        report['voice_memory_scope']='MLX child' if worker is not None else 'ONNX in client process'
    finally:
        voice.close()
        report['voice_retained_after_reply']=_POOL.idle is voice.engine
        release_idle()
        report['voice_worker_reaped']=worker is None or worker.poll() is not None
        report['voice_handles_closed']=(voice.engine.engine is None if worker is None else
            all(s.closed for s in (worker.stdin,worker.stdout,voice.engine.worker_log)))


async def trial(config,report):
    async with AsyncExitStack() as stack:
        client=await session(stack,config)
        await cancel_active(client,report)
        await voice_overlap(client,report)
        report['gates']={
            'native_stop_idle':not any(r['is_processing'] for r in report['slot_after_stop']),
            'native_stop_within5s':report['native_idle_after_stop_ms']<=5000,
            'recovery_amount':'13' in report['stop_recovery']['answer'],
            'voice_answer':'13' in report['voice_overlap_answer']['answer'],
            'valid_voice':report['voice_shape'][:3]==[1,2,24000] and report['voice_shape'][3]>0,
            'voice_cleanup':report['voice_worker_reaped'] and report['voice_handles_closed'],
            'retention_policy':report['voice_retained_after_reply']==report['voice_expected_retention']}
