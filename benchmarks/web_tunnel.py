"""Read-only login/API boundary check over saved SSH, without owner credentials."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import socket
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request,ProxyHandler,HTTPRedirectHandler,build_opener

from configure_helper import connection
from gemma_config import ROOT,setting
from helper_peers import selected_peer


def command(host,project,port):
    if type(port) is not int or not 1024<=port<=65535:
        raise ValueError('Choose an integer unprivileged local port')
    if not host:raise ValueError('Select a saved SSH host')
    config=connection(host,project)
    return [config['command'],*config['args'][:-2],'-N','-o','ExitOnForwardFailure=yes',
            '-o','ControlMaster=no','-o','ControlPath=none',
            '-o','ForkAfterAuthentication=no','-o','PermitLocalCommand=no',
            '-o','GatewayPorts=no',
            '-L',f'127.0.0.1:{port}:127.0.0.1:8765',host]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def get(port,path,headers=None,*,timeout=3):
    request=Request(f'http://127.0.0.1:{port}'+path,headers=headers or {})
    opener=build_opener(ProxyHandler({}),NoRedirect())
    with opener.open(request,timeout=timeout) as response:
        body=response.read(262145)
        if len(body)>262144:raise ValueError('Oversized forwarded response')
        return response.status,body,response.headers


@contextmanager
def tunnel(host,project):
    with socket.socket() as reserve:
        reserve.bind(('127.0.0.1',0));port=reserve.getsockname()[1]
    process=subprocess.Popen(command(host,project,port),stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    try:
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            if process.poll() is not None:raise RuntimeError('SSH tunnel failed; inspect saved connection/trust/key setup')
            try:
                status,body,_=get(port,'/api/health',timeout=min(3,max(.05,deadline-time.monotonic())))
                value=json.loads(body)
                if status==200 and isinstance(value,dict) and value.get('name')=='Gemma':break
            except (OSError,ValueError):pass
            time.sleep(.2)
        else:raise TimeoutError('Forwarded Gemma did not become ready')
        yield port
    finally:
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
        for _ in range(20):
            with socket.socket() as check:
                if check.connect_ex(('127.0.0.1',port))!=0:break
            time.sleep(.05)
        else:raise RuntimeError('Owned tunnel listener did not close')


def check(host,project,report=None):
    if report is None:report={}
    report.update(status='failed',connections=[],disconnect_reconnect=False,
        scope='Read-only real SSH forwarding; no sign-in, model call, upload or audio qualification.')
    for _ in range(2):
        row={'health':False,'login_form':False,'anonymous_api_denied':False,'foreign_host_denied':False}
        report['connections'].append(row)
        with tunnel(host,project) as port:
            row['health']=True
            status,body,headers=get(port,'/login')
            if (status!=200 or b'name="password"' not in body
                    or headers.get('Cache-Control')!='no-store' or headers.get('X-Frame-Options')!='DENY'):
                raise RuntimeError('Forwarded login boundary failed')
            row['login_form']=True
            for key,path,extra,expected in [('anonymous_api_denied','/api/speech/status',{},401),
                    ('foreign_host_denied','/api/health',{'Host':'foreign.invalid'},400)]:
                try:get(port,path,extra)
                except HTTPError as error:
                    try:
                        if error.code!=expected:raise RuntimeError('Forwarded access boundary failed') from None
                    finally:error.close()
                else:raise RuntimeError('Forwarded access boundary failed')
                row[key]=True
        row['tunnel_closed']=True
    report.update(status='complete',disconnect_reconnect=True)
    return report


def saved_destination(peer=None):
    if peer is not None:
        row=selected_peer(peer)
        return row['address'],row['project']
    host=setting('helper','ssh_host')
    project=setting('helper','ssh_project')
    if not host:raise ValueError('Configure a saved SSH host or select a registered --peer')
    return host,project


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--peer',help='Registered peer ID; otherwise use the saved helper host')
    parser.add_argument('--output',type=Path,required=True,help='Fresh result inside .native-runtime')
    args=parser.parse_args(argv)
    output=args.output.resolve()
    if not output.is_relative_to((ROOT/'.native-runtime').resolve()):
        raise ValueError('Choose a private result inside .native-runtime')
    host,project=saved_destination(args.peer)
    command(host,project,1024)  # Reject bad settings before creating any result or process.
    output.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    report={'status':'failed','scope':__doc__}
    began=time.monotonic()
    # Exclusive creation preserves every earlier result, including a failed attempt.
    with output.open('x') as stream:
        output.chmod(0o600)
        try:
            check(host,project,report)
        except Exception as error:
            report['error_type']=type(error).__name__
        finally:
            report['elapsed_seconds']=round(time.monotonic()-began,3)
            json.dump(report,stream,indent=2);stream.write('\n')
    print(json.dumps({key:report[key] for key in ('status','elapsed_seconds','error_type') if key in report}))
    return 0 if report['status']=='complete' else 1


if __name__=='__main__':raise SystemExit(main())
