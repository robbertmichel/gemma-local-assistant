# Local browser agent

Architecture: the app's Gemma 4 llama.cpp server → small decision loop → Stagehand 4.5.0 → local Chrome → JSON result.

Stagehand runs in the separate Python 3.15.2 environment `.venv-stagehand315`.

In Gemma's web chat, enable **Internet access** to let her choose when a question needs current information. Release questions can use GitHub's repository index. General web searches try DuckDuckGo Lite first, then Google in a separate Chrome session, then Bing's feed. Factual questions can fall back to Wikipedia's search API when those results are irrelevant. News searches continue through Google and Bing. Gemma shows the page link under her answer. The switch also controls explicit `/browse https://example.com What does this page say?` commands. The assistant starts the local llama.cpp server when needed.

Before Stagehand reads a page, the browser removes ad and tracker elements using [Pi-hole's default StevenBlack hosts-list source](https://github.com/pi-hole/docker-pi-hole/blob/master/src/bash_functions.sh), plus marked sponsored blocks. Oversized pages are reduced to their main text and useful links so they fit the local model. The cached list is `browser_agent/data/pihole-default-hosts.txt`. A macOS LaunchAgent checks for a fresh copy on the first of each month at 09:00; `.venv-stagehand315/bin/python -m browser_agent.pihole_filter` runs the refresh manually. This filtering affects Gemma's browser view, not system DNS.

To install the monthly LaunchAgent for the current macOS user, run these from the project root after creating `.venv-stagehand315`:

```bash
.venv-app/bin/python -m browser_agent.install_launchagent
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.gemma.pihole-update.plist"
```

You can use `.venv-app/bin/python setup_local.py --install-launch-agent` instead of the first command to build the app and write the plist together.

The tracked `.plist.in` file is a template. The installer writes a plist with absolute paths for this checkout because launchd does not expand `~` in plist paths. If you move the project, boot out the installed job, rerun the installer, and bootstrap it again. Existing `com.<user>.gemma-pihole-update` jobs remain visible in To-do & jobs; remove an older job before enabling the new one to avoid two monthly refreshes.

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

The agent prints a JSON object with `url`, `answer`, `evidence`, `source_date`, `uncertainty`, and `steps`. Dates are included only when visible on the opened page; otherwise `source_date` is null. The model server binds only to localhost. Stagehand's model callback and the decision loop both use Gemma's schema constrained chat endpoint.
