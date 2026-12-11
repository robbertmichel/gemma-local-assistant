# Gemma — a local voice assistant for macOS

Gemma is a personal assistant that runs on an Apple Silicon Mac. It brings local chat, speech, document work, spreadsheet tools, and optional web browsing into one browser interface. The microphone stays off until you press **Record**. Your chats stay in the browser, and files you give Gemma stay on your Mac.

<img src="web/static/gemma-avatar.png" alt="Gemma avatar" width="144">

This project was developed on a 24 GB Apple Silicon Mac. For an 8 GB Mac, start with the `small` profile. Its Gemma 4 E2B model has been tested on an 8 GB M1 for chat, image attachments, and Kokoro speech. The `full` profile and FLUX image generation need more memory.

## What it can do

| Area | What is available |
| --- | --- |
| Chat and voice | Stream replies from Gemma 4, record with Whisper, and speak with Kokoro. You can stop a reply or steer it while it runs. |
| Documents | Attach text, PDF, DOCX, images, and other supported files. Review PDF table reading order, resume long PDF jobs, and export speech as MP3. |
| Local search | Search text and PDFs in **Gemma Files** through a read-only MCP server, with file and page links beside the answer. |
| Excel | Inspect, filter, and audit `.xlsx` workbooks through a local MCP server. Edits show a preview and save a new copy. |
| Images | Make illustrations with FLUX.2 Klein, or show attributed Wikimedia Commons images when browsing is enabled. |
| Web | Let Stagehand open pages in local Chrome when you enable **Browse when needed**. Gemma shows the page links it used. |
| Tasks | Keep a local to-do list and see the status of longer jobs and installed schedules. |

The interface is served only at `127.0.0.1:8765`. Ordinary chat uses a private `llama-server` on `127.0.0.1:18082`. The Excel and document tools run as local stdio MCP servers. Browsing, model downloads, and optional Open WebUI use the network when you choose those features.

## Install

You need macOS on Apple Silicon and [Homebrew](https://brew.sh/). Run the installer from this checkout.

| Profile | Model | Context | Model directory |
| --- | --- | --- | --- |
| `small` | [Gemma 4 E2B Q4_K_M](https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF/tree/e3a2496ed4c0f928c7df4f62aba7d5174c28cd0a) | 8,192 tokens | `models/e2b/` |
| `full` (default) | [Gemma 4 26B A4B](https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF) with an MTP draft model for text | 16,384 tokens | `benchmarks/gemma_mtp/models/` |

### Small profile on an 8 GB Mac

```bash
bash install.sh --profile small
```

The installer verifies the pinned E2B weights and vision projector, about 4.1 GB total. Rerun the same command to resume an interrupted download.

If you’re upgrading from E4B, stop the running web server before running the installer. Once E2B is working, you can remove the old E4B weights and their projector from `models/small/` to reclaim disk space.

### Full profile

```bash
bash install.sh --profile full
```

Running `bash install.sh` also selects `full`. It downloads the 26B weights, MTP draft model, and matching vision projector. MTP proposes tokens that the main model checks during text generation.

Each profile installs chat, voice, FLUX dependencies, Stagehand, and the macOS app wrapper. Add `--core-only` for the core chat setup, or `--with-launch-agent` to activate the monthly browser hosts refresh. Browsing requires local Chrome. FLUX downloads its weights on first use.

### Start or switch profiles

Open `dist/Voice Assistant.app` if you installed the wrapper, or start the server and open <http://127.0.0.1:8765>.

```bash
.venv-app/bin/python web_server.py
```

To switch profiles, stop the running `web_server.py` process and rerun the installer with the other profile. Press Ctrl-C if you started it in a terminal, or quit the background process in Activity Monitor if you started it from the wrapper. The installer saves your choice in `models/gemma-profile`. Git ignores both model directories and the selection file.

### Verification on the 8 GB M1

At 8,192 tokens, E2B completed two cold text runs, two spoken replies, and an image attachment check with zero new swap-outs. These measurements count new writes to swap during each test. An earlier 768 × 768 `/draw` test measured a peak physical footprint of about 4 GB for the FLUX worker.

All 127 automated tests passed under each profile configuration. The 26B weights were absent on the 8 GB test Mac, so full-profile verification covered launch settings and fallback behavior with mocks.

The tested setup used Python 3.15.3, llama.cpp 1.1.1 (build 12977), FFmpeg 9.1, Stagehand 4.5.0, MLX Audio 0.6.9, spaCy 3.8.18, and MFLUX 0.24.0. Requirements files pin Python packages. Homebrew supplies the versions it currently offers.

### Install the full profile step by step

You need macOS on Apple Silicon, [Homebrew](https://brew.sh/), Python 3.15, and a `llama-server` build that supports the MTP draft model. This project currently uses Homebrew's Python and llama.cpp packages.

From the project directory:

```bash
brew install python@3.15 python-tk@3.15 llama.cpp
python3.15 -m venv .venv-app
.venv-app/bin/python -m pip install -r requirements-app.txt
```

The model files are deliberately excluded from Git. Download the three GGUF files used by the app into `benchmarks/gemma_mtp/models`:

```bash
.venv-app/bin/python - <<'PY'
from model_profiles import FULL, PROFILE_FILE
from model_updates import install_gemma

install_gemma(FULL)
PROFILE_FILE.parent.mkdir(exist_ok=True)
PROFILE_FILE.write_text("full\n")
PY
```

These are large downloads. Check the [model page](https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF) for its terms and access requirements.

Start the web app, then open <http://127.0.0.1:8765>:

```bash
.venv-app/bin/python web_server.py
```

The web page can open before every optional model and worker is installed. A missing component affects its matching feature; the rest of the interface can still run.

### Add voice and image features

For spoken replies, build the local Kokoro FP16 model in a separate environment:

```bash
python3.15 -m venv .venv-mlx315
.venv-mlx315/bin/python -m pip install --ignore-requires-python -r voice/requirements-mlx.txt
.venv-mlx315/bin/python -m spacy download en_core_web_sm
.venv-mlx315/bin/python -m voice.build_mlx_model
```

The `--ignore-requires-python` flag is needed because Misaki 0.9.4 declares an older Python range; this combination has been tested here on Python 3.15. Whisper transcription is installed with the main environment and downloads its model on first use. macOS will ask for microphone permission when you record.

For locally generated pictures:

```bash
python3.15 -m venv .venv-image
.venv-image/bin/python -m pip install -r flux/requirements.txt
```

The first `/draw` request downloads the FLUX model. Gemma drafts the image prompt, then unloads before FLUX starts. Chat waits until FLUX finishes.

Image attachments load the selected profile’s vision projector on demand. The next text-only chat returns to the text runtime. The full profile uses its MTP draft model during text generation. If the full model or its projector is missing, image requests can use the optional local Ollama model tagged `gemma4-26b-16k:latest`.

MP3 export also needs `ffmpeg` (`brew install ffmpeg`).

For web browsing, install the separate Stagehand environment and follow the [browser agent guide](browser_agent/README.md). Browsing uses local Chrome and is enabled per chat with **Browse when needed**. The guide also covers the optional monthly LaunchAgent that refreshes the browser's hosts list.

### Optional macOS launcher

The repository does not include a built `.app`. Run the setup script to build the local alias-mode wrapper. It checks that the bundle uses `Gemma.icns` and that the web avatar is present in `web/static`:

```bash
.venv-app/bin/python setup_local.py
open "dist/Voice Assistant.app"
```

The wrapper starts the local web app and opens it in your browser. Gemma looks for `llama-server` on `PATH` and in Homebrew’s standard locations, so it can also start from Finder. Keep the alias app with this checkout and its Python environments. You can also double-click `Voice Assistant.command` after building. The command-line voice assistant is available with `.venv-app/bin/python assistant.py`; it waits for **Hey Gemma** by default. Use `--no-listen` for typed input.

If you also want the monthly browser filter schedule, create the Stagehand environment first, then build the app and write your personal LaunchAgent plist in one command:

```bash
.venv-app/bin/python setup_local.py --install-launch-agent
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.gemma.pihole-update.plist"
```

The script writes absolute paths for your checkout. The schedule is optional and is activated only by the `launchctl` command. See the [browser agent guide](browser_agent/README.md) before enabling it when an older Gemma schedule is already installed.

## Working with files

Put files in `Gemma Files` or attach them in chat. Supported attachments include TXT, Markdown, CSV, JSON, HTML, XML, Python, PDF, DOCX, XLSX, PNG, JPG/JPEG, and WebP, up to 50 MB each. **Gemma Files**, uploads, task state, generated images, model weights, and caches are ignored by Git.

| In chat | Result |
| --- | --- |
| **Find** or `/find topic` | Search local documents and show source links. Scanned PDFs need OCR first. |
| **Excel** or `/excel ...` | Inspect an `.xlsx` workbook. Audits report observed issues and their limits; formulas are not generally recalculated. |
| **Create** or `/draw description` | Make a local FLUX image and save its prompt alongside it in `flux/images`. |
| `/browse URL question` | Open a specific page with Stagehand when internet access is enabled. |
| `/work list` and `/work read name.md` | Read persistent notes in `Gemma Files/work`. `/work save` and `/work append` write notes there. |
| `/todo list` or `/jobs` | See local tasks and installed schedules. |

For Excel edits, Gemma previews the exact cells and writes a new workbook under `Gemma Files/excel-output`; the original is preserved. The audit can find stored formula errors, broken references, duplicate transaction IDs, and some running-balance or simple SUM mismatches. A cached formula value is not proof that the formula is correct. Bookkeeping review is read-only and cites workbook cells; it does not post ledger entries.

Before a long PDF read or MP3 export, use **Review PDF tables** to check pages where extracted reading order looks uncertain. Choices are saved for that PDF. Long jobs resume from the last completed chapter; a stopped chapter starts again. Exports can take hours for a book-length document.

## Project layout and checks

| Path | Purpose |
| --- | --- |
| `web/` | Flask interface, local MCP servers, routes, and browser assets. |
| `voice/` | Speech capture, Kokoro worker, and voice helpers. |
| `browser_agent/` | Stagehand browsing and page filtering. |
| `flux/` | FLUX notes, cache, and generated images. |
| `benchmarks/` | Gemma runtime benchmarks and reproducible comparisons. |
| `Gemma Files/` | Your local documents and persistent work notes; ignored by Git. |

Run the test suite and lint the MCP tool definitions with:

```bash
.venv-app/bin/python -m unittest discover
.venv-app/bin/python -m web.tool_checks
```

The [development checkpoint](AGENT_CHECKPOINT.md) records recent changes and verification. The [FLUX notes](flux/README.md) and [browser agent guide](browser_agent/README.md) cover those optional workers in more detail.

## Upstream projects and model sources

This project connects existing open-source tools; it does not include their source or model weights. Thanks to the teams behind:

- [Google DeepMind's Gemma repository](https://github.com/google-deepmind/gemma) for the reference implementation and tool-use guidance. Both profiles run Unsloth’s Gemma 4 GGUF builds through [llama.cpp](https://github.com/ggml-org/llama.cpp).
- [OpenAI Whisper](https://github.com/openai/whisper) for transcription, [MLX Audio](https://github.com/Neywa-Labs/mlx-audio) for Kokoro speech, and the [Kokoro model files](https://huggingface.co/mlx-community/Kokoro-82M-bf16).
- [MFLUX](https://github.com/mflux-community/mflux) for local image generation with the [FLUX.2 Klein MLX model](https://huggingface.co/mlx-community/flux2-klein-4b-4bit).
- [Stagehand](https://github.com/browserbase/stagehand) for browser work and [StevenBlack/hosts](https://github.com/StevenBlack/hosts) for the optional page filter, following the [Pi-hole Docker project's default-list source](https://github.com/pi-hole/docker-pi-hole). [Vane](https://github.com/ItzCrazyKns/Vane) informed the search flow and source attribution; this app does not embed Vane.
- The [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) for the local Excel and document servers.
- [Ollama](https://github.com/ollama/ollama) for the optional vision path and [Open WebUI](https://github.com/open-webui/open-webui) for the separate optional web interface.

Each upstream project and model has its own licence or terms. Review those before redistributing a bundled build.

## Licence

Original code and documentation © 2026 Robbert Michel. Licensed under the [MIT License](LICENSE). Third-party projects, models, and assets retain their own licences.

This is a personal project. It is not affiliated with or supported by my employer.

The project is provided as is, without warranty. Test it in a safe environment before relying on it.

If you use it, I’d love a comment saying where you’re from—perhaps with a link to a nice photo of your pet, town or region. Think of it as modern postcardware 😊 This is an invitation, not a condition of use.

Feedback and suggestions are appreciated.
