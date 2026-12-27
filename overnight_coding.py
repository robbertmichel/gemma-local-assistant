"""Manually start the private overnight coding comparison, or inspect its plan."""

import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parent
STORE=ROOT/'.native-runtime/overnight-coding'


def preflight(*,full=False) -> dict:
    import local_gemma as gemma
    from benchmarks.dory_bf16_parity import sha256
    from benchmarks.overnight_trial import tasks,CONDITIONS
    from benchmarks.programming_trial import BF16_SHA
    from benchmarks.litert_app_runtime import ASSET,SDK_PYTHON
    parity=json.loads((ROOT/'.native-runtime/dory-bf16/parity-v2.json').read_text())
    asset=ROOT/'.native-runtime/dory-bf16/model-original-bf16.gguf'
    template=ROOT/'.native-runtime/dory-bf16/inputs/chat_template.jinja'
    binary=ROOT/'.native-runtime/dory/build/bin/llama-server'
    if gemma.PROFILE.context!=16384:raise ValueError('Select the installed16K Gemma profile first')
    for path in (gemma.TARGET,asset,template,binary,ASSET,SDK_PYTHON):
        if not path.is_file():raise ValueError('A required installed model/runtime asset is missing')
    if (parity.get('status')!='passed' or parity.get('tensor_count')!=507
        or not parity.get('all_bf16') or parity.get('export_sha256')!=BF16_SHA
        or not parity.get('tokenizer',{}).get('vocabulary_and_special_ids_match')
        or parity['tokenizer']['official_template_sha256']!=sha256(template)):
        raise ValueError('BF16/template parity preflight failed')
    if full and sha256(asset)!=BF16_SHA:raise ValueError('BF16 asset checksum changed')
    sdk_manifest=json.loads((ROOT/'benchmarks/litert-provenance.json').read_text())
    sdk_pinned=next(row for row in sdk_manifest['larger_models'] if row['file']==ASSET.name)
    if ASSET.stat().st_size!=sdk_pinned['bytes'] or (full and sha256(ASSET)!=sdk_pinned['sha256']):
        raise ValueError('LiteRT asset checksum/size changed')
    cases=tasks()
    return {'gemma':gemma.TARGET.name,'dory':'Dory1.0-4B BF16,4loops,last-loop','litert':ASSET.name,
            'conditions':[{'variant':variant,'thinking':thinking} for variant,thinking in CONDITIONS],
            'context':16384,'output_tokens':12288,
            'tasks':len(cases),'public_checks':2*len(cases),
            'hidden_checks':sum(len(case['tests'])-2 for case in cases),
            'task_ids':[case['id'] for case in cases],
            'fixture_hashes':{name:sha256(ROOT/'benchmarks'/name) for name in
                              ('programming-cases.json','overnight-cases.json')},
            'code_hashes':{name:sha256(ROOT/name) for name in ('overnight_coding.py',
                'benchmarks/overnight_trial.py','benchmarks/coding_eval.py',
                'benchmarks/programming_trial.py','benchmarks/model_probe.py',
                'benchmarks/inference_runtime.py','benchmarks/litert_app_runtime.py',
                'benchmarks/litert_http.py','benchmarks/litert_protocol.py','benchmarks/litert_messages.py')},
            'full_weight_checksum_verified':full}


def stop_child(child) -> None:
    if child.poll() is not None:return
    try:os.killpg(child.pid,signal.SIGTERM)
    except ProcessLookupError:return
    try:child.wait(timeout=20)
    except subprocess.TimeoutExpired:
        try:os.killpg(child.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        child.wait(timeout=10)


def restore(gemma,was_running: bool,directory: Path,*,backend=None) -> bool:
    if backend is not None and (type(backend) is not str or backend not in ('llama','litert')):
        raise ValueError('Unknown original backend; no replacement model started')
    if not was_running:return True
    command=[sys.executable,'helper_host.py']
    target=None
    if backend is not None:
        from inference_backends.selection import profile
        from model_profiles import active_profile
        target=profile(active_profile(),backend=backend).target
        command+=['--backend',backend]
    with (directory/'restored-host.log').open('a') as log:
        subprocess.Popen(command,cwd=ROOT,stdin=subprocess.DEVNULL,
                         stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    deadline=time.monotonic()+180
    while time.monotonic()<deadline:
        if gemma._healthy():
            owned=(gemma._managed_pid(target,vision=False) if target is not None
                   else gemma._managed_pid(vision=False))
            if owned:return True
        time.sleep(.25)
    return False


def run(hours: int) -> Path:
    import local_gemma as gemma
    os.umask(0o077)
    plan=preflight(full=True)
    directory=STORE/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    directory.mkdir(parents=True,mode=0o700)
    record={'status':'running','plan':plan,'hours_per_setup':hours}
    (directory/'controller.json').write_text(json.dumps(record,indent=2))
    child=None;cafe=None;watchdog=None;stopped=False;was_running=False
    cancelled=threading.Event();lease_timer=threading.Timer(10,cancelled.set)
    try:
        lease_timer.start()
        with gemma.exclusive_model_runtime(cancelled=cancelled):
            lease_timer.cancel()
            if gemma._managed_pid(vision=True):
                raise ValueError('Switch the normal model back to text mode before this trial')
            was_running=bool(gemma._managed_pid(vision=False))
            stopped=True;gemma.stop_server()
            cafe=subprocess.Popen(['/usr/bin/caffeinate','-i','-w',str(os.getpid())],
                                  stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            command=[sys.executable,'-m','benchmarks.overnight_trial','--hours',str(hours),
                     '--output',str(directory/'results.json')]
            child=subprocess.Popen(command,cwd=ROOT,stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                   text=True,errors='replace',start_new_session=True)
            watchdog=threading.Timer(hours*3600*len(plan['conditions'])+120,stop_child,args=(child,));watchdog.daemon=True
            watchdog.start()
            print('Private results:',directory,flush=True)
            with (directory/'progress.log').open('w') as log:
                for line in child.stdout:
                    log.write(line);log.flush();print(line,end='',flush=True)
            record['returncode']=child.wait()
            record['status']='complete' if child.returncode==0 else 'failed'
    except BaseException as error:
        record['status']='interrupted' if isinstance(error,KeyboardInterrupt) else 'failed'
        record['error']=type(error).__name__
        if child is not None:stop_child(child)
    finally:
        lease_timer.cancel()
        if watchdog is not None:watchdog.cancel()
        if cafe is not None:
            try:cafe.terminate();cafe.wait(timeout=5)
            except (OSError,subprocess.SubprocessError):pass
        # Release the model lease before the normal helper tries to acquire it.
        if stopped:
            try:record['restored_original_state']=restore(gemma,was_running,directory)
            except Exception as error:
                record['restored_original_state']=False
                record['restoration_error']=type(error).__name__
        (directory/'controller.json').write_text(json.dumps(record,indent=2)+'\n')
    print('Trial:',record['status'],'Restored:',record.get('restored_original_state',False),flush=True)
    return directory


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group()
    action.add_argument('--run',action='store_true',help='Start inference explicitly; default is dry-run')
    action.add_argument('--status',action='store_true',help='Show latest private trial progress')
    parser.add_argument('--hours',type=int,choices=(1,2,3),default=3,help='Budget per setup, default3')
    args=parser.parse_args()
    if args.status:
        runs=sorted(STORE.glob('*/controller.json'))
        if not runs:
            print('No overnight trial has started.');return
        controller=runs[-1];print(controller.parent)
        record=json.loads(controller.read_text());print('Controller:',record['status'])
        results=controller.parent/'results.json'
        if results.exists():
            for model in json.loads(results.read_text())['models']:
                scored=[task for task in model['tasks'] if task.get('status')=='complete']
                print(model['variant'],'thinking',model['thinking'],model['status'],
                      f"{sum(task['passed'] for task in scored)}/{len(scored)} tasks passed")
        return
    plan=preflight(full=False)
    print(json.dumps(plan,indent=2))
    print(f"Budget: up to {args.hours} hours per setup; {args.hours*len(plan['conditions'])} hours total plus startup/restoration.")
    print('One model at a time; native Gemma and LiteRT Gemma thinking on/off, Dory thinking on; 10 minutes per answer; up to3 attempts per task.')
    print('256MiB new-swap guard. Synthetic inputs. No application edits, speech or weight training.')
    if not args.run:
        print('DRY RUN ONLY: no model started or stopped. Add --run when you are ready.');return
    print('Keep the Mac plugged in, lid open and this terminal open. Ctrl+C once stops and restores the original model state.',flush=True)
    def stop(signum,frame):raise KeyboardInterrupt('Owner stopped trial')
    signal.signal(signal.SIGTERM,stop)
    directory=run(args.hours)
    result=json.loads((directory/'controller.json').read_text())
    if result['status']!='complete' or not result.get('restored_original_state'):
        raise SystemExit(1)


if __name__=='__main__':main()
