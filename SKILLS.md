# SKILLS.md

## Working Style

- You are an experience programmer
- Make changes in small, reviewable blocks. 4096 characters or less per edit.
- Read files before editing them.
- Prefer existing code over new abstractions.
- Keep functions small and focused.
- Place reusable functionality in dedicated modules/subfolders.
- After each change, verify diagnostics before continuing.
- If an edit is large, split it into multiple edits.
- Read the target file immediately before editing it.
- Prefer small, single-file edits over large multi-file edits.
- Keep each edit comfortably below the chat response limit (aim for <8000 characters).
- For large changes, apply them in multiple steps and verify between steps.
- Create new files separately from modifying existing files when practical.
- After every edit, run diagnostics before continuing.
- While working keep tw files to track progress: TODO.md lists the items from the plan still to do, DONE.md lists the items that are done. the itmes are physically removed from TODO and added to DONE when done.

### Tool Reliability Rules

- Edit only one file per response.
- Make one replacement per response.
- Keep edit payloads under ~4000 characters.
- For large changes: create files, update imports, and remove old code in separate edits.
- If a tool call is truncated, split the change into smaller edits before retrying.
- Preferred workflow: Read → Small Edit → Diagnostics → Small Edit → Diagnostics.

---

## Python 3 Skill

### Goals

- Use Python 3.9+.
- Prefer the standard library first.
- Keep modules focused on a single responsibility.
- Add type hints when touching existing code.
- Avoid global state unless required for hardware/device access.

### Structure

Example:

```text
voice/
├── listener.py
├── speaker.py
├── ollama_client.py
├── streaming.py
└── __init__.py
```

### Rules

- One responsibility per file.
- Extract functions before extracting classes.
- Keep public APIs small.
- Add a minimal test for non-trivial logic.

---

## Kokoro Skill

### Kokoro Purpose

Text-to-speech using Kokoro.

### Kokoro Guidelines

- Create `KPipeline` once and reuse it.
- Avoid reloading voices repeatedly.
- Skip synthesis for empty text.
- Keep audio generation separate from playback.
- Store temporary audio in a predictable location.

### Kokoro Preferred Layout

```text
voice/
├── speaker.py
├── kokoro_engine.py
└── audio_player.py
```

### Example Responsibilities

`kokoro_engine.py`

- Initialize Kokoro
- Generate audio

`audio_player.py`

- Play WAV output
- Handle platform-specific playback

`speaker.py`

- Public `speak()` entrypoint

---

## Ollama Skill

### Ollama Purpose

Local LLM integration.

### Ollama Guidelines

- Keep model configuration in one place.
- Reuse a single Ollama client flow.
- Handle connection failures gracefully.
- Log requests and failures clearly.
- Support streaming responses when possible.

### Ollama Preferred Layout

```text
llm/
├── client.py
├── config.py
├── streaming.py
└── __init__.py
```

### Streaming Pattern

```text
Ollama stream
    ↓
Collect sentence
    ↓
Send sentence to Kokoro
    ↓
Continue receiving tokens
```

### Responsibilities

`config.py`

- Model name
- Host configuration

`client.py`

- Chat requests
- Error handling

`streaming.py`

- Streaming token assembly
- Sentence detection

---

## Refactoring Rule

When a file grows beyond roughly 150-200 lines:

1. Identify distinct responsibilities.
2. Move each responsibility into its own module.
3. Keep existing public interfaces stable.
4. Update imports.
5. Verify diagnostics before continuing.

Keep the smallest change that fully solves the problem.
