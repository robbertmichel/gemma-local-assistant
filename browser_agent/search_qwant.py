"""Collect organic Qwant result links in the local Stagehand Chrome browser."""

import argparse
import asyncio
import json
import os
from urllib.parse import quote

from stagehand import Stagehand, local_browser

from browser_agent.llama_model import stagehand_generate
from browser_agent.pihole_filter import filter_page, load_domains


async def search(query: str, kind: str) -> list[dict[str, str]]:
    browser = await local_browser.launch(headless=True,
        user_data_dir=os.environ.get("GEMMA_BROWSER_PROFILE"))
    try:
        stagehand = await Stagehand.create(browser=browser, model=stagehand_generate)
        try:
            page = (await browser.context.pages())[0]
            url = f"https://www.qwant.com/?q={quote(query)}&t={'news' if kind == 'NEWS' else 'web'}"
            await page.goto(url)
            await asyncio.sleep(2)
            page_text = (await page.evaluate("document.body.innerText")).lower()
            if "temporarily unavailable" in page_text or "http 403" in page_text:
                raise RuntimeError("Qwant search is temporarily unavailable")
            await filter_page(page, load_domains())
            results = await page.evaluate("""Array.from(document.querySelectorAll('a[href]'))
              .map(a => ({title: a.innerText.trim(), url: a.href,
                sponsored: !!a.closest('[data-ad],[aria-label*="advertisement" i],.sponsored')}))
              .filter(x => x.title && x.url.startsWith('https://') && !x.sponsored
                && !['qwant.com'].some(domain => {
                  const host = new URL(x.url).hostname.replace(/[.]$/, '');
                  return host === domain || host.endsWith('.' + domain);
                })).slice(0,20)""")
            terms = [word.lower() for word in query.split() if len(word) > 2]
            results = [item for item in results if any(
                term in (item["title"] + " " + item["url"]).lower() for term in terms)]
            if not results:
                raise RuntimeError("Qwant did not return usable search results")
            return [{"title": item["title"], "url": item["url"],
                     "provider": "Qwant"} for item in results]
        finally:
            await stagehand.close()
    finally:
        await browser.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("kind", choices=("WEB", "NEWS"))
    args = parser.parse_args()
    print(json.dumps(asyncio.run(search(args.query, args.kind))))


if __name__ == "__main__":
    main()
