"""Owner-started M5 app/memory/power continuation with unchanged resource guards."""

import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

import local_gemma as gemma
from benchmarks.coding_bundle_v2 import digest
from benchmarks.coding_compare_control import protected
from benchmarks.power_capture import Capture
from benchmarks.terminal_auth import authenticate
from inference_backends.routing import resident
from inference_backends import selection
from model_profiles import active_profile
from overnight_coding import restore,stop_child

ROOT=Path(__file__).resolve().parents[1]
OBSERVER=ROOT/'.native-runtime/litert-qualification/venv/bin/python'


def marker():
    return {'monotonic':time.monotonic(),'utc':datetime.now(timezone.utc).isoformat()}


def prepare(directory: Path) -> dict:
    directory=directory.resolve()
    if not directory.is_relative_to(ROOT/'.native-runtime'):
        raise ValueError('Keep private power data under .native-runtime')
    if gemma.CPU_ONLY or gemma.PROFILE.context!=16384:
        raise ValueError('This continuation is for the installed M5 16K GPU stacks')
    directory.mkdir(mode=0o700,parents=True,exist_ok=False)
    files=['benchmarks/whole_app_power.py','benchmarks/power_capture.py','benchmarks/terminal_auth.py',
        'benchmarks/whole_app_power_worker.py','benchmarks/browser_voice_workflow.py',
        'benchmarks/browser_voice_probe.py','benchmarks/litert_guard.py',
        'benchmarks/inference_runtime.py','inference_backends/litert_protocol.py',
        'inference_backends/litert_requests.py','inference_backends/litert_constraints.py',
        'local_gemma.py','model_transport.py','voice_engine.py','voice/retention.py']
    files += [str(p.relative_to(ROOT)) for folder in ('web','voice','inference_backends')
        for p in (ROOT/folder).rglob('*') if p.is_file() and p.suffix in ('.py','.js','.html','.css')]
    files += ['tool_fidelity.py','model_messages.py','gemma_config.py',
              'benchmarks/litert-provenance.json','model_integrity.py']
    assets=[]
    for backend in ('llama','litert'):
        profile=selection.profile(active_profile(),backend=backend)
        assets.append({'file':str(profile.target),'sha256':profile.checksums[0]})
    if gemma.DRAFT:
        assets.append({'file':str(gemma.DRAFT),'sha256':gemma.PROFILE.draft_checksum})
    plan={'version':1,'scope':'Same actual frontend/model/Kokoro silent-processing workload on Native and LiteRT; OS power estimates and whole-host memory. No real microphone, physical speaker energy, wall-plug power or broad quality release.',
        'source_hashes':{f:digest(ROOT/f) for f in files},'assets':assets,
        'order':['llama','litert'],'thinking':False,'context':16384,
        'new_swap_limit_bytes':256*1024**2,'phase_deadline_seconds':120,
        'minimum_released_available_bytes':12*1024**3,'stable_idle_seconds':10,
        'continuation_reason':'Earlier M5 complete voice trial failed with about 9.96 GiB available after release. Require at least 12 GiB released available and stable idle swap before any new workflow. Same model/context/guard; no unchanged retry.',
        'sampler_samples':300,'sampler_interval_ms':1000}
    (directory/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    return plan


def released_headroom() -> dict:
    code='import json,psutil,time;s=[]\nfor _ in range(21):\n s.append({"available":psutil.virtual_memory().available,"swap":psutil.swap_memory().used});time.sleep(.5)\nprint(json.dumps(s))'
    samples=json.loads(subprocess.check_output([str(OBSERVER),'-c',code],text=True,timeout=20))
    return {'samples':samples,'minimum_available':min(x['available'] for x in samples),
        'swap_growth':max(x['swap'] for x in samples)-samples[0]['swap']}


def phase(directory: Path,backend: str,record: dict) -> None:
    prefix=directory/(backend+'-guard');output=directory/(backend+'-workflow.json')
    row={'backend':backend,'begin':marker()};record['phases'].append(row)
    command=[str(OBSERVER),'-m','benchmarks.litert_guard','--prefix',str(prefix),
        '--deadline-seconds','120','--',sys.executable,'-m',
        'benchmarks.whole_app_power_worker','--backend',backend,'--output',str(output)]
    print(f'Testing {backend}: frontend, Kokoro, Stop and recovery. No training or microphone recording.',flush=True)
    child=None;record['cleanup_uncertain']=True
    try:
        with (directory/(backend+'-controller.log')).open('x') as log:
            child=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,start_new_session=True)
            code=child.wait(timeout=165)
    finally:
        if child is not None:stop_child(child)
        row['end']=marker()
        guard=json.loads(prefix.with_suffix('.json').read_text()) if prefix.with_suffix('.json').exists() else {}
        row['guard']=guard;record['cleanup_uncertain']=guard.get('cleanup_confirmed') is not True
    if record['cleanup_uncertain'] or code or guard.get('exitcode') or guard.get('stop_reason'):
        raise RuntimeError('Owned workflow/guard failed; preserve it without replay')
    result=json.loads(output.read_text());row['workflow']=result
    if result['status']!='complete' or result['browser']['status']!='complete':
        raise RuntimeError('Frontend/voice workflow did not complete')
    if not all(result['browser']['checks'].values()):
        raise RuntimeError('Frontend/voice acceptance check failed')


def run(directory: Path,plan: dict,*,preflight_only: bool=False,memory_only: bool=False) -> dict:
    if preflight_only and memory_only:
        raise ValueError('Choose preflight or a memory workload, not both')
    if (directory/'controller.json').exists():
        raise ValueError('Preserve the previous continuation; prepare a new directory')
    if not (preflight_only or memory_only) and not sys.stdin.isatty():
        raise ValueError('Run in your own Terminal for the Apple administrator prompt')
    if any(digest(ROOT/f)!=h for f,h in plan['source_hashes'].items()):
        raise ValueError('Prepared source changed; prepare a new frozen plan')
    from model_integrity import model_sha256
    print('Verifying installed model checksums; no downloads. Capture can take up to five minutes.',flush=True)
    for asset in plan['assets']:
        if model_sha256(Path(asset['file']))!=asset['sha256']:
            raise ValueError('Installed model checksum changed')
    if not (preflight_only or memory_only):
        print('Authenticate the Apple sampler before model release; enter the password only in Terminal.',flush=True)
        authenticate()
    before=protected();owned=None;stopped=False;meter=None;cafe=None
    record={'status':'failed','phases':[],'cleanup_uncertain':False,'begin':marker(),
            'energy_capture_requested':not (preflight_only or memory_only)}
    timer=threading.Timer(10,(waiting:=threading.Event()).set)
    signal.signal(signal.SIGTERM,lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        timer.start()
        with gemma.exclusive_model_runtime(cancelled=waiting):
            timer.cancel();owned=resident(gemma);record['original']=owned
            if gemma._healthy() and owned is None:raise RuntimeError('Unmanaged worker preserved')
            if owned:
                if owned['backend']=='llama' and gemma._managed_pid(vision=True):
                    raise RuntimeError('Owner vision worker preserved')
                with gemma._request('/slots',timeout=3) as response:
                    if any(x['is_processing'] for x in json.load(response)):
                        raise RuntimeError('Existing generation is busy; no interruption')
                gemma.stop_server(selection.target() if owned['backend']=='litert' else gemma.TARGET)
                stopped=True
            cafe=subprocess.Popen(['/usr/bin/caffeinate','-i','-w',str(__import__('os').getpid())],
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
            print('Checking released memory and ten seconds of idle swap before any workload.',flush=True)
            headroom=released_headroom();record['released_headroom']=headroom
            minimum=plan['minimum_released_available_bytes']/1024**3
            print(f"Released memory available: {headroom['minimum_available']/1024**3:.2f} GiB; required: {minimum:g} GiB.",flush=True)
            if headroom['minimum_available']<plan['minimum_released_available_bytes'] or headroom['swap_growth']:
                record['status']='blocked_headroom';raise RuntimeError(f'Need {minimum:g} GiB available after release and stable idle swap; no workload or sudo started')
            if preflight_only:
                record['status']='preflight_passed'
            else:
                if not memory_only:
                    print('Starting Apple power sampler. Enter the administrator password only in Terminal.',flush=True)
                    meter=Capture(directory/'power.plist',plan['sampler_samples'])
                    record['sampler']=meter.start();record['baseline_begin']=marker();time.sleep(10)
                for backend in plan['order']:
                    phase(directory,backend,record)
                record['status']='complete_memory_only' if memory_only else 'complete'
    except BaseException as error:
        record.update(error_type=type(error).__name__,error=str(error)[:350])
    finally:
        timer.cancel()
        if stopped and not record['cleanup_uncertain']:
            try:record['restored_original_state']=restore(gemma,True,directory,backend=owned['backend'])
            except Exception as error:record.update(restored_original_state=False,restoration_error=type(error).__name__)
        else:record['restored_original_state']=not stopped
        if meter is not None:
            try:record['sampler_cleanup']=meter.finish()
            except Exception as error:record['sampler_cleanup_error']=type(error).__name__
        if cafe is not None:stop_child(cafe)
        after=resident(gemma)
        record['model_identity_preserved']=(after is None if owned is None else after is not None and all(after[k]==owned[k] for k in ('backend','model','context')))
        record['private_settings_preserved']=protected()==before;record['end']=marker()
        if not record['restored_original_state'] or not record['model_identity_preserved'] or not record['private_settings_preserved']:
            record['status']='failed'
        (directory/'controller.json').write_text(json.dumps(record,indent=2)+'\n')
    return record


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare',action='store_true')
    mode.add_argument('--preflight',action='store_true')
    mode.add_argument('--run',action='store_true')
    mode.add_argument('--memory-only',action='store_true')
    args=parser.parse_args();directory=args.output.resolve()
    if args.prepare:
        prepare(directory)
        print('Plan prepared. Close unused apps before preflight. Run capture in your own Terminal.')
        return
    if not directory.is_relative_to(ROOT/'.native-runtime'):
        raise ValueError('Private capture path must remain under .native-runtime')
    plan=json.loads((directory/'plan.json').read_text())
    result=run(directory,plan,preflight_only=args.preflight,memory_only=args.memory_only)
    print(result['status'],'original model restored:',result['restored_original_state'])
    if result['status'] not in ('complete','complete_memory_only','preflight_passed'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
