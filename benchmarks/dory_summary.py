"""Summarise Dory trials without publishing prompts or private reasoning."""

import argparse
import json
from pathlib import Path
import statistics


def median(values):
    values=[v for v in values if v is not None]
    return statistics.median(values) if values else None


def summarize(data: dict) -> dict:
    result={k:data.get(k) for k in ('status','error','installed_model','installed_context',
        'dory_context','long_context_rows','cpu_only','thinking','sampling','cpu_calibration')}
    result['limits']='Different model/context defaults; RSS/charged overlap, not total app RAM. CPU excludes GPU energy. Thinking-off final strict output and fenced-content diagnostic separate. Failures retained; no automatic adoption.'
    result['settings']=[]
    keys=list(dict.fromkeys((g['build'],g['loops'],g['cache_mode']) for g in data['groups']))
    for build,loops,mode in keys:
        groups=[g for g in data['groups'] if (g['build'],g['loops'],g['cache_mode'])==(build,loops,mode)]
        rows=[r for g in groups for r in g['rows']]
        resources=[g['resources'] for g in groups if 'resources' in g]
        cases={}
        for identifier in dict.fromkeys(r['id'] for r in rows):
            samples=[r for r in rows if r['id']==identifier]
            cases[identifier]={'samples':len(samples),
                'strict_passes':sum(r['passed'] for r in samples),
                'fenced_content_passes':sum(r['fenced_content_passed'] for r in samples),
                'median_wall_ms':median(r['wall_ms'] for r in samples),
                'wall_range_ms':[min(r['wall_ms'] for r in samples),max(r['wall_ms'] for r in samples)],
                'median_first_content_ms':median(r.get('first_content_or_tool_ms') for r in samples),
                'median_native_cpu_seconds':median(r.get('native_cpu_seconds') for r in samples),
                'median_output_tokens':median(r.get('native',{}).get('timings',{}).get('predicted_n') for r in samples)}
        result['settings'].append({'build':build,'loops':loops,'cache_mode':mode,
            'groups_attempted':len(groups),'groups_complete':sum(g['status']=='complete'
                and not g.get('resources',{}).get('guard_stop_reason') for g in groups),
            'case_count':len(rows),'strict_passes':sum(r['passed'] for r in rows),
            'fenced_content_passes':sum(r['fenced_content_passed'] for r in rows),
            'median_load_ms':median(g.get('load',{}).get('ready_ms') for g in groups),
            'peak_rss_bytes':max((r['peak_server_rss_bytes'] for r in resources),default=None),
            'peak_charged_bytes':max((r['peak_server_charged_bytes'] for r in resources),default=None),
            'max_swap_growth_bytes':max((r['host_swap_peak']-r['host_swap_before'] for r in resources),default=None),
            'guards':[r['guard_stop_reason'] for r in resources if r.get('guard_stop_reason')],
            'failures':[g.get('error') or g.get('resources',{}).get('guard_stop_reason') for g in groups
                if g.get('error') or g.get('resources',{}).get('guard_stop_reason')],
            'cases':cases})
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    args.output.write_text(json.dumps(summarize(json.loads(args.input.read_text())),indent=2)+'\n')
