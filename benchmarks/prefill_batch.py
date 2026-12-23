"""Matched prefill batch diagnostic; external guard/controller required."""
import json,time
from pathlib import Path
import local_gemma as gemma
from benchmarks.cancellation_edges import prefill
from benchmarks.inference_cases import native_interval,recover
from benchmarks.inference_runtime import Runtime


def run(path):
    PATH=Path(path)
    if any(gemma._managed_pid(p.target) for p in gemma.PROFILES.values()):
        raise RuntimeError("Release the selected model through the job controller first")
    PATH.parent.mkdir(parents=True,exist_ok=True)
    assert not PATH.exists()
    report={'status':'running','model':gemma.TARGET.name,'groups':[],
     'primary_gate':'HTTP-observed native idle within 5,000 ms; client return within 250 ms; recovery READY; no guard failure',
     'scope':'512→256→512, fresh server per group, three cancellation trials then three warm throughput observations'}
    def save():PATH.write_text(json.dumps(report,indent=2))
    save()
    try:
     for index,batch in enumerate((512,256,512)):
      group={'batch':batch,'index':index,'trials':[]};report['groups'].append(group);save()
      runtime=Runtime(batch=batch,cache_ram=0,http_timeout=30)
      try:
       with runtime:
        group['load']=runtime.start();group['initial_recovery']=recover()
        for trial in range(3):
         row=prefill(runtime)
         task=next(x['id_task'] for x in row['slot_before'] if x['is_processing'])
         try:row['native_cancel_to_release_ms']=native_interval(gemma.LOG_FILE,0,task)
         except ValueError:row['native_cancel_to_release_ms']=None
         row['latency_gate_passed']=row['native_slot_idle_ms']<=5000 and row['client_return_ms']<=250
         group['trials'].append(row);save()
        group['full_prefills']=[]
        for trial in range(3):
         prompt=(f'Trial {time.monotonic_ns()}. '+'Reference notes about ordinary garden planning. '*350+
                 '\nReply with only the word READY.')
         began=time.monotonic()
         answer=gemma.chat(gemma.TARGET.stem,[{'role':'user','content':prompt}],
                          options={'num_predict':16,'temperature':0})['message']['content'].strip()
         group['full_prefills'].append({'ms':(time.monotonic()-began)*1000,'answer':answer})
         assert answer=='READY',answer
         save()
       if runtime.reason:raise RuntimeError(runtime.reason)
       group['status']='complete'
      finally:group['resources']=runtime.summary();save()
     report['status']='complete'
    except BaseException as error:
     report.update(status='failed',error_type=type(error).__name__,error=str(error));raise
    finally:save()
    print(json.dumps(report))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label",nargs="?",choices=("run",))
    parser.add_argument("--output",type=Path,default=Path(".native-runtime/prefill-batch-comparison.json"))
    run(parser.parse_args().output)
