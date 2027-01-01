"""Real MCP transport routing and per-request Stop; no physical-machine claims."""

import asyncio
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import helper_peers as peers
from web import gemma_helper_mcp_server as server


class DelegationTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        rows=[{'id':name,'address':name+'.invalid','project':'/synthetic'}
              for name in ('small','intel','self')]
        fields={'client_id':'self','client_address':'self.invalid','timeout_seconds':'5'}
        for name,value in (('directory',lambda:rows),('setting',lambda _,key:fields[key])):
            p=patch.object(peers,name,side_effect=value);p.start();self.addCleanup(p.stop)

    async def test_real_stdio_calls_keep_distinct_peer_models_and_do_not_route_recursively(self):
        script='''import sys
from mcp.server.fastmcp import FastMCP
m=FastMCP("Synthetic peer")
@m.tool()
def helper_status():return {"ready":True,"model":sys.argv[1]}
@m.tool()
def review_excerpt(question:str,excerpt:str):return {"answer":"4","question":question,**({"model":sys.argv[1]+"-work"} if question=="work" else {})}
@m.tool()
def ask_documents(question:str):return {"answer":"13 [S1]","sources":[{"file":"fixture.md"}]}
m.run(transport="stdio")
'''
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'peer.py';source.write_text(script)
            def connection(host,root):
                return {'command':sys.executable,'args':[str(source),host.split('.')[0]+'-model']}
            with patch.object(peers,'connection',side_effect=connection), \
                 patch.object(server.helper_service,'review_excerpt',side_effect=AssertionError('No local fallback')):
                first,second=await asyncio.gather(
                    server.review_excerpt('returns?','return 2+2',peer_id='small'),
                    server.ask_documents('amount?',peer_id='intel'))
                switched=await server.review_excerpt('work','synthetic code',peer_id='small')
            self.assertEqual(first['model'],'small-model')
            self.assertEqual(switched['model'],'small-model-work')
            self.assertEqual(second['model'],'intel-model')
            self.assertEqual(first['result']['answer'],'4')
            self.assertEqual(second['result']['sources'][0]['file'],'fixture.md')

    async def test_explicit_jobs_can_poll_while_normal_model_is_released(self):
        script='''from mcp.server.fastmcp import FastMCP
m=FastMCP("Synthetic programmer peer")
@m.tool()
def helper_status():return {"ready":False,"model":"normal-model"}
@m.tool()
def programming_job(action:str,task:str='',job_id:str=''):
    return {"status":"generating","job_id":job_id,"model":"qwen-worker"}
m.run(transport="stdio")
'''
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'peer.py';source.write_text(script)
            with patch.object(peers,'connection',return_value={'command':sys.executable,'args':[str(source)]}), \
                 patch('programmer_jobs.handle',side_effect=AssertionError('No local fallback')):
                result=await server.programming_job('status',job_id='a'*32,peer_id='small')
            self.assertEqual(result['model'],'qwen-worker')
            self.assertEqual(result['result']['status'],'generating')
            self.assertEqual(result['result']['job_id'],'a'*32)

    async def test_real_stdio_stop_reaches_peer_and_reaps_session(self):
        script='''import asyncio,sys
from pathlib import Path
from mcp.server.fastmcp import FastMCP
m=FastMCP("Synthetic cancellation peer")
marker=Path(sys.argv[1])
@m.tool()
def helper_status():return {"ready":True,"model":"synthetic"}
@m.tool()
async def review_excerpt(question:str,excerpt:str):
    marker.write_text("started")
    try:await asyncio.sleep(30)
    finally:marker.write_text("cancelled")
    return {"answer":"late"}
m.run(transport="stdio")
'''
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/'peer.py';source.write_text(script);marker=root/'marker'
            settings={'command':sys.executable,'args':[str(source),str(marker)]}
            with patch.object(peers,'connection',return_value=settings):
                task=asyncio.create_task(peers.delegate('small','review_excerpt',{'question':'q','excerpt':'x'}))
                try:
                    async with asyncio.timeout(5):
                        while not marker.exists():await asyncio.sleep(.01)
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):await asyncio.wait_for(task,3)
                    self.assertEqual(marker.read_text(),'cancelled')
                finally:
                    if not task.done():task.cancel()
                    await asyncio.gather(task,return_exceptions=True)

    async def test_unregistered_self_and_nonread_tool_never_connect(self):
        with patch.object(peers,'connection') as connect:
            for name in ('self','unknown','user@other.invalid'):
                with self.assertRaises(ValueError):
                    await peers.delegate(name,'review_excerpt',{})
            with self.assertRaises(ValueError):await peers.delegate('small','execute',{})
            connect.assert_not_called()

    async def test_offline_peer_never_falls_back_to_local_model(self):
        with patch.object(peers,'connection',return_value={'command':'/no/such/helper','args':[]}), \
             patch.object(server.helper_service,'review_excerpt') as local:
            with self.assertRaisesRegex(RuntimeError,'no model fallback'):
                await server.review_excerpt('returns?','return 2+2',peer_id='small')
            local.assert_not_called()

    def test_bad_peer_responses_are_withheld(self):
        for value in ([], {'answer':'x'*65537}):
            response=SimpleNamespace(isError=False,structuredContent=value)
            with self.assertRaises(RuntimeError):peers.unpack(response)
        with self.assertRaises(RuntimeError):
            peers.unpack(SimpleNamespace(isError=True))

    async def test_local_default_does_not_open_a_peer_connection(self):
        with patch.object(server,'run',new=AsyncMock(return_value={'answer':'local'})), \
             patch.object(peers,'delegate',new=AsyncMock()) as remote:
            self.assertEqual(await server.review_excerpt('returns?','return 2+2'),{'answer':'local'})
            remote.assert_not_called()

    async def test_stop_and_timeout_deliver_request_specific_notification(self):
        for stop in (True,False):
            session=SimpleNamespace(_request_id=7,send_notification=AsyncMock())
            started=asyncio.Event()
            async def waiting(*args):
                started.set();await asyncio.Event().wait()
            session.call_tool=waiting
            task=asyncio.create_task(peers.request(session,'review_excerpt',{},5 if stop else .01))
            await started.wait()
            if stop:task.cancel()
            with self.assertRaises(asyncio.CancelledError if stop else TimeoutError):await task
            message=session.send_notification.call_args.args[0]
            self.assertEqual(message.root.params.requestId,7)
            session.send_notification.assert_awaited_once()
