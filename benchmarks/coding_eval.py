"""Evaluate pure function proposals in a bounded OS sandbox, never the app process."""

import ast
import builtins
import ctypes
import json
import os
from pathlib import Path
import re
import resource
import struct
import subprocess
import sys
import tempfile
import time

SAFE=('abs','all','any','bool','dict','enumerate','filter','int','isinstance','len','list','map',
      'max','min','range','reversed','set','sorted','str','sum','tuple','type','zip','next','iter','divmod','ord','chr','ValueError',
      'TypeError','IndexError','KeyError','Exception')
METHODS={'append','extend','get','items','keys','values','copy','split','isdigit','startswith',
         'endswith','lstrip','rstrip','strip','sort','pop','replace','join','count','index',
         'ljust','rjust','partition','rpartition','removeprefix','removesuffix','isdecimal',
         'isnumeric','isalnum','lower','upper','casefold','insert','setdefault','clear',
         'add','discard','remove','update','union','intersection','difference','issubset',
         'issuperset','reverse','find','rfind','isalpha','isspace','splitlines'}


def checked_code(answer: str,name: str) -> tuple[str,bool]:
    match=re.fullmatch(r'\s*```(?:python|py)?\s*\n([\s\S]*?)\n```\s*',answer)
    code=match[1] if match else answer
    if len(code)>12000:raise ValueError('Code exceeds12000characters')
    tree=ast.parse(code)
    if (len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef)
            or tree.body[0].name!=name or tree.body[0].decorator_list):
        raise ValueError('Expected only the requested function')
    functions={n.name for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)}
    for node in ast.walk(tree):
        if isinstance(node,(ast.Import,ast.ImportFrom,ast.ClassDef,ast.Global,ast.Nonlocal,ast.AsyncFunctionDef)):
            raise ValueError('Unsupported code construct')
        if isinstance(node,ast.Name) and node.id.startswith('__'):raise ValueError('Private name rejected')
        if isinstance(node,ast.Attribute) and node.attr not in METHODS:raise ValueError('Unsupported attribute')
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id not in (*SAFE,*functions):
            raise ValueError('Unsupported callable')
    return code,bool(match)


def worker(path: Path) -> None:
    resource.setrlimit(resource.RLIMIT_CPU,(2,2))
    resource.setrlimit(resource.RLIMIT_FSIZE,(1024**2,1024**2))
    resource.setrlimit(resource.RLIMIT_NOFILE,(32,32))
    resource.setrlimit(resource.RLIMIT_NPROC,(0,0))
    payload=json.loads(path.read_text());case=payload['case']
    code,fenced=checked_code(payload['answer'],case['function'])
    namespace={'__builtins__':{key:getattr(builtins,key) for key in SAFE}}
    exec(compile(code,'<candidate>','exec'),namespace)
    outcomes=[]
    for test in case['tests']:
        arguments=json.loads(json.dumps(test['args']));before=json.dumps(arguments,sort_keys=True)
        try:
            actual=namespace[case['function']](*arguments)
            passed='error' not in test and actual==test.get('expected')
        except Exception as error:
            passed=type(error).__name__==test.get('error')
        outcomes.append(bool(passed and json.dumps(arguments,sort_keys=True)==before))
    print(json.dumps({'status':'complete','passed':all(outcomes),'checks':outcomes,'fenced':fenced}))


def sandbox_policy(directory: Path) -> str:
    paths=[str(Path(sys.prefix).resolve()),str(directory)]
    read=' '.join('(subpath '+json.dumps(p)+')' for p in paths)
    # Keep macOS interpreter bootstrap access, then exclude user data and effects.
    return ('(version 1)(allow default)(deny network*)(deny process-fork)(deny file-write*)'
        '(deny file-read* (subpath "/Users") (subpath "/Volumes")'
        ' (subpath '+json.dumps(str(Path.home()))+'))(allow file-read-metadata)'
        '(allow file-read* '+read+' (literal '+json.dumps(str(Path(__file__).resolve()))+'))'
        '(allow file-write-data (literal "/dev/null"))')


def evaluate(answer: str,case: dict) -> dict:
    try:checked_code(answer,case['function'])
    except (ValueError,SyntaxError) as error:
        return {'status':'rejected','passed':False,'error':str(error)[:160]}
    with tempfile.TemporaryDirectory(prefix='gemma-code-',dir='/private/tmp') as temporary:
        directory=Path(temporary);payload=directory/'payload.json'
        payload.write_text(json.dumps({'answer':answer,'case':case}))
        command=['/usr/bin/sandbox-exec','-p',sandbox_policy(directory),sys.executable,
                 '-I','-S','-B',str(Path(__file__).resolve()),'--worker',str(payload)]
        process=subprocess.Popen(command,cwd=directory,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        began=time.monotonic();reason=None;peak=0;lib=ctypes.CDLL('/usr/lib/libproc.dylib')
        try:
            while process.poll() is None:
                buffer=ctypes.create_string_buffer(96)
                if lib.proc_pid_rusage(process.pid,0,buffer)==0:
                    peak=max(peak,struct.unpack_from('Q',buffer,64)[0])
                if peak>192*1024**2:reason='192MiB code-worker RSS limit'
                if time.monotonic()-began>5:reason='5-second code-worker deadline'
                if reason:process.kill();break
                time.sleep(.01)
            stdout,stderr=process.communicate(timeout=2)
        finally:
            if process.poll() is None:process.kill();process.wait(timeout=2)
        if reason or process.returncode:
            return {'status':'failed','passed':False,'error':reason or stderr.decode(errors='replace')[-300:],
                    'exitcode':process.returncode,'peak_worker_rss_bytes':peak}
        result=json.loads(stdout);result['peak_worker_rss_bytes']=peak
        return result


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--worker':worker(Path(sys.argv[2]))
    else:raise SystemExit('Use evaluate() from the benchmark; no candidate executes in this process')
