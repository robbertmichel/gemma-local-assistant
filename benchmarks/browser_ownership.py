"""Actual localhost Stagehand/Chrome Stop ownership check; external memory guard required."""
import argparse,json,os,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from browser_agent.process import run_agent
from browser_agent.ownership import browser_environment

def run(mode="stop"):
 import psutil
 if not Path(".venv-stagehand315/bin/python").is_file():
  raise RuntimeError("Installed Stagehand runtime required")
 if mode not in {'stop','answer','forced-stop'}:raise ValueError('Unknown mode')
 root=Path.cwd();stop=threading.Event();requested=threading.Event();release=threading.Event()
 before={p.pid:p.create_time() for p in psutil.process_iter(['name']) if 'chrome' in p.info['name'].lower()}
 owned={};profiles=set();errors=[];outcome={}
 class Page(BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def do_GET(self):
   requested.set()
   if mode!='answer':release.wait(30)
   try:self.send_response(200);self.end_headers();self.wfile.write(b'<html>Controlled cancellation page</html>')
   except (BrokenPipeError,ConnectionResetError):pass
  def do_POST(self):
   self.rfile.read(int(self.headers['Content-Length']))
   value={'answer':'Controlled cancellation page','evidence':['Controlled cancellation page'],
          'source_date':None,'uncertainty':None}
   payload=json.dumps({'choices':[{'message':{'content':json.dumps(value)}}]}).encode()
   self.send_response(200);self.send_header('Content-Type','application/json')
   self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload)
 server=ThreadingHTTPServer(('127.0.0.1',0),Page)
 threading.Thread(target=server.serve_forever,daemon=True).start()
 def observe():
  deadline=time.monotonic()+25
  while time.monotonic()<deadline:
   for p in psutil.Process().children(recursive=True):
    try:
     owned[p.pid]=p.create_time()
     for arg in p.cmdline():
      if arg.startswith('--user-data-dir='):profiles.add(arg.split('=',1)[1])
    except psutil.Error:pass
   if requested.wait(.05):
    if mode!='answer':stop.set()
    return
  errors.append('Controlled page was not reached');stop.set()
 watcher=threading.Thread(target=observe);watcher.start();started=time.monotonic()
 try:
  try:
   environment=os.environ.copy()
   environment.update(LLAMA_SERVER_URL=f'http://127.0.0.1:{server.server_port}',LLAMA_MODEL='browser-control-fixture')
   # Use the actual SDK/browser with a deterministic local model response and
   # no ad-list refresh. This is ownership/protocol evidence, not model quality.
   code='from browser_agent import agent; agent.load_domains=lambda:set(); agent.main()'
   if mode=='forced-stop':code='import signal; signal.signal(signal.SIGINT,signal.SIG_IGN); '+code
   with browser_environment(environment) as environment:
    profiles.add(environment['GEMMA_BROWSER_PROFILE'])
    result=run_agent([str(root/'.venv-stagehand315/bin/python'),'-c',code,'--headless','--',
              f'http://127.0.0.1:{server.server_port}/','Read only this local test page'],
             cwd=root,env=environment,cancelled=stop,timeout=35)
   if mode!='answer':errors.append('Worker returned an answer instead of cancellation')
   else:
    assert result.returncode==0,result.stderr
    assert json.loads(result.stdout)['answer']=='Controlled cancellation page'
    outcome['answer_protocol_passed']=True
  except InterruptedError:
   if mode=='answer':raise
   outcome['interrupted']=True
 except BaseException as e:errors.append(type(e).__name__+': '+str(e))
 finally:
  release.set();watcher.join(timeout=3);server.shutdown();server.server_close()
 def alive(pid,created):
  try:return psutil.Process(pid).create_time()==created and psutil.Process(pid).status()!=psutil.STATUS_ZOMBIE
  except psutil.Error:return False
 left=[pid for pid,created in owned.items() if alive(pid,created)]
 missing=[pid for pid,created in before.items() if not alive(pid,created)]
 remaining_profiles=[p for p in profiles if Path(p).exists()]
 assert requested.is_set() and profiles,'No actual owned Chrome/page evidence'
 assert not left and not remaining_profiles and not errors,(left,remaining_profiles,errors)
 assert not missing,'A pre-existing Chrome process exited during the trial'
 outcome.update(status='passed',elapsed_s=round(time.monotonic()-started,3),owned_processes_observed=len(owned),
  profiles_observed=len(profiles),owned_processes_left=len(left),profiles_left=len(remaining_profiles),
  preexisting_chrome_unchanged=True,mode=mode,
  scope='Actual fresh Stagehand/Chrome ownership; localhost page/model fixture, not model-quality evidence')
 return outcome


if __name__ == "__main__":
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--mode',choices=('stop','answer','forced-stop'),default='stop')
 args=parser.parse_args()
 print(json.dumps(run(args.mode)))
