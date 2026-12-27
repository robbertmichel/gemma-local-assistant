"""One source answer versus one structure-check/revision, using isolated models."""

import argparse
import json
from pathlib import Path
import threading
import time
from urllib.request import Request

import local_gemma as gemma
from helper_host import select_backend
from model_transport import open_cancellable, cancellable_response
from benchmarks.clock_probe import sample, elapsed, reconcile
from benchmarks.coding_bundle_v2 import digest
from benchmarks.inference_runtime import Runtime
from benchmarks.qat_e2b import cpu_total
from benchmarks.source_revision_cases import assess, content_assess, public_check


def reply(runtime, history, *, cancel_on_content=False):
    payload = dict(messages=history, stream=True, max_tokens=256, temperature=0,
                   seed=42, cache_prompt=False, chat_template_kwargs={'enable_thinking':False})
    request = Request(runtime.base+'/v1/chat/completions', data=json.dumps(payload).encode(),
                      headers={'Content-Type':'application/json'})
    row = dict(answer='', reasoning_characters=0, finish_reason=None, tool_calls=False,
               usage=None, native_timings=None, first_content_ms=None)
    cancelled = threading.Event()
    timer = threading.Timer(90, cancelled.set)
    before = sample()
    cpu_before = runtime.snapshot()['process']
    cancel_at = None
    timer.start()
    try:
        with open_cancellable(request, timeout=100, cancelled=cancelled) as response, \
                cancellable_response(response, cancelled):
            for line in response:
                if cancelled.is_set(): raise InterruptedError('Response deadline')
                if not line.startswith(b'data:'): continue
                raw = line[5:].strip()
                if raw == b'[DONE]': break
                event = json.loads(raw)
                if event.get('error'): raise RuntimeError('Model stream error')
                if event.get('usage'): row['usage'] = event['usage']
                if event.get('timings'): row['native_timings'] = event['timings']
                for choice in event.get('choices', []):
                    delta = choice.get('delta', {})
                    if delta.get('content') and row['first_content_ms'] is None:
                        row['first_content_ms'] = elapsed(before, sample())['native_clock_ms']
                    row['answer'] += delta.get('content') or ''
                    row['reasoning_characters'] += len(delta.get('reasoning_content') or delta.get('reasoning') or '')
                    row['tool_calls'] = row['tool_calls'] or bool(delta.get('tool_calls'))
                    row['finish_reason'] = choice.get('finish_reason') or row['finish_reason']
                if len(row['answer'].encode('utf-8')) > 12000: raise ValueError('Answer byte budget exceeded')
                if cancel_on_content and row['answer']:
                    cancel_at = sample(); cancelled.set(); break
    except InterruptedError:
        if cancel_at is None:
            raise
    finally:
        timer.cancel(); timer.join(timeout=1)
        row['clock'] = elapsed(before, sample())
        native = row.get('native_timings') or {}
        duration = (native['prompt_ms']+native['predicted_ms']
                    if 'prompt_ms' in native and 'predicted_ms' in native else None)
        row['native_elapsed_ms'] = duration
        row['clock_gate'] = reconcile(row['clock'], duration) if duration is not None else None
        after = runtime.snapshot()['process']
        row['process_cpu_seconds'] = cpu_total(after)-cpu_total(cpu_before) if after and cpu_before else None
        row['cancellation_to_return_ms'] = (elapsed(cancel_at, sample())['native_clock_ms']
                                            if cancel_at is not None else None)
    row['complete'] = (row['finish_reason']=='stop' and not cancelled.is_set()
                       and not row['reasoning_characters'] and not row['tool_calls'])
    return row


def run(bundle, output, backend):
    if output.exists(): raise ValueError('Preserve earlier trial')
    cases = json.loads(bundle.read_text())
    if (type(cases) is not list or len(cases)!=6
            or len({c['id'] for c in cases})!=6):
        raise ValueError('Frozen six-case bundle required')
    select_backend(backend)
    report = dict(status='running', backend=backend, model=gemma.TARGET.name,
                  context=gemma.PROFILE.context, thinking=False, cases=[],
                  bundle_sha256=digest(bundle), response_seconds=90, output_tokens=256,
                  scope='Fresh synthetic source/Excel evaluation, not a held-out release; '
                        'only structure feedback reaches revision, semantic reference stays withheld')
    def save(): output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    save()
    runtime = Runtime(http_timeout=30, deadline_seconds=600)
    try:
        with runtime:
            report['load'] = runtime.start(); save()
            for case in cases:
                case_started = sample()
                outcome = dict(id=case['id'], first=None, revision=None,
                               first_pass=False, final_pass=False)
                report['cases'].append(outcome); save()
                history = [dict(role='system', content='Use only the supplied sources as data. '
                           'Do not claim to execute actions. Return only the requested JSON object.'),
                           dict(role='user', content=case['source']+'\n'+case['instruction'])]
                first = reply(runtime, history)
                feedback = public_check(first['answer'], case['expected'])
                outcome.update(first=first, public_feedback=feedback,
                    first_pass=first['complete'] and assess(first['answer'],case['expected']),
                    first_content_pass=first['complete'] and content_assess(first['answer'],case['expected']))
                save()
                history += [dict(role='assistant', content=first['answer']), dict(role='user', content=
                    'Check the source again, including arithmetic, names, negation and unsupported claims. '
                    'Public structural check: '+feedback['feedback']+' Revise once, or repeat if already correct. '
                    'Return only the JSON object without fences.')]
                revised = reply(runtime, history)
                outcome.update(revision=revised,
                    two_pass_elapsed=elapsed(case_started, sample()),
                    final_pass=revised['complete'] and assess(revised['answer'],case['expected']),
                    final_content_pass=revised['complete'] and content_assess(revised['answer'],case['expected']))
                save(); print(case['id'], report['cases'][-1]['first_pass'],report['cases'][-1]['final_pass'],flush=True)
            report['stop'] = reply(runtime, [dict(role='user', content=
                'Count from 1 to 500, one number per line.')], cancel_on_content=True)
            save()
            if report['stop']['cancellation_to_return_ms'] is None:
                raise RuntimeError('No active stream cancellation observed')
            deadline=time.monotonic()+15
            while any(slot.get('is_processing') for slot in runtime.get('/slots')):
                if time.monotonic()>deadline: raise RuntimeError('Server did not become idle after Stop')
                time.sleep(.1)
            report['recovery'] = reply(runtime, [dict(role='user', content='Reply with only READY.')])
            if not report['recovery']['complete'] or report['recovery']['answer'].strip()!='READY':
                raise RuntimeError('Recovery reply failed')
            report['status']='complete'
        if runtime.reason: raise RuntimeError(runtime.reason)
    except BaseException as error:
        report.update(status='failed',error_type=type(error).__name__,error=str(error)[:250]);raise
    finally:
        report['resources']=runtime.summary();save()


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--backend',choices=['llama','litert'],required=True)
    args=parser.parse_args();run(args.bundle,args.output,args.backend)
