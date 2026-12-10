# Voice Assistant Completion Plan

## Assumptions
- Goal is a usable local voice assistant on macOS using Ollama + Gemma + Kokoro.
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
- `app.py` = separate Open WebUI launcher.
- `test_voice.py` = manual Kokoro smoke test.

### Duplicate Logic
- `assistant.py` contains its own speech and TTS implementation instead of using `voice_engine.py` and `ears_engine.py`.

### Smallest Working Architecture
- Keep `assistant.py` as the entry point.
- Reuse `KokoroVoice` from `voice_engine.py`.
- Reuse `EarsEngine` from `ears_engine.py`.
- Remove duplicated voice code from `assistant.py`.
- Leave `app.py` unchanged unless a real integration gap is found.

Status: Complete.

## Step 2 - Choose the Smallest Working Architecture
Acceptance criteria:
- One clear entry point.
- Reuse existing `EarsEngine` and `KokoroVoice` if they are already fit for purpose.
- Avoid maintaining multiple speech implementations.

Status: Complete.

### Architecture Decision
- `assistant.py` remains the only entry point.
- Remove Kokoro and speech-recognition implementation details from `assistant.py`.
- Import and use `KokoroVoice` from `voice_engine.py`.
- Import and use `EarsEngine` from `ears_engine.py`.
- Keep the Ollama interaction loop in `assistant.py`.
- Leave `app.py` unchanged because it is a separate UI launcher and is not currently called by the assistant.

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

## Step 4 - Implement Missing Runtime Fixes
Acceptance criteria:
- Assistant starts cleanly.
- Speech recognition works.
- Ollama requests use the configured model.
- Voice playback works.
- Graceful shutdown.

## Step 4 - Add a Minimal Smoke Test
Acceptance criteria:
- One small test for non-trivial logic introduced during the fix.
- No unnecessary test framework changes.

## Step 5 - Verify
Acceptance criteria:
- Diagnostics checked.
- Run path identified and verified where practical.
- Document remaining known limitations.

## Change Reach Checklist
- assistant.py
- voice_engine.py
- ears_engine.py
- app.py
- test_voice.py
- Any imports/callers identified during audit
