"""Summarise measured warm runs without hiding setup errors or format failures."""

import json
import re
from pathlib import Path
import statistics

HERE=Path(__file__).resolve().parent


def reference_pass(name, answer):
    if name=='amount':
        return bool(re.fullmatch(r'96(?:\.0+)?(?: euros)?\.?',answer.strip()))
    if name=='negation':
        return answer.strip() in {
            'Keep invoice A and do not delete it, but delete invoice B.',
            'Keep invoice A and delete only invoice B.',
            'Retain invoice A and delete only invoice B.',
        }
    if name not in ('json','document'): return None
    text=answer.strip()
    if text.startswith('```json') and text.endswith('```'): text=text[7:-3].strip()
    try: data=json.loads(text)
    except json.JSONDecodeError: return False
    if name=='json': return data==dict(name='apples',quantity=3)
    return (isinstance(data,dict) and set(data)=={'launch','approver','budget_euros'}
            and data['launch']=='Thursday' and data['budget_euros']==240
            and data['approver'] in ('Support','Support signs off'))


def median(rows, key):
    values=[row[key] for row in rows if isinstance(row.get(key),(int,float))]
    return statistics.median(values) if values else None


def summarize():
    results={}
    for path in sorted(HERE.glob('litert-*.json')):
        if path.name in ('litert-summary.json','litert-provenance.json'): continue
        data=json.loads(path.read_text())
        if not isinstance(data,dict) or 'runs' not in data: continue
        if 'backend' not in data: continue
        item={key:data.get(key) for key in ('backend','context','mtp','int8_kv','status','load_s','error','memory','cancel_s','after_cancel_answer')}
        item['completed_runs']=len(data['runs'])
        item['cases']={}
        for name in sorted({r['case'] for r in data['runs']}):
            rows=[r for r in data['runs'] if r['case']==name and r['iteration']>0]
            if not rows: continue
            rates=[]
            for row in rows:
                native=row.get('native',{})
                rate=native.get('last_decode_tokens_per_second',native.get('timings',{}).get('predicted_per_second'))
                if rate is not None: rates.append(rate)
            case=dict(samples=len(rows),median_wall_s=median(rows,'wall_s'),
                      median_ttft_s=median(rows,'ttft_s'),
                      median_end_to_end_s=median(rows,'end_to_end_s'),
                      median_decode_tps=statistics.median(rates) if rates else None,
                      unique_answers=list(dict.fromkeys(r['answer'] for r in rows)))
            if name in ('amount','negation','json','document'):
                case['reference_fact_passes']=sum(reference_pass(name,r['answer']) for r in rows)
            if name in ('json','document'):
                valid=0
                for row in rows:
                    try: json.loads(row['answer']);valid+=1
                    except json.JSONDecodeError: pass
                case['strict_json_passes']=valid
            item['cases'][name]=case
        results[path.name]=item
    guard_files=list((HERE.parent/'.native-runtime/litert-test').glob('*guard.json'))
    archived=HERE/'litert-summary.json'
    guards=json.loads(archived.read_text()).get('guards',{}) if not guard_files and archived.is_file() else {}
    for path in guard_files:
        guards[path.name]=json.loads(path.read_text())
    for guard in guards.values():
        if guard.get('stop_reason'):
            command=guard['command']
            target=Path(command[command.index('--output')+1]).name
            item=results.setdefault(target,dict(completed_runs=0,cases={},memory=None,load_s=None))
            if not guard_files and item.get('status')=='complete':
                continue  # An archived abort must not override a successful laptop rerun.
            item.update(status='aborted',error=guard['stop_reason'])
    summary=dict(results=results,guards=guards,
                 limitations=['Three warm repetitions per task in one loaded process; not independent hardware trials.',
                              'Different quantizations and output lengths; compare correctness and wall time as well as native rates.',
                              'Process RSS and charged physical footprint differ; external ANE/compiler services excluded.',
                              'Host swap is shared and not causal attribution. Energy and 8GB hardware not measured.'])
    (HERE/'litert-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    for name,item in results.items():
        case=item['cases'].get('generation',{})
        print(name,'runs',item['completed_runs'],'load',item['load_s'],
              'gen_s',case.get('median_wall_s'),'tps',case.get('median_decode_tps'),
              'memory',item['memory'],'error',item['error'])


if __name__=='__main__': summarize()
