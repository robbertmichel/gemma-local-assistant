# Gemma agent checkpoint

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

