"""Summarise preregistered routing gates without changing labels or thresholds."""

import hashlib
import json
import math
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parents[1]


def timing(rows):
    values=sorted(row['ms'] for row in rows if not row.get('skipped'))
    return dict(p50_ms=statistics.median(values),p95_ms=values[math.ceil(.95*len(values))-1])


def main():
    fixture=json.loads((ROOT/'benchmarks/decision-maker-cases.json').read_text())
    held={row['id'] for row in fixture['cases'] if row['split']=='held_out'}
    candidate=[]
    for trial in range(1,4):
        data=json.loads((ROOT/f'benchmarks/decision-cpu-{trial}-measurement.json').read_text())
        resource=json.loads((ROOT/f'benchmarks/decision-cpu-{trial}.json').read_text())
        rows=[row for row in data['rows'] if row['phase']=='prewarmed_1' and not row.get('skipped')]
        clear=[row for row in rows if row['id'] in held]
        candidate.append(dict(trial=trial,import_ms=data['import_ms'],load_ms=data['load_ms'],
            prewarm_ms=data['prewarm_ms'],**timing(rows),
            clear_correct=sum(row['prediction']==row['expected'] for row in clear),clear_total=len(clear),
            raw_clear_correct=sum(row['raw']['selected_key']==row['expected'] for row in clear),
            failures=[row['id'] for row in rows if row['prediction']!=row['expected']],
            overflow=data['overflow'],resources=resource))
    baseline=json.loads((ROOT/'benchmarks/decision-baseline.json').read_text())
    groups=[]
    for group in baseline['groups']:
        phases={}
        for phase in ('baseline','candidate_full_path'):
            rows=[row for row in group['rows'] if row['phase']==phase]
            if not rows: continue
            clear=[row for row in rows if row['id'] in held]
            phases[phase]=dict(complete=len(rows)==len(fixture['cases']),evaluated_cases=len(rows),**timing(rows),clear_correct=sum(row['prediction']==row['expected'] for row in clear),
                clear_total=len(clear),permission_off_skipped=all(row.get('skipped') for row in rows if row['id']=='permission-off'))
        groups.append(dict(trial=group['trial'],phases=phases,failure=group.get('failure'),coexistence=group.get('coexistence'),resources=group['resources']))
    report=dict(status='comparison_complete_not_adopted',reason='Candidate fails all12clear held-out acceptance; retain existing route/query fallback. Baseline unbounded-call failure separately preserved; bounded64token baseline is diagnostic, not unchanged production timing.',
        fixture_sha256=hashlib.sha256((ROOT/'benchmarks/decision-maker-cases.json').read_bytes()).hexdigest(),
        sdk='mediapipe==1.5.0',dependencies=(ROOT/'.native-runtime/decision-maker/requirements.lock').read_text().splitlines(),
        candidate=candidate,baseline=groups,
        limits='Zero-shot descriptions/thresholds frozen before inference. No held-out tuning, fitted-head training, browsing, tool execution, private inputs or production dependency/config change. Native network denied for candidate including telemetry. RSS/charged overlap and host available is not physical app ownership. Intel/8GiB/full UI/energy not qualified.')
    (ROOT/'benchmarks/decision-summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
