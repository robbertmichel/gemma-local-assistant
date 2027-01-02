"""Benchmark-only Native reasoning/speculation controls; no default changes."""
from contextlib import contextmanager
import dataclasses
import json
from unittest.mock import patch

import local_gemma as gemma
from benchmarks import role_probe
from benchmarks.inference_runtime import Runtime

DRAFTS=(0,1,2,4)
BUDGETS=(-1,512,1024,1536)
SAMPLING=dict(temperature=0,seed=42,top_k=64,top_p=.95,min_p=0,
              repeat_penalty=1.0,cache_prompt=False)
OUTPUT_TOKENS=6144


def policy(draft,thinking,budget=-1,context=16384):
    if (type(draft) is not int or draft not in DRAFTS or type(thinking) is not bool
            or type(budget) is not int or budget not in BUDGETS
            or type(context) is not int or context not in (8192,16384)
            or (not thinking and budget!=-1)):
        raise ValueError('Use declared draft/thinking/budget/context controls')
    return dict(draft=draft,thinking=thinking,budget=budget,context=context)


def command(original,options):
    options=policy(**options)
    result=list(original)
    values={'--spec-type','--spec-draft-model','--spec-draft-n-max','--spec-draft-ngl',
            '--cache-type-k','--cache-type-v','--reasoning-format','--reasoning',
            '--reasoning-budget'}
    for flag in values:
        if result.count(flag)>1:raise ValueError('Duplicate controlled launch flag')
        if flag in result:
            i=result.index(flag)
            if i+1==len(result) or result[i+1].startswith('--'):
                raise ValueError('Missing controlled launch value')
            if flag.startswith('--spec-') and options['draft']:
                if flag=='--spec-draft-n-max':result[i+1]=str(options['draft'])
                continue
            del result[i:i+2]
    for flag,expected in (('--ctx-size',str(options['context'])),('--flash-attn','on'),
                          ('--batch-size','256'),('--ubatch-size','256')):
        if result.count(flag)!=1 or result[result.index(flag)+1]!=expected:
            raise ValueError('Unmatched fixed launch policy: '+flag)
    if options['draft'] and not all(flag in result for flag in
            ('--spec-type','--spec-draft-model','--spec-draft-n-max','--spec-draft-ngl')):
        raise ValueError('Matching draft configuration missing')
    return result+['--cache-type-k','f16','--cache-type-v','f16',
        '--reasoning-format','deepseek','--reasoning','on' if options['thinking'] else 'off',
        '--reasoning-budget',str(options['budget'])]


@contextmanager
def configured(options):
    options=policy(**options)
    native=dataclasses.replace(gemma.PROFILES['medium'],context=options['context'])
    if gemma.CPU_ONLY or not native.draft or not native.target.is_file():
        raise ValueError('Prepared M5 Native 12B and matching draft required')
    original=gemma._server_command
    def launch(*,vision=False):
        if vision:raise ValueError('Text-only thinking experiment')
        return command(original(vision=False),options)
    with patch.multiple(gemma,PROFILE=native,TARGET=native.target,
            DRAFT=native.directory/native.draft,MMPROJ=native.directory/native.projector,
            _server_command=launch):
        yield


class CheckedRuntime(Runtime):
    def start(self,**kwargs):
        try:
            return super().start(**kwargs)
        finally:
            self.owned_process=gemma._process

    def _guard(self):
        try:
            super()._guard()
        except Exception as error:
            self.reason='Resource observer failed: '+type(error).__name__
            process=gemma._process
            if process and process.poll() is None:process.kill()


def payload(case,model,effort,tokens):
    body=dict(SAMPLING,messages=case['messages'],stream=True,
        stream_options={'include_usage':True},max_tokens=tokens,
        chat_template_kwargs={'enable_thinking':effort=='low'})
    for name in ('tools','tool_choice','response_format'):
        if name in case:body[name]=case[name]
    if effort not in ('none','low') or type(tokens) is not int or not 1<=tokens<=OUTPUT_TOKENS:
        raise ValueError('Invalid request policy')
    return json.dumps(body,allow_nan=False).encode()


_consume=role_probe.consume


def consume(row,calls,raw,elapsed):
    previous=row['reasoning_characters']
    _consume(row,calls,raw,elapsed)
    if row['reasoning_characters']>previous and row.get('first_reasoning_ms') is None:
        row['first_reasoning_ms']=elapsed
    for key in ('timings','metrics'):
        if key in raw:
            if type(raw[key]) is not dict:raise ValueError('Malformed native timing object')
            row[key]=json.loads(json.dumps(raw[key],allow_nan=False))
    for choice in raw.get('choices',[]):
        if choice.get('delta',{}).get('content'):row['last_content_ms']=elapsed


def post(base,path,body):
    from urllib.request import Request,urlopen
    request=Request(base+path,data=json.dumps(body,allow_nan=False).encode(),
                    headers={'Content-Type':'application/json'})
    with urlopen(request,timeout=30) as response:raw=response.read(2*1024**2+1)
    if len(raw)>2*1024**2:raise ValueError('Native diagnostic response too large')
    return json.loads(raw)


def rendered(runtime,case,thinking,tokens):
    request=json.loads(payload(case,'unused','low' if thinking else 'none',tokens))
    value=post(runtime.base,'/apply-template',request).get('prompt')
    if type(value) is not str or len(value.encode())>65536:
        raise ValueError('Missing or oversized rendered prompt')
    counted=post(runtime.base,'/tokenize',dict(content=value,add_special=True,parse_special=True)).get('tokens')
    if type(counted) is not list or any(type(n) is not int for n in counted):
        raise ValueError('Missing exact native tokenization')
    if len(counted)+64+tokens>gemma.PROFILE.context:
        raise ValueError('Rendered prompt exceeds declared context; never truncate')
    return dict(prompt=value,input_tokens=len(counted),output_budget=tokens)


def probe(runtime,case,thinking,*,seconds=600,tokens=OUTPUT_TOKENS):
    from benchmarks.inference_runtime import footprint
    from benchmarks.programming_trial import quiet
    if type(thinking) is not bool:raise ValueError('Exact thinking boolean required')
    prompt=rendered(runtime,case,thinking,tokens)
    process=gemma._process
    before=footprint(process.pid)
    if not before:raise RuntimeError('Native CPU/resource counters missing')
    with patch.object(role_probe,'payload',payload),patch.object(role_probe,'consume',consume):
        row=role_probe.probe(runtime.base,case,'unused','low' if thinking else 'none',
                             seconds=seconds,tokens=tokens)
    quiet(runtime)
    after=footprint(process.pid)
    if not after or runtime.reason:raise RuntimeError(runtime.reason or 'CPU counters lost')
    row.update(rendered=prompt,declared_thinking=thinking,server_tree_cpu_seconds=sum(
        after[k]-before[k] for k in ('user_cpu_seconds','system_cpu_seconds')))
    if not thinking and row['reasoning_characters']:
        row.update(error_type='UnexpectedReasoning',finish_reason=None)
    return row
