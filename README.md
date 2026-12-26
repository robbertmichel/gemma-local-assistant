# Gemma — a local voice assistant for macOS

<p><img src="web/static/gemma-avatar.png" alt="Gemma avatar" width="144" align="left" hspace="16">Gemma is a personal assistant that runs on Apple Silicon and Intel Macs. It brings local chat, speech, document work, spreadsheet tools, and optional web browsing into one app window. The microphone stays off until you press <strong>Record</strong>. Your chats stay in the app, and files you give Gemma stay on your Mac.</p>

<br clear="all">

![Gemma chat in Chrome showing a hand-drawn flowchart beneath the reply](docs/images/gemma-chat-screenshot.png)

This project was developed on a 24 GB Apple Silicon Mac. For an 8 GB Mac, start with the `small` profile. Its Gemma 4 E2B model has been tested on an 8 GB M1 for chat, image attachments, and Kokoro speech. The `medium` profile is intended for a 24 GB Mac. **The `full` 26B profile needs at least 32 GB of unified memory** for practical use with speech and other apps open. FLUX image generation also needs memory headroom.

## What it can do

| Area | What is available |
| --- | --- |
| Chat and voice | Stream replies from Gemma 4, record with Apple speech and a Whisper base check on macOS 26+, and hear Kokoro replies. You can stop a reply or steer it while it runs. |
| Documents | Attach text, PDF, DOCX, images, and other supported files. Review PDF table reading order, resume long PDF jobs, and export speech as MP3. |
| Local search | Search text and PDFs in **Gemma Files** through a read-only MCP server, with file and page links beside the answer. |
| Excel | Inspect, filter, and audit `.xlsx` workbooks through a local MCP server. Edits show a preview and save a new copy. |
| Images | Make illustrations with FLUX.2 Klein, or show attributed Wikimedia Commons images when browsing is enabled. |
| Web | Stagehand can open pages in local Chrome. **Browse when needed** is on by default. Gemma shows the page links it used. |
| Tasks | Keep a local to-do list and see the status of longer jobs and installed schedules. |

The interface is served only at `127.0.0.1:8765`. Ordinary chat uses a private `llama-server` on `127.0.0.1:18082`. The Excel and document tools run as local stdio MCP servers. Browsing, model downloads, and optional Open WebUI use the network when you choose those features.

### Models and how they fit together

See [Model architecture](MODEL_ARCHITECTURE.md) for what each model does, which profile to run, and how chat, voice, images, and diagrams fit together.

Native project components compile on the destination Mac during installation. Full ARM and Intel installers build the selected C PCM audio converter with `python -m native_build --pcm-backend c`, plus the Swift speech helper with `--apple-speech` on macOS 26+. Intel also builds its pinned CPU llama.cpp locally. Native helper builds verify the local architecture and record source/compiler details in ignored `.native-runtime/builds.json`. App startup and requests do not compile these helpers. Apple Command Line Tools are required; missing builds should be repaired by rerunning installation. Package-manager dependencies and Apple's internal runtime/shader compilation retain their own behaviour. Rust joins the Homebrew installation requirements only when an adopted module needs it. Follow the [module benchmark table](benchmarks/checker-base-results.md), where the chosen implementation is **bold** and both latency and memory are recorded.

Apple speech rebuilds are signed and checked in a separate folder before replacing the working helper. Compilation, signing or verification failures leave the old helper in place. Publication failures trigger rollback; if that also fails, the error gives the location of the retained recovery copy. You can check the current toolchain and build fresh native helpers and an app wrapper in a private staging folder:

```sh
.venv-app/bin/python -m benchmarks.installer_staging --directory .native-runtime/install-check-1
```

Use a new folder name each time to preserve earlier results. This uses the dependencies already installed on that Mac. It does not replace the live app, download models or test a clean installation.

```mermaid
---
config:
  look: handDrawn
---
flowchart TD
    A["Gemma Local Assistant"] --> B["Gemma 4 · Chat and vision"]
    A --> C["Apple speech + Whisper base check"]
    A --> D["Kokoro · Text to speech"]
    A --> E["FLUX.2 Klein · Images"]
    B --> F["Small: E2B · Medium: 12B · Full: 26B A4B"]
    B --> H["Native / llama.cpp · all profiles"]
    B --> I["Optional LiteRT GPU · qualified 12B local trial"]
    G["Native MTP draft · Medium and full text chat"] --> H
```

Ask Gemma to **show me a diagram of the models used by Gemma** to see this diagram in chat. For bar charts, line charts, scatter plots, and two- or three-set Venn diagrams, provide the values or set relationships in chat or in a readable attachment. Gemma prepares the labels and data, and the chat renders the result locally. Flowcharts and Venn diagrams use a hand-drawn style. FLUX handles illustrations and photos.

Once a bar or line chart is finished, use its **Bar**, **Line** or **Data** buttons. You can also send “show bar chart”, “show line chart” or “show chart data” to change the latest chart. The same route accepts a microphone transcript after you send it. This changes the view locally, with no model request or change to the values. The data table works with a keyboard and keeps the original labels and amounts. Commands against an unfinished chart ask you to retry; quoted commands stay ordinary chat. Remove an attachment before using a view command. Live microphone and independent screen-reader acceptance are still pending on each Mac.

### Voice input

Current speech testing and acceptance are **English only**. Dutch is kept as future reference; Slovak belongs to a separate project.

Kokoro's installed default speech speed is **1.1×**. Adjust it under **Her voice** in the toolkit; explicit slider choices are remembered. The old automatically saved 1.2× default follows the new installed default, while other saved custom speeds are preserved.

Press **Record** to dictate one message. Recording ends after about 1½ seconds of quiet following speech; you can also press the microphone's **Stop**. The limit is two minutes, or 15 seconds without detected speech. If audio monitoring is unavailable, use Stop; the two-minute limit still applies. These are initial energy-detection settings, with real-microphone qualification still pending.

For a repeatable transcription test, select **Keep next recording for ASR tests (saved locally)** before pressing Record. Use the microphone's **Stop** when finished: test recordings allow pauses and keep the two-minute cap. This saves the original audio under ignored `web/data/asr-tests/` before transcription, including when recognition fails. The option resets after recording starts; ordinary clips are deleted after processing. Saved test clips remain until you remove them. Restart Gemma and refresh the browser after updating to load this option. The [English reference script](benchmarks/owner-english-reference.txt) and [benchmark report](benchmarks/checker-base-results.md) describe accuracy, speed and memory comparisons on the same saved clip. Stutters/restarts need a checked spoken reference before script differences can be called recognition errors.

On macOS 26+, Apple speech transcribes first and multilingual Whisper `base` checks the recording through the **C++ whisper.cpp checker**, compiled locally during installation. It exits after each check; production checking does not load PyTorch. Press Send whenever the Apple text is ready. **🤬 Whisper heard:** shows only differing words in the composer and chat; missing words use `[omitted: …]`. Full alternatives remain available to Gemma and the transcript-choice buttons. Gemma favours a coherent Apple reading when the checker is garbled, and can clarify plausible meaning changes. Edited drafts are kept, with an explicit choice to use Apple text. New Chat stops/discards the old recording. Automatic follow-ups cannot repeat tool actions; a failed/empty check does not restart a reply.

See [Apple speech and transcription checking](docs/APPLE_SPEECH.md) for language setup, recording-cache settings and the explicit Whisper fallback. Older macOS versions use Whisper `small` through a locally compiled C++ helper; the CLI uses that helper too. It supplies wake-confidence data and exits after each request. Set `GEMMA_WHISPER_SMALL_BACKEND=python` for the explicit cached-checkpoint Python override. See the [measured results](benchmarks/apple_speech-results.md) for speed and memory limits.

## Install

<a id="verification-on-the-8-gb-m1"></a>
<a id="native-llamacpp-rebuild-on-intel"></a>

Follow the [manual installation and setup guide](docs/INSTALL.md) for Apple Silicon or Intel. It covers Small, Medium and Full profiles, optional LiteRT, browser passwords, SSH and shared RAG, voice/image features, and the private source-bootstrap preview.

For an existing installation, see [start or switch profiles](docs/INSTALL.md#start-or-switch-profiles), [browser sign-in](docs/INSTALL.md#how-do-i-sign-in-to-the-browser-interface) and [access through an SSH tunnel](docs/INSTALL.md#how-do-i-open-another-macs-gemma-page).

The guide also keeps the [8 GB verification](docs/INSTALL.md#verification-on-the-8-gb-m1) and [Intel build measurements](docs/INSTALL.md#native-llamacpp-rebuild-on-intel).

## Can Gemma use my preferences?

Three optional Markdown files let you give Gemma a little background without repeating it in every chat. They are prompt context, not model training or permanent memory. Installation prepares private copies; for an existing installation, run:

```bash
.venv-app/bin/python -m web.personal_context
open -e web/data/personal-context/*.md
```

Replace the commented examples with your own notes, keeping each file under 1,000 characters:

| Private file | What to put in it | Example (fictional) |
| --- | --- | --- |
| `about-me.md` | Your background and everyday preferences | `Preferred name: Alex. Use metric units and explain unfamiliar terms.` |
| `anti-ai-writing-style.md` | Your rules for drafts | `Use plain English. Keep paragraphs short. Do not invent personal experiences.` |
| `my-company.md` | Current company or project facts and goals | `Example Studio serves local businesses. This quarter we need to finish two client projects.` |

The [starter examples](docs/personal-context/) contain comments only, so they add no fictional facts until you replace them. Then edit the existing section in private `gemma.ini`, or add it once if absent:

```ini
[personal_context]
enabled = true
directory = web/data/personal-context
```

Restart Gemma after changing the INI. Later edits to the Markdown files apply to the next normal chat request. Identity notes can personalise chat; writing rules apply to drafting; company notes are included for company, client, team or project questions. Missing files are optional; oversized files produce an error asking you to shorten them. The generic [Gemma skill](web/skills/personal-context/SKILL.md) keeps these preferences separate from tool permissions and evidence of actions. Existing private writing guidance remains available for drafts.

The feature starts disabled on every installation type. Private files are Git-ignored and are not automatically copied to other Macs; fill them separately where you want them. Keep passwords, keys and sensitive details out. Browsing, helper calls and file tools do not receive these files through this loader.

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

Open **About → My actions** to save a custom slash shortcut. For example, name it `anime` and use `/draw anime-style illustration of {input}` as its template. Then `/anime a fox` creates an anime-style image of a fox. Actions are stored locally in `web/data/actions.json`; built-in command names are reserved.

For Excel edits, Gemma previews the exact cells and writes a new workbook under `Gemma Files/excel-output`; the original is preserved. The audit can find stored formula errors, broken references, duplicate transaction IDs, and some running-balance or simple SUM mismatches. A cached formula value is not proof that the formula is correct. Bookkeeping review is read-only and cites workbook cells; it does not post ledger entries.

For write-enabled Excel requests, the app supplies the completion message after reopening the saved file and checking the requested values. It checks that the original stayed unchanged and that the saved file still matches when the reply is sent. The model's assurance alone cannot produce a verified-save message. Missing, failed or stale evidence leaves the change unverified; if a tool failed after saving, inspect the output folder before trying again. Checking stored cells does not prove that the calculation or the model's proposed changes were right.

Excel write attempts and verified results are also recorded privately in `web/data/execution-receipts/receipts.sqlite`. The app records the pending attempt before calling the tool, then commits the verified result before confirming success. The journal stores file IDs, hashes, counts and timestamps; it does not store raw cell values or passwords. It survives a restart. A pending attempt after a crash stays uncertain, and the same request cannot repeat the write automatically. Keep the journal private alongside the saved workbooks.

The task list distinguishes a verified save from partial or unverified work. Ordinary chat completion says “Reply finished; no external action confirmed.” Stopping a request retains any files and evidence already saved. Signed-in clients can inspect a request's recorded metadata at `/api/executions/<request_id>`; a historical receipt does not prove that a worker is still running or that the file has remained unchanged since verification.

Document search records the exact source hash, passage hash and page or line location. It checks file contents even when the size and timestamp haven't changed, and checks again before releasing a document answer. Source links open that version or ask you to search again if it has changed. Markdown links open the indexed Markdown itself; a `Source:` header cannot redirect them to another file. These checks read each eligible file on every search, so a large collection can add disk work. Existing indexes rebuild once to add source hashes. A private temporary snapshot keeps extraction consistent; interrupted processes can leave a private extraction snapshot in the system temporary directory.

Gemma has no calendar, payment-account or scheduled-reminder integration. Recognised requests for those changes receive an explanation that nothing was done. Generated chat and read-only Excel replies also check completed sentences for common English claims such as “I saved”, “I moved” or “the workbook was updated”, before displaying or speaking them. Detected claims become an unverified-result message. Chat appears a sentence at a time; speech can still overlap later generation. Explicit readback and code-owned tool receipts keep their separate paths. This conservative language check can reject quoted examples and miss unfamiliar wording; it is not universal semantic verification. Coding-helper output remains explicitly unverified advice. The local `/todo` list is a separate feature.

Before a long PDF read or MP3 export, use **Review PDF tables** to check pages where extracted reading order looks uncertain. Choices are saved for that PDF. Long jobs resume from the last completed chapter; a stopped chapter starts again. Exports can take hours for a book-length document.

In PDF review, **Original** shows the extracted text, **Revised** lets you edit the proposed reading order, and **Diff** shows what changed. Use the arrow keys between tabs, or type `show original`, `show revised` or `show diff` in the view-command box. These commands change the view locally. To save a reading, choose Original or Revised and use the explicit save button; viewing Diff does not approve it.

Unsaved edits survive view changes and page navigation for up to eight edited pages in the open document. Save an edited page before editing more; existing drafts are not evicted to make room. Save before reloading or changing documents. Only your selected view is remembered across a reload, not unsaved text.

## Project layout and checks

For setup diagnostics, run `.venv-app/bin/python -m web.diagnostics`, or read `/api/diagnostics` from the local web app after restarting it. The summary checks the selected profile, native checker, speech/browser worker files and model assets, with repair actions for missing files. It does not start workers, load models, build or download anything. File readiness does not establish Apple locale-asset readiness, package/ABI compatibility or running-service health. Memory counters distinguish total RAM, free/inactive pages and this process's peak RSS; they are not a guaranteed model budget or whole-app physical footprint. The summary does not dump environment variables or credentials.

| Path | Purpose |
| --- | --- |
| `web/` | Flask interface, local MCP servers, routes, and browser assets. |
| `voice/` | Speech capture, Kokoro worker, and voice helpers. |
| `browser_agent/` | Stagehand browsing and page filtering. |
| `flux/` | FLUX notes, cache, and generated images. |
| `benchmarks/` | Gemma runtime benchmarks and reproducible comparisons. |
| `tests/` | Python and JavaScript regression tests and optional manual checks. |
| `Gemma Files/` | Your local documents and persistent work notes; ignored by Git. |

Run checks from the repository root:

```bash
.venv-app/bin/python -m unittest discover -s tests -t .
node --test tests/test_*.js
.venv-app/bin/python -m web.tool_checks
```

Standard unittest commands use temporary default configuration, keeping your installed backend policy and credentials out of unit fixtures. Tests that exercise configuration provide their own fixtures; direct optional hardware/browser/audio entry points keep their real installation settings.

Run a focused Python module with `.venv-app/bin/python -m unittest tests.test_gemma_runtime`. Add future regression tests under `tests/`; keep runtime validation and installation commands such as `runtime_smoke.py` at their documented entry points. Optional real Chrome checks use `.venv-stagehand315/bin/python -m tests.test_recording_chrome`; manual Kokoro playback uses `.venv-app/bin/python -m tests.test_voice`. The legacy desktop Tk window check requires working Tk and an active desktop session: run `GEMMA_TEST_TK=1 .venv-app/bin/python -m unittest tests.test_update_window`. These optional checks are not started by standard discovery. Intel currently lacks a usable Tk library; that optional window is not qualified there.

For signed-in browser transport, run `.venv-app/bin/python -m benchmarks.web_tunnel_workflow --local --output .native-runtime/tunnel-workflow-first.json`. This needs the existing Chrome/Stagehand test environment. It uses synthetic credentials, temporary uploads and a deterministic worker behind the actual login, chat and Stop routes. The browser check blocks local model files and inference-runtime imports; it does not uninstall or stop your model. This audit guard is a test check, not a general operating-system sandbox.

For a cross-Mac trial, run `.venv-app/bin/python -m benchmarks.web_tunnel_workflow --serve` on the test host and leave its Terminal open. It prints an isolated fixture port. On a client with that host registered, run `.venv-app/bin/python -m benchmarks.web_tunnel_workflow --peer <registered-peer-id> --fixture-port <printed-port> --output .native-runtime/tunnel-workflow-first.json`, replacing both placeholders. The client runs two signed-in checks over separate SSH tunnels. Press Enter in the host Terminal to stop the fixture. Use new result filenames; the production web port is rejected. These checks cover synthetic upload/stream/Stop/disconnect/logout transport, with no microphone, model inference or audible speech. Live-model and physical-audio acceptance are separate.

### Can I leave the coding comparison running overnight?

This is the archived item 119 experiment, retained to reproduce its original scores. New coding comparisons use the version-two checks below with thinking off. Do not start the archived run automatically. It compares the installed 16K Gemma model with Dory 1.0-4B BF16 at four loops, using the verified BF16 files and locally compiled runtime already staged on the development Mac. Its original plan can still be inspected:

```bash
.venv-app/bin/python overnight_coding.py
```

This is a dry run. When you're ready to leave it working:

```bash
.venv-app/bin/python overnight_coding.py --run
```

Allow up to three hours for each setup: native Gemma with thinking on, Dory with four loops and thinking on, native Gemma with thinking off, then LiteRT Gemma with thinking on and off. That's up to fifteen hours overall plus startup and restoration; each setup may finish sooner. All five use a16K context and the same nine synthetic tasks. Each task allows up to three proposals, ten minutes per answer and12,288 generated tokens. The model sees public test feedback when repairing its code;37 withheld checks score the final proposals. The tasks cover small functions relevant to configuration, model sharing, context and benchmark reporting. Passing them does not complete the corresponding application work or establish full repository-agent ability.

Keep the Mac plugged in, its lid open and the terminal open. The launcher prevents idle sleep while running. It uses one model at a time, retains the256MiB new-swap guard and releases the normal chat model during the trial. Ctrl+C once stops the trial and attempts to restore the previous text-model state. The experiment is silent and doesn't train weights or apply code to the application. Candidate functions and results stay in ignored `.native-runtime/overnight-coding/` for review. Avoid changing the checkout while it runs; use `--hours 1` for a shorter budget per setup.

Check progress from another terminal:

```bash
.venv-app/bin/python overnight_coding.py --status
```

### How do we check coding repairs now?

A reply that passes two simple examples can still fail on malformed input or return data tied to the original object. The version-two fixture checks exact types, missing and unknown fields, duplicates, ordering, budget boundaries, input changes and nested aliases. It has separate implementation tasks and deliberately defective starting functions, so repair ability is actually exercised.

Prepare a fresh private fixture before a comparison:

```bash
.venv-app/bin/python -m benchmarks.coding_bundle_v2 --freeze .native-runtime/coding-v2/run-01
```

This verifies the reference functions and seeded failures in the macOS sandbox, then records hashes for public checks, fresh held-out values and the evaluator revision. It does not call a model. Choose a new directory each time; existing evidence is preserved. Changing a frozen fixture or evaluator blocks scoring.

The `benchmarks.coding_trial_v2.solve` interface accepts a generation callback and allows at most three proposals. Repairs receive concrete public expected-versus-actual failures. Held-out checks score the first and final proposals only after generation has ended, and never enter repair feedback. Reports distinguish implementation, seeded repair, incomplete answers, exhausted repairs and held-out failures. Candidate code runs in the bounded sandbox; it is not applied to Gemma. The native/LiteRT comparison is a separate step, using the same frozen fixture and thinking off. Original overnight files and scores stay unchanged.

For the focused M5 comparison, inspect the plan with `.venv-app/bin/python -m benchmarks.coding_compare_control --bundle .native-runtime/coding-v2/run-01`; add `--run` to start it. It compares native, LiteRT, LiteRT and native, using the same frozen tasks and thinking off. Each block reuses its loaded model. Limits are three proposals, two minutes per response and five minutes per task, with the 256 MiB new-swap guard retained. The M5's normal chat model is released during the trial and restored afterward; the other Macs are unaffected. Results and partial streams stay private. This measures the installed quantised stacks, whose model packages differ; it does not change the default backend.

The focused comparison now enables LiteRT's optional local-attention ring-buffer cache; the prototype's default remains unchanged. On the M5, both stacks scored 10/12 across two blocks. LiteRT took about 33% less time on matched correct tasks, with less measured server CPU work. Whole-system memory savings were not established. The run was interrupted and resumed after a startup failure; context implementation remained incomplete on both stacks. See the [full results and limits](benchmarks/checker-base-results.md). A recovered trial can use `--continue-from` only after recovery is verified and no SDK coding proposals were spent; it preserves the completed Native block and records the interruption, rather than replaying failed tasks.

You can try the six local view commands by opening [the visual controls trial](benchmarks/visual_controls.html) in Chrome. Type “show original”, “show revised”, “show diff”, “show bar chart”, “show line chart” or “show chart data”. You can also paste a confirmed microphone transcript. The page uses the existing review and chart renderers, with buttons and a data table as fallbacks. It makes no model calls. Microphone capture is not connected on this trial page; independent screen-reader use still needs testing.

Run the isolated browser checks with `.venv-stagehand315/bin/python -m benchmarks.visual_controls_browser --output .native-runtime/visual-controls/result-01.json`, choosing a new private result path each time. Use the existing resource observer for hardware memory trials. The check starts its own temporary Chrome profile and closes it afterward; it does not use your signed-in browser or change Gemma's model.

Before a future speech or answer-quality tuning trial, freeze the [quality release gates](benchmarks/quality-release-gates.json) with the private fixtures, references, scorer and model settings. The contract requires separate held-out speakers, raw and documented normalised scores, names/numbers/negation/silence controls and reporting of every regression. Added context must not introduce unsupported claims. These definitions are not an installed validator or evidence that a model has passed; the [measurement notes](benchmarks/checker-base-results.md) explain the thresholds and remaining work.

The [development checkpoint](AGENT_CHECKPOINT.md) records recent changes and verification. The [FLUX notes](flux/README.md) and [browser agent guide](browser_agent/README.md) cover those optional workers in more detail.

## Upstream projects and model sources

See the [source assessment register](docs/SOURCE_ASSESSMENTS.md) for what we learned from external projects and papers, sources we decided against adopting, and the Python/Rust comparison.

This project connects existing open-source tools; it does not include their source or model weights. Thanks to the teams behind:

- [Google DeepMind's Gemma repository](https://github.com/google-deepmind/gemma) for the reference implementation and tool-use guidance. Both profiles run Unsloth’s Gemma 4 GGUF builds through [llama.cpp](https://github.com/ggml-org/llama.cpp).
- [OpenAI Whisper](https://github.com/openai/whisper) for model weights/conversion and [pinned whisper.cpp](https://github.com/ggml-org/whisper.cpp/tree/c331e9ca30b539cb5104150cabd654b6d6cd011c) for native transcription; [MLX Audio](https://github.com/Neywa-Labs/mlx-audio) and the [Kokoro model files](https://huggingface.co/mlx-community/Kokoro-82M-bf16) for speech output.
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
