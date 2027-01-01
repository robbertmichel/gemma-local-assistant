"""Owner-started paired Qwen coding experiment; never changes app defaults."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import threading
import time

from benchmarks.coding_bundle_v2 import digest,private_json
from benchmarks.role_code_bundle import cases,check,SOURCES as CODE_SOURCES
from benchmarks.role_capacity_bundle import tasks,SOURCES as CAPACITY_SOURCES
from benchmarks.qwen_thinking import ThinkingWorker,probe,run_task
from programmer_config import settings,ROOT

SOURCES=tuple(sorted(set((*CODE_SOURCES,*CAPACITY_SOURCES,
    'benchmarks/qwen_thinking.py','benchmarks/qwen_thinking_trial.py',
    'programmer_runtime.py','programmer_work.py','programmer_config.py'))))
POLICY=dict(context=16384,metal_bytes=9*1024**3,output_tokens=6144,task_seconds=600,
    attempts=3,repetitions=2,seed=42,temperature=0,
    feedback='Public only; held-out scoring after every generation is finished.',
    setup='Fresh worker per task; identical readiness warmup; OS file caches uncontrolled.',
    default_change=False,swap_growth_limit=256*1024**2)


def order(rows):
    jobs=[]
    for repetition in range(2):
        for index,task in enumerate(rows):
            modes=('none','low') if (index+repetition)%2==0 else ('low','none')
            for effort in modes:
                jobs.append(dict(repetition=repetition,task_id=task['id'],effort=effort,
                    name=f'r{repetition+1}-{task["id"]}-{effort}'))
    return jobs


def freeze(directory):
    directory.mkdir(mode=0o700,parents=True,exist_ok=False)
    config=settings()
    cpu=subprocess.check_output(['/usr/sbin/sysctl','-n','machdep.cpu.brand_string'],text=True).strip()
    memory=int(subprocess.check_output(['/usr/sbin/sysctl','-n','hw.memsize'],text=True))
    if cpu!='Apple M5' or memory!=24*1024**3 or platform.machine()!='arm64':
        raise ValueError('This paired trial is M5/24 GiB only')
    rows=cases()+tasks();preflight=[]
    for task in rows:
        result={part:check(task,task['reference'],part) for part in ('public','hidden')}
        if not all(r.get('passed') is True for r in result.values()):
            raise ValueError('Reference fails actual sandbox')
        preflight.append(dict(id=task['id'],**result))
    jobs=order(rows)
    private_json(directory/'cases.json',dict(tasks=rows))
    private_json(directory/'preflight.json',dict(controls=preflight))
    private_json(directory/'config.json',{k:str(v) if isinstance(v,Path) else v for k,v in config.items()})
    vendor=('install/launcher.py','server/chat_templates.py','server/chat_format.py','engine/splash')
    plan=dict(version=1,jobs=jobs,hardware=dict(cpu=cpu,memory_bytes=memory,os=platform.mac_ver()[0]),
        sources={p:digest(ROOT/p) for p in SOURCES},
        vendor={p:digest(config['package']/p) for p in vendor},
        files={p:digest(directory/p) for p in ('cases.json','preflight.json','config.json')},
        policy=POLICY)
    private_json(directory/'plan.json',plan)
    return plan


def load(directory):
    from programmer_jobs import read
    from benchmarks.coding_eval_v2 import equal
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise ValueError('Private real experiment directory required')
    plan=read(directory/'plan.json')
    if (set(plan)!={'version','jobs','hardware','sources','vendor','files','policy'}
            or type(plan['version']) is not int or plan['version']!=1
            or set(plan['sources'])!=set(SOURCES) or not equal(plan['policy'],POLICY)
            or set(plan['files'])!={'cases.json','preflight.json','config.json'}
            or set(plan['vendor'])!={'install/launcher.py','server/chat_templates.py','server/chat_format.py','engine/splash'}):
        raise ValueError('Incomplete frozen thinking manifest')
    for p,h in plan['sources'].items():
        if digest(ROOT/p)!=h:raise ValueError('Frozen source changed: '+p)
    for p,h in plan['files'].items():
        if digest(directory/p)!=h:raise ValueError('Frozen input changed: '+p)
    config=read(directory/'config.json')
    for p,h in plan['vendor'].items():
        if digest(Path(config['package'])/p)!=h:raise ValueError('Installed runtime changed')
    data=read(directory/'cases.json');rows=cases()+tasks()
    if set(data)!={'tasks'} or not equal(data['tasks'],rows) or not equal(plan['jobs'],order(rows)):
        raise ValueError('Frozen tasks or counterbalanced order changed')
    current={k:str(v) if isinstance(v,Path) else v for k,v in settings().items()}
    if not equal(current,config):raise ValueError('Private worker settings changed after freeze')
    return plan,data['tasks']


def run_job(directory,job,task):
    import local_gemma as gemma
    from benchmarks.coding_compare_control import protected
    from benchmarks.role_probe import completed
    from inference_backends.routing import resident
    from inference_backends.selection import target
    from programmer_runtime import verify_assets
    from programmer_work import restore_in_lease
    output=directory/job['name'];output.mkdir(mode=0o700)
    config=settings();cancelled=threading.Event()
    verify_assets(config,cancelled)
    record=dict(status='failed',job=job,cleanup_confirmed=False,restored=False)
    before=protected();began=time.monotonic();wall=time.time();worker=None;released=False
    with gemma.exclusive_model_runtime():
        original=resident(gemma);record['original_identity']=original
        if gemma._managed_pid(vision=True) or (gemma._healthy() and original is None):
            raise RuntimeError('Unowned or vision runtime; no model switched')
        try:
            released=True
            gemma.stop_server(target() if original and original['backend']=='litert' else gemma.TARGET)
            worker=ThinkingWorker(config,output,cancelled,job['effort'])
            record['load_seconds']=worker.start()
            private_json(output/'launch.json',dict(command=worker.launches[0]))
            ready=probe(worker,dict(id='ready',messages=[dict(role='user',content=
                'Reply with only READY.')]),
                job['effort'],120,1024,output,'ready')
            if not completed(ready) or ready['answer'].strip()!='READY':
                raise RuntimeError('Readiness control failed')
            if (job['effort']=='low') != (ready['reasoning_characters']>0):
                raise RuntimeError('Thinking control did not match declared mode')
            record['thinking_control_confirmed']=True
            record['task']=run_task(worker,task,job['effort'],output)
            record['status']='complete'
        except BaseException as error:
            record.update(error_type=type(error).__name__,error=str(error)[:250])
        finally:
            try:
                if worker:
                    worker.close();record['cleanup_confirmed']=worker.cleaned
                if released and record['cleanup_confirmed']:
                    record['restored']=restore_in_lease(gemma,original is not None,output,
                        backend=original['backend'] if original else None)
            except BaseException as error:
                record.update(status='failed',cleanup_error=type(error).__name__+': '+str(error)[:200])
            if worker:record['resources']=worker.resources
            now=resident(gemma)
            record['identity_matches']=(now is None if original is None else now is not None and
                all(now[k]==original[k] for k in ('model','backend','context')))
            record['private_settings_preserved']=protected()==before
            record.update(elapsed_seconds=time.monotonic()-began,wall_elapsed_seconds=time.time()-wall)
            private_json(output/'controller.json',record)
    if (record['status']!='complete' or not all(record[k] for k in
            ('cleanup_confirmed','restored','identity_matches','private_settings_preserved')) or worker.reason):
        raise RuntimeError('Trial job failed or restoration uncertain; inspect private receipt')
    return record


def observe_host(path,parent):
    import psutil
    with path.open('x') as stream:
        while psutil.pid_exists(parent):
            memory=psutil.virtual_memory()
            stream.write(json.dumps(dict(time=time.time(),available=memory.available,
                used=memory.used,total=memory.total,swap=psutil.swap_memory().used))+'\n')
            stream.flush();time.sleep(.25)


def run(directory):
    import inspect
    from programmer_runtime import stop_owned
    plan,rows=load(directory);lookup={t['id']:t for t in rows}
    record=dict(status='running',jobs=[]);cafe=observer=None
    signal.signal(signal.SIGTERM,lambda *_: (_ for _ in ()).throw(InterruptedError('Owned trial stopped')))
    try:
        cafe=subprocess.Popen(['/usr/bin/caffeinate','-i','-w',str(os.getpid())],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        observer=subprocess.Popen([str(ROOT/'.native-runtime/litert-qualification/venv/bin/python'),
            '-c','import json,time,sys\nfrom pathlib import Path\n'+inspect.getsource(observe_host)+
            '\nobserve_host(Path(sys.argv[1]),int(sys.argv[2]))',str(directory/'host-samples.jsonl'),
            str(os.getpid())],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,start_new_session=True)
        end=time.monotonic()+10
        while not (directory/'host-samples.jsonl').exists():
            if observer.poll() is not None or time.monotonic()>end:
                raise RuntimeError('Read-only host sampler failed before inference')
            time.sleep(.1)
        for index,job in enumerate(plan['jobs']):
            load(directory)
            print('Starting',index+1,'of',len(plan['jobs']),job['name'],flush=True)
            row=run_job(directory,job,lookup[job['task_id']]);record['jobs'].append(row)
            private_json(directory/f'progress-{index+1}.json',record)
            print('Finished',job['name'],'public',row['task']['public_pass'],
                'task seconds',round(row['task']['task_seconds'],3),'restored',row['restored'],flush=True)
        record['status']='generation_complete'
    except BaseException as error:
        record.update(status='failed',error_type=type(error).__name__,error=str(error)[:250])
        raise
    finally:
        errors=[]
        for child in (observer,cafe):
            if child is not None:
                try:stop_owned(child)
                except Exception as error:errors.append(type(error).__name__)
        if errors:record.update(status='failed',observer_cleanup_errors=errors)
        private_json(directory/'generation.json',record)
        if errors:raise RuntimeError('Owned observer/awake cleanup uncertain')


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path);parser.add_argument('--freeze',action='store_true')
    args=parser.parse_args()
    if args.freeze:freeze(args.output)
    else:run(args.output)
