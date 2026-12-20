"""Private guarded Q5/current-MTP versus official QAT/matching-QAT-MTP."""

import dataclasses
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.inference_cases import Job, recover, stop_job, wait_busy
from benchmarks.inference_runtime import Runtime
from benchmarks.model_probe import FIXTURE, ROOT, assess, probe
from model_profiles import MEDIUM as CONFIGURED_MEDIUM

# Keep the historical baseline reproducible after changing installation defaults.
MEDIUM=dataclasses.replace(CONFIGURED_MEDIUM,repo='unsloth/gemma-4-12b-it-GGUF',
 directory=ROOT/'models/12b',files=('gemma-4-12b-it-Q5_K_M.gguf',
 'mtp-gemma-4-12b-it.gguf','mmproj-BF16.gguf'),draft='mtp-gemma-4-12b-it.gguf',
 projector='mmproj-BF16.gguf',checksums=(),revision='main',draft_build='',draft_checksum='')

STORE=ROOT/'.native-runtime/qat12b'
RESULT=ROOT/'benchmarks/qat-comparison.json'
QAT=dataclasses.replace(MEDIUM,repo='google/gemma-4-12B-it-qat-q4_0-gguf',directory=STORE/'target',
 files=('gemma-4-12b-it-qat-q4_0.gguf','mmproj-gemma-4-12b-it-qat-q4_0.gguf'),
 draft=str(STORE/'assistant/mtp-qat-q4_0.gguf'),projector='mmproj-gemma-4-12b-it-qat-q4_0.gguf')


def run_group(name,profile,trial,report):
    group=dict(model=name,trial=trial,status='running',rows=[])
    report['groups'].append(group)
    RESULT.write_text(json.dumps(report,indent=2)+'\n')
    draft=profile.directory/profile.draft if profile.draft else None
    with patch.multiple(gemma,PROFILE=profile,TARGET=profile.target,DRAFT=draft,
                        MMPROJ=profile.directory/profile.projector):
        with Runtime() as runtime:
            try:
                group['load']=runtime.start()
                for case in json.loads(FIXTURE.read_text())['cases']:
                    if case.get('vision') and not group.get('vision_load'):
                        group['vision_load']=runtime.start(vision=True)
                    row=probe(runtime.base,case)
                    row['passed']=assess(case,row);row['memory']=runtime.snapshot();row['phase']='primary'
                    group['rows'].append(row)
                    RESULT.write_text(json.dumps(report,indent=2)+'\n')
                    print(name,trial,case['id'],row['passed'],round(row['wall_ms']),flush=True)
                if trial==0:
                    runtime.start()
                    job=Job()
                    try:
                        before=wait_busy(runtime,job,min_decoded=1,timeout=60)
                        group['stop']=stop_job(runtime,job,before,timeout=10)
                        group['recovery']=recover()
                    finally:
                        job.cancelled.set();job.thread.join(timeout=5)
                group['status']='complete'
            except BaseException as exc:
                group['status']='failed';group['error']=dict(type=type(exc).__name__,message=str(exc))
                raise
            finally:
                try:group['shutdown']=runtime.stop()
                finally:
                    group['resources']=runtime.summary()
                    RESULT.write_text(json.dumps(report,indent=2)+'\n')
    return group


def main():
    if RESULT.exists():raise RuntimeError('Preserve prior comparison before rerun')
    if any(gemma._managed_pid(p.target) for p in gemma.PROFILES.values()):
        raise RuntimeError('Quit Gemma before benchmarking; no app worker will be stopped')
    for path in (QAT.target,QAT.directory/QAT.projector,Path(QAT.draft)):
        if not path.is_file():raise RuntimeError(f'Missing verified test asset: {path}')
    report=dict(status='running',fixture_sha256=hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
                context=16384,max_output=160,seed=42,temperature=0,groups=[],
                limits='Three fresh processes per stack, warm filesystem not disk-cold. Same fixtures/no held-out tuning. Existing Q5/currentMTP versus officialQAT/Q4matchingassistant; image mode disables MTP. Native timings/childRSS/charged and whole-hostswap are distinct. No external tools execute or app config change.')
    try:
        for trial in range(3):
            order=(('q5',MEDIUM),('qat',QAT)) if trial%2==0 else (('qat',QAT),('q5',MEDIUM))
            for name,profile in order:run_group(name,profile,trial,report)
        report['status']='complete'
    except BaseException:report['status']='failed';raise
    finally:RESULT.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
