"""Measure compaction in real Chrome using local synthetic DOM; no model/network."""

import ast
import asyncio
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = "2ae0b81"


def script(source: str) -> str:
    tree = ast.parse(source)
    return next(ast.literal_eval(node.args[0]) for node in ast.walk(tree)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "evaluate")


PROBE = """(() => {
  const compact = new Function('return '+SCRIPT);
  const makePage = count => '<nav>Navigation outside main</nav><main><p>'+('Evidence. '.repeat(400))+
    '</p><a href="javascript:void(0)">Invalid scheme</a><a href="https://example.test/blank"> </a>'+
    '<a href="https://example.test/label" aria-label="Labelled link"></a>'+
    Array.from({length:count}, (_,i)=>'<a href="https://example.test/'+i+'">Link '+i+'</a>').join('')+'</main>';
  const output = () => ({text:document.body.innerText,
    links:[...document.body.querySelectorAll('a')].map(a=>[a.textContent,a.href])});
  const rows=[];
  for (const count of [20,10000]) {
    const html=makePage(count), times=[], heaps=[];
    let result;
    for (let i=0;i<6;i++) {
      document.body.innerHTML=html;
      void document.body.offsetHeight;
      if (typeof gc === 'function') gc();
      const before=performance.memory.usedJSHeapSize, began=performance.now();
      if (compact()!==true) throw new Error('Large page not compacted');
      const elapsed=performance.now()-began;
      const delta=performance.memory.usedJSHeapSize-before;
      result=output();
      if (i) { times.push(elapsed); heaps.push(delta); }
    }
    rows.push({anchors:count, times_ms:times, transient_heap_bytes:heaps, result});
  }
  document.body.innerHTML='<main><p>Small page</p><a href="https://example.test/">Keep</a></main>';
  const smallBefore=document.body.innerHTML;
  if(compact()!==false || document.body.innerHTML!==smallBefore) throw new Error('Small page changed');
  for (const tag of ['article','section']) {
    document.body.innerHTML='<'+tag+'><p>'+('Fallback '.repeat(500))+'</p>'+ 
      '<a href="https://example.test/fallback">Fallback link</a></'+tag+'>';
    if(compact()!==true || !document.querySelector('pre').textContent.startsWith('Fallback'))
      throw new Error('Root fallback failed');
  }
  return {rows, gc_available:typeof gc==='function', user_agent:navigator.userAgent};
})()"""


async def run() -> None:
    from stagehand import Stagehand, local_browser
    async def forbidden(*_args, **_kwargs):
        raise AssertionError("Compaction must not invoke a model")
    original = subprocess.check_output(["git", "show", f"{REFERENCE}:browser_agent/page_compact.py"],
                                       cwd=ROOT, text=True, timeout=5)
    sources = {"legacy": script(original),
               "current": script((ROOT/"browser_agent/page_compact.py").read_text())}
    records = []
    for mode in ("legacy", "current", "current", "legacy", "legacy", "current"):
        with tempfile.TemporaryDirectory(prefix="gemma-compaction-") as temporary:
            browser = await local_browser.launch(headless=True, user_data_dir=Path(temporary)/"profile",
                preserve_user_data_dir=False, accept_downloads=False,
                args=["--disable-background-networking", "--disable-component-update",
                      "--js-flags=--expose-gc", "--enable-precise-memory-info"])
            client = None
            try:
                client = await Stagehand.create(browser=browser, model=forbidden)
                page = (await browser.context.pages())[0]
                await page.goto("about:blank")
                result = await page.evaluate(PROBE.replace("SCRIPT", json.dumps(sources[mode])))
                if not result["gc_available"]:
                    raise RuntimeError("Explicit fixture garbage collection unavailable")
                for row in result["rows"]:
                    row["result_sha256"] = hashlib.sha256(json.dumps(row.pop("result"), sort_keys=True).encode()).hexdigest()
                    row["mode"] = mode
                    records.append(row)
                agent = result["user_agent"]
            finally:
                try:
                    if client: await client.close()
                finally:
                    await browser.close()
    summary = []
    for count in (20, 10000):
        rows = [r for r in records if r["anchors"] == count]
        if len({r["result_sha256"] for r in rows}) != 1:
            raise RuntimeError("Compacted DOM outputs differ")
        summary.append({"anchors": count, **{mode: {
            "median_ms": round(statistics.median(statistics.median(r["times_ms"]) for r in rows if r["mode"] == mode), 4),
            "median_transient_heap_bytes": statistics.median(statistics.median(r["transient_heap_bytes"]) for r in rows if r["mode"] == mode)}
            for mode in ("legacy", "current")}})
    report = {"user_agent": agent, "reference": REFERENCE,
        "reference_source_sha256": hashlib.sha256(original.encode()).hexdigest(),
        "rows": records, "summary": summary,
        "limits": "Synthetic DOM in six isolated headless Chrome launches, alternating mode, one warmup plus five measured runs each. Explicit GC precedes each timed compaction. JS heap delta sampled immediately after compaction, before output extraction; excludes DOM/native/GPU/process memory and can be affected by GC. Small pages, article/body fallback, invalid links and aria-label checked. No model or external URL. No C++/Rust port compared; Chrome owns DOM operations."}
    Path(__file__).with_name("browser-compaction-results.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    asyncio.run(run())
