"""Summarise matched E2B trials without hiding strict failures or partial runs."""

import argparse
import json
from pathlib import Path
import statistics

from benchmarks.model_probe import FIXTURE
from benchmarks.qat_summary import content_diagnostic


def median(values):
    values=list(values)
    return statistics.median(values) if values else None


def summarize(data):
    cases={row['id']:row for row in json.loads(FIXTURE.read_text())['cases']}
    result={key:data.get(key) for key in ('status','context','cpu_only','batch_size','ram_bytes','cpu_calibration','long_context_rows')}
    result['stacks']={}
    result['limits']='Per-computer delivered-build comparison, three trials; CPU excludes GPU energy. RSS/charged overlap. Fenced-content diagnostic never changes strict acceptance. Partial/guard failures retained.'
    for name in ('installed','qat'):
        groups=[g for g in data['groups'] if g['build']==name]
        if not groups:continue
        rows=[row for group in groups for row in group['rows']]
        per_case={}
        for identifier,case in cases.items():
            samples=[row for row in rows if row['id']==identifier]
            if not samples:continue
            per_case[identifier]={
                'samples':len(samples),'strict_passes':sum(row['passed'] for row in samples),
                'fenced_content_passes':sum(content_diagnostic(case,row) for row in samples),
                'median_wall_ms':median(row['wall_ms'] for row in samples),
                'min_wall_ms':min(row['wall_ms'] for row in samples),
                'max_wall_ms':max(row['wall_ms'] for row in samples),
                'median_first_content_ms':median(row['first_content_or_tool_ms'] for row in samples if row['first_content_or_tool_ms'] is not None),
                'median_native_cpu_seconds':median(row['native_cpu_seconds'] for row in samples),
                'median_output_tokens':median(row.get('native',{}).get('timings',{}).get('predicted_n') for row in samples if row.get('native',{}).get('timings',{}).get('predicted_n') is not None)}
        resources=[g['resources'] for g in groups]
        result['stacks'][name]={
            'groups_attempted':len(groups),'groups_complete':sum(g['status']=='complete' for g in groups),
            'strict_passes':sum(row['passed'] for row in rows),'case_count':len(rows),
            'fenced_content_passes':sum(content_diagnostic(cases[row['id']],row) for row in rows),
            'median_load_ms':median(g['load']['ready_ms'] for g in groups if 'load' in g),
            'median_startup_cpu_seconds':median(sum(g['load']['process'][key] for key in ('user_cpu_seconds','system_cpu_seconds')) for g in groups if g.get('load',{}).get('process')),
            'peak_model_rss_bytes':max(r['peak_server_rss_bytes'] for r in resources),
            'peak_model_charged_bytes':max(r['peak_server_charged_bytes'] for r in resources),
            'max_host_swap_growth_bytes':max(r['host_swap_peak']-r['host_swap_before'] for r in resources),
            'guards':[r['guard_stop_reason'] for r in resources if r.get('guard_stop_reason')],
            'failures':[g.get('error') for g in groups if g['status']!='complete'],
            'stops':[g['stop'] for g in groups if 'stop' in g],
            'speech':[g['speech'] for g in groups if 'speech' in g], 'cases':per_case}
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():raise RuntimeError('Preserve prior summary; choose a fresh output')
    result=summarize(json.loads(args.input.read_text()))
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
