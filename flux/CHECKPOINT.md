# FLUX integration checkpoint

Scope: Gemma prepares prompts from chat and FLUX.2 Klein 4B generates local PNGs that appear in the same chat. A dedicated `flux/` workfolder stores model weights, outputs, prompt text files, and worker log. The left menu opens that folder in Finder. The composer accepts typing during work; Steer adds guidance to the current visible chat turn and restarts generation.

Edited: `web/image_generation.py`, `web/chat.py`, `web/routes_chat.py`, `web/routes_files.py`, `web/static/index.html`, `web/static/app.js`, `web/static/styles.css`, `README.md`, `flux/README.md`, `test_image_generation.py`.

Checks: mflux 0.24.0 installed in `.venv-image`; 512×512 CLI generation passed (4 steps, 3.02 GB peak MLX memory); full Gemma → FLUX handoff passed (768×768 PNG, chat image event, 3.18 GB peak MLX memory); HTTP image route returned 200 `image/png`; Finder endpoint returned the `flux/` path; 15 focused unit tests passed; JavaScript syntax parsed successfully.

Limitations: Steer restarts local inference because Ollama streaming calls cannot accept new input mid-response. Image generation does not make exact data charts or labels; use code or SVG for those.

Next: The web server was restarted after the final Python edit. Verify a new prompt file appears beside the next image made in chat.

Update (2026-12-08): Both user `/draw` requests and `/draw` commands written on a line in Gemma's streamed reply now invoke the FLUX worker. The reply path waits until the complete answer is assembled, so commands split across stream chunks are recognized. Edited `web/image_generation.py`, `web/chat.py`, and `test_image_generation.py`. Checks: 14 focused image tests passed. The already-running web server has not been restarted for this update; restart Gemma to load the changed Python code.
