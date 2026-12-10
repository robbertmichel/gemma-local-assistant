# Voice-First Ollama Desktop App Proposal

## Goal

Create a simple macOS desktop application that:

- Starts Ollama automatically when the app launches.
- Optionally starts Open WebUI automatically.
- Opens the chat interface in a desktop window (no browser management).
- Supports continuous speech-to-text (STT).
- Supports streaming text-to-speech (TTS).
- Feels like ChatGPT Voice Mode.
- Stops Ollama and Open WebUI when the application closes.

---

# Recommended Architecture

## Option 1 (Recommended)

### Desktop Shell
Electron

Why:

- Easy local desktop app distribution.
- Can manage child processes.
- Can embed Open WebUI directly in a desktop window.
- Good microphone support.
- Easy system tray support.

### LLM

Ollama

Example:

```bash
ollama serve
```

Model examples:

```bash
ollama run gemma3
ollama run gemma2
ollama run llama3.2
```

### UI

Open WebUI

Run locally:

```bash
docker run -d \
  --name open-webui \
  -p 3000:8080 \
  --add-host=host.docker.internal:host-gateway \
  -v open-webui:/app/backend/data \
  ghcr.io/open-webui/open-webui:v0.13.5
```

### Speech-To-Text

Whisper.cpp

Reasons:

- Fast on Apple Silicon.
- Streaming support.
- Local.
- No cloud costs.

Alternative:

- FasterWhisper
- OpenAI Whisper

### Text-To-Speech

Kokoro

Reasons:

- Excellent quality.
- Local.
- Already installed.

---

# Desired User Experience

Launch:

```text
Voice Assistant.app
        ↓
Starts Ollama
        ↓
Starts Open WebUI
        ↓
Checks health
        ↓
Opens window
        ↓
Ready
```

Conversation:

```text
You talk
    ↓
Whisper streaming STT
    ↓
Text sent to Ollama
    ↓
Tokens stream back
    ↓
Sentence chunks sent to Kokoro
    ↓
Speech starts immediately
```

No push-to-talk.

Continuous conversation.

---

# Streaming TTS Design

Current code waits until the full answer is generated.

Instead:

```text
Ollama streams tokens
        ↓
Collect sentence
        ↓
Kokoro speaks sentence
        ↓
Continue receiving tokens
```

Example:

Ollama output:

```text
"The weather is nice today.
You can expect some rain tonight.
Temperatures remain mild."
```

As soon as the first sentence is complete:

```text
"The weather is nice today."
```

Kokoro starts speaking immediately.

This makes the assistant feel responsive.

---

# Process Management

Electron becomes the parent process.

### Start

```javascript
ollama serve
docker start open-webui
```

or

```javascript
docker run ...
```

if container not yet created.

### Stop

On app close:

```javascript
ollama stop <model>
docker stop open-webui
```

Then kill remaining child processes.

---

# Simple Folder Structure

```text
voice-assistant/

├── electron/
│   ├── main.js
│   ├── process-manager.js
│
├── backend/
│   ├── whisper_service.py
│   ├── kokoro_service.py
│   ├── ollama_service.py
│
├── frontend/
│   ├── voice-overlay.js
│   ├── microphone.js
│
└── package.json
```

---

# Better Than Open WebUI Alone

Open WebUI is excellent for chat.

It is not optimized for:

- always-on voice
- wake words
- streaming TTS
- desktop lifecycle management

Therefore:

### Keep Open WebUI

For:

- chat history
- model switching
- settings
- file uploads

### Add a Thin Voice Layer

For:

- microphone capture
- Whisper streaming
- Kokoro streaming
- process management

This minimizes custom code.

---

# Alternative (Even Simpler)

Skip Electron entirely.

Create a small Python application with:

- pywebview
- Ollama
- Open WebUI
- Kokoro
- FasterWhisper

Flow:

```text
Python App
    ├── Launch Ollama
    ├── Launch Open WebUI
    ├── Open pywebview window
    ├── Provide voice services
    └── Shutdown everything on exit
```

Advantages:

- Single language (Python)
- Smaller codebase
- Easier maintenance
- Uses the Python environment you already have

Since your current project is already Python-based, this is what I would personally build.

---

# My Recommendation

For your setup (macOS, Ollama, Kokoro, Docker, Open WebUI, Python already installed):

1. Keep Open WebUI.
2. Keep Ollama.
3. Use FasterWhisper or whisper.cpp for streaming STT.
4. Use Kokoro for TTS.
5. Build a small Python desktop app with `pywebview`.
6. Let that app:
   - start Ollama
   - start Open WebUI Docker container
   - open the UI in a native window
   - provide voice streaming services
   - stop everything when the window closes

This gives you a ChatGPT Voice–style local assistant with the least amount of new code and the fewest moving parts.
