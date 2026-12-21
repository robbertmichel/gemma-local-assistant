"""Physical SSH client qualification; host restart requires an explicit flag."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import shlex
import select
import subprocess
import time
from unittest.mock import patch
from contextlib import contextmanager
from functools import partial

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from configure_helper import connection,stdio_environment
from helper_peers import selected_peer
from benchmarks import helper_controls,helper_shared
from benchmarks.helper_smoke import prepare
from benchmarks.inference_runtime import footprint,swap_bytes


class Remote:
    def __init__(self,row):
        self.root=row['project']
        self.settings=connection(row['address'],self.root)

    def python(self,source,timeout=15):
        command='cd '+shlex.quote(self.root)+' && '+shlex.quote(self.root+'/.venv-app/bin/python')+' -'
        result=subprocess.run([self.settings['command'],*self.settings['args'][:-1],command],
                              input=source,capture_output=True,text=True,timeout=timeout)
        if result.returncode:raise RuntimeError('Remote diagnostic failed; inspect private settings')
        return json.loads(result.stdout)

    def state(self):
        return self.python("import json,local_gemma as g\nwith g._request('/slots',timeout=2) as r: slots=json.load(r)\nprint(json.dumps({'pid':g._managed_pid(),'slots':slots}))")

    async def busy(self,active,timeout=15):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            rows=(await asyncio.to_thread(self.state))['slots']
            if any(row['is_processing'] for row in rows)==active:return rows
            await asyncio.sleep(.05)
        raise TimeoutError('Remote native slot state not observed')

    async def session(self,stack,config):
        name='fixture-timeout.ini' if config.name.endswith('timeout.ini') else 'fixture.ini'
        args=list(self.settings['args'])
        # Test-only corpus/config on the destination; no production INI changes.
        args[-1]='cd '+shlex.quote(self.root)+' && exec env '+shlex.quote(
            'GEMMA_CONFIG='+self.root+'/.native-runtime/gemma-helper/'+name)+' '+shlex.quote(
            self.root+'/.venv-app/bin/python')+' -m web.gemma_helper_mcp_server'
        read,write=await stack.enter_async_context(stdio_client(StdioServerParameters(
            command=self.settings['command'],args=args,env=stdio_environment())))
        client=await stack.enter_async_context(ClientSession(read,write))
        await client.initialize()
        return client

    @contextmanager
    def locked(self):
        source="import sys,local_gemma as g\nwith g.exclusive_model_runtime():\n print('locked',flush=True)\n sys.stdin.read(1)"
        command='cd '+shlex.quote(self.root)+' && '+shlex.quote(self.root+'/.venv-app/bin/python')+' -c '+shlex.quote(source)
        process=subprocess.Popen([self.settings['command'],*self.settings['args'][:-1],command],
                                 stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
        try:
            if not select.select([process.stdout],[],[],15)[0]:
                raise TimeoutError('Remote test lock readiness timed out')
            if process.stdout.readline().strip()!='locked':raise RuntimeError('Remote test lock not acquired')
            yield
        finally:
            if process.poll() is None:
                try:process.stdin.write('x');process.stdin.flush()
                except BrokenPipeError:pass
            process.stdin.close();process.stdout.close()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.terminate();process.wait(timeout=5)

    def restart(self):
        return self.python('''import json,subprocess,time
from pathlib import Path
import local_gemma as g
from benchmarks.inference_runtime import swap_bytes
before=swap_bytes()
with g.exclusive_model_runtime():
 old=g._managed_pid();g.stop_server()
 if g._managed_pid() is not None:raise RuntimeError('Old model still alive')
store=Path('.native-runtime/gemma-helper');log=(store/'physical-host-restart.log').open('a')
host=subprocess.Popen(['.venv-app/bin/python','helper_host.py'],stdout=log,stderr=log,start_new_session=True)
deadline=time.monotonic()+60
while not g._healthy():
 if host.poll() is not None or time.monotonic()>deadline or swap_bytes()>before+256*1024**2:
  host.terminate();raise RuntimeError('Guarded model restart failed')
 time.sleep(.1)
print(json.dumps({'previous_pid':old,'new_pid':g._managed_pid(),'old_model_exited':True,'model':g.TARGET.name,'swap_before':before,'swap_after':swap_bytes()}))
''',timeout=80)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--peer',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--restart-host',action='store_true',required=True,
                        help='Required explicit permission to restart selected peer text runtime during this full suite')
    args=parser.parse_args()
    output=Path(args.output)
    if output.exists():raise RuntimeError('Preserve previous results; choose a fresh output')
    row=selected_peer(args.peer);remote=Remote(row);config=prepare()
    remote.python("import configparser,json\nfrom benchmarks.helper_smoke import prepare\np=prepare();c=configparser.ConfigParser(interpolation=None);c.read(p);c['helper']['timeout_seconds']='5'\nwith p.with_name('fixture-timeout.ini').open('w') as f:c.write(f)\nprint(json.dumps({'fixture_ready':True}))")
    import helper_check
    checker=partial(helper_check.exercise,host=row['address'],remote_root=row['project'])
    report={'status':'running','swap_before':swap_bytes()};began=time.monotonic()
    try:
        with patch.object(helper_shared,'session',remote.session), \
             patch.object(helper_shared,'wait_slot',remote.busy), \
             patch.object(helper_check,'exercise',checker), \
             patch.object(helper_shared.gemma,'exclusive_model_runtime',remote.locked), \
             patch.object(helper_shared.gemma,'_managed_pid',side_effect=lambda:remote.state()['pid']):
            asyncio.run(asyncio.wait_for(helper_shared.trial(config,report,
                remote.restart if args.restart_host else None),180))
        report['status']='passed' if all(report['gates'].values()) and args.restart_host else 'partial'
    except BaseException as exc:
        report['status']='failed';report['error_type']=type(exc).__name__
        report['error']=str(exc)[:1000]
    finally:
        report['scope']='Physical client to registered SSH host; synthetic isolated corpus, selected host model'
        report['elapsed_seconds']=time.monotonic()-began
        report['client_memory']=footprint(os.getpid());report['swap_after']=swap_bytes()
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report.get(k) for k in ('status','elapsed_seconds','gates','error_type')}))
    return 0 if report['status']=='passed' else 1


if __name__=='__main__':raise SystemExit(main())
