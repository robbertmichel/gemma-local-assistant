"""Shared fixed model/template probes, strict outputs and native stream timing."""

import base64
import json
from pathlib import Path
import time
from urllib.request import Request, urlopen
from model_transport import cancellable_response,open_cancellable

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/'benchmarks/model-qualification-cases.json'
CARD=ROOT/'benchmarks/model-qualification-card.png'
TOOL={'type':'function','function':{'name':'record_amount','description':'Record a supplied amount; benchmark stub, never executed.',
 'parameters':{'type':'object','properties':{'name':{'type':'string'},'euros':{'type':'integer'},'note':{'type':'string'}},
 'required':['name','euros','note'],'additionalProperties':False}}}


def messages(case, *, image_first=False):
    if case.get('vision'):
        image={'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(CARD.read_bytes()).decode()}}
        text={'type':'text','text':case['prompt']}
        return [{'role':'user','content':[image,text] if image_first else [text,image]}]
    if case.get('long_context'):
        content=('Archive receipt: NORA-13.\n'+
                 ''.join(f'Ledger entry {i}: value seven; status checked.\n' for i in range(800))+
                 '\nReturn only JSON with key receipt, copying the archive receipt from the beginning.')
        return [{'role':'user','content':content}]
    return case['messages']


def probe(base, case, *, image_first=False, sampling=None,cancelled=None):
    payload=dict(messages=messages(case,image_first=image_first),stream=True,max_tokens=160,
                 temperature=0,seed=42,cache_prompt=False,
                 chat_template_kwargs={'enable_thinking':False})
    if case.get('tool'): payload['tools']=[TOOL]
    payload.update(sampling or {})
    data=json.dumps(payload).encode()
    request=Request(base+'/v1/chat/completions',data=data,headers={'Content-Type':'application/json'})
    began=time.perf_counter();first=None;content='';reasoning='';calls={};native={};finish=None
    response_context=(urlopen(request,timeout=120) if cancelled is None else
                      open_cancellable(request,timeout=600,cancelled=cancelled))
    with response_context as response,cancellable_response(response,cancelled):
        for line in response:
            if cancelled is not None and cancelled.is_set():raise InterruptedError('Probe deadline reached')
            if not line.startswith(b'data: '):continue
            if line.strip()==b'data: [DONE]':break
            event=json.loads(line[6:])
            if 'error' in event:raise RuntimeError(str(event['error']))
            for key in ('timings','usage'):
                if key in event:native[key]=event[key]
            for choice in event.get('choices',[]):
                delta=choice.get('delta',{})
                if first is None and (delta.get('content') or delta.get('tool_calls')):first=time.perf_counter()-began
                content+=delta.get('content') or ''
                reasoning+=delta.get('reasoning_content') or delta.get('reasoning') or ''
                finish=choice.get('finish_reason') or finish
                for call in delta.get('tool_calls',[]):
                    row=calls.setdefault(call.get('index',0),{'id':'','name':'','arguments':''})
                    row['id']+=call.get('id') or ''
                    row['name']+=call.get('function',{}).get('name') or ''
                    row['arguments']+=call.get('function',{}).get('arguments') or ''
    return dict(id=case['id'],wall_ms=(time.perf_counter()-began)*1000,
                first_content_or_tool_ms=first*1000 if first is not None else None,
                answer=content,hidden_reasoning=reasoning,tool_calls=list(calls.values()),
                native=native,finish_reason=finish,image_first=image_first)


def assess(case, row):
    if row.get('hidden_reasoning') or row.get('finish_reason')=='length':return False
    if 'expected_text' in case:return row['answer'].strip()==case['expected_text']
    if 'expected_json' in case:
        try:return json.loads(row['answer'])==case['expected_json'] and not row['tool_calls']
        except ValueError:return False
    calls=row['tool_calls']
    if len(calls)!=1 or not calls[0]['id']:return False
    try: actual={'name':calls[0]['name'],'arguments':json.loads(calls[0]['arguments'])}
    except ValueError:return False
    return actual==case['expected_tool']
