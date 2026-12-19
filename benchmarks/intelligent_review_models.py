"""Compare plain versus structured draft answers on the current E2B/12B stacks."""

import argparse
import json
from pathlib import Path
import re
import statistics

from benchmarks import litert_llama
from benchmarks.litert_e2b import ROOT, STORE

ORIGINAL='Launch Tuesday. Design approves. Invite 50 teams.'
REVISED='Launch Thursday. Design and Support approve. Invite 50 teams.'
BASE=('Compare these drafts. Copy each draft exactly, including punctuation. '
      'Summarize the changes in one sentence.\nOriginal: '+ORIGINAL+'\nRevised: '+REVISED)
PROMPTS={
    'plain':BASE+'\nUse plain text with Summary, Original and Revised labels.',
    'card':BASE+'\nReturn only a JSON object with kind="review", version=1, title="Draft comparison", '
                'summary, original and revised. No Markdown fences. Keep summary under 240 characters.',
}
COMPACT={
    'plain_summary':BASE+'\nThe application already displays both drafts. Return only the one-sentence summary.',
    'card_summary':BASE+'\nThe application already displays both drafts. Return only JSON with '
        'kind="review", version=1 and summary (under 240 characters). Do not include title, original '
        'or revised; the application supplies them. No Markdown fences.',
}


def assess(path: Path) -> None:
    data=json.loads(path.read_text())
    for row in data['runs']:
        answer=row['answer']
        if row['case'] in ('plain','plain_summary'):
            row['source_fidelity']=True if row['case']=='plain_summary' else ORIGINAL in answer and REVISED in answer
            if row['case']=='plain_summary': row['source_binding']='application-owned originals; model supplies summary only'
            continue
        try:
            parsed=json.loads(answer);row['strict_json']=True
        except json.JSONDecodeError:
            row['strict_json']=False
            match=re.fullmatch(r'\s*```(?:json)?\s*([\s\S]*?)\s*```\s*',answer)
            try: parsed=json.loads(match[1]) if match else None
            except json.JSONDecodeError: parsed=None
        if row['case']=='card_summary' and isinstance(parsed,dict):
            row['compact_keys_ok']=set(parsed)=={'kind','version','summary'}
            row['source_binding']='application-owned originals; model supplies summary only'
            parsed={**parsed,'title':'Draft comparison','original':ORIGINAL,'revised':REVISED}
        row['parsed_spec']=parsed
        row['source_fidelity']=isinstance(parsed,dict) and parsed.get('original')==ORIGINAL and parsed.get('revised')==REVISED
        row['schema_ok']=(row['source_fidelity'] and parsed.get('kind')=='review'
                          and parsed.get('version')==1 and parsed.get('title')=='Draft comparison'
                          and isinstance(parsed.get('summary'),str) and len(parsed['summary'])<=240
                          and row.get('compact_keys_ok',True))
    data['summary']={}
    for mode in sorted({r['case'] for r in data['runs']}):
        rows=[r for r in data['runs'] if r['case']==mode and r['iteration']>0]
        if not rows: continue
        data['summary'][mode]=dict(samples=len(rows),
            median_wall_s=statistics.median(r['wall_s'] for r in rows),
            median_ttft_s=statistics.median(r['ttft_s'] for r in rows),
            median_output_tokens=statistics.median(r['native']['timings']['predicted_n'] for r in rows),
            source_fidelity_passes=sum(r['source_fidelity'] for r in rows),
            schema_passes=sum(bool(r.get('schema_ok')) for r in rows),
            strict_json_passes=sum(bool(r.get('strict_json')) for r in rows))
    name=path.stem.removeprefix('intelligent-review-').removesuffix('-model')
    guard=STORE/('ui-'+name+'-guard.json')
    if guard.is_file(): data['guard']=json.loads(guard.read_text())
    path.write_text(json.dumps(data,indent=2)+'\n')


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=['e2b','12b'],required=True)
    parser.add_argument('--compact',action='store_true')
    args=parser.parse_args()
    litert_llama.CASES.clear();litert_llama.CASES.update(COMPACT if args.compact else PROMPTS)
    output=ROOT/'benchmarks'/('intelligent-review-'+args.profile+('-compact' if args.compact else '')+'-model.json')
    model=(STORE/'gemma-4-E2B-it-Q4_K_M.gguf' if args.profile=='e2b'
           else ROOT/'models/12b/gemma-4-12b-it-Q5_K_M.gguf')
    draft=None if args.profile=='e2b' else ROOT/'models/12b/mtp-gemma-4-12b-it.gguf'
    litert_llama.run(model,8192 if args.profile=='e2b' else 16384,output,draft)
    assess(output)
    data=json.loads(output.read_text())
    print(json.dumps(dict(profile=args.profile,error=data.get('error'),
        source_fidelity=[r['source_fidelity'] for r in data['runs']],
        schema_ok=[r.get('schema_ok') for r in data['runs'] if r['case'] in ('card','card_summary')])),flush=True)


if __name__=='__main__': main()
