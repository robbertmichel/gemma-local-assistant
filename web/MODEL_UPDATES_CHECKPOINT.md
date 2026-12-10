# Model update check checkpoint

- Scope: Add Gemma GGUF and FLUX to the right-panel update check. A later change routes Internet access through Gemma and removes Qwen from the check.
- Changed: `model_updates.py`, `web/static/app.js`, `web/static/index.html`, `test_model_updates.py`, `browser_agent/bridge.py`, `browser_agent/llama_model.py`, `web/internet.py`, `browser_agent/README.md`, `test_browser_bridge.py`, `test_internet.py`.
- Gemma: Compare installed target, MTP draft, and vision projector SHA-256 hashes with Hugging Face LFS hashes. Download changed assets, stage them locally, stop the managed Gemma server, and replace the files.
- FLUX: Compare the dedicated `flux/cache/hub` snapshot with the Hub revision and required model files. Download into that same cache.
- Verification: `.venv-app/bin/python -m unittest test_browser_bridge test_internet test_model_updates -v` passed (19 tests). A live Stagehand request through the Gemma 26B server read `https://example.com/` and returned `Example Domain` with evidence. The first attempt closed its browser session; the second completed. No live network update check or model download was run.
- Qwen removal: Deleted the 4.4 GB Hugging Face cache at `~/.cache/huggingface/hub/models--Qwen--Qwen2.5-7B-Instruct-GGUF` and its matching lock directory after the successful browser test. Historical `DONE.md` entries remain as records of past work.
- Live app check: Restarted the web app, then sent `/browse https://example.com What is the page title?` through `/api/chat` with Internet access enabled. It returned source `https://example.com/` and answer `Example Domain` after Qwen removal.
- Next action: None for the Gemma browser migration. Live Hugging Face model update check remains unrun because this change did not require a download.
