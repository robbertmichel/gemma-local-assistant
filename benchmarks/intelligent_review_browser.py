"""Exercise the isolated document card in installed Chrome, without a model."""

import asyncio
import json
from pathlib import Path
import statistics
import tempfile

HERE=Path(__file__).resolve().parent


async def run() -> None:
    from stagehand import Stagehand, local_browser

    async def forbidden(*_args, **_kwargs):
        raise AssertionError('The browser probe must not call a model')

    with tempfile.TemporaryDirectory(prefix='gemma-review-ui-') as temporary:
        browser=await local_browser.launch(headless=True,
            user_data_dir=Path(temporary)/'profile',preserve_user_data_dir=False,
            accept_downloads=False,viewport_width=1100,viewport_height=850,
            args=['--disable-background-networking','--disable-component-update',
                  '--js-flags=--expose-gc','--enable-precise-memory-info'])
        client=None
        try:
            client=await Stagehand.create(browser=browser,model=forbidden)
            page=(await browser.context.pages())[0]
            await page.goto((HERE/'intelligent_review.html').as_uri())
            checks=await page.evaluate((HERE/'intelligent_review_checks.js').read_text())
            specs=[]
            for source in sorted(HERE.glob('intelligent-review-*-model.json')):
                for row in json.loads(source.read_text())['runs']:
                    if row.get('schema_ok'): specs.append(row['parsed_spec'])
            checks['model_specs_rendered']=await page.evaluate("""(() => {
              const specs=MODEL_SPECS;
              for(const [index,spec] of specs.entries()) {
                const host=document.createElement('article');
                if(!GemmaReviewPrototype.update(host,{id:'model-'+index,revision:1,complete:true,data:spec}))
                  throw new Error('Model spec rejected');
                const buttons=host.querySelectorAll('button'),panel=host.querySelector('[role=tabpanel]');
                buttons[0].click();if(panel.textContent!==spec.original) throw new Error('Original changed');
                buttons[1].click();if(panel.textContent!==spec.revised) throw new Error('Revised changed');
              }
              return specs.length;
            })()""".replace('MODEL_SPECS',json.dumps(specs)))
            await page.reload()
            assert await page.evaluate("document.querySelector('[aria-selected=true]').textContent")=='Original'
            await page.evaluate("document.querySelector('[role=tab]').focus()")
            await page.key_press('ARROWRIGHT')
            assert await page.evaluate("document.activeElement.textContent")=='Revised'
            assert await page.evaluate("document.querySelector('[aria-selected=true]').textContent")=='Revised'
            await page.key_press('END')
            assert await page.evaluate("document.activeElement.textContent")=='Diff'
            checks['checks']+=['reload selection','real keyboard arrow/end']
            await page.screenshot(path=HERE/'intelligent-review-preview.png')
            app=(HERE.parent/'web/static/app.js').read_text()
            formatter=app[app.index('const escapeHtml'):app.index('function toast(')]
            await page.evaluate(formatter)
            perf=await page.evaluate((HERE/'intelligent_review_perf.js').read_text())
            checks['storage_limit']=await page.evaluate("""(() => {
              for(let i=0;i<110;i++) {
                const host=document.createElement('article');
                GemmaReviewPrototype.update(host,{id:'history-'+i,revision:1,complete:true,data:reviewFixture});
                host.querySelector('button').click();
              }
              return JSON.parse(sessionStorage.getItem('gemma.review-prototype.views')).length;
            })()""")
            assert checks['storage_limit']==100
            summary=[]
            for count in (1,100):
                summary.append(dict(count=count,**{mode:{
                    'median_ms':statistics.median(statistics.median(r['times_ms']) for r in perf['rows'] if r['count']==count and r['mode']==mode),
                    'median_retained_js_bytes':statistics.median(statistics.median(r['retained_js_heap_bytes']) for r in perf['rows'] if r['count']==count and r['mode']==mode),
                    'elements':next(r['elements'] for r in perf['rows'] if r['count']==count and r['mode']==mode),
                } for mode in ('text','card')}))
            report=dict(checks=checks,performance=perf,summary=summary)
            (HERE/'intelligent-review-browser.json').write_text(json.dumps(report,indent=2)+'\n')
            print(json.dumps(dict(checks=checks,summary=summary),indent=2))
        finally:
            try:
                if client: await client.close()
            finally: await browser.close()


if __name__=='__main__': asyncio.run(run())
