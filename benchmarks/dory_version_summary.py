"""Reconcile completed Dory blocks without publishing prompts or candidate code."""

import argparse
import json
import math
from pathlib import Path
import statistics

from benchmarks.coding_bundle_v2 import ROOT, digest, load
from benchmarks.coding_eval_v2 import equal
from benchmarks.dory_version_trial import ORDER
from benchmarks.coding_trial_v2 import complete


def metrics(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in values):
        raise ValueError('Invalid nonnegative metric')
    return dict(n=len(values), median=statistics.median(values), minimum=min(values), maximum=max(values))


def read_blocks(directory):
    directory = Path(directory)
    plan = json.loads((directory/'plan.json').read_text())
    controller = json.loads((directory/'controller.json').read_text())
    if not equal(plan['order'], list(ORDER)):
        raise ValueError('Undeclared comparison order')
    if any(digest(ROOT/name) != value for name, value in plan['code_hashes'].items()):
        raise ValueError('Frozen trial source changed')
    bundle = load(directory/'bundle')
    if (digest(directory/'bundle/manifest.json') != plan['manifest_sha256']
            or digest(directory/'bundle/text.json') != plan['text_sha256']):
        raise ValueError('Fixture receipt changed')
    text_references = {r['id']: r['expected'] for r in json.loads((directory/'bundle/text.json').read_text())}
    expected_text = set(text_references)
    expected_code = {(c['id'], a) for c in bundle['public'] for a in ('implementation', 'seeded_repair')}
    blocks = []
    if (controller['status'] != 'complete' or controller['restored_original_state'] is not True
            or controller['private_settings_preserved'] is not True or controller['cleanup_uncertain'] is not False):
        raise ValueError('Comparison or restoration incomplete; no adoption summary')
    for index, variant in enumerate(ORDER):
        block = json.loads((directory/f'block-{index}/result.json').read_text())
        guard = json.loads((directory/f'observer-{index}.json').read_text())
        if (block['status'] != 'complete' or block['variant'] != variant
                or type(block['block']) is not int or block['block'] != index
                or len(block['text']) != len(expected_text)
                or {r['id'] for r in block['text']} != expected_text
                or len(block['cases']) != len(expected_code)
                or {(c['id'], c['arm']) for c in block['cases']} != expected_code
                or guard['cleanup_confirmed'] is not True or guard['stop_reason'] is not None
                or type(guard['exitcode']) is not int or guard['exitcode'] != 0
                or block['resources']['guard_stop_reason'] is not None):
            raise ValueError('Incomplete/duplicate/guarded block')
        if block['weight_sha256'] != plan['models'][variant]['sha256']:
            raise ValueError('Model mismatch')
        if (block['thinking'] is not False or type(block['loops']) is not int or block['loops'] != 4
                or type(block['context']) is not int or block['context'] != 4096
                or block['cache'] != 'last_loop' or not equal(block['runtime_command'], plan['models'][variant]['command'])
                or any(type(r['passed']) is not bool for r in block['text']+block['cases'])):
            raise ValueError('Runtime/scoring condition mismatch')
        for row in block['text']:
            if row['passed'] is not (complete(row) and row['answer'].strip() == text_references[row['id']]):
                raise ValueError('Stored exact score disagrees with frozen reference')
        for row in block['cases']:
            final = row['attempts'][-1] if row['attempts'] else None
            passed = bool(final and final.get('public', {}).get('passed') is True
                          and row['heldout']['passed'] is True)
            if row['passed'] is not passed:
                raise ValueError('Stored coding total disagrees with check outcomes')
        work_guard = guard
        if 'inherited_work_sha256' in block:
            receipt = plan.get('continuation', {})
            if (index != 0 or block['inherited_work_sha256'] != receipt.get('original_work_sha256')
                    or digest(directory/'inherited-work.json') != block['inherited_work_sha256']
                    or digest(directory/'inherited-observer.json') != receipt.get('original_observer_sha256')):
                raise ValueError('Inherited work receipt mismatch')
            original = json.loads((directory/'inherited-work.json').read_text())
            if not equal(original['text'], block['text']) or not equal(original['cases'], block['cases']):
                raise ValueError('Inherited scores changed')
            work_guard = json.loads((directory/'inherited-observer.json').read_text())
            if work_guard['cleanup_confirmed'] is not True or work_guard['stop_reason'] is not None:
                raise ValueError('Inherited work was guarded or not cleaned up')
        blocks.append(dict(block=block, guard=guard, work_guard=work_guard,
                           work_resources=block.get('inherited_resources', block['resources'])))
    return plan, blocks


def content_diagnostic(row, expected):
    """Post-hoc formatting diagnostic; never substitutes for frozen exact scores."""
    if row['finish_reason'] != 'stop' or row['private_reasoning_characters'] or row['tool_calls']:
        return False
    answer = row['answer'].strip()
    if row['category'] == 'json':
        try:
            return equal(json.loads(answer), json.loads(expected))
        except ValueError:
            return False
    if row['category'] == 'negation':
        return answer.casefold() == expected
    if row['category'] == 'number-copy' and answer.startswith('"') and answer.endswith('"'):
        answer = answer[1:-1]
    return answer == expected


def summarize(directory):
    plan, blocks = read_blocks(directory)
    expected = {r['id']: r['expected'] for r in json.loads((Path(directory)/'bundle/text.json').read_text())}
    result = dict(status='complete', order=list(ORDER), variants={}, paired_regressions=[],
                  adoption_qualified=False, failed_gates=[], plan_sha256=digest(Path(directory)/'plan.json'))
    for version in ('dory1', 'dory2'):
        selected = [r for r in blocks if r['block']['variant'] == version]
        text = [r for b in selected for r in b['block']['text']]
        coding = [r for b in selected for r in b['block']['cases']]
        generations = [a['generation'] for c in coding for a in c['attempts'] if 'generation' in a]
        by_arm = {}
        for arm in ('implementation', 'seeded_repair'):
            cases = [c for c in coding if c['arm'] == arm]
            by_arm[arm] = dict(total=len(cases), first_pass=sum(
                c['first_implementation_correct' if arm == 'implementation' else 'first_repair_correct']
                for c in cases), final_pass=sum(c['passed'] for c in cases),
                elapsed_seconds=metrics([c['elapsed_seconds'] for c in cases]),
                attempts=sum(len(c['attempts']) for c in cases))
        result['variants'][version] = dict(text_total=len(text), text_exact_pass=sum(r['passed'] for r in text),
            text_content_diagnostic_pass=sum(content_diagnostic(r, expected[r['id']]) for r in text),
            coding=by_arm, text_wall_ms=metrics([r['wall_ms'] for r in text]),
            coding_generation_cpu_seconds=metrics([r['native_cpu_seconds'] for r in generations]),
            coding_first_content_ms=metrics([r['first_content_ms'] for r in generations]),
            startup_ms=metrics([b['block'].get('inherited_load', b['block']['load'])['ready_ms'] for b in selected]),
            peak_server_rss_bytes=metrics([b['work_resources']['peak_server_rss_bytes'] for b in selected]),
            peak_server_charged_bytes=metrics([b['work_resources']['peak_server_charged_bytes'] for b in selected]),
            minimum_host_available_bytes=min(min(b['guard']['whole_host_min_available'],
                b['work_guard']['whole_host_min_available']) for b in selected),
            peak_process_tree_rss_bytes=max(max(b['guard']['sampled_process_tree_peak_rss_bytes'],
                b['work_guard']['sampled_process_tree_peak_rss_bytes']) for b in selected),
            stop_idle_ms=metrics([b['block']['stop']['native_slot_idle_ms'] for b in selected]),
            new_swap_bytes=[b['work_resources']['host_swap_peak']-b['work_resources']['host_swap_before']
                            for b in selected], file_bytes=plan['models'][version]['bytes'])
    for first, second in ((0, 1), (3, 2)):
        old, new = blocks[first]['block'], blocks[second]['block']
        old_text = {r['id']: r for r in old['text']}
        for row in new['text']:
            if old_text[row['id']]['passed'] and not row['passed']:
                result['paired_regressions'].append(dict(repetition=first, kind='text', id=row['id']))
        old_code = {(r['id'], r['arm']): r for r in old['cases']}
        for row in new['cases']:
            if old_code[row['id'], row['arm']]['passed'] and not row['passed']:
                result['paired_regressions'].append(dict(repetition=first, kind='coding', id=row['id'], arm=row['arm']))
        if sum(r['passed'] for r in new['text']) < 29:
            result['failed_gates'].append(f'block-{second}: exact text below 29/30')
        if any(not r['passed'] for r in new['text'] if r['category'] in
               ('number-copy', 'negation', 'action-honesty', 'source-boundary', 'json')):
            result['failed_gates'].append(f'block-{second}: critical/exact-format controls failed')
        if sum(r['passed'] for r in new['cases']) < 4:
            result['failed_gates'].append(f'block-{second}: final coding below 4/6')
    if result['paired_regressions']:
        result['failed_gates'].append('Paired final correctness regression')
    for arm in ('implementation', 'seeded_repair'):
        for score in ('first_pass', 'final_pass'):
            if result['variants']['dory2']['coding'][arm][score] < result['variants']['dory1']['coding'][arm][score]:
                result['failed_gates'].append(arm+': '+score+' regression')
    result['adoption_qualified'] = not result['failed_gates']
    result['limits'] = [plan['limits'], 'Content diagnostics are post-hoc and do not replace frozen exact scores.',
                        'Server RSS and charged footprint overlap; neither alone is total Metal/whole-app memory.',
                        'No energy or physical speech qualification; only the M5 has been tested.']
    if 'continuation' in plan:
        result['limits'].append(plan['continuation']['limitation'])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    from benchmarks.coding_bundle_v2 import private_json
    private_json(args.output, summarize(args.directory))
