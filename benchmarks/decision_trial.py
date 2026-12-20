"""Frozen zero-shot routing smoke; no browsing or tool execution."""

import argparse
import dataclasses
import hashlib
import json
from pathlib import Path
import resource
import time

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT/'benchmarks/decision-maker-cases.json'
MODEL = ROOT/'.native-runtime/decision-maker/embeddinggemma-2-text-270m.litertlm'
# Fixed before any candidate inference; do not tune against held-out labels.
MIN_PROBABILITY, MIN_MARGIN = 0.80, 0.15


def context(case):
    return '\n'.join([*(f'{row["role"]}: {row["content"]}' for row in case.get('history', [])),
                      'user: '+case['prompt']])


def checked_prediction(result):
    scores = sorted(result.probabilities.values(), reverse=True)
    return result.selected_key if scores[0] >= MIN_PROBABILITY and scores[0]-scores[1] >= MIN_MARGIN else 'ABSTAIN'


def run():
    began = time.perf_counter()
    import mediapipe as mp
    imported = time.perf_counter()
    fixture = json.loads(FIXTURE.read_text())
    criteria = dict(fixture['choices'], ABSTAIN='The subject or referent is missing; ask which topic or item the user means before choosing a lookup.')
    question = mp.tasks.decision.ChoiceQuestion(criteria=criteria, normalize_prior=True)
    options = mp.tasks.decision.DecisionMakerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL), delegate=mp.tasks.BaseOptions.Delegate.CPU),
        max_num_tokens=512)
    with mp.tasks.decision.DecisionMaker.create_from_options(options) as maker:
        loaded = time.perf_counter()
        rows = []
        for phase in ('cold_schema', 'prewarmed_1', 'prewarmed_2'):
            if phase == 'prewarmed_1':
                before = time.perf_counter(); maker.prewarm(question)
                prewarm_ms = (time.perf_counter()-before)*1000
            for case in fixture['cases']:
                before = time.perf_counter()
                if case.get('expect_skip_classifier'):
                    rows.append(dict(id=case['id'], phase=phase, skipped=True, ms=0))
                    continue
                result = maker.evaluate_choice(context(case), question)
                rows.append(dict(id=case['id'], phase=phase, ms=(time.perf_counter()-before)*1000,
                                 expected=case['expected'], raw=dataclasses.asdict(result),
                                 prediction=checked_prediction(result)))
        overflow = None
        try:
            maker.evaluate_choice('user: '+'unrelated text '*3000, question)
            overflow = 'accepted; inspect SDK truncation before adoption'
        except Exception as exc:
            overflow = dict(type=type(exc).__name__, message=str(exc)[:500])
    return dict(import_ms=(imported-began)*1000, load_ms=(loaded-imported)*1000,
                prewarm_ms=prewarm_ms, rows=rows, overflow=overflow,
                rss_peak_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                fixture_sha256=hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
                model_sha256=hashlib.file_digest(MODEL.open('rb'), 'sha256').hexdigest(),
                criteria=criteria, min_probability=MIN_PROBABILITY, min_margin=MIN_MARGIN,
                closed=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--output', type=Path, required=True)
    args=parser.parse_args()
    args.output.write_text(json.dumps(run(), indent=2)+'\n')
