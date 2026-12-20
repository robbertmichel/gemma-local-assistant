"""Bounded real12B cancellation/batch and model-mode switching qualification."""

import argparse
import json
from pathlib import Path
import re
import statistics
import subprocess
import time

import local_gemma as gemma
from benchmarks.inference_runtime import Runtime,ROOT
from benchmarks.inference_cases import cancel_case,recover
from benchmarks.inference_switch import startup_case,image_wait_case,queued_mode_case


def throughput() -> dict:
    offset=gemma.LOG_FILE.stat().st_size
    prompt=f'Trial nonce {time.monotonic_ns()}. '+('Ordinary background notes: the garden budget is17.50 euros. '*160)+'\nReply with only the word READY.'
    began=time.perf_counter()
    result=gemma.chat(gemma.TARGET.stem,[{'role':'user','content':prompt}],
        options={'num_predict':16,'temperature':0})
    text=result['message']['content'].strip();elapsed=(time.perf_counter()-began)*1000
    assert text=='READY',text
    time.sleep(.02)
    with gemma.LOG_FILE.open('rb') as stream:
        stream.seek(offset);log=stream.read().decode(errors='replace')
    match=re.search(r'prompt eval time =\s*([\d.]+) ms /\s*(\d+) tokens',log)
    assert match,log[-1000:]
    follow_offset=gemma.LOG_FILE.stat().st_size
    began=time.perf_counter()
    follow=gemma.chat(gemma.TARGET.stem,[{'role':'user','content':prompt},
        {'role':'assistant','content':'READY'},{'role':'user','content':'Reply with only the word AGAIN.'}],
        options={'num_predict':16,'temperature':0})
    follow_ms=(time.perf_counter()-began)*1000
    assert follow['message']['content'].strip()=='AGAIN'
    time.sleep(.02)
    with gemma.LOG_FILE.open('rb') as stream:
        stream.seek(follow_offset);follow_log=stream.read().decode(errors='replace')
    follow_match=re.search(r'prompt eval time =\s*([\d.]+) ms /\s*(\d+) tokens',follow_log)
    assert follow_match and int(follow_match[2])<64,follow_log[-1000:]
    return dict(wall_ms=elapsed,prompt_eval_ms=float(match[1]),prompt_tokens=int(match[2]),answer=text,
        followup_ms=follow_ms,followup_new_prompt_tokens=int(follow_match[2]),live_prefix_reused=True)


def vision_cycle(runtime) -> dict:
    import pymupdf
    previous=gemma._process
    with pymupdf.open() as document:
        page=document.new_page(width=16,height=16)
        page.draw_rect(page.rect,color=(0,0,1),fill=(0,0,1))
        image=page.get_pixmap().tobytes('png')
    began=time.perf_counter()
    result=gemma.chat(gemma.TARGET.stem,[{'role':'user','content':'Name the dominant color in one word.',
        'images':[image]}],options={'num_predict':16,'temperature':0})
    answer=result['message']['content'].strip()
    assert answer.casefold().strip(' .!')=='blue',answer
    vision=gemma._process
    assert vision.pid!=previous.pid and previous.poll() is not None
    loaded=dict(ms=(time.perf_counter()-began)*1000,answer=answer,**runtime.snapshot())
    back=recover();assert gemma._process.pid!=vision.pid and vision.poll() is not None
    return dict(vision=loaded,text_recovery=back,after=runtime.snapshot(),old_processes_exited=True)


def run(mode: str, batches=(512,256)) -> None:
    target=ROOT/('benchmarks/inference-batch-results.json' if mode=='batches' else 'benchmarks/inference-cancel-results.json')
    if target.exists(): raise RuntimeError('Archive prior result before rerunning')
    report=dict(status='running',mode=mode,configurations=[],
        version=subprocess.check_output(['llama-server','--version'],text=True,stderr=subprocess.STDOUT).strip(),
        model=str(gemma.TARGET.relative_to(ROOT)),context=gemma.PROFILE.context,
        limits='Actual local_gemma chat/ensure/stop paths, isolated endpoint/PID/log/lock; original profile file/app untouched. Server task cancel-to-slot-release timestamps differ from client return and RPC-observed idle; not GPU hardware fence/energy. Model-mode switching is12B text+MTP versus12B vision, not26B/E2B profile changes or actual FLUX inference. Queued image handoff mocks only prompt composition/unused worker. Process RSS/charged footprint excludes other apps/OS services, not whole-app physical memory. Each runtime has256MiB new-swap/600s guard.')
    for batch in (batches if mode=='batches' else (None,)):
        rt=Runtime(batch=batch,cache_ram=0 if mode=='batches' else None);row=dict(batch_override=batch,cache_ram_override=0 if mode=='batches' else None,cancel=[],throughput=[],switches=[])
        report['configurations'].append(row)
        try:
            with rt:
                row['command']=gemma._server_command();row['load']=rt.start()
                for trial in range(3):
                    for phase in ('stream','nonstream','prefill'):
                        case=cancel_case(rt,phase);case['trial']=trial;row['cancel'].append(case)
                        target.write_text(json.dumps(report,indent=2)+'\n')
                        print(batch,trial,phase,case['native_cancel_to_release_ms'],flush=True)
                    row['throughput'].append(throughput())
                    if mode=='verify':
                        image=image_wait_case(rt);assert image['cancelled_without_stopping_chat']
                        queued=queued_mode_case(rt)
                        startup=startup_case(rt);assert not startup['owned_process_left_alive']
                        rt.start()
                        row['switches'].append(dict(image_wait=image,queued_mode=queued,startup=startup,
                            vision_cycle=vision_cycle(rt)))
                row['stop']=rt.stop();assert row['stop']['exited']
            row['resources']=rt.summary()
            if rt.reason: raise RuntimeError(rt.reason)
        except BaseException as exc:
            row['resources']=rt.summary();report.update(status='failed',error=repr(exc));raise
        finally: target.write_text(json.dumps(report,indent=2)+'\n')
    report['status']='complete'
    for row in report['configurations']:
        row['summary']={phase:statistics.median(c['native_cancel_to_release_ms'] for c in row['cancel'] if c['phase']==phase)
            for phase in ('stream','nonstream','prefill')}
        row['summary']['median_prompt_eval_ms']=statistics.median(r['prompt_eval_ms'] for r in row['throughput'])
    target.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('mode',choices=('batches','verify'))
    parser.add_argument('--batches',nargs='+',type=int,choices=(2048,512,256),default=[512,256])
    args=parser.parse_args();run(args.mode,args.batches)
