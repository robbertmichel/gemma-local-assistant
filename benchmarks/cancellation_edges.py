"""Installed-profile startup/queued/prefill Stop controls; external guard required."""

import json
import time

import local_gemma as gemma
from benchmarks.inference_cases import Job, LONG, recover, stop_job, wait_busy
from benchmarks.inference_runtime import Runtime
from benchmarks.inference_switch import startup_case, queued_mode_case, image_wait_case


def prefill(runtime):
    # Explicit bounded fixture, not the frozen model-quality/long-context suite.
    prompt=(f'Trial {time.monotonic_ns()}. '+
            'Reference notes about ordinary garden planning. '*350+'\n'+LONG)
    with gemma._request('/tokenize',{'content':prompt},timeout=30) as response:
        count=len(json.load(response)['tokens'])
    assert count+1024<gemma.PROFILE.context,'Bounded prefill does not fit installed context'
    job=Job(prompt=prompt)
    try:
        state=wait_busy(runtime,job,prefill=True,timeout=60)
        result=stop_job(runtime,job,state,timeout=15)
        result.update(prompt_content_tokens=count,recovery=recover())
        assert not result['watcher_left']
        return result
    finally:
        job.cancelled.set();job.thread.join(timeout=10)
        assert not job.thread.is_alive(),'Prefill client left running'


def run():
    from runtime_smoke import preflight
    preflight()
    report={'status':'running','model':gemma.TARGET.name,
            'context':gemma.PROFILE.context,'cpu_only':gemma.CPU_ONLY,
            'scope':'Installed-profile startup/queued cancellation and bounded prefill; no FLUX loading'}
    runtime=Runtime(http_timeout=30)
    try:
        with runtime:
            report['startup']=startup_case(runtime)
            assert not report['startup']['owned_process_left_alive']
            assert report['startup']['cleanup_exited']
            report['text_load']=runtime.start()
            report['queued_vision']=queued_mode_case(runtime)
            assert report['queued_vision']['current_model_preserved']
            report['queued_image']=image_wait_case(runtime)
            assert report['queued_image']['cancelled_without_stopping_chat']
            report['prefill']=prefill(runtime)
        if runtime.reason:raise RuntimeError(runtime.reason)
        report['status']='passed'
        return report
    except BaseException as error:
        report.update(status='failed',error_type=type(error).__name__,error=str(error))
        raise
    finally:
        report['resources']=runtime.summary()
        (runtime.store/'cancellation-edges.json').write_text(json.dumps(report,indent=2))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label',nargs='?',choices=('run',))
    parser.parse_args()
    print(json.dumps(run()))
