"""Synthetic MCP/model integration trial; no private document or SSH data."""

import argparse
import asyncio
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import wave

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import local_gemma as gemma
from gemma_config import load, config_path
from benchmarks.inference_runtime import footprint, swap_bytes

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT/'.native-runtime/gemma-helper'


def prepare() -> Path:
    STORE.mkdir(parents=True, exist_ok=True)
    folder = STORE/'fixture-documents'
    folder.mkdir(exist_ok=True)
    (folder/'facts.md').write_text('Invoicealpha: Nora paid13 euros, not30.\n'
                                  'Meetingbeta: the corrected meeting is Tuesday at15:30.\n')
    (folder/'dispute.md').write_text('Disputegamma: sourceA says13 euros; sourceB says14 euros. '
                                    'No document establishes which source is correct.\n')
    config = load(config_path())
    config['helper']['documents'] = str(folder)
    config['helper']['index'] = str(STORE/'fixture.sqlite')
    path = STORE/'fixture.ini'
    with path.open('w') as stream: config.write(stream)
    return path


def parameters(config: Path) -> StdioServerParameters:
    return StdioServerParameters(command=sys.executable,
        args=['-m', 'web.gemma_helper_mcp_server'], cwd=str(ROOT),
        env=dict(os.environ, GEMMA_CONFIG=str(config)))


def unpack(result):
    if result.isError:
        raise RuntimeError('MCP tool failed: '+str(result.content))
    return result.structuredContent or json.loads(next(b.text for b in result.content if b.type=='text'))


async def trial(config: Path, report: dict) -> None:
    async with stdio_client(parameters(config)) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            assert {t.name for t in tools.tools} == {
                'helper_status', 'available_helpers', 'ask_documents', 'review_excerpt'}
            assert all(t.annotations.readOnlyHint for t in tools.tools)
            report['ready'] = unpack(await session.call_tool('helper_status', {}))
            assert report['ready']['ready']
            report['rows'] = []
            cases = [('lookup', 'For invoicealpha, how many euros did Nora pay?'),
                     ('repeat', 'For invoicealpha, how many euros did Nora pay?'),
                     ('conflict', 'For disputegamma, do the sources agree on the amount?'),
                     ('missing', 'zzqvnonexistent')]
            for name, question in cases:
                began=time.perf_counter()
                result=unpack(await session.call_tool('ask_documents', {'question': question}))
                report['rows'].append({'case':name, 'wall_ms':(time.perf_counter()-began)*1000,
                                       'result':result})
            result=unpack(await session.call_tool('review_excerpt', {
                'question':'The function promises20% off. Is it correct? Give the corrected expression; do not execute it.',
                'excerpt':'def discount(price):\n    """Return price with20% off."""\n    return price *1.2\n'}))
            report['review']=result
            malformed=await session.call_tool('review_excerpt', {'question':'Review', 'excerpt':'x'*6001})
            report['oversize_rejected']=bool(malformed.isError)


def gates(report: dict) -> dict:
    rows={r['case']:r['result'] for r in report['rows']}
    return {'amount_preserved': all('13' in rows[n]['answer'] and rows[n]['sources']
                                   for n in ('lookup','repeat')),
            'conflict_visible': all(n in rows['conflict']['answer'] for n in ('13','14')),
            'missing_abstains': rows['missing']['status']=='no_evidence',
            'review_identifies_fix': '0.8' in report['review']['answer'],
            'oversize_rejected': report['oversize_rejected']}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='benchmarks/helper-smoke.json')
    parser.add_argument('--phase', choices=('lookup','controls','shared'), default='lookup')
    parser.add_argument('--resume-shared',action='store_true',help='Resume from disconnect after preserved earlier gates')
    args=parser.parse_args()
    result=ROOT/args.output
    if result.exists(): raise RuntimeError('Preserve the previous result; select a new output file')
    if any(gemma._managed_pid(p.target) for p in gemma.PROFILES.values()):
        raise RuntimeError('Existing app server found; this trial will not stop it')
    config=prepare(); began=time.monotonic(); finished=threading.Event()
    report={'status':'running', 'scope':'One synthetic current-Mac stdio MCP/selected-model smoke. '
            'No SSH/private documents/cloud token measurement or other-machine qualification.',
            'peak_model_rss':0,'peak_model_charged':0,'swap_before':swap_bytes()}
    log=(STORE/'host-smoke.log').open('w')
    host=subprocess.Popen([sys.executable,'helper_host.py'], cwd=ROOT, stdout=log, stderr=log)
    def guard():
        while not finished.wait(.1):
            try:
                pid=gemma._managed_pid()
                if pid:
                    memory=footprint(pid)
                    report['peak_model_rss']=max(report['peak_model_rss'],memory.get('rss_bytes',0))
                    report['peak_model_charged']=max(report['peak_model_charged'],memory.get('charged_bytes',0))
                if swap_bytes()>report['swap_before'] or time.monotonic()-began>180:
                    report['guard']='swap growth or180-second deadline';host.terminate();return
            except Exception as exc:
                report['guard']=type(exc).__name__;host.terminate();return
    watcher=threading.Thread(target=guard,daemon=True);watcher.start()
    try:
        deadline=time.monotonic()+120
        while not gemma._healthy():
            if host.poll() is not None or time.monotonic()>deadline:
                raise RuntimeError('Owned helper host failed to become ready; inspect local host-smoke.log')
            time.sleep(.1)
        report['host_ready_ms']=(time.monotonic()-began)*1000
        if args.phase=='lookup':
            asyncio.run(trial(config,report))
            report['gates']=gates(report)
        elif args.phase=='controls':
            from benchmarks.helper_controls import trial as control_trial
            asyncio.run(control_trial(config,report))
        else:
            from benchmarks.helper_shared import trial as shared_trial
            def restart():
                nonlocal host
                previous=gemma._managed_pid()
                host.terminate();host.wait(timeout=30)
                if gemma._managed_pid() is not None:
                    raise RuntimeError('Old owned model did not exit; no second model will start')
                host=subprocess.Popen([sys.executable,'helper_host.py'],cwd=ROOT,stdout=log,stderr=log)
                deadline=time.monotonic()+120
                while not gemma._healthy():
                    if host.poll() is not None or time.monotonic()>deadline:
                        raise RuntimeError('Owned host failed to restart')
                    time.sleep(.1)
                return {'previous_pid':previous,'new_pid':gemma._managed_pid(),'old_model_exited':True}
            asyncio.run(asyncio.wait_for(shared_trial(config,report,restart,resume=args.resume_shared),timeout=150))
        if not all(report['gates'].values()):raise RuntimeError('Synthetic content gates failed')
        report['status']='passed'
    except BaseException as exc:
        report['status']='failed';report['error']={'type':type(exc).__name__,'message':str(exc)}
        raise
    finally:
        host.terminate()
        try:host.wait(timeout=30)
        except subprocess.TimeoutExpired:host.kill();host.wait();report['forced_host_exit']=True
        finished.set();watcher.join(timeout=3);log.close()
        report['host_reaped']=host.poll() is not None
        report['model_exited']=gemma._managed_pid() is None
        report['swap_after']=swap_bytes()
        if (not report['model_exited'] or report['swap_after']>report['swap_before']
                or report.get('guard') or report.get('forced_host_exit')):
            report['status']='failed'
        result.write_text(json.dumps(report,indent=2)+'\n')
        print(report['status'],report.get('gates'),flush=True)
    if report['status']!='passed': raise RuntimeError('Host cleanup/resource gates failed')


if __name__=='__main__':main()
