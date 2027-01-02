"""Manually started Large coding/Stop trial; raw attempts stay on that Mac."""
import json
import os
import signal
import subprocess
import sys
import time

from large_trial.core import ROOT,sha256,pins
from large_trial.preflight import prepare_run,workers_present,result,verify_models
from large_trial.monitor import HostMonitor
from large_trial.results import export


def run(output):
    hardware=prepare_run()  # Must precede every model/runtime import.
    import local_gemma as gemma
    from benchmarks.role_code_bundle import freeze,check,load
    from benchmarks.role_code_worker import solve
    from large_trial import runtimes
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    bundle=freeze(output/'fixtures');before=sha256(ROOT/'gemma.ini')
    receipt=json.loads((ROOT/'.native-runtime/large-test/setup.json').read_text())
    if receipt['config_sha256']!=before:raise ValueError('Setup config changed')
    record=result(hardware,'trial_failed');record.update(status='failed')
    record['limitations']+=['background_uncontrolled','different_model_and_reasoning_policies']
    record['hashes'].update(fixture_manifest=sha256(output/'fixtures/manifest.json'),
        native_executable=sha256(receipt['native']))
    record['hashes'].update(verify_models(gemma.PROFILE))
    source=ROOT/'SOURCE-MANIFEST.json'
    if source.is_file():record['hashes']['source_manifest']=sha256(source)
    if receipt['qwen_supported']:
        record['hashes']['splash_executable']=sha256(ROOT/'.native-runtime/large-test/splash-package/engine/splash')
        qwen=pins()['qwen']
        for label,asset in zip(('qwen_weight_1','qwen_weight_2'),qwen['weights']['files']):
            record['hashes'][label]=asset['sha256']
        record['hashes']['qwen_draft']=qwen['draft']['files'][0]['sha256']
    else:record['limitations'].append('qwen_hardware_unsupported')
    original_inactive=False;cafe=None;raw=[]
    gemma.PID_FILE.parent.mkdir(parents=True,exist_ok=True)
    def interrupted(*_):raise InterruptedError('Owner stopped trial')
    signal.signal(signal.SIGTERM,interrupted)
    try:
        cafe=subprocess.Popen(['/usr/bin/caffeinate','-i','-w',str(os.getpid())],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        with gemma.exclusive_model_runtime():
            if workers_present() or gemma._healthy():raise RuntimeError('Unowned resident; no switch')
            original_inactive=True
            for repetition in (0,1):
                names=['gemma26b-native','qwen4-splash']
                if repetition:names.reverse()
                for name in names:
                    load(output/'fixtures')
                    if workers_present():raise RuntimeError('Foreign worker appeared; no switch')
                    row=dict(name=name,repetition=repetition,status='not_run',
                        thinking='off' if name=='gemma26b-native' else 'low',
                        context=16384,metrics={},tasks=[],checks={})
                    record['variants'].append(row)
                    if name=='qwen4-splash' and not receipt['qwen_supported']:
                        row['status']='unsupported';continue
                    directory=output/f'{repetition}-{name}';directory.mkdir(mode=0o700)
                    runtime=None;started=time.monotonic();details=[]
                    factory=runtimes.native if name=='gemma26b-native' else runtimes.qwen
                    try:
                        with HostMonitor() as monitor,factory(directory) as runtime:
                            row['metrics']['load_seconds']=runtime['load_seconds']
                            row['checks'].update(runtime['checks'])
                            for task in bundle['tasks'] if not repetition else reversed(bundle['tasks']):
                                if monitor.failure:raise RuntimeError('Host observer failed')
                                details.append(solve(task,runtime['generate'],directory/task['id']))
                        row['checks']['cleanup_confirmed']=runtime['cleanup_confirmed']
                        resource=runtime['resource']();row['metrics'].update(monitor.summary())
                        cpu=[attempt.get('cpu_core_seconds') for task in details for attempt in task['attempts']]
                        row['metrics']['cpu_core_seconds']=sum(cpu) if cpu and all(type(n) in (int,float) for n in cpu) else None
                        row['metrics'].update(task_seconds=time.monotonic()-started,
                            peak_rss_bytes=resource.get('peak_server_rss_bytes',resource.get('peak_tree_rss_bytes')),
                            peak_charged_bytes=resource.get('peak_server_charged_bytes',resource.get('peak_tree_charged_bytes')))
                        if not row['metrics']['peak_rss_bytes']:raise RuntimeError('Worker footprint unavailable')
                        if resource.get('guard_stop_reason'):raise RuntimeError('Resource guard stopped trial')
                        row['status']='failed'  # Actual scores are deferred until ALL generation.
                    finally:
                        if runtime:row['checks']['cleanup_confirmed']=runtime.get('cleanup_confirmed',False)
                        (directory/'public-results.json').write_text(json.dumps(details,indent=2)+'\n')
                    raw.append((row,directory,details))
                    print(name,'repetition',repetition+1,'generation finished',flush=True)
            record.update(status='complete',blocked_reason=None)
    finally:
        if cafe:
            cafe.terminate();cafe.wait(timeout=10)
        preserved=sha256(ROOT/'gemma.ini')==before
        inactive=original_inactive and not workers_present() and not gemma._healthy()
        record['checks'].update(private_settings_preserved=preserved,
            original_state_restored=inactive,cleanup_confirmed=inactive)
        if not preserved or not inactive:
            record.update(status='failed',blocked_reason='trial_failed')
        (output/'private-controller.json').write_text(json.dumps(record,indent=2)+'\n')
        if record['status']=='failed':export(output/'results.zip',record)
    # No held-out result is ever sent back to either model.
    for row,directory,details in raw:
        row['checks'].update(record['checks'])
        for task_result in details:
            task=next(t for t in bundle['tasks'] if t['id']==task_result['id']);scored=[]
            for number,attempt in enumerate(task_result['attempts'],1):
                proposal=json.loads((directory/task['id']/f'proposal-{number}.json').read_text())
                hidden=check(task,proposal['answer'],'hidden') if attempt['complete'] else {'passed':False}
                scored.append(bool(attempt['public'].get('passed') and hidden.get('passed')))
            row['tasks'].append(dict(id=task['id'],first_correct=bool(scored and scored[0]),
                final_correct=bool(scored and scored[-1]),proposals=len(scored),
                metrics=dict(task_seconds=task_result['task_seconds'])))
        if len(row['tasks'])==3 and all(t['final_correct'] for t in row['tasks']):row['status']='passed'
    export(output/'results.zip',record)
    print('Finished. Review results.zip before transferring it manually. No defaults were changed.',flush=True)
    return record
