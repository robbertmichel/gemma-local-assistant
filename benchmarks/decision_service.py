"""Network-denied benchmark sidecar, closed when its owning client's pipe closes."""

import dataclasses
import json
import sys
import time

import mediapipe as mp
from benchmarks.decision_trial import FIXTURE, MODEL, checked_prediction, context

fixture=json.loads(FIXTURE.read_text())
question=mp.tasks.decision.ChoiceQuestion(criteria=dict(fixture['choices'],
    ABSTAIN='The subject or referent is missing; ask which topic or item the user means before choosing a lookup.'),normalize_prior=True)
options=mp.tasks.decision.DecisionMakerOptions(base_options=mp.tasks.BaseOptions(
    model_asset_path=str(MODEL),delegate=mp.tasks.BaseOptions.Delegate.CPU),max_num_tokens=512)
with mp.tasks.decision.DecisionMaker.create_from_options(options) as maker:
    maker.prewarm(question)
    print(json.dumps({'ready':True}),flush=True)
    for line in sys.stdin:
        case=json.loads(line)
        began=time.perf_counter()
        result=maker.evaluate_choice(context(case),question)
        print(json.dumps(dict(prediction=checked_prediction(result),raw=dataclasses.asdict(result),
                              ms=(time.perf_counter()-began)*1000)),flush=True)
