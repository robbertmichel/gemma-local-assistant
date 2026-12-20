"""Measure existing query route and conservative candidate fallback, no web calls."""

import json
from pathlib import Path
import subprocess
import time
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.decision_trial import FIXTURE, ROOT
from benchmarks.inference_runtime import Runtime, footprint
from voice.retention import acquire_voice, release_idle
from voice.worker_protocol import ResponseReader, read_ready
from web.internet import browse_decision


def route(case):
    if case.get('allow_web') is False:
        return dict(skipped=True, prediction='SKIPPED', query=None)
    try:
        answer=browse_decision(case['prompt'],case.get('history'))
        return dict(prediction=answer[0] if answer else 'LOCAL',query=answer[1] if answer else None)
    except ValueError as exc:
        return dict(prediction='ABSTAIN',query=None,error=str(exc))


def run(start_trial=0):
    if any(gemma._managed_pid(p.target) for p in gemma.PROFILES.values()):
        raise RuntimeError('Quit Gemma before benchmarking; no app worker will be stopped')
    cases=json.loads(FIXTURE.read_text())['cases']
    report={'groups':[],'benchmark_num_predict_cap':64,'model_messages':MODEL_MESSAGES,'policy':'Skip existing query route only for confident LOCAL; otherwise preserve full current route/query. Browsing-off skips both.'}
    if start_trial:
        report=json.loads(Path("benchmarks/decision-baseline-capped-partial.json").read_text())
    for trial in range(start_trial,3):
        sidecar=None
        with Runtime() as runtime:
            group=dict(trial=trial,initial_load=runtime.start(),rows=[])
            report['groups'].append(group)
            try:
                for case in cases:
                    began=time.perf_counter();row=route(case)
                    group['rows'].append(dict(id=case['id'],phase='baseline',expected=case['expected'],
                                              ms=(time.perf_counter()-began)*1000,**row))
                if trial==2:
                    voice=acquire_voice(voice='af_bella',speed=1.2)
                    voice.speak('Ready.',return_audio=True);voice_pid=voice.engine.worker.pid;voice.close()
                    with (runtime.store/'decision-sidecar.log').open('w') as log:
                        sidecar=subprocess.Popen(['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network*)',
                          str(ROOT/'.native-runtime/decision-maker/venv/bin/python'),'-m','benchmarks.decision_service'],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True,bufsize=1)
                    read_ready(sidecar.stdout,timeout=45)
                    reader=ResponseReader(sidecar.stdout)
                    group['coexistence']=dict(gemma=runtime.snapshot(),decision=footprint(sidecar.pid),kokoro=footprint(voice_pid))
                    for case in cases:
                        began=time.perf_counter()
                        if case.get('allow_web') is False:
                            row=route(case);decision={'skipped':True}
                        else:
                            sidecar.stdin.write(json.dumps(case)+'\n');sidecar.stdin.flush()
                            decision=reader.read(timeout=10)
                            row=dict(prediction='LOCAL',query=None) if decision['prediction']=='LOCAL' else route(case)
                        group['rows'].append(dict(id=case['id'],phase='candidate_full_path',expected=case['expected'],
                            ms=(time.perf_counter()-began)*1000,decision=decision,**row))
            except BaseException as exc:
                group["failure"]={"type":type(exc).__name(),"message":str(exc)}
                raise
            finally:
                if sidecar is not None:
                    sidecar.stdin.close()
                    try: sidecar.wait(timeout=10)
                    except subprocess.TimeoutExpired: sidecar.kill();sidecar.wait(timeout=5)
                    sidecar.stdout.close()
                    group['sidecar_exited']=sidecar.poll() is not None
                release_idle()
                group['resources']=runtime.summary()
                Path('benchmarks/decision-baseline.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


MODEL_MESSAGES=[]


if __name__=='__main__':
    original_chat=gemma.chat
    def capped_chat(*args, **kwargs):
        kwargs['options']={**kwargs.get('options', {}), 'num_predict':64}
        result=original_chat(*args, **kwargs)
        MODEL_MESSAGES.append(result['message'])
        return result
    gemma.chat=capped_chat
    import sys
    resume='--resume-third' in sys.argv
    if Path('benchmarks/decision-baseline.json').exists() and not resume:
        raise RuntimeError('Preserve previous results before rerun')
    run(start_trial=2 if resume else 0)
