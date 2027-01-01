# Historical voice-assistant completion plan

Historical record of the initial CLI refactor and runtime repairs, retained on 30 December 2026. The architecture, completion claims and edit-size guidance below describe that earlier scope.

For the current system, see [README.md](README.md), verified completed work in [DONE.md](DONE.md), active session evidence in [AGENT_CHECKPOINT.md](AGENT_CHECKPOINT.md), and current working rules in [SKILLS.md](SKILLS.md). The numbered unfinished work queue is maintained locally in `TODO.md`. Current development includes three-Mac cooperation, unified INI configuration, Native/LiteRT task routing, the selected Qwen programmer rollout and browser access protection. Dory and Mistral are retired worker candidates; their results remain historical evidence.

Recorded status on 13 December 2026: the working voice assistant and runtime fixes are complete. The CLI conversation, document dispatch, and streaming orchestration live in `cli_runtime.py`; `assistant.py` remains the entry point and shared model configuration.

## Assumptions
- Goal is a usable local voice assistant on macOS using Gemma + Kokoro. Ordinary text chat now uses llama.cpp; Ollama remains an optional vision path.
- Existing files (`assistant.py`, `voice_engine.py`, `ears_engine.py`, `app.py`) should be reused where possible.
- Keep changes minimal and avoid adding dependencies unless required.

## Step 1 - Audit Existing Code
Acceptance criteria:
- Understand responsibility of each file.
- Identify duplicate logic and unused files.
- List every caller affected by changes.

Status: Complete.

## Audit Results

### Files and Roles
- `assistant.py` = current voice assistant entry point.
- `voice_engine.py` = reusable Kokoro TTS implementation.
- `ears_engine.py` = reusable Whisper STT implementation.
- `app.py` = macOS launcher for the local web interface, with an optional Open WebUI action.
- `tests/test_voice.py` = manual Kokoro smoke test.

### Duplicate Logic
- At the original audit, `assistant.py` contained speech and TTS implementation details. Those paths now use `voice/speaker.py` and `voice/listener.py`.

### Smallest Working Architecture
- Keep `assistant.py` as the entry point.
- Reuse `KokoroVoice` from `voice_engine.py`.
- Reuse `EarsEngine` from `ears_engine.py`.
- Remove duplicated voice code from `assistant.py`.
- Leave `app.py` unchanged unless a real integration gap is found.

Status: Complete.

## Step 2 - Choose the Smallest Working Architecture
Acceptance criteria:
- One clear entry point for each interface.
- Reuse existing `EarsEngine` and `KokoroVoice` if they are already fit for purpose.
- Avoid maintaining multiple speech implementations.

Status: Complete.

### Architecture Decision
- `assistant.py` remains the command-line voice entry point; `web_server.py` starts the browser interface.
- Remove Kokoro and speech-recognition implementation details from `assistant.py`.
- Use `KokoroVoice` from `voice_engine.py` through `voice/speaker.py`.
- Use `EarsEngine` from `ears_engine.py` through `voice/listener.py`.
- Keep the Gemma interaction loop in `assistant.py`; `local_gemma.py` handles the llama.cpp runtime.
- The later web interface uses `app.py` as its macOS launcher.

## Step 3 - Modularize Before Fixing

Acceptance criteria:
- Large functions moved into dedicated modules.
- `assistant.py` becomes a thin entry point.
- One responsibility per file.
- Small edits (<8000 chars each).

### Target Structure

```text
voice/
├── speaker.py          # speak()
├── listener.py         # listen()
└── __init__.py

assistant.py            # main loop only
voice_engine.py         # KokoroVoice
ears_engine.py          # EarsEngine
```

### Change Order

1. Create `voice/speaker.py`.
2. Create `voice/listener.py`.
3. Switch `assistant.py` imports to those modules.
4. Verify diagnostics.
5. Continue with runtime fixes.
6. Add minimal test.
7. Final verification.

Status: Complete. Speech capture and playback use dedicated modules. `cli_runtime.py` owns the CLI loop, streaming speech queue, and document dispatch; `assistant.py` exposes compatibility wrappers and the command-line entry point.

## Step 4 - Implement Missing Runtime Fixes
Acceptance criteria:
- Assistant starts cleanly.
- Speech recognition works.
- Gemma requests use the configured llama.cpp model; image attachments use the optional Ollama vision path.
- Voice playback works.
- Graceful shutdown.

Status: Complete. The local web and CLI paths, speech, model routing, and shutdown have been exercised in earlier checks.

## Step 5 - Add a Minimal Smoke Test
Acceptance criteria:
- One small test for non-trivial logic introduced during the fix.
- No unnecessary test framework changes.

Status: Complete. The project has focused voice, runtime, browser, document, and MCP tests.

## Step 6 - Verify
Acceptance criteria:
- Diagnostics checked.
- Run path identified and verified where practical.
- Document remaining known limitations.

Status: Complete for the implemented runtime. On 13 December 2026, 21 focused CLI-adjacent tests passed, the typed CLI started and exited cleanly, and full discovery passed 175 tests with one skip after correcting a `KokoroVoice.stop()` test fixture; see `AGENT_CHECKPOINT.md`.

## Change Reach Checklist
- assistant.py
- voice_engine.py
- ears_engine.py
- app.py
- tests/test_voice.py
- Any imports/callers identified during audit
