"""Installed-profile baseline for SDK qualification; preserve draft/context/voice."""

import argparse
import json
from pathlib import Path

import local_gemma as gemma
from benchmarks.inference_runtime import Runtime
from benchmarks.inference_cases import Job,wait_busy,stop_job,recover
from benchmarks.model_probe import FIXTURE,assess,probe
from benchmarks.qat_e2b import cases,calibrate_cpu,cpu_total,speech_smoke


def run(path: Path,long_rows: int) -> None:
    if path.exists():raise ValueError('Preserve earlier baseline')
    if any(gemma._managed_pid(profile.target) for profile in gemma.PROFILES.values()):
        raise RuntimeError('Release selected model through the job controller first')
    report={'status':'running','model':gemma.TARGET.name,'context':gemma.PROFILE.context,
            'draft_enabled':gemma.DRAFT is not None,'long_context_rows':long_rows,
            'cpu_calibration':calibrate_cpu(),'rows':[],
            'scope':'Installed native profile; one process group under desktop activity, not energy qualification'}
    def save():path.write_text(json.dumps(report,indent=2)+'\n')
    rows=cases() if long_rows==200 else json.loads(FIXTURE.read_text())['cases']
    runtime=Runtime(http_timeout=30);save()
    try:
        with runtime:
            report['load']=runtime.start()
            for case in rows:
                if case.get('vision') and not report.get('vision_load'):
                    report['vision_load']=runtime.start(vision=True)
                before=runtime.snapshot()
                row=probe(runtime.base,case)
                row['passed']=assess(case,row)
                row['native_cpu_seconds']=cpu_total(runtime.snapshot()['process'])-cpu_total(before['process'])
                report['rows'].append(row);save();print(case['id'],row['passed'],flush=True)
            report['switch_back']=runtime.start();job=Job()
            try:
                state=wait_busy(runtime,job,min_decoded=1,timeout=60)
                report['stop']=stop_job(runtime,job,state,timeout=15)
                report['recovery']=recover()
            finally:job.cancelled.set();job.thread.join(timeout=5)
            report['voice']=speech_smoke(runtime)
        if runtime.reason:raise RuntimeError(runtime.reason)
        report['status']='complete'
    except BaseException as error:
        report.update(status='failed',error_type=type(error).__name__,error=str(error));raise
    finally:report['resources']=runtime.summary();save()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--long-rows',type=int,choices=(200,800),default=200)
    args=parser.parse_args();run(args.output,args.long_rows)
