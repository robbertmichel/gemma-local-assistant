# Local browser agent

Architecture: the app's Gemma 4 llama.cpp server → small decision loop → Stagehand 4.5.0 → local Chrome → JSON result.

Stagehand runs in the separate Python 3.15.2 environment `.venv-stagehand315`.

In Gemma's web chat, enable **Internet access** to let her choose when a question needs current information. Search tries Qwant first; if Qwant is unavailable, release questions use GitHub's repository index and other queries use a fallback search feed. Gemma shows the page link under her answer. The switch also controls explicit `/browse https://example.com What does this page say?` commands. The assistant starts the local llama.cpp server when needed.

Before Stagehand reads a page, the browser removes ad and tracker elements using [Pi-hole's default StevenBlack hosts-list source](https://github.com/pi-hole/docker-pi-hole/blob/master/src/bash_functions.sh), plus marked sponsored blocks. Oversized pages are reduced to their main text and useful links so they fit the local model. The cached list is `browser_agent/data/pihole-default-hosts.txt`. A macOS LaunchAgent checks for a fresh copy on the first of each month at 09:00; `.venv-stagehand315/bin/python -m browser_agent.pihole_filter` runs the refresh manually. This filtering affects Gemma's browser view, not system DNS.

If the environment needs to be recreated:

```bash
python3.15 -m venv .venv-stagehand315
.venv-stagehand315/bin/python -m pip install -r browser_agent/requirements.txt
```

For standalone command-line use, start the same Gemma server as the web app in one terminal:

```bash
.venv-app/bin/python -c 'import local_gemma; local_gemma.ensure_server(); input("Gemma is ready; press Enter to stop it. ")'
```

Then run a browser task in another terminal:

```bash
.venv-stagehand315/bin/python -m browser_agent.agent \
  http://localhost:3000/api/version "What Open WebUI version is shown?"
```

The agent prints a JSON object with `url`, `answer`, `evidence`, and `steps`. The model server binds only to localhost. Stagehand's model callback and the decision loop both use Gemma's schema constrained chat endpoint.
