"""Compare exact static HTML prefixes against the pre-change reader."""

import argparse
import ast
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc

from browser_agent.public_text import extract_public_text

ROOT=Path(__file__).resolve().parents[1]
REFERENCE='0bdedd2'


def legacy_parser():
    source=subprocess.check_output(['git','show',REFERENCE+':browser_agent/bridge.py'],cwd=ROOT,text=True)
    node=next(n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.ClassDef) and n.name=='Text')
    namespace={'HTMLParser':HTMLParser}
    exec(compile(ast.Module(body=[node],type_ignores=[]),'<archived static reader>','exec'),namespace)
    return namespace['Text']


def legacy(html: str, limit: int = 18000) -> str:
    parser=legacy_parser()();parser.feed(html)
    return '\n'.join(parser.parts)[:limit]


def measure(mode: str,path: Path) -> dict:
    html=path.read_text();parser_type=legacy_parser()
    def old():
        parser=parser_type();parser.feed(html)
        return '\n'.join(parser.parts)[:18000]
    action=old if mode=='old' else lambda:extract_public_text(html)
    times=[]
    for _ in range(5):
        began=time.perf_counter();text=action();times.append((time.perf_counter()-began)*1000)
    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024**2
    tracemalloc.start();text=action();_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
    return dict(mode=mode,median_ms=statistics.median(times),process_peak_rss_mib=rss,
        traced_peak_bytes=peak,output_sha256=hashlib.sha256(text.encode()).hexdigest())


def run() -> None:
    report=dict(reference=REFERENCE,runs=[],limits='Cached synthetic HTML below the existing2MB response cap, three fresh processes per option/size and five timed calls before separate tracemalloc. Parsing only, excludes HTTP/model/Chrome. RSS includes interpreter/input/allocator, not whole-app physical memory.')
    with tempfile.TemporaryDirectory(prefix='gemma-public-text-') as name:
        for case,count in [('small',20),('large',20000)]:
            path=Path(name)/(case+'.html')
            path.write_text('<nav>Skip menu</nav><main>'+('<p>Keep café evidence, amount17.50 and not30.</p>'*count)+'</main><footer>Skip footer</footer>')
            for trial in range(3):
                for mode in ('old','new') if trial%2==0 else ('new','old'):
                    result=subprocess.run([sys.executable,'-m','benchmarks.public_text','--mode',mode,
                        '--path',str(path)],capture_output=True,text=True,check=True,timeout=120)
                    row=json.loads(result.stdout);row.update(case=case,trial=trial,input_bytes=path.stat().st_size)
                    report['runs'].append(row)
            rows=[r for r in report['runs'] if r['case']==case]
            assert len({r['output_sha256'] for r in rows})==1
    report['summary']={case:{mode:{key:statistics.median(r[key] for r in report['runs'] if r['case']==case and r['mode']==mode)
        for key in ('median_ms','process_peak_rss_mib','traced_peak_bytes')} for mode in ('old','new')} for case in ('small','large')}
    (ROOT/'benchmarks/public-text-results.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report['summary'],indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('old','new'));parser.add_argument('--path',type=Path)
    args=parser.parse_args()
    if args.mode: print(json.dumps(measure(args.mode,args.path)))
    else: run()
