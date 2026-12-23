"""Temporary installed-weight profile switches; external guard/controller required."""

from dataclasses import replace
import json
import os
from pathlib import Path
from unittest.mock import patch

import local_gemma as gemma
from model_profiles import SMALL
from benchmarks.inference_cases import Job, recover, stop_job, wait_busy
from benchmarks.inference_runtime import Runtime
from benchmarks.model_probe import FIXTURE, assess, probe


def run():
    from runtime_smoke import preflight
    preflight()
    assets=Path(os.environ['GEMMA_PROFILE_ASSETS']).resolve()
    small=replace(SMALL,directory=assets)
    assert all((assets/name).is_file() for name in small.files)
    if gemma.TARGET.name==small.target.name:
        raise ValueError('This probe requires two different model weights')
    report={'status':'running','scope':'Real backend weight/mode switches in a private runtime; default INI unchanged',
            'original_model':gemma.TARGET.name,'alternate_model':small.target.name}
    runtime=Runtime(http_timeout=30)
    profiles=dict(gemma.PROFILES,small=small)
    try:
        with patch.object(gemma,'PROFILES',profiles),runtime:
            report['original_load']=runtime.start()
            report['original_recovery']=recover()
            previous=gemma._process
            with patch.multiple(gemma,PROFILE=small,TARGET=small.target,DRAFT=None,
                                MMPROJ=assets/small.projector if small.projector else None):
                report['alternate_load']=runtime.start()
                report['original_process_exited']=previous.poll() is not None
                assert report['original_process_exited']
                assert gemma._managed_pid(small.target)==gemma._process.pid
                report['alternate_recovery']=recover()
                job=Job()
                try:
                    busy=wait_busy(runtime,job,min_decoded=1,timeout=120)
                    report['alternate_stop']=stop_job(runtime,job,busy,timeout=15)
                    assert not report['alternate_stop']['watcher_left']
                    report['alternate_stop_recovery']=recover()
                finally:
                    job.cancelled.set();job.thread.join(timeout=10)
                    assert not job.thread.is_alive()
                previous=gemma._process
                report['alternate_vision_load']=runtime.start(vision=True)
                assert previous.poll() is not None
                case=next(x for x in json.loads(FIXTURE.read_text())['cases'] if x['id']=='vision-count')
                row=probe(runtime.base,case)
                row['strict_model_quality_pass']=assess(case,row)
                report['alternate_vision']=row
                assert row['answer'].strip() and not row['hidden_reasoning']
                assert row['finish_reason']!='length'
                previous=gemma._process
            report['original_return']=runtime.start()
            report['alternate_process_exited']=previous.poll() is not None
            assert report['alternate_process_exited']
            assert gemma._managed_pid()==gemma._process.pid
            report['original_return_recovery']=recover()
        if runtime.reason:raise RuntimeError(runtime.reason)
        report['status']='passed';return report
    except BaseException as error:
        report.update(status='failed',error_type=type(error).__name__,error=str(error));raise
    finally:
        report['resources']=runtime.summary()
        (runtime.store/'profile-switch.json').write_text(json.dumps(report,indent=2))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label',nargs='?',choices=('run',))
    parser.parse_args()
    print(json.dumps(run()))
