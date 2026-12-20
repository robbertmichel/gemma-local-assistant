"""Two independent local MCP clients sharing one model; not remote acceptance."""

import asyncio
from contextlib import AsyncExitStack
import time

from mcp import types

import local_gemma as gemma
from benchmarks.helper_controls import session,wait_slot,voice_overlap
from benchmarks.helper_smoke import unpack

AMOUNT={'question':'For invoicealpha, how many euros did Nora pay?'}
LARGE={'question':'How many euros did Nora pay? Give the amount only.',
       'excerpt':'\n'.join(f'# Context entry{n}: a synthetic ordinary note.' for n in range(100))+
                 '\nNora paid13 euros, not30.'}


async def stop(client,request_id,task):
    await client.send_notification(types.ClientNotification(types.CancelledNotification(
        params=types.CancelledNotificationParams(requestId=request_id,reason='Synthetic shared-client Stop'))))
    task.cancel()
    try:await task
    except asyncio.CancelledError:pass


async def trial(config,report,restart,*,resume=False):
    report['scope']='Two independent loopback stdio MCP sessions sharing one selected host. '
    report['scope']+='No physical remote client/SSH acceptance or cloud quota measurement.'
    report['gates']={}
    pending=[]
    async with AsyncExitStack() as stack:
        first=await session(stack,config)
        async with AsyncExitStack() as other:
            second=await session(other,config)
            original_pid=gemma._managed_pid()
            if resume:
                report['prior_gate_evidence']='benchmarks/helper-shared.json; earlier four gates passed before harness wait failure'
            else:
                active=asyncio.create_task(first.call_tool('review_excerpt',LARGE));pending.append(active)
                await wait_slot(True)
                request_id=second._request_id
                queued=asyncio.create_task(second.call_tool('ask_documents',AMOUNT));pending.append(queued)
                await asyncio.sleep(.1)
                await stop(second,request_id,queued)
                report['queued_cancel_survivor']=unpack(await active)
                report['gates']['queued_stop_isolated']='13' in report['queued_cancel_survivor']['answer']
                report['gates']['same_model_after_queued_stop']=gemma._managed_pid()==original_pid

                request_id=first._request_id
                active=asyncio.create_task(first.call_tool('review_excerpt',dict(LARGE,
                    question='Explain each source entry carefully, retaining the details.')));pending.append(active)
                await wait_slot(True)
                survivor=asyncio.create_task(second.call_tool('ask_documents',AMOUNT));pending.append(survivor)
                await asyncio.sleep(.1)
                began=time.perf_counter();await stop(first,request_id,active)
                report['active_cancel_survivor']=unpack(await survivor)
                report['survivor_after_stop_ms']=(time.perf_counter()-began)*1000
                report['gates']['active_stop_isolated']='13' in report['active_cancel_survivor']['answer']

                pair=await asyncio.gather(first.call_tool('ask_documents',AMOUNT),
                    second.call_tool('ask_documents',{'question':'For meetingbeta, what day and time is the corrected meeting?'}))
                report['overlapping_answers']=[unpack(result) for result in pair]
                report['gates']['overlap_answers_distinct']=(
                    '13' in report['overlapping_answers'][0]['answer'] and
                    'Tuesday' in report['overlapping_answers'][1]['answer'] and
                    '15:30' in report['overlapping_answers'][1]['answer'])

            # Disconnect the queued client, while the other client owns inference.
            active=asyncio.create_task(first.call_tool('review_excerpt',LARGE));pending.append(active)
            await wait_slot(True)
            queued=asyncio.create_task(second.call_tool('ask_documents',AMOUNT));pending.append(queued)
            await asyncio.sleep(.1)
            await other.aclose()
            queued.cancel()
            await asyncio.gather(queued,return_exceptions=True)
            report['disconnected_caller_cancelled']=True
            report['disconnect_survivor']=unpack(await active)
            report['gates']['disconnect_isolated']='13' in report['disconnect_survivor']['answer']
            report['gates']['same_model_after_disconnect']=gemma._managed_pid()==original_pid

        reconnected=await session(stack,config)
        report['reconnected_answer']=unpack(await reconnected.call_tool('ask_documents',AMOUNT))
        report['gates']['client_reconnect']='13' in report['reconnected_answer']['answer']

        import configparser
        settings=configparser.ConfigParser(interpolation=None);settings.read(config)
        settings['helper']['timeout_seconds']='5'
        timeout_config=config.with_name('fixture-timeout.ini')
        with timeout_config.open('w') as stream:settings.write(stream)
        timed=await session(stack,timeout_config)
        with gemma.exclusive_model_runtime():
            began=time.perf_counter()
            response=await timed.call_tool('ask_documents',AMOUNT)
            report['queued_timeout_ms']=(time.perf_counter()-began)*1000
            report['gates']['queued_timeout']=bool(response.isError) and 4500<=report['queued_timeout_ms']<=8000
        recovery=unpack(await first.call_tool('ask_documents',AMOUNT))
        report['gates']['timeout_releases_lock']='13' in recovery['answer']

        await voice_overlap(first,report)
        report['gates']['voice_cleanup']=report['voice_worker_reaped'] and report['voice_handles_closed']
        report['gates']['voice_valid']=report['voice_shape'][:3]==[1,2,24000] and report['voice_shape'][3]>0

        report['host_restart']=await asyncio.to_thread(restart)
        report['after_restart']=unpack(await first.call_tool('ask_documents',AMOUNT))
        report['gates']['host_restart_reconnect']='13' in report['after_restart']['answer']
        from helper_check import exercise
        report['rollout_checker']=await exercise()
        report['gates']['rollout_checker']=report['rollout_checker']['arithmetic_preserved']
    for task in pending:
        if not task.done():task.cancel()
    await asyncio.gather(*pending,return_exceptions=True)
