# Gemma agent checkpoint

## Kokoro stop test fixture (2026-12-13)

- Scope: fix the full-suite error found after CLI modularisation. The test bypassed `KokoroVoice.__init__` and omitted its MLX/ONNX mode flag.
- Edited: `test_chat_stop.py`, `plan.md`, and this checkpoint. The test now sets `voice.onnx = False` for its mocked MLX worker; production voice code is unchanged.
- Checks: four `test_chat_stop` tests passed; full discovery passed 175 tests with one skip.


## CLI modularisation (2026-12-13)

- Scope: complete Step 3 of `plan.md` without changing CLI commands, model settings, or web imports.
- Edited: `assistant.py`, new `cli_runtime.py`, `plan.md`, `TODO.md`, and this checkpoint. The existing untracked ARM benchmark was left alone.
- Behavior: `assistant.py` keeps `MODEL_NAME`, `PERSONA_PROMPT`, the CLI arguments, and public wrappers. `cli_runtime.py` handles conversation flow, attachments, browsing, and streamed speech.
- Checks: 21 focused tests passed; `assistant.py --help` and a typed `exit` run passed in `.venv-app`; `git diff --check` passed. Full discovery ran 175 tests with one skip and one unrelated error: `test_chat_stop` constructs `KokoroVoice` without `__init__`, then `stop()` accesses the missing `onnx` attribute. No CLI tests failed.


## Full-profile Kokoro off/on benchmark (2026-12-11)

- Scope: four identical `/api/chat` requests through the running app with its full 26B server already loaded; order off, on, on, off. Same prompt and Bella voice; no browser preference was changed. Spoken requests synthesized audio but did not play it in a browser.
- Results: speech off took 1.933 s and 1.230 s total, with 58.8 MiB and 0 MiB new system swapouts. Speech on took 4.076 s and 3.774 s total, with 671.8 MiB and 6.9 MiB new swapouts. Each spoken turn produced one audio event; text answers were similar. First-token times were 1.129/0.391 s off and 0.387/0.370 s on.
- Interpretation: Kokoro roughly added 2.2-2.5 s to end-to-end completion for these short replies. The first spoken run coincided with much more swapping than the others, so swap volume is sensitive to current system memory state. `vm_stat` swapouts are system-wide, not attributable solely to Gemma. No runtime setting was changed.

## Medium 12B profile and full-profile RAM warning (2026-12-11)

- Scope: keep `full` as the existing 26B default, document a 32 GB unified-memory recommendation for it, and add an installable `medium` Gemma 4 12B option for 24 GB Macs. The active full profile was not changed.
- Selection: Unsloth `gemma-4-12b-it-Q5_K_M.gguf` (8.41 GB), its `mtp-gemma-4-12b-it.gguf` drafter (465 MB), and `mmproj-BF16.gguf` projector (210 MB), all listed in the model repository. Medium uses a 16,384-token context and MTP for text.
- Edited for this package: `model_profiles.py`, `install.sh`, `model_updates.py`, `browser_agent/llama_model.py`, `README.md`, `test_gemma_runtime.py`, `test_model_updates.py`, `test_browser_bridge.py`, and this checkpoint.
- Checks: 139 unit tests passed (one skipped); installer shell syntax, help text, and `git diff --check` passed. Medium download calls, profile selection, model server launch flags, and browser agent environment are covered by focused tests. Medium weights have not been downloaded, so live 12B inference and memory fit remain unverified.
- Kokoro measurement: with the 26B server unloaded, the worker used about 236 MiB RSS after loading and 457 MiB RSS after synthesizing one short Bella line; `vmmap` showed a 451 MiB physical footprint after synthesis. Metal allocations may not be fully reflected in these process figures. The current app-owned full server was reloaded afterward.

## Pre-small large-profile comparison (2026-12-11)

- Scope: compare commit `7bfdd8a` (immediately before the small profile) with the current full profile, using the same installed 26B GGUF and llama.cpp binary. No project settings or tracked code were changed for this test.
- Source comparison: both launch the 26B target with the same MTP draft, 16,384-token context, one slot, full GPU offload and Flash Attention. The current Kokoro worker adds `mx.set_cache_limit(0)`; speech queue behavior is otherwise nearly unchanged.
- Isolated baseline archive: `/private/tmp/gemma-pre-small-compare`, with symlinks to the current model files and environments. Sequential runs kept only one large model server loaded. The fixed prompt was “In one sentence, explain what a paper kite is.” Voice was Bella; one text-only and one spoken turn per version.
- Baseline: text 4.506 s, 64.0 MiB swapouts; spoken 3.963 s, 1,495.8 MiB swapouts. Current after unloading the baseline: text 3.868 s, 0 MiB swapouts; spoken 3.531 s, 0 MiB swapouts. A prior current run under severe memory pressure took about 65 s for each turn, so results are sensitive to system memory state and order; this is not a robust performance ranking.
- Conclusion: adding the small profile did not change the large-profile launch flags or model files. The pre-small version also showed substantial swapping during speech, so the small-profile change does not explain the regression. The current app-owned full server was reloaded through `/api/chat` and confirmed running afterward.

## GitHub installer (2026-12-10)

- Scope: add one install command for the documented core, voice, image, browser, and app setup; keep the manual README steps. The monthly LaunchAgent requires an explicit option.
- Edited: `install.sh`, `flux/requirements.txt`, `README.md`, and this checkpoint.
- Versions documented from the current Mac: Python 3.15.3, llama.cpp 1.1.1 (build 12977), FFmpeg 9.1, Stagehand 4.5.0, MLX Audio 0.6.9, spaCy 3.8.18, MFLUX 0.24.0. Python package requirements are pinned; Homebrew packages are not pinned.
- Checks: `bash -n install.sh`, installer help, invalid-option combination, and `git diff --check` passed. Full installation was not run because it installs packages and downloads large model files.

## Working rules

- Reuse the configured Gemma model across sequential requests. Keep each role's system instructions, history, and permissions in its own request; never merge role histories.
- Keep stable instructions first and changing task facts in the user request. Measure repeated prompt evaluation before claiming cache reuse.
- Make the smallest edit that solves a verified problem and reuse existing helpers.
- Within an approved task, implement, check, inspect failures, and make bounded corrections. Pause for material ambiguity or actions outside that scope.
- When correcting an attempt, record the exact expected result, actual result, and next test. Preserve failed attempts and verified progress in the task's checkpoint.
- Benchmark small edits and new code separately before enabling speculative decoding. Preserve the existing thinking and context settings.

## Recurring mistakes to avoid

- Do not infer background work or task progress from chat history; use the persisted task record.
- Do not put changing ledger facts in the system prompt; that defeats stable-prefix reuse.
- Do not unload Gemma after each CLI conversation when another task may follow. The former CLI `ollama stop` call was removed; inspect `assistant.py` before restoring one.
- Do not claim a prompt cache hit from prompt evaluation timing alone; Ollama does not expose a hit count here.
- Do not hardcode a model residency duration without a machine-specific memory qualification. The earlier `30m` override was removed after inspection; check Ollama request arguments in `test_gemma_runtime.py`.
- Do not create a real Tk root in the Codex seatbelt sandbox: macOS AppKit aborts the process before Python can raise an exception. `test_update_window.py` skips only in that sandbox and runs normally with GUI access.

## Current checkpoint

- Approved scope: inspect and improve the local Gemma workflow; preserve model, permissions, thinking and context settings.
- Edited files in this pass: `assistant.py`, `web/chat.py`, `benchmark_gemma.py`, `test_gemma_runtime.py`, `DONE.md`, and this checkpoint.
- Implemented: removed the unqualified 30-minute residency override from CLI and web requests. The CLI still avoids `ollama stop`, so Ollama's configured/default residency applies. The benchmark now streams like web chat and records first-token latency, output length and per-case medians.
- Verified: 20 focused tests and a separate 21-test streaming/task/web group passed. On 2026-12-04 after package updates, the GUI test still exited 134 at `tk.Tk()` inside the execution sandbox, but passed outside that sandbox (1 test, 0.704 s). This isolates the abort to sandboxed AppKit access rather than a test assertion or application logic. The 20 focused tests also passed again after the updates.
- Performance: the revised benchmark ran on 2026-12-04 with an already warm model. Median wall time was 0.762 s for a small edit and 32.805 s for new code; median first-token time was 0.249 s and 0.258 s. Median prompt evaluation duration was 3,459 ns and 5,542 ns. Output lengths varied for new code, and there is no comparable cold baseline or explicit cache-hit count, so no performance gain is established. Earlier non-streaming measurements remain historical and are not directly comparable.
- GUI correction verified: `test_update_window` skips inside the seatbelt sandbox and passes outside it (1 test). Full discovery now completes without SIGABRT: 67 tests ran, with one GUI skip and one unrelated error in `test_pdf_sections.PdfSectionTests.test_discussion_processes_each_section_then_synthesises`, which uses nonexistent `book.pdf` after the checkpoint API began requiring a real file.
- Next action: keep the current Ollama settings. If speculative decoding becomes available, benchmark it against the same small-edit and new-code cases with output checks before enabling it. Repair the separate PDF test fixture if full-suite green status is needed.
# Tool-call checks (2026-12-08)

- Scope: lint existing Excel and document-search MCP schemas; validate Gemma's Excel tool calls before execution. No new tool provider or general agent framework.
- Edited: `web/tool_checks.py`, `web/test_tool_checks.py`, `web/excel_mcp_client.py`, `web/excel_mcp_server.py`, `web/document_search_mcp_server.py`, `README.md`.
- Checks: `python -m unittest web.test_tool_checks` (3 passed); `python -m web.tool_checks` (OK); compileall of changed Python modules (passed), using `.venv-app/bin/python`.
- Remaining: No known issue. A live Ollama conversation was not run; the tool boundary was checked with the actual FastMCP schemas.

# Excel write preview and verification (2026-12-08)

- Scope: preview exact current/proposed cells before an edit; require a matching source-bound token; reopen saved edit and new-workbook copies to verify stored values.
- Edited: `web/excel_mcp_server.py`, `web/excel_mcp_client.py`, `test_excel_mcp.py`, `README.md`.
- Checks: `.venv-app/bin/python -m unittest test_excel_mcp web.test_tool_checks` (10 passed); `.venv-app/bin/python -m web.tool_checks` (OK).
- Remaining: No known issue. No live Ollama conversation was run. Formula verification checks the stored formula text, not its calculated result.

# Excel table filtering and targeted formula checks (2026-12-08)

- Scope: read-only filtering by explicit workbook, sheet, exact header, condition, value, and result limit; return full count, row numbers, and cell addresses. Expose formula text plus cached result for returned rows; check simple same-sheet SUM arithmetic in `inspect_cell`.
- Edited: `web/excel_mcp_server.py`, `web/excel_mcp_client.py`, `test_excel_mcp.py`, `README.md`.
- Checks: `.venv-app/bin/python -m unittest test_excel_mcp web.test_tool_checks` (14 passed), `.venv-app/bin/python -m web.tool_checks` (OK), compileall (passed).
- Limits: max 100,000 rows, 50 columns, 50 returned matches. SUM checks use cached operand values, so they do not prove upstream formulas or recalculate the workbook. No live Ollama conversation was run.

# Gemma bookkeeping review skill (2026-12-08)

- Scope: local, read-only bookkeeping review guidance for Excel requests; no ledger posting, new accounting connector, or jurisdiction-specific rules.
- Edited: `web/skills/bookkeeping-review/SKILL.md`, `web/bookkeeping_skill.py`, `web/excel_mcp_client.py`, `test_excel_mcp.py`, `README.md`, `DONE.md`.
- Checks: `.venv-app/bin/python -m unittest test_excel_mcp web.test_tool_checks` (14 passed); skill creator `quick_validate.py` (valid); MCP tool lint previously passed after the routing change.
- Remaining: No known issue. No live Gemma conversation run. The review still depends on the source documents supplied by the user.

# Excel tool-step TaskGroup error (2026-12-08)

- Cause: `web/excel_mcp_client.py` raised after six tool rounds; nested MCP/AnyIO contexts wrapped that RuntimeError as `unhandled errors in a TaskGroup`.
- Edited: `web/excel_mcp_client.py`, `test_excel_mcp.py`, `DONE.md`.
- Fix: allow ten rounds, then ask Gemma for a tool-free partial answer that states unfinished work. No invented completion or silent truncation.
- Checks: `.venv-app/bin/python -m unittest test_excel_mcp web.test_tool_checks` (15 passed); `.venv-app/bin/python -m web.tool_checks` (OK).
- Remaining: Running Gemma app must reload the changed Python module before retry. The exact user prompt was not recorded in the error log.

# Official Gemma MCP handler comparison (2026-12-10)

- Scope: add the official repository as a reference, validate the app's local MCP tool boundary, and compare it with Google DeepMind's handler. No runtime replacement or model change.
- Edited: `README.md`, `local_gemma.py`, `web/excel_mcp_client.py`, `web/test_tool_checks.py`, `test_excel_mcp.py`, `DONE.md`, and this checkpoint.
- Official source: `gemma/gm/tools/_manager.py` and `_mcp_manager.py` from `google-deepmind/gemma` main, downloaded to `/tmp`; isolated dependencies installed under `/tmp/gemma-handler-deps`, not in the app environment.
- Comparison: official `McpToolHandler` discovered and called a tiny in-memory FastMCP `double` tool (7 -> 14); bad-type and unknown-tool calls returned MCP errors. The app validator accepted the same valid schema and rejected the two bad calls before MCP execution. The official handler owns a FastMCP client and wraps tool output; the app owns a stdio session, validates JSON Schema, limits write tools by intent, and maps OpenAI-style call IDs.
- Repair: malformed model JSON is retained for validator feedback; when Gemma asks for more than four tools in a round, every extra call gets an explicit skipped result so the next model request has complete tool-call pairing.
- Checks: 23 focused tests passed (`test_excel_mcp`, `web.test_tool_checks`, `test_gemma_runtime`); actual local Excel MCP subprocess handled four calls in the five-call regression; MCP schema lint passed; changed Python compiled.
- Limit: comparison used the official handler source with an in-memory FastMCP tool and a mocked model for the app's five-call test. It did not load the JAX Gemma model or run a live model-generated tool call; the local llama server was stopped.

# Pre-commit project cleanup (2026-12-10)

- Scope: keep application source, tests, documentation, and small benchmark records available for the first commit while excluding generated runtime files and user data.
- Edited: `.gitignore` and this checkpoint. Removed `browser_agent/test_site.py`, an unreferenced standalone smoke-test page.
- Ignore rules cover Gemma Files, FLUX outputs and cache, downloaded models, local environments, web runtime data, generated app bundles, exports, reviews, Playwright snapshots, logs, WAV files, and Python/macOS cache files.
- Checks: `git check-ignore` matched representative generated files; `git ls-files --others --exclude-standard` showed 130 remaining source/documentation files, none over 5 MB; `.venv-app/bin/python -m unittest discover -v` passed 119 tests with one environment-related skip.
- Next action: review the untracked source list and make the initial commit when ready. No files are staged.

# Portable Pi-hole refresh LaunchAgent (2026-12-10)

- Scope: replace the username-specific tracked plist with a reusable template and installer for each checkout, while preserving detection of the existing installed legacy job.
- Edited: `browser_agent/com.gemma.pihole-update.plist.in`, `browser_agent/install_launchagent.py`, `browser_agent/README.md`, `web/task_store.py`, `test_task_store.py`, `test_launchagent.py`, and this checkpoint. The old tracked plist was removed from the working tree.
- Behavior: installer renders absolute Python, working-directory, and log paths into `~/Library/LaunchAgents/com.gemma.pihole-update.plist`; installation and activation are explicit commands in the browser-agent README. The app lists both generic and legacy schedule names.
- Checks: template passed `plutil -lint`; rendering found the active Python environment; full unittest discovery passed 121 tests with one environment-related skip.
- Limit: the previously installed username-specific LaunchAgent copy is unchanged. The initial Git commit still contains the old plist in history until that commit is rewritten.

# One-command local app build (2026-12-10)

- Scope: make the GitHub setup path build the macOS alias app with a generic bundle identifier and optionally generate the current user's LaunchAgent plist.
- Edited: `setup_local.py`, `setup_app.py`, `Voice Assistant.command`, `README.md`, `browser_agent/README.md`, and this checkpoint.
- Checks: `.venv-app/bin/python setup_local.py` built and signed `dist/Voice Assistant.app`; its Info.plist reports `com.gemma.voiceassistant` and the Gemma icon resolves; Flask served the web avatar as a 200 PNG; `zsh -n` passed for the launcher; 12 focused tests passed; `git diff --check` passed.
- Limit: alias-mode bundles refer back to this checkout. The `--install-launch-agent` option writes the user plist only when invoked and does not activate it; the previously installed legacy job was not changed.

# Profile-independent Kokoro playback (2026-12-11)

- Scope: use the small profile's Kokoro cache and direct Mac playback settings for both model sizes. Gemma model selection and context settings are unchanged.
- Edited: `model_profiles.py`, `voice/mlx_worker.py`, `web/app.py`, `web/chat.py`, `web/static/index.html`, `test_chat_reliability.py`, `README.md`, and this checkpoint. The prior README E4B removal remains in the working tree.
- Checks: 128 unit tests passed (one skipped), MCP tool schemas passed, the web page rendered with native speech, and a live full-profile Kokoro direct playback completed. `git diff --check` passed.
- Limit: playback now comes from the Mac running the app for both profiles; a remote browser does not receive speech audio events.

# About dialog (2026-12-11)

- Scope: add an in-app About button with a short product overview and built-in chat command examples. No screenshot or installation instructions appear in the dialog.
- Edited: `web/static/index.html`, `web/static/app.js`, `web/static/styles.css`, and this checkpoint.
- Checks: `node --check web/static/app.js`, HTML parser, and `git diff --check` passed.
- Limit: users cannot define custom slash commands in the current app. Unknown slash text goes to normal chat.

# Custom chat actions (2026-12-11)

- Scope: add locally saved user-defined slash actions, editable in About → My actions. A template contains `{input}` once, and `/name words` expands before existing chat routing. Built-in command names are reserved.
- Edited: `web/custom_actions.py`, `web/routes_chat.py`, `web/static/index.html`, `web/static/app.js`, `web/static/styles.css`, `README.md`, `test_custom_actions.py`, and this checkpoint.
- Checks: 18 focused unit tests passed; JavaScript syntax, HTML parsing, and `git diff --check` passed.
- Limit: actions are local to this Mac and do not sync across installations. An unknown slash name remains a normal chat message.
- Follow-up: The About editor showed “Unexpected token” when a running server returned HTML for `/api/actions` (consistent with the Python server not having been restarted after the route was added). `web/static/app.js` now reports a restart instruction for an HTML 404. Flask test client accepted the user's `ghibli` template, listed it, and expanded `/ghibli a forest`; JavaScript syntax and `git diff --check` passed. The sandbox could not reach the user's loopback server, so its live process remains unverified.

# App-owned process lifetime (2026-12-11)

- Scope: keep the macOS wrapper running after opening Chrome and stop the process group of the web server it launched when the app quits.
- Edited: `app.py`, `test_app_launcher.py`, `README.md`, and this checkpoint. Rebuilt `dist/Voice Assistant.app` locally.
- Checks: focused launcher and custom-action tests passed; py2app alias build completed and signed the app.
- Limit: closing a Chrome tab does not quit the app. A web server already running before app launch is not owned by that app instance and is not stopped by it.

# Browser wake phrase (2026-12-11)

- Scope: opt-in hands-free browser listening under Her voice. Browser microphone audio is segmented by local voice activity detection, sent as WAV to the existing local Whisper transcription route, and only a transcript beginning with “Hey Gemma” (or a follow-up during its two-minute window) is sent to chat. “Bye Gemma” turns listening off.
- Edited: `web/static/index.html`, `web/static/app.js`, `README.md`, and this checkpoint.
- Checks: JavaScript syntax and HTML parsing passed; 17 focused speech/chat tests passed; `git diff --check` passed.
- Limit: microphone recognition quality and permissions require an interactive Chrome test on the user's Mac. The microphone is released on switch-off, stop phrase, page exit, or failed server health check.
- Follow-up: hands-free utterances now end after three seconds of silence, with a 60-second maximum recording instead of 20 seconds. Updated the voice-card hint and README. JavaScript syntax and `git diff --check` passed.


- Latest adjustment: hands-free silence threshold changed to two seconds in `web/static/app.js`, the voice-card hint, and README.
- Transcription repair: live `/api/transcribe` returned HTML 500 because Finder's minimal PATH omitted the installed `/opt/homebrew/bin/ffmpeg`. `web/routes_speech.py` now finds Homebrew FFmpeg and returns JSON 503 if absent; `test_transcribe_ffmpeg.py` covers both cases. Restarted the root alias app as the current `dist/Voice Assistant.app`. A one-second silent WAV sent to the live endpoint returned HTTP 200 with a JSON `text` field. Focused tests and `git diff --check` passed.
- Kokoro follow-up: live logs showed `afplay` failing after Kokoro synthesis. Chat replies now stream Kokoro WAV audio to the browser. The browser ignores wake microphone input while chat is busy, audio is pending/playing, and for 700 ms afterward. Updated voice label and README. Restarted `dist/Voice Assistant.app`; live spoken `/api/chat` returned `token`, `audio` (441,660 base64 bytes), and `done` without errors. Seven focused tests, JavaScript syntax, and `git diff --check` passed. Interactive speaker and microphone echo behavior still need user verification.
- User paused hands-free rollout after breathing produced “okay/okey” and spoken words were misheard. The wake toggle and status are hidden in the browser UI; Record remains visible. README describes it as temporarily hidden. Added the repair to `TODO.md` and the app's local to-do list (id `45d202b3957f4c07af86722b977e9ff0`). Relaunched the app and verified served HTML hides wake controls and shows Record. Ten focused tests, JavaScript syntax, and `git diff --check` passed.

# Avatar false file match and slow chat (2026-12-11)

- Scope: stop generic mentions of Gemma from automatically selecting `Gemma Files/gemma-avatar.png` and switching ordinary chat to vision mode.
- Edited: `web/library.py`, `test_web_library.py`, and this checkpoint.
- Evidence: `mentioned_file` matched the word “Gemma” against `gemma-avatar.png`; recent model logs showed a vision model load and a 1,051-token prompt taking 45.35 seconds. The user's CPU screenshot showed 74.35% idle, so CPU saturation was not the observed bottleneck.
- Checks: 11 focused tests passed, including a regression that “Hello Gemma” does not attach the avatar while “Describe the avatar” still does. `git diff --check` passed. Restarted `dist/Voice Assistant.app`; port 8765 is live and no llama-server remains loaded until the next request.
- Limit: the full 26B profile can still have meaningful cold-start and generation latency. No runtime/model settings were changed without a controlled measurement.
- After the restart, two identical text-only `/api/chat` probes returned `hello` without errors. Cold request: 10.02 s total, 9.50 s to first byte; warm request: 0.77 s total, 0.69 s to first byte. Model log showed 1.87 s and 0.73 s inference totals respectively. This supports the avatar/vision switch as the immediate regression; it does not characterize longer replies or concurrent workloads. The user-provided Activity Monitor screenshots showed 74.35% CPU idle and green current memory pressure; cumulative swap used is not evidence of active swapping during a request.
- Memory correction: the user's screenshot showed pressure spikes during Gemma use. A 57-word text-only reply took 7.57 s and produced 15,700 new 16 KiB swap-out pages (about 245 MB), while system swap used reached 5.8 GB of 6 GB. This confirms pressure even without accidental vision mode. The full model weighs 16 GB with a 16,384-token context; the smaller E2B model is not installed. Asked the user which tradeoff to apply before changing profile/context settings.
- Follow-up with user's authorization to keep the current profile: process inventory found one current `Voice Assistant.app`, one web server, one managed `llama-server`, and an idle Ollama service with no model loaded. No older Gemma instance was found. With the full model loaded, macOS reported 23 GB used and 20 GB wired. A warm 57-word text-only reply took 2.27 s with 0 new swap-outs. The same prompt with speech caused about 304 MB swap-outs; a trial deferring Kokoro until generation completed caused about 472 MB and was reverted. Kokoro alone, after unloading the 26B model, took 2.28 s with 0 swap-outs. Thus combined 26B plus Kokoro and other open apps causes memory contention; the current model/context profile remains unchanged.
- Browser UI test: launched a fresh headless local Chrome with Stagehand, opened `http://127.0.0.1:8765/` (HTTP 200), sent `Reply with one word: hello.` (reply `hello`, 8.3 s including cold model load), then sent `/draw a simple blue paper boat on a white background` (generated image after 22.9 s). The image was saved as `flux/images/bbac4fcae44440838a56cad51df88cad.png` and visually inspected. FLUX unloaded the text model as designed. The temporary speech-order change was reverted and the app relaunched with its existing full profile.

# Native Gemma window (2026-12-11)

- The app wrapper now presents the local chat in a single `WKWebView` window instead of launching Chrome. The window uses the existing app lifecycle, so closing it terminates the app and stops any server it owns. The microphone capture delegate grants requests only to the local chat origin; macOS microphone permission still applies.
- Added `pyobjc-framework-WebKit==13.1` to app requirements, updated launcher tests and README, and rebuilt the alias app. Four focused launcher tests passed. A second app instance launched and stayed running for a smoke test, then was closed; the prior instance and its server were left running.
- Interactive Record and spoken audio inside the new window still need a user check on the Mac. Optional Stagehand browsing remains in Chrome.

# Medium profile and first-launch speech (2026-12-11)

- Installed Gemma 4 12B Q5_K_M, its MTP draft model, and vision projector in `models/12b`; `models/gemma-profile` now selects `medium`. Rebuilt and relaunched the app. A live spoken `/api/chat` request returned a short answer and a 345,660-character Kokoro audio payload with no speech error. The running `llama-server` command uses the medium model and draft model.
- The new WebKit window has fresh local storage; the voice switch previously initialized off when no setting was saved. `web/static/app.js` now enables spoken replies by default unless the user has explicitly saved off. Updated the visible label, asset version, and README.
- `install.sh` now defaults to medium and documents small/medium/full requirements; README matches. The installer completed successfully on rerun after an in-flight script edit disrupted the first run. `bash -n`, JavaScript syntax, `git diff --check`, and 22 focused tests passed.
- The app is open on the medium profile. Actual speaker output cannot be heard by this agent; user should confirm audibility in the window. The medium profile's memory use has not yet been benchmarked under extended conversation.

# Browser lookup diagnostics (2026-12-11)

- Scoped change: distinguish failed web search from failed page reading, report a short reason for each failed source in the chat status, and retain fallback to another source. Log each failed source's host, exception type, and reason locally without placing raw page content in the user-facing error.
- Edited `web/chat.py`, `test_internet.py`, and this checkpoint. The explicit `/browse` route now reports page-reading failures with the same safe reason. Corrected an existing test that expected `/browse` to take the GitHub README shortcut.
- Checks: 28 focused internet and browser bridge tests passed. No live external site was used for this diagnostic change; the tests cover failed search, failed page, explicit browse failure, and successful second-source fallback.

# Historical web lookup repair (2026-12-11)

- User supplied a screenshot of “who was genghis khan 2nd wife” failing before pages opened. Logs identified `rank_sources`: Google redirected the headless helper to its unusual-traffic page, and Bing RSS returned unrelated Outlook/phone results. Stagehand action formatting was not involved.
- Added Wikipedia API fallback for noncurrent factual questions when search feeds lack relevant sources, with ordinal and question-word normalization, result snippets for ranking, and a title relevance boost. Kept current information questions on the existing search path. Increased compacted page text to 6,000 characters and the answer excerpt to 7,000 so the relevant spouses section is visible. Stop after the first verified Wikipedia finding and reject “page does not state” as an answer.
- Live search ranked `Wives of Genghis Khan` first for the model's actual query. Live Stagehand read the section identifying Yesugen Khatun as a second-ranking khatun; full `run_chat` returned a sourced answer. 30 focused internet/browser tests passed and `git diff --check` passed. The running web server still needs restart to load this repair.

# DuckDuckGo-first web discovery (2026-12-11)

- General WEB searches now try DuckDuckGo Lite's organic links before Google Chrome search, Bing RSS, and the existing Wikipedia fallback. News and explicit GitHub release lookups retain their existing paths. Source URLs are unwrapped and checked for HTTPS, blocked hosts, and ad titles before the relevance filter.
- Tested the `ddgs` package's DuckDuckGo backend; it returned no results locally. DuckDuckGo Lite returned direct links, so the app uses a small standard-library HTML parser and has no new install dependency. The temporary `ddgs`, `primp`, and `lxml` packages were removed after the comparison.
- Live search found relevant links for the Genghis Khan question and for Hilversum weather. A complete chat lookup used DuckDuckGo, read the Wikipedia spouses page through Stagehand, emitted its source link, and answered with Yesugen Khatun as second-ranking wife. Updated README and browser guide; 32 focused internet/browser tests passed and `git diff --check` passed. Relaunched the dist app; its server health endpoint returned HTTP 200 with the new search order loaded.
