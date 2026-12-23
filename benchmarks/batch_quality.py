"""Frozen 16K quality comparison before a batch-setting change; external guard required."""
import json
from pathlib import Path
import local_gemma as gemma
from benchmarks.inference_runtime import Runtime
from benchmarks.model_probe import FIXTURE,assess,probe


def run(path):
    PATH=Path(path)
    if gemma.PROFILE.context<16384:
        raise ValueError("This unchanged frozen long-context fixture requires at least 16K context")
    if any(gemma._managed_pid(p.target) for p in gemma.PROFILES.values()):
        raise RuntimeError("Release the selected model through the job controller first")
    PATH.parent.mkdir(parents=True,exist_ok=True)
    assert not PATH.exists()
    report={'status':'running','model':gemma.TARGET.name,'groups':[],
     'gate':'No strict-score losses and identical answer/reasoning/finish/tool function+arguments; tool correlation IDs excluded'}
    def save():PATH.write_text(json.dumps(report,indent=2))
    save()
    try:
     for batch in (512,256):
      group={'batch':batch,'rows':[]};report['groups'].append(group);save()
      runtime=Runtime(batch=batch,cache_ram=0,http_timeout=30)
      try:
       with runtime:
        group['load']=runtime.start();vision=False
        for case in json.loads(FIXTURE.read_text())['cases']:
         if case.get('vision') and not vision:
          runtime.start(vision=True);vision=True
         row=probe(runtime.base,case);row['strict_pass']=assess(case,row)
         group['rows'].append(row);save()
       if runtime.reason:raise RuntimeError(runtime.reason)
       group['status']='complete'
      finally:group['resources']=runtime.summary();save()
     before,after=(g['rows'] for g in report['groups'])
     assert [r['id'] for r in before]==[r['id'] for r in after]
     def content(row):
      return {**{k:row[k] for k in ('answer','hidden_reasoning','finish_reason')},
        'tool_calls':[{k:t[k] for k in ('name','arguments')} for t in row['tool_calls']]}
     report['different_responses']=[a['id'] for a,b in zip(before,after) if content(a)!=content(b)]
     report['strict_score_losses']=[a['id'] for a,b in zip(before,after) if a['strict_pass'] and not b['strict_pass']]
     report['complete_thinking_off_responses']=all(
      r['finish_reason'] in ('stop','tool_calls') and not r['hidden_reasoning'] for r in before+after)
     report['batch_change_gate_passed']=(not report['different_responses'] and
      not report['strict_score_losses'] and report['complete_thinking_off_responses'])
     report['status']='complete'
    except BaseException as error:
     report.update(status='failed',error_type=type(error).__name__,error=str(error));raise
    finally:save()
    print(json.dumps(report))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label",nargs="?",choices=("run",))
    parser.add_argument("--output",type=Path,default=Path(".native-runtime/batch-quality-comparison.json"))
    run(parser.parse_args().output)
