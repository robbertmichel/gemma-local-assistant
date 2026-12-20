"""Keep strict adoption gates separate from fenced-JSON content diagnostics."""

import json
from pathlib import Path
import re
import statistics

ROOT=Path(__file__).resolve().parents[1]


def content_diagnostic(case,row):
    if row.get('hidden_reasoning') or row.get('finish_reason')=='length':return False
    if 'expected_json' in case:
        text=row['answer'];match=re.fullmatch(r'\s*```(?:json)?\s*([\s\S]*?)\s*```\s*',text)
        try:return json.loads(match[1] if match else text)==case['expected_json']
        except ValueError:return False
    return row['passed']


def main():
    data=json.loads((ROOT/'benchmarks/qat-comparison.json').read_text())
    cases={case['id']:case for case in json.loads((ROOT/'benchmarks/model-qualification-cases.json').read_text())['cases']}
    summary={'status':data['status'],'strict_gate':'All critical primary cases pass; no relaxation for adoption.',
        'content_diagnostic':'Additionally strip one exact enclosing Markdown JSON fence, for content comparison only; never turns a strict failure into an adoption pass.',
        'stacks':{},'failures':[]}
    for name in ('q5','qat'):
        groups=[g for g in data['groups'] if g['model']==name]
        if not groups:continue
        rows=[r for g in groups for r in g['rows']]
        bycase={}
        for case in cases:
            samples=[r for r in rows if r['id']==case]
            if not samples:continue
            bycase[case]=dict(samples=len(samples),strict_passes=sum(r['passed'] for r in samples),
                content_diagnostic_passes=sum(content_diagnostic(cases[case],r) for r in samples),
                median_wall_ms=statistics.median(r['wall_ms'] for r in samples),
                median_first_content_or_tool_ms=statistics.median(r['first_content_or_tool_ms'] for r in samples if r['first_content_or_tool_ms'] is not None))
        summary['stacks'][name]=dict(groups=len(groups),complete=sum(g['status']=='complete' for g in groups),
            median_load_ms=statistics.median(g['load']['ready_ms'] for g in groups if 'load' in g),
            peak_server_rss_bytes=max(g['resources']['peak_server_rss_bytes'] for g in groups),
            peak_server_charged_bytes=max(g['resources']['peak_server_charged_bytes'] for g in groups),
            no_swap_growth=all(g['resources']['host_swap_peak']<=g['resources']['host_swap_before'] for g in groups),
            strict_passes=sum(r['passed'] for r in rows),total_cases=len(rows),cases=bycase,
            stops=[g['stop'] for g in groups if 'stop' in g])
        summary['failures'] += [dict(model=name,trial=g['trial'],error=g.get('error')) for g in groups if g['status']!='complete']
    summary['decision']='No production replacement: strict gate fails; content diagnostic and resource tradeoff require broader qualification, including hardware subtasks.'
    (ROOT/'benchmarks/qat-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
