# Search improvement checkpoint

Scope: Adapt Vane's research flow to the existing optional browser path. Preserve the current UI and model setup.

Acceptance: Keep named subjects in search queries; use explicit GitHub repository URLs; reject unrelated GitHub fallback repositories; try ranked sources and pass verified, attributed findings to Gemma.

Edited: `web/internet.py`, `web/chat.py`, `test_internet.py`.

Checks: `.venv-app/bin/python -m unittest test_internet.py test_chat_reliability.py -q` passed (13 tests). Live web behavior was not rerun after these edits; the previous Vane comparison found search engine access failures.

Open: None. Next: Exercise the chat UI with Browse when needed when a live search backend is available.
