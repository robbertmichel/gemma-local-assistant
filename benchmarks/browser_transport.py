"""Local Chrome RPC/ad-filter costs with no model or external navigation."""

import asyncio
import ctypes
import json
import os
from pathlib import Path
import platform
import statistics
import struct
import subprocess
import tempfile
import time

from browser_agent.pihole_filter import filter_page

ROOT=Path(__file__).resolve().parents[1]


def memory() -> dict:
    output=subprocess.check_output(['ps','-axo','pid=,ppid=,comm='],text=True,timeout=5)
    rows=[line.split(maxsplit=2) for line in output.splitlines()]
    parents={int(pid):int(parent) for pid,parent,command in rows if Path(command).name!='ps'}
    selected={os.getpid()}
    while True:
        expanded=selected|{pid for pid,parent in parents.items() if parent in selected}
        if expanded==selected: break
        selected=expanded
    library=ctypes.CDLL('/usr/lib/libproc.dylib');samples=[];unavailable=[]
    for pid in selected:
        buffer=ctypes.create_string_buffer(96)
        if library.proc_pid_rusage(pid,0,buffer): unavailable.append(pid);continue
        samples.append(dict(pid=pid,rss_bytes=struct.unpack_from('Q',buffer,64)[0],
            charged_bytes=struct.unpack_from('Q',buffer,72)[0]))
    return dict(processes=samples,unavailable=unavailable,
        rss_bytes=sum(row['rss_bytes'] for row in samples),
        charged_bytes=sum(row['charged_bytes'] for row in samples))


def fixture(count: int) -> str:
    links=''.join(f'<a href="https://{"sub.ads.example" if i%5==0 else "source.example"}/{i}">Evidence {i}</a>' for i in range(count))
    return links+'''<div class="sponsored">Sponsored</div>
      <iframe data-src="https://ads.example/frame"></iframe>
      <form action="https://ads.example/submit"></form>
      <aside aria-label="advertisement">Advertisement</aside>
      <a href="https://notads.example/good">Allowed suffix</a>'''


async def run() -> None:
    from stagehand import Stagehand,local_browser
    async def forbidden(*_args,**_kwargs): raise AssertionError('No model calls in browser profiling')
    report=dict(platform=platform.platform(),runs=[],status='running',
        limits='Three isolated headless Chrome profiles; local synthetic DOM,100001 synthetic filter domains. No external URL, network/model search or user state. One warmup plus five measured filter calls per size. Whole RPC/filter time, not DOM-only timing. Tree snapshots include driver/owned Chrome/Stagehand helpers, exclude unrelated browser and OS services. RSS may double-count shared pages; charged footprint is not total production app memory. Cold OS caches/8GB/Intel/energy unqualified.')
    domains={'ads.example'}|{f'ad-{i}.example' for i in range(100000)}
    for trial in range(3):
        before=memory();began=time.perf_counter()
        with tempfile.TemporaryDirectory(prefix='gemma-browser-transport-') as name:
            browser=await local_browser.launch(headless=True,user_data_dir=Path(name)/'profile',
                preserve_user_data_dir=False,accept_downloads=False,
                args=['--disable-background-networking','--disable-component-update'])
            client=None
            try:
                client=await Stagehand.create(browser=browser,model=forbidden)
                page=(await browser.context.pages())[0]
                await page.goto('about:blank')
                startup=(time.perf_counter()-began)*1000
                rpc=[]
                for _ in range(5):
                    began=time.perf_counter();assert await page.evaluate('1')==1
                    rpc.append((time.perf_counter()-began)*1000)
                for count in (200,10000):
                    samples=[]
                    for iteration in range(6):
                        await page.evaluate('document.body.innerHTML='+json.dumps(fixture(count)))
                        began=time.perf_counter();removed=await filter_page(page,domains)
                        elapsed=(time.perf_counter()-began)*1000
                        assert removed==count//5+4,(count,removed)
                        remaining=await page.evaluate("document.querySelectorAll('a[href]').length")
                        assert remaining==count-count//5+1
                        if iteration: samples.append(elapsed)
                    report['runs'].append(dict(trial=trial,anchors=count,startup_ms=startup,
                        rpc_ms=rpc,filter_ms=samples,removed=removed,remaining=remaining,
                        memory_before=before,memory_active=memory()))
            finally:
                try:
                    if client: await client.close()
                finally: await browser.close()
    report['summary']={str(count):dict(median_filter_ms=statistics.median(v for r in report['runs'] if r['anchors']==count for v in r['filter_ms']),
        median_tree_charged_bytes=statistics.median(r['memory_active']['charged_bytes'] for r in report['runs'] if r['anchors']==count),
        median_tree_rss_bytes=statistics.median(r['memory_active']['rss_bytes'] for r in report['runs'] if r['anchors']==count)) for count in (200,10000)}
    report['status']='complete'
    (ROOT/'benchmarks/browser-transport-results.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report['summary'],indent=2))


if __name__=='__main__': asyncio.run(run())
