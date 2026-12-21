"""Publish coding metrics without candidate code, reasoning, PIDs or local paths."""

import argparse
import json
from pathlib import Path


def summarize(report: dict) -> dict:
    groups=[]
    for group in report['groups']:
        rows=[]
        for row in group['rows']:
            evaluation=row.get('evaluation',{})
            rows.append({
                'case':row['id'],'wall_ms':row['wall_ms'],
                'native_cpu_seconds':row.get('native_cpu_seconds'),
                'finish_reason':row.get('finish_reason'),
                'reasoning_characters':row.get('private_reasoning_characters'),
                'response_budget_seconds':row.get('response_budget_seconds'),
                'evaluation_status':evaluation.get('status'),
                'passed':bool(evaluation.get('passed')),
                'checks':evaluation.get('checks',[]),
                'generated_tokens':row.get('native',{}).get('timings',{}).get('predicted_n')})
        resources=group.get('resources',{})
        guard=resources.get('guard_stop_reason')
        groups.append({
            'variant':group['variant'],'context':group['context'],
            'cache_mode':group['cache_mode'],'thinking':group['thinking'],
            'status':group['status'],'passed_cases':sum(row['passed'] for row in rows),
            'completed_cases':sum(row['evaluation_status']=='complete' for row in rows),
            'rows':rows,'ready_ms':group.get('load',{}).get('ready_ms'),
            'peak_server_rss_bytes':resources.get('peak_server_rss_bytes'),
            'peak_server_charged_bytes':resources.get('peak_server_charged_bytes'),
            'host_swap_before':resources.get('host_swap_before'),
            'host_swap_peak':resources.get('host_swap_peak'),
            'host_swap_after':resources.get('host_swap_after'),
            'guard_triggered':guard is not None,
            'stop_native_idle_ms':group.get('stop_current_app_off',{}).get('native_slot_idle_ms'),
            'recovery_ready':group.get('recovery',{}).get('answer','').strip()=='READY',
            'voice_cleaned_up':group.get('speech',{}).get('cleaned_up')})
    return {'status':report['status'],'installed_model':report['installed_model'],
            'coding_fixture_sha256':report['coding_fixture_sha256'],
            'max_output_tokens':report.get('max_output_tokens',2048),
            'response_budgets_seconds':report['response_budgets_seconds'],
            'groups':groups,
            'limits':'Three frozen functions, one process per setting under desktop activity. Deadline/token exhaustion leaves correctness unscored. Different installed/Dory contexts. RSS and charged footprint overlap; CPU work excludes GPU energy. No default change.'}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Preserve prior summaries; use a fresh output')
    report=json.loads(args.input.read_text())
    if report['status']=='running':raise ValueError('Wait for the trial to finish')
    args.output.write_text(json.dumps(summarize(report),indent=2)+'\n')


if __name__=='__main__':main()
