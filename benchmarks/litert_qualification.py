"""Guarded SDK qualification; no production backend or tool execution changes."""

import argparse
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import resource
import threading
import time
from benchmarks.model_probe import CARD,FIXTURE,TOOL,assess,messages
from benchmarks.litert_messages import sdk_messages
from benchmarks.qat_summary import content_diagnostic

ROOT=Path(__file__).resolve().parents[1]


def cpu_seconds() -> float:
    usage=resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_utime+usage.ru_stime


def definitions(case: dict) -> list[dict]:
    if case.get('tool'):return [TOOL]
    names={call['function']['name'] for message in case.get('messages',[])
           for call in message.get('tool_calls',[])}
    return [{'type':'function','function':{'name':name,'description':'Synthetic host-owned stub; never execute.',
             'parameters':{'type':'object','properties':({'name':{'type':'string'}} if name=='lookup_count' else {}),
                           'additionalProperties':False}}}
            for name in sorted(names)]


def stub(lm,definition):
    class Stub(lm.Tool):
        def get_tool_description(self):return definition
        def execute(self,param):raise RuntimeError('Automatic SDK tool execution is forbidden')
    return Stub()


def parallel_tools() -> list[dict]:
    calls=[{'id':identifier,'type':'function','function':{'name':'lookup_count','arguments':json.dumps({'name':name})}}
           for identifier,name in (('cedar','Cedar'),('pine','Pine'))]
    results=[{'role':'tool','tool_call_id':identifier,'content':json.dumps({'count':count})}
             for identifier,count in (('cedar',7),('pine',19))]
    return [{'id':'parallel-'+order,'messages':[
        {'role':'user','content':'Look up the counts for Cedar and Pine.'},
        {'role':'assistant','content':'','tool_calls':calls}]+replies+[
        {'role':'user','content':'Using only those tool results, return JSON with integer keys Cedar and Pine.'}],
        'expected_json':{'Cedar':7,'Pine':19}} for order,replies in
        (('forward',results),('reverse',list(reversed(results))))]


def payload(case: dict,long_rows: int) -> list[dict]:
    if case.get('vision'):
        return [{'role':'user','content':[{'type':'image','path':str(CARD)},
                                         {'type':'text','text':case['prompt']}]}]
    if case.get('long_context'):
        text=('Archive receipt: NORA-13.\n'+
              ''.join(f'Ledger entry {i}: value seven; status checked.\n' for i in range(long_rows))+
              '\nReturn only JSON with key receipt, copying the archive receipt from the beginning.')
        return [{'role':'user','content':text}]
    return messages(case)


def infer(lm,engine,case: dict,*,long_rows=200,cancel_first=False) -> dict:
    history=sdk_messages(payload(case,long_rows));before=cpu_seconds();began=time.perf_counter()
    row={'id':case['id'],'answer':'','hidden_reasoning':'','tool_calls':[],
         'hidden_reasoning_characters':0,'finish_reason':None}
    first=None;cancelled_at=None;deadline=threading.Event()
    with engine.create_conversation(messages=history[:-1],
            tools=[stub(lm,definition) for definition in definitions(case)],automatic_tool_calling=False,
            sampler_config=lm.SamplerConfig(temperature=0,top_k=1,seed=42),
            thinking_config=lm.ThinkingConfig(enable_thinking=False),max_output_tokens=160) as conversation:
        def expire():deadline.set();conversation.cancel_process()
        timer=threading.Timer(90,expire);timer.daemon=True;timer.start()
        try:
            for chunk in conversation.send_message_stream(history[-1]):
                text=str(chunk)
                if (text or chunk.tool_calls) and first is None:first=time.perf_counter()
                row['answer']+=text
                row['hidden_reasoning_characters']+=sum(len(value) for value in chunk.channels.values())
                for call in chunk.tool_calls:
                    identifier=call.id or f"host_{case['id']}_{len(row['tool_calls'])}"
                    row['tool_calls'].append({'id':identifier,'provider_id':call.id,
                        'name':call.name,'arguments':json.dumps(call.arguments)})
                row['finish_reason']=chunk.finish_reason or row['finish_reason']
                if cancel_first and (text or chunk.tool_calls) and cancelled_at is None:
                    cancelled_at=time.perf_counter();conversation.cancel_process()
            row['tokens_after']=conversation.token_count
            row['native']=dataclasses.asdict(conversation.get_benchmark_info())
        finally:timer.cancel();timer.join(timeout=1)
    row['wall_ms']=(time.perf_counter()-began)*1000
    row['input_text_tokens']=case.get('input_text_tokens')
    row['first_content_ms']=(first-began)*1000 if first else None
    row['cancel_to_return_ms']=(time.perf_counter()-cancelled_at)*1000 if cancelled_at else None
    row['deadline_reached']=deadline.is_set()
    if row['hidden_reasoning_characters']:row['hidden_reasoning']='present'
    row['complete']=row['finish_reason']=='stop' and not row['deadline_reached']
    row['passed']=row['complete'] and assess(case,row) if not cancel_first else False
    row['fenced_content_passed']=row['complete'] and content_diagnostic(case,row) if not cancel_first else False
    row['native_cpu_seconds']=cpu_seconds()-before
    return row


def near_capacity(engine,context: int) -> dict:
    prefix='Archive receipt: NORA-13.\n';suffix='\nReturn only JSON with key receipt from the archive receipt.'
    target=context-512;low=0;high=context
    while low<high:
        middle=(low+high+1)//2
        if len(engine.tokenize(prefix+'Checked ledger. '*middle+suffix))<=target:low=middle
        else:high=middle-1
    text=prefix+'Checked ledger. '*low+suffix
    return {'id':'near-capacity','messages':[{'role':'user','content':text}],
            'expected_json':{'receipt':'NORA-13'},'input_text_tokens':len(engine.tokenize(text))}


def voice_overlap(lm,engine,long_rows):
    import base64,io,wave
    from concurrent.futures import ThreadPoolExecutor
    from gemma_config import setting
    from voice.retention import acquire_voice,release_idle,warm_enabled,_POOL
    voice=acquire_voice(voice=setting('tts','voice'),speed=float(setting('tts','speed')))
    worker=voice.engine.worker;result={'expected_retention':warm_enabled()}
    try:
        voice.speak('Ready.',True)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(voice.speak,'Nora paid thirteen euros, not thirty. The meeting starts at three thirty.',True)
            case=next(case for case in json.loads(FIXTURE.read_text())['cases'] if case['id']=='arithmetic')
            result['chat']=infer(lm,engine,case,long_rows=long_rows)
            encoded=future.result(timeout=120)
        with wave.open(io.BytesIO(base64.b64decode(encoded,validate=True)),'rb') as wav:
            result['audio_shape']=[wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getnframes()]
        if result['audio_shape'][:3]!=[1,2,24000] or not result['audio_shape'][3]:
            raise RuntimeError('Invalid Kokoro audio')
    finally:
        voice.close();result['retained_after_reply']=_POOL.idle is voice.engine;release_idle()
        result['cleaned_up']=(voice.engine.engine is None if worker is None else
            worker.poll() is not None and all(stream.closed for stream in
                (worker.stdin,worker.stdout,voice.engine.worker_log)))
    if not result['cleaned_up'] or result['retained_after_reply']!=result['expected_retention']:
        raise RuntimeError('Kokoro cleanup/retention mismatch')
    result['scope']='Existing Kokoro lease/worker plus in-process SDK generation; not browser/HTTP integration'
    return result


def run(args) -> None:
    import litert_lm as lm
    from benchmarks.litert_e2b import Memory
    if args.output.exists():raise ValueError('Preserve earlier results')
    manifest=json.loads((ROOT/'benchmarks/litert-provenance.json').read_text())
    expected=next(row for row in manifest['models']+manifest['larger_models'] if row['file']==args.model.name)
    digest=hashlib.sha256()
    with args.model.open('rb') as stream:
        for chunk in iter(lambda:stream.read(8*1024**2),b''):digest.update(chunk)
    if digest.hexdigest()!=expected['sha256'] or args.model.stat().st_size!=expected['bytes']:
        raise ValueError('Pinned asset verification failed')
    result={'status':'running','backend':args.backend,'context':args.context,'mtp':True,
            'model':args.model.name,'long_context_rows':args.long_rows,'rows':[],
            'tool_bridge':'Host validates/canonicalises IDs, emits SDK typed responses and assigns missing response IDs; SDK never executes tools',
            'cpu_scope':'SDK process threads; external OS/ANE services and Kokoro children excluded, not energy',
            'scope':'SDK/app-owned tool stubs, Kokoro worker overlap; browser routes and energy not qualified'}
    def save():args.output.write_text(json.dumps(result,indent=2,default=str)+'\n')
    cache=args.output.parent/'cache';cache.mkdir(parents=True,exist_ok=True)
    save();memory=Memory();began=time.perf_counter()
    try:
        with lm.Engine(str(args.model),backend=getattr(lm.Backend,args.backend.upper())(),
                max_num_tokens=args.context,vision_backend=lm.Backend.GPU(),audio_backend=lm.Backend.CPU(),
                cache_dir=str(cache.resolve()),enable_benchmark=True,
                enable_speculative_decoding=True) as engine:
            result['ready_ms']=(time.perf_counter()-began)*1000;save()
            cases=json.loads(FIXTURE.read_text())['cases']+parallel_tools()+[near_capacity(engine,args.context)]
            for case in cases:
                try:row=infer(lm,engine,case,long_rows=args.long_rows)
                except Exception as error:row={'id':case['id'],'passed':False,'error':str(error),'error_type':type(error).__name__}
                result['rows'].append(row);save();print(case['id'],row['passed'],flush=True)
            count={'id':'cancel','messages':[{'role':'user','content':'Count from1 to500, one number per line.'}]}
            result['cancel']=infer(lm,engine,count,cancel_first=True)
            ready={'id':'ready','messages':[{'role':'user','content':'Reply with only READY.'}],'expected_text':'READY'}
            result['recovery']=infer(lm,engine,ready)
            result['voice']=voice_overlap(lm,engine,args.long_rows);save()
        result['status']='complete'
    except Exception as error:
        result.update(status='failed',error=str(error),error_type=type(error).__name__);raise
    finally:
        result['memory']=memory.finish();result['elapsed_seconds']=time.perf_counter()-began;save()


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',type=Path,required=True)
    parser.add_argument('--backend',choices=('npu','gpu'),required=True)
    parser.add_argument('--context',type=int,choices=(8192,16384),required=True)
    parser.add_argument('--long-rows',type=int,choices=(200,800),default=200)
    parser.add_argument('--output',type=Path,required=True)
    run(parser.parse_args())


if __name__=='__main__':main()
