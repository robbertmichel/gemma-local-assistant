"""Run the matching GGUF workload in a private llama.cpp server."""

import argparse
import json
from pathlib import Path
import subprocess
import time
import urllib.request

from benchmarks.litert_e2b import CASES, Memory, ROOT, STORE

BASE='http://127.0.0.1:18089'
SYSTEM='Follow the user instructions precisely. Answer in English.'


def request(path, data=None):
    body=None if data is None else json.dumps(data).encode()
    return urllib.request.urlopen(urllib.request.Request(
        BASE+path, data=body, headers={'Content-Type':'application/json'}), timeout=120)


def run(model, context, output, draft=None, iterations=4):
    result=dict(backend='llama-metal', model=str(model), context=context,
                max_output=160, mtp=bool(draft), runs=[])
    command=['llama-server','--model',str(model),'--ctx-size',str(context),
             '--host','127.0.0.1','--port','18089','--parallel','1',
             '--gpu-layers','all','--flash-attn','on','--jinja','--no-webui',
             '--no-mmproj',
             '--cache-reuse','0','--slot-prompt-similarity','1.0']
    if draft: command+=['--spec-type','draft-mtp','--spec-draft-model',str(draft),
                         '--spec-draft-n-max','2','--spec-draft-ngl','all']
    result['command']=command
    if context==8192: command+=['--cache-type-k','q8_0','--cache-type-v','q8_0']
    result['status']='starting'
    output.write_text(json.dumps(result,indent=2)+'\n')
    begin=time.monotonic()
    with (STORE/'llama.log').open('w') as log:
        process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT)
    memory=Memory(process.pid)
    try:
        while time.monotonic()-begin<120:
            if process.poll() is not None: raise RuntimeError('llama-server exited; see isolated llama.log')
            try:
                with request('/health') as response:
                    if json.load(response).get('status')=='ok': break
            except Exception: time.sleep(.2)
        else: raise TimeoutError('llama startup exceeded 120s')
        result['load_s']=time.monotonic()-begin
        result['status']='running'
        output.write_text(json.dumps(result,indent=2)+'\n')
        for iteration in range(iterations):
            for name,prompt in CASES.items():
                payload=dict(messages=[dict(role='system',content=SYSTEM),
                                       dict(role='user',content=prompt)],
                             max_tokens=160,temperature=0,top_k=1,seed=42,stream=True,
                             cache_prompt=False,chat_template_kwargs=dict(enable_thinking=False))
                start=time.monotonic(); first=None; answer=''; native={}
                with request('/v1/chat/completions',payload) as response:
                    for line in response:
                        if not line.startswith(b'data: '): continue
                        if line.strip()==b'data: [DONE]': break
                        item=json.loads(line[6:])
                        if 'error' in item: raise RuntimeError(str(item['error']))
                        choices=item.get('choices') or [{}]
                        text=choices[0].get('delta',{}).get('content') or ''
                        if text and first is None: first=time.monotonic()-start
                        answer+=text
                        for key in ('timings','usage'):
                            if key in item: native[key]=item[key]
                row=dict(case=name,iteration=iteration,wall_s=time.monotonic()-start,
                         ttft_s=first,answer=answer,native=native)
                result['runs'].append(row)
                output.write_text(json.dumps(result,indent=2)+'\n')
                print(name,iteration,row['wall_s'],flush=True)
    except Exception as error: result['error']=repr(error)
    finally:
        result['memory']=memory.finish()
        process.terminate()
        try: process.wait(timeout=10)
        except subprocess.TimeoutExpired: process.kill(); process.wait()
        result['exitcode']=process.returncode
        result['status']='error' if 'error' in result else 'complete'
        output.write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',type=Path,default=STORE/'gemma-4-E2B-it-Q4_K_M.gguf')
    parser.add_argument('--context',type=int,default=8192)
    parser.add_argument('--draft',type=Path)
    parser.add_argument('--iterations',type=int,default=4)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    run(args.model,args.context,args.output,args.draft,args.iterations)
