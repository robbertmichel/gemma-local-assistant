"""Keep large pages inside the local browser model's context window."""


async def compact_page(page) -> bool:
    """Replace an oversized page with its main text and useful links."""
    return await page.evaluate("""(() => {
      const root = document.querySelector('main') || document.querySelector('article') || document.body;
      const text = root.innerText || '';
      const bodyText = document.body.innerText || '';
      if (bodyText.length <= 2800 && document.body.querySelectorAll('*').length <= 100) {
        return false;
      }
      const links = [];
      for (const a of root.querySelectorAll('a[href]')) {
        const text = (a.innerText || a.getAttribute('aria-label') || '').trim().slice(0,80);
        const href = a.href;
        if (text && /^https?:/.test(href)) links.push({text, href});
        if (links.length === 8) break;
      }
      const heading = document.createElement('h1'); heading.textContent = document.title;
      const content = document.createElement('pre'); content.textContent = text.slice(0,6000);
      content.style.whiteSpace = 'pre-wrap';
      const list = document.createElement('section');
      const label = document.createElement('h2'); label.textContent = 'Useful page links';
      list.append(label);
      for (const item of links) {
        const anchor = document.createElement('a');
        anchor.href = item.href; anchor.textContent = item.text;
        list.append(anchor, document.createElement('br'));
      }
      document.body.replaceChildren(heading, content, list);
      return true;
    })()""")
