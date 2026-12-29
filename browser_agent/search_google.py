"""Read organic links from a public Google results page in Chrome."""

import argparse
import asyncio
import json
import os
from urllib.parse import urlencode

from stagehand import Stagehand, local_browser

from browser_agent.llama_model import stagehand_generate


async def search(query: str, kind: str) -> list[dict[str, str]]:
    parameters = {"q": query}
    if kind == "NEWS":
        parameters["tbm"] = "nws"
    browser = await local_browser.launch(headless=True,
        user_data_dir=os.environ.get("GEMMA_BROWSER_PROFILE"))
    try:
        stagehand = await Stagehand.create(browser=browser, model=stagehand_generate)
        try:
            page = (await browser.context.pages())[0]
            await page.goto("https://www.google.com/search?" + urlencode(parameters))
            return await page.evaluate(r"""(() => {
              if (location.hostname !== 'www.google.com' || location.pathname !== '/search') return [];
              const results = document.querySelectorAll('#search a[href]');
              return Array.from(results).flatMap(link => {
                const heading = link.querySelector('h3,[role="heading"]');
                if (!heading || link.closest('#tads,#bottomads,[data-text-ad]')) return [];
                const url = new URL(link.href);
                const host = url.hostname.replace(/\.$/, '');
                if (url.protocol !== 'https:' || ['google.com', 'googleadservices.com'].some(
                  domain => host === domain || host.endsWith('.' + domain))) return [];
                const title = heading.innerText.trim();
                return title ? [{title, url: url.href, provider: 'Google'}] : [];
              }).slice(0, 10);
            })()""")
        finally:
            await stagehand.close()
    finally:
        await browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query")
    parser.add_argument("kind", choices=("WEB", "NEWS"))
    args = parser.parse_args()
    print(json.dumps(asyncio.run(search(args.query, args.kind))))


if __name__ == "__main__":
    main()
