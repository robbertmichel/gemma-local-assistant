"""Compare PCM16 variation within unchanged synthesis and across wrappers."""

from array import array
import ast
import math
import subprocess
import wave

from benchmarks.inference_runtime import ROOT
from benchmarks.kokoro_lifecycle_worker import BASELINE


def pcm(item: dict) -> array:
    with wave.open(str(ROOT/item['path']), 'rb') as wav:
        if wav.getsampwidth()!=2: raise ValueError('Expected PCM16 WAV')
        return array('h', wav.readframes(wav.getnframes()))


def distance(first: dict, second: dict) -> dict:
    if first['wav_shape']!=second['wav_shape']: raise ValueError('WAV shape changed')
    deltas=[int(a)-int(b) for a,b in zip(pcm(first),pcm(second))]
    return dict(first=first['path'],second=second['path'],
        max_abs_lsb=max(map(abs,deltas),default=0),
        rms_lsb=math.sqrt(sum(d*d for d in deltas)/max(1,len(deltas))))


def compare(samples: list[dict]) -> dict:
    groups={};within=[];across=[];fresh=[]
    for sample in samples:
        if sample['kind']!='mlx': continue
        for row in sample['measurement']['rows']:
            pair=row['audio']
            within.append(distance(pair[0],pair[1]))
            groups[sample['trial'],row['cycle'],sample['version']]=pair[0]
    for trial,cycle,version in groups:
        if version=='baseline':
            across.append(distance(groups[trial,cycle,version],groups[trial,cycle,'fixed']))
    for version in ('baseline','fixed'):
        items=[item for (trial,cycle,v),item in groups.items() if v==version]
        fresh.extend(distance(a,b) for a,b in zip(items,items[1:]))
    def summary(rows):
        return dict(pairs=len(rows),max_abs_lsb=max(r['max_abs_lsb'] for r in rows),
            worst_rms_lsb=max(r['rms_lsb'] for r in rows),rows=rows)
    return dict(within_worker=summary(within),between_fresh_workers=summary(fresh),
        between_versions=summary(across),
        limits='PCM numerical differences, not independent pronunciation or listening qualification.')


def synthesis_source_unchanged() -> bool:
    sources=[subprocess.check_output(['git','show',f'{BASELINE}:voice_engine.py']),
             (ROOT/'voice_engine.py').read_bytes()]
    def functions(source):
        tree=ast.parse(source)
        voice=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='KokoroVoice')
        return {n.name:ast.dump(n,include_attributes=False) for n in voice.body
            if isinstance(n,ast.FunctionDef) and n.name in ('speak','_start_onnx','_onnx_wav')}
    return functions(sources[0])==functions(sources[1])


def ownership_summary(report: dict) -> dict:
    """Keep failed fidelity criteria visible; qualify only resource ownership."""
    import statistics
    result=dict(status='ownership_passed_audio_fidelity_unqualified',
        raw_status=report['status'],raw_error=report.get('error'),
        synthesis_methods_identical=synthesis_source_unchanged(),
        pcm_comparison=report['pcm_comparison'],pcm_limits=report['pcm_limits'],groups={})
    if len(report['samples'])!=12: raise ValueError('Expected12 completed sample groups')
    for kind in ('control','mlx'):
        for version in ('baseline','fixed'):
            samples=[s for s in report['samples'] if s['kind']==kind and s['version']==version]
            if len(samples)!=3 or any(s['returncode'] or s['guard_reason'] for s in samples):
                raise ValueError('Incomplete resource trial')
            measures=[s['measurement'] for s in samples]
            rows=[row for m in measures for row in m['rows']]
            expected=0 if version=='fixed' else (16 if kind=='control' else 3)
            if any(m['closed_wrappers_alive']!=expected for m in measures):
                raise ValueError('Ownership expectation failed')
            median=statistics.median
            data=dict(closed_wrappers_alive=expected,
                median_load_ms=median(r['load_ms'] for r in rows),
                median_close_ms=median(r['close_ms'] for r in rows),
                median_parent_peak_rss_bytes=median(m['parent_peak_rss_bytes'] for m in measures),
                median_largest_child_peak_rss_bytes=median(m['largest_child_peak_rss_bytes'] for m in measures),
                max_observed_swap_growth=max(max(s['swap_peak'],s['swap_after'])-s['swap_before'] for s in samples))
            if kind=='control':
                data.update(median_retained_bytes=median(m['traced_retained_bytes'] for m in measures),
                    median_traced_peak_bytes=median(m['traced_peak_bytes'] for m in measures))
            else:
                if not all(r['worker_exited'] and r['handles_closed'] for r in rows):
                    raise ValueError('Worker cleanup failed')
                data.update(median_first_synthesis_ms=median(r['audio'][0]['ms'] for r in rows),
                    median_second_synthesis_ms=median(r['audio'][1]['ms'] for r in rows))
            result['groups'][f'{kind}_{version}']=data
    return result


if __name__ == '__main__':
    import json
    from pathlib import Path
    import sys
    source=Path(sys.argv[1]);target=source.with_name('kokoro-lifecycle-summary.json')
    if target.exists(): raise RuntimeError('Archive prior summary before rerunning')
    result=ownership_summary(json.loads(source.read_text()))
    result['evidence']=str(source)
    result['limits']='Ownership-only acceptance. Exact/numerical audio checks failed, including unchanged baseline repeats. Synthetic ONNX allocation is not actual Intel model memory. MLX synthesis unchanged; no speed/whole-app memory or pronunciation claim.'
    result['model_build_info']=json.loads((ROOT/'models/kokoro-82m-v1.0-fp16/BUILD_INFO.json').read_text())
    target.write_text(json.dumps(result,indent=2)+'\n')
    print(result['status'])
