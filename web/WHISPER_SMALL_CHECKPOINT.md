# Whisper small change

- Scope: Switch this voice project from multilingual Whisper base to multilingual Whisper small. The separate offline translator was not changed.
- Changed: `web/routes_speech.py`, `ears_engine.py`, `web/static/index.html`.
- Installed: Whisper `small` checkpoint in the local OpenAI Whisper cache; `whisper.load_model("small")` completed.
- Verified: A local `test_output.wav` transcription returned nonempty text in 1.2 seconds after 0.78 seconds model load in a fresh process. Restarted the web app and `/api/transcribe` returned the expected spoken sentence from that file.
- Limitation: This test clip is synthetic and does not measure recognition of the user's accent. The app still uses Whisper's transcription task, not speech translation.
