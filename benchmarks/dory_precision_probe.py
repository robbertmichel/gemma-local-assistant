"""Explicit Dory 2 capacity/liveness component; caller owns the exclusive job lease."""

import argparse
import dataclasses
import json
from pathlib import Path
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.coding_bundle_v2 import ROOT, private_json
from model_integrity import model_sha256
from benchmarks.coding_generation_v2 import collect
from benchmarks.dory_version_trial import configuration as selected
from benchmarks.inference_runtime import Runtime


def configuration(precision,cache):
    if type(precision) is not str or precision not in ('bf16','q5'):
        raise ValueError('Choose bf16 or q5 explicitly')
    if type(cache) is not str or cache not in ('last_loop','per_loop'):
        raise ValueError('Choose an explicit Dory 2 cache mode')
    provenance=json.loads((ROOT/'benchmarks/dory2-provenance.json').read_text())
    row=provenance['official' if precision=='bf16' else 'local_q5']
    asset=ROOT/'.native-runtime/dory2/assets'/row['file']
    _,_,base=selected('dory2');command=base.copy()
    command[command.index('--model')+1]=str(asset)
    command[command.index('--override-kv')+1]=(
        'dory2.num_loops=int:4,dory2.recurrent_kv_cache_mode=str:'+cache)
    return asset,row['sha256'],row.get('size'),command


def run(precision,cache,output):
    from inference_backends.routing import resident
    from benchmarks.inference_cases import Job,wait_busy,stop_job
    if output.exists():raise ValueError('Preserve earlier capacity evidence')
    if resident(gemma) is not None or gemma._healthy():
        raise RuntimeError('Exclusive controller must release the original worker first')
    asset,checksum,size,command=configuration(precision,cache)
    if asset.stat().st_size!=size or model_sha256(asset)!=checksum:
        raise ValueError('Dory 2 precision asset changed')
    profile=dataclasses.replace(gemma.PROFILE,directory=asset.parent,files=(asset.name,),
                                draft=None,projector=None,context=4096)
    def launch(*,vision=False):
        if vision:raise ValueError('Capacity probe is text only')
        return command.copy()
    record=dict(status='failed',precision=precision,cache=cache,loops=4,thinking=False,
        context=4096,model=asset.name,sha256=checksum,bytes=size,command=command,
        scope='Load, READY, active Stop and recovery only; no coding quality qualification.')
    try:
        with patch.multiple(gemma,PROFILE=profile,TARGET=asset,DRAFT=None,MMPROJ=None,
                            _server_command=launch),Runtime(http_timeout=30,deadline_seconds=710) as runtime:
            try:
                record['load']=runtime.start()
                def ready():
                    result=collect(runtime,prompt='Reply with only the word READY.',
                                   response_seconds=600,max_tokens=32)
                    if (result['finish_reason']!='stop' or result['answer'].strip()!='READY'
                            or result['private_reasoning_characters']):
                        raise RuntimeError('READY control incomplete or incorrect; no quality conclusion')
                    return result
                record['ready']=ready()
                # Keep the experimental target instead of applying daily task routing.
                with patch.object(gemma,'chat',gemma._chat):
                    job=Job()
                    try:
                        busy=wait_busy(runtime,job,min_decoded=1,timeout=60)
                        record['stop']=stop_job(runtime,job,busy,timeout=15)
                    finally:
                        job.cancelled.set();job.thread.join(timeout=5)
                record['recovery']=ready();record['status']='complete'
            finally:
                record['shutdown']=runtime.stop();record['resources']=runtime.summary()
                if runtime.reason:raise RuntimeError(runtime.reason)
    except BaseException as error:
        record.update(status='failed',error_type=type(error).__name__,error=str(error)[:250]);raise
    finally:private_json(output,record)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--precision',required=True,choices=('bf16','q5'))
    parser.add_argument('--cache',required=True,choices=('last_loop','per_loop'))
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args();output=args.output.resolve()
    if not output.is_relative_to(ROOT/'.native-runtime'):
        parser.error('Choose a fresh private output under .native-runtime')
    run(args.precision,args.cache,output)
