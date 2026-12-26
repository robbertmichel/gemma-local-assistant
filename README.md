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

Apple Silicon uses [Homebrew](https://brew.sh/) and `install_arm.sh`. Intel Macs use [MacPorts](https://www.macports.org/install.php) and `Install_intel.sh`; see the Intel instructions below. Run either installer from this checkout.

| Profile | Model | Context | Model directory |
| --- | --- | --- | --- |
| `small` | [Gemma 4 E2B Q4_K_M](https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF/tree/e3a2496ed4c0f928c7df4f62aba7d5174c28cd0a) | 8,192 tokens | `models/e2b/` |
| `medium` (default) | [Gemma 4 12B QAT Q4_0](https://huggingface.co/google/gemma-4-12B-it-qat-q4_0-gguf/tree/29d097773436b69ff9feafd636ab4cf873786537) with a matching QAT MTP draft for text | 16,384 tokens | `models/12b/` |
| `full` | [Gemma 4 26B A4B](https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF) with an MTP draft model for text | 16,384 tokens | `benchmarks/gemma_mtp/models/` |

### Small profile on an 8 GB Mac

```bash
bash install_arm.sh --profile small
```

The installer verifies the pinned E2B weights and vision projector, about 4.1 GB total. Rerun the same command to resume an interrupted download.

### Medium profile on a 24 GB Mac

```bash
bash install_arm.sh --profile medium
```

Fresh configurations install the pinned12B QAT Q4_0 target (about7.0GB), its175MB image projector and matching323MB QAT draft. Installation verifies hashes and prepares the draft from Google's matching checkpoint using pinned conversion sources in an isolated Python3.12 environment. This may download substantial conversion dependencies on first installation; the app never converts weights during startup or chat. A verified cached draft is reused. ARM full/core and Intel use the same preparation entry point; fresh conversion on Intel remains unqualified and may lack compatible dependencies. A hash/dependency failure stops installation rather than substituting an incompatible draft. Other-machine qualification is scheduled with the RAG/VM rollout.

A fresh `bash install_arm.sh` selects `medium`; reinstalling preserves existing INI model choices, including legacy Q5. To opt an existing installation into QAT, back up `gemma.ini`, copy the `[model.medium]` section from `gemma.ini.example` while retaining your directory/context, then rerun the installer. To roll back, restore that section from the backup and restart Gemma. This Mac's pre-adoption backup is `.native-runtime/qat12b/rollback-gemma.ini`; Q5 files are retained. The owner selected QAT after the [measured comparison](benchmarks/checker-base-results.md#official-qat12b-comparison--2026-12-20). Its8.51GiB peak serverRSS is not evidence of8GB fit: keep the small profile on8GB machines until separately tested.

### Can I use LiteRT instead?

LiteRT is an optional backend for a separately qualified Apple Silicon medium/16K installation. Fresh installations still select Native (llama.cpp); Small and Intel keep their existing Native paths. The current experiment uses the pinned 12B LiteRT bundle, GPU/speculative decoding and local-attention ring buffers. It reuses one bundle for text and images. The app process does not import the SDK. It requires the already-qualified isolated SDK environment; this option is not a request for the normal installer to download or adopt it on other Macs.

On a computer with the qualified runtime and model already installed, quit Gemma and select it with:

```bash
.venv-app/bin/python configure_chat_backend.py --backend litert --work-backend ''
```

Open Gemma again. The command verifies the model checksum and pinned package versions, then changes only the requested backend choices in private `gemma.ini`. It does not install dependencies, download models or start inference. Keep the Native weights: rolling back uses `.venv-app/bin/python configure_chat_backend.py --backend llama --work-backend ''`, followed by restarting Gemma. No failed request is silently replayed on another backend.

The M5 coding trial took about 33% less time on matched correct tasks, with equal scores. Actual app checks show a tradeoff: LiteRT handled image/chart requests faster, while Native's cached follow-ups were faster. The shared near-capacity extraction and exact tool-note failures remain open. This supports an owner-controlled local trial, not a general quality or memory-saving claim. See the [complete measurements and failures](benchmarks/checker-base-results.md).

For the qualified M5, the task policy can keep **Native for conversation** and use **LiteRT for file work, bookkeeping and coding**:

```bash
.venv-app/bin/python configure_chat_backend.py --backend llama --work-backend litert
```

This policy is opt-in; the installers leave it disabled on other computers. Attached files, explicit work requests and recognised work follow-ups select LiteRT. Helper document and excerpt reviews use LiteRT too, switching only when an owned model service is already active. Ordinary conversation uses Native. The app shows the selected task runtime; local operations that need no inference still run directly in code. Keep the file attached or name the task when a short follow-up is ambiguous: this is a deterministic intent rule, not a model that understands every paraphrase.

Only one owned model runs at a time. A matching loaded worker is reused; switching confirms the previous worker stopped before loading the replacement. The shared worker can remain ready after a short-lived client exits, and explicit release still stops it before FLUX image generation. No failed request is replayed on another backend. Small and Intel retain their own Native models and voice policy. The final calibration task compares loading overhead, warm reuse, cached context, memory and correctness before proposing more adaptive switching. The MTP intern drafts tokens; it does not select runtimes or set reply-length limits.

Helper token budgeting uses the SDK's own template/tokenizer. Output counters distinguish a natural completion from a token limit, and incomplete streams remain incomplete. The optional worker allows bounded long replies rather than imposing the old experimental 512-token default. Normal resource guards, application-owned tools, browser authentication and the existing Kokoro voice remain in place. Automated browser playback uses an explicit silent sink where the headless output clock stalls; that check does not establish physical speaker playback.

### Optional RAG helper and SSH across computers

ARM full/core and Intel installers offer optional RAG/review assistance. Fresh setup lists known model hosts, **This computer** for local inference, and **Add another SSH host**. Existing setup reuses its saved model host. You can run setup later:

```bash
.venv-app/bin/python configure_helper.py --install
```

To select a different known host or add one, run `.venv-app/bin/python configure_helper.py --choose-host`. Setup reads the existing INI and private peer directory first, reusing known addresses and checkout paths. Its own checkout location is known locally; its return address is reused from INI or detected automatically as `user@hostname`, with no repeated address question. Use `--client-address user@host` to override detection. Only missing remote connection facts are requested, and offline hosts can remain configured for later connection. Private machine facts stay local and are not shipped through GitHub.

RAG/SSH setup runs before the local model Stop/switch test. If an older installer stopped at that test, run the setup command above directly; no package upgrades or model downloads are needed. A later local smoke failure still leaves the installation partially validated and exits with an error; saved client settings remain available. Run `helper_check.py --exercise` separately to verify the shared host connection.

If the smoke report says `Host swap grew >256MiB`, its memory guard stopped the test. Quit Gemma and memory-heavy apps (or restart the Mac), then retry only `.venv-app/bin/python runtime_smoke.py`. Keep the guard enabled. Failure output includes the guard reason and bounded native log tail; native startup errors also identify an exit status or signal. The complete result stays in ignored `.native-runtime/install-smoke.json`.

For shared RAG, enable SSH on each computer that should accept connections. On a Mac, open **System Settings → General → Sharing → Remote Login**, turn it on, and choose **Only these users** with your account. Leave **Allow full disk access for remote users OFF**; ordinary account access to this checkout and its document folder is sufficient. Note the SSH command shown in Remote Login. These are [Apple's Remote Login steps](https://support.apple.com/guide/mac-help/allow-a-remote-computer-to-access-your-mac-mchlp1066/mac). SSH is optional for local-only RAG. No router port forwarding is required between machines on the same LAN.

From a client, first connect in Terminal using the displayed address:

```bash
ssh user@host
```

Verify the host fingerprint against that host's public key (`ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` on the host), sign in with its account password, then type `exit`. For unattended helper calls, use an existing SSH key or create one with `ssh-keygen -t ed25519` without overwriting an existing key. Install its **public** key on the destination account:

```bash
cat ~/.ssh/id_ed25519.pub | ssh user@host 'umask 077; mkdir -p ~/.ssh; cat >> ~/.ssh/authorized_keys'
ssh -o BatchMode=yes user@host true
```

Load a passphrase-protected key into your SSH agent before the second command. Never copy the private key. Repeat the connection/key setup in the reverse direction if the host should execute tests on that client; registering an address alone grants no reverse access. Full Disk Access remains off on both computers.

Enter commands only at the shell prompt. At an SSH fingerprint prompt, confirm the verified key; at `Password:`, enter the destination account's login password (characters are not displayed). Interactive registration allows time for these human steps while connection attempts retain their timeout. Background helper calls use `BatchMode=yes`, so verify key/agent login before running the helper check. Once it succeeds, retry `configure_helper.py --announce`, then `helper_check.py --exercise`.

If Terminal SSH and registration work but the MCP exercise reports permission denied, pull the current code and refresh the generated MCP entry:

```bash
git pull
.venv-app/bin/python configure_helper.py --refresh
.venv-app/bin/python helper_check.py --exercise
```

The checker explicitly preserves `SSH_AUTH_SOCK` for its local subprocess; Codex entries allow that variable by name. This keeps access to your unlocked local key agent without copying keys or forwarding the agent to the remote host. Keep the key loaded in the launching environment and restart Codex after refresh. Shared clients use the host's model; their own local model can remain stopped.

SSH folders, standard key filenames, `.pem`/`.key`/`.ppk`/`.pub` files, `authorized_keys` and `known_hosts` are ignored, including accidental copies into the checkout. Keys normally remain outside this repository in `~/.ssh`; do not store key contents in INI or tracked files. Private connection settings stay in ignored files.

Setup saves the host address, checkout path, this computer's return address and peer directory in **ignored `gemma.ini`**. A successful SSH login registers the return address with the host's INI and returns its known peer directory. Offline hosts do not block installation: settings remain saved and registration can be retried with `.venv-app/bin/python configure_helper.py --announce`. Codex starts a small launcher that reads the INI when each connection opens; reconnect/restart Codex after changing hosts. Installation can replace its generated helper entry while preserving other Codex settings; customised extra helper fields require review. Machine-specific Codex configuration is also ignored; SSH addresses/keys/results do not belong on GitHub.

On the model host, keep the service available during testing:

```bash
caffeinate -i .venv-app/bin/python helper_host.py
```

Restart the Codex extension/thread after setup to discover **Gemma Helper**. It offers cited document lookup and bounded excerpt review; suggestions do not execute edits/tests. Model HTTP stays on loopback; SSH carries MCP stdio. Clients need no local model for this connection. Saved connections appear in the left sidebar, between **Runs on your Mac** and **Open WebUI**, with each status underneath. A sleeping or disconnected Mac stays listed, so the list keeps its size while statuses change. Checks run in the background and distinguish ready, inactive, unavailable and SSH setup problems. Run `.venv-app/bin/python helper_check.py --exercise` on each new installation.

If SSH works in Terminal but Gemma's app reports **Network unavailable**, check **System Settings → Privacy & Security → Local Network** and allow **Voice Assistant**. Then reopen Gemma. This app permission is separate from Remote Login; see [Apple's Local Network instructions](https://support.apple.com/en-gb/guide/mac-help/mchla4f49138/mac). New app builds include an explanation of the saved-peer connections. Existing bundles gain that explanation when rebuilt with `.venv-app/bin/python setup_local.py`; approval remains your choice in System Settings.

For cooperation between computers, each keeps its own installed model, context and memory policy. `available_helpers` lists reachable registered peer IDs and their local model readiness. Both `review_excerpt` and `ask_documents` accept an optional `peer_id`; `local` uses the computer running this MCP server, while an explicit peer ID delegates to that computer's own model. Document questions use that destination's corpus; peer folders/indexes are not automatically synchronised. There is no automatic routing, model loading, recursive delegation or fallback to the12B model when a peer is unavailable. The caller chooses work suitable for the peer and verifies its answer. The saved default connection is unchanged.

Authenticate SSH in every direction you intend to use: a client logging into a host does not grant the host reverse access. Verify each destination's public host fingerprint and set up that caller's key/agent login; remote agent forwarding remains disabled. Keep private connection facts in ignored INI/SSH files. A ready local text model is required on each computer receiving model tasks; start `helper_host.py` there if needed. Avoid running multiple model owners or increasing context on the8GB machine.

Validate each computer's own model separately from its saved shared connection:

```bash
.venv-app/bin/python helper_check.py --local --exercise
.venv-app/bin/python helper_check.py --list-peers
.venv-app/bin/python helper_check.py --peer <registered-peer-id> --exercise
```

These commands do not change the default host. Each pass covers a synthetic review only; cited RAG, voice, concurrent Stop/reconnect and memory tests remain separate acceptance checks. Runtime results stay in ignored `.native-runtime/`.

After installation on each client, run:

```bash
.venv-app/bin/python helper_check.py --exercise
```

This verifies the configured connection and runs a synthetic MCP review; it reads no private documents. Results stay in ignored `.native-runtime/gemma-helper/connection-check.json`. A reachable computer with an inactive model is reported separately from an SSH/authentication failure. For16/17qualification, also run the installed profile's existing `runtime_smoke.py` locally and record cold/warm timing, memory/swap and speech behaviour; a shared-host pass does not establish local model fit. Keep unrun small/Intel/VM checks pending.

For developer qualification while a local model is already active, `python -m benchmarks.helper_machine --phase lookup --output .native-runtime/lookup-new.json` tests synthetic RAG/reviews; repeat with `--phase controls` and a fresh output for Stop/Kokoro/retention. It attaches to the existing model, monitors memory/swap and leaves that runtime active. Closing memory-heavy apps can matter on8GB; do not weaken the swap guard or assume a window has already loaded its model.

The full physical-client suite is `python -m benchmarks.helper_ssh --peer <registered-peer-id> --restart-host --output .native-runtime/ssh-new.json`. Run through the app virtual environment. This explicitly restarts the selected peer's text model and checks recovery, so schedule it when that peer is free; the flag is required. It uses isolated synthetic documents, verifies queue/Stop/disconnect/timeout isolation, voice cleanup and a surviving/reconnected client. Each result filename must be new. SSH destinations/keys/trust and generated connection details remain private; the suite does not change installed model/voice choices.

### Bootstrap preparation preview

The preparation tool can record a committed source version, inspect an installation plan and package a private source-setup app preview. With explicit approval, it copies that version into a fresh folder. Full installer execution and first-login key enrolment are later stages; these commands only prepare or copy source.

On a fully installed source Mac with clean committed `main`, run:

```bash
.venv-app/bin/python -m bootstrap_install --prepare --output .native-runtime/bootstrap/first/gemma-bootstrap.json
```

It reuses this Mac's saved return SSH address and reads its **public** ED25519 host key. The metadata pins the source commit and host fingerprint. Keep it private: `gemma-bootstrap.json` is ignored even if copied elsewhere in the checkout. The preparer rejects known private/runtime paths in the committed source tree and never packages your active INI, models or private keys. Uncommitted changes are not transferred.

To make the copyable preview from that same clean committed version:

```bash
.venv-app/bin/python -m bootstrap_install --bundle .native-runtime/bootstrap/first/gemma-bootstrap.json --output .native-runtime/bootstrap/first/GemmaSourceSetup.app
```

Copy the whole app to your other Mac through a private channel. It carries the host details, public fingerprint and a small Python payload. The preview is unsigned; use the copy from your trusted first Mac. Its payload receipt checks for missing or changed files. Building the app does not open it or start a transfer.

The destination needs Apple's Command Line Tools and working SSH key access to the first Mac for this preview. On opening, the app asks Terminal to show the source, version and public fingerprint. macOS may ask you to allow that automation; this remains your choice. Choose a destination and type `COPY` to approve the source copy. Other answers exit without copying. No installer is run. Existing source/configuration/models stay protected by the same destination-ownership and local-work checks as the command below. Private resume state lives under `~/Library/Application Support/Gemma Bootstrap/`, so the copied app stays unchanged. First-login enrolment, the full installation and peer registration still need their own rollout checks.

From an existing checkout on the intended destination, inspect a dry plan with:

```bash
python3 -B -m bootstrap_install --plan .native-runtime/bootstrap/first/gemma-bootstrap.json --destination "$HOME/GitHub/gemma-new" --output .native-runtime/bootstrap/first/plan.json
```

Copy the private metadata there first and choose a fresh destination. The read-only planning code works on Apple's system Python 3.9 without app/model dependencies. It reads that Mac's OS, architecture and physical RAM, selects Small for Intel or 8 GB Apple Silicon and Medium for Apple Silicon with at least 16 GiB, and uses the existing installer. Intel core-only is unsupported and rejected. The plan includes strict pinned host verification and separate command arguments; it refuses an existing destination. No destination checkout is created. Real installation, reciprocal registration and model-fit acceptance remain separate work.

If SSH key access to the first Mac already works, you can copy the pinned source:

```bash
python3 -B -m bootstrap_install --fetch .native-runtime/bootstrap/first/gemma-bootstrap.json --destination "$HOME/GitHub/gemma-new" --state "$PWD/.native-runtime/bootstrap/first/resume" --approve-source-copy
```

This is a source copy only. It checks the host against the metadata's public key, fetches Git history and inspects the exact pinned revision before checkout. It does not copy the host's uncommitted files, active configuration or models. The known-path audit covers that revision; it is not a content audit of every historical commit. Use a source repository whose history you trust.

Keep the private resume folder. If the host is asleep or the transfer stops, run the same command again. Existing folders are accepted only when the matching receipt proves this tool created them; changed revisions, local edits, ignored files or a replaced directory stop the retry without resetting your work. Private logs retain failed attempts. A ready source folder still needs installation; desktop launch, first-login enrolment and registration remain separate rollout checks.

### Full profile

```bash
bash install_arm.sh --profile full
```

Use at least 32 GB of unified memory for this profile. It downloads the 26B weights, MTP draft model, and matching vision projector. MTP proposes tokens that the main model checks during text generation.

Each profile installs chat, voice, FLUX dependencies, Stagehand, and the macOS app wrapper. Add `--core-only` for the core chat setup, or `--with-launch-agent` to activate the monthly browser hosts refresh. Browsing requires local Chrome. FLUX downloads its weights on first use.

All installer types write one **`gemma.ini`** (ignored by Git) using `configure_install.py`. It records the detected system model, CPU, core count, architecture, OS and RAM, the selected model/profile, model locations, chat settings, speech backends, voice/speed and ASR weight paths. `gemma.ini.example` is the tracked portable template/catalogue. Small/medium/full are data in this file; ARM and Intel keep their package-manager bootstraps. Reinstalling refreshes hardware facts and preserves configured paths, voice and backend choices; `--profile` explicitly changes selection. Without that flag an existing INI selection is preserved. New installs default to medium on ARM and small on Intel.

To migrate an existing checkout without installing or downloading anything:

```bash
.venv-app/bin/python configure_install.py --check-runtime
```

This imports the legacy `models/gemma-profile` selection when no INI exists. Missing INI retains the old profile/default behaviour; malformed INI fails with an actionable error. Paths may be absolute or relative to the checkout. The shared stdlib reader caches settings per process: restart Gemma after edits. `GEMMA_CONFIG=/absolute/path/gemma.ini` selects an alternate file; explicit `GEMMA_CPU_ONLY`, `KOKORO_RUNTIME`, `KOKORO_VOICE`, `GEMMA_STT_BACKEND` and Whisper backend environment overrides remain available for troubleshooting. A hardware read failure records unknown/zero, which cannot qualify a memory-based warm policy. Conversation/UI state and native build receipts remain separate application data.

Kokoro uses `[tts] keep_warm = auto`: **at least16GiB saved system RAM keeps one engine loaded between replies**, including Intel ONNX; smaller or unknown RAM releases it after each reply. A CLI reply still shares its engine across sentences. No eager startup load: the first spoken reply loads Kokoro. Voice/speed/backend/path changes replace the idle engine, and Stop or synthesis failure discards it. Each reply owns an exclusive lease; an old request cannot stop a later one. Idle speech memory is released before FLUX; active ONNX synthesis is non-interruptible and discards on completion. `off` restores release-after-reply; `on` is an explicit manual override. The default applies to every installer; physical16GiB/Intel qualification remains for owner retesting. Browser voice/speed preferences override installation defaults for that browser. Restart after changing INI settings.


Every installer profile, including core-only and Intel, ends with a local Stop/switch smoke test. **Expected wait: 1–3 minutes; slower computers may take longer.** It checks generation, Stop, recovery and switching between text and vision modes, then shuts down its test server. This validates the runtime on that computer; it does not train or change the model. Quit Gemma first. Failures stop installation and save diagnostics in `.native-runtime/install-smoke.json`. Rerun with `.venv-app/bin/python runtime_smoke.py`; on Intel the generated INI selects the native CPU binary and ONNX speech. Legacy installations can still use the environment/PATH defaults from `Run_intel.sh`. The short check does not replace full memory/performance qualification on new hardware.

### Intel Mac installation

Tested on a 2019 iMac with an Intel Core i5-9600K (six cores), 32 GB RAM, and Radeon Pro 580X. Start with `small`: larger profiles require substantially more CPU time even when they fit in RAM. Intel runs Gemma on the CPU and Kokoro through ONNX Runtime. Recording selects Apple speech on macOS 26+, with Whisper base checking; older macOS uses native C++ Whisper small. Fresh small-backend performance measurements are Apple silicon; Intel hardware qualification remains pending. FLUX generation is unavailable in this version; online image search remains available.

Install MacPorts and Apple's Command Line Tools first (`xcode-select --install`), and install Google Chrome for Stagehand browsing. Then run:

```bash
bash Install_intel.sh --profile small
bash Run_intel.sh
```

Intel accepts `small` (default), `medium`, or `large`; `large` selects the existing `full` 26B profile. Rerunning the installer reuses downloaded model files and builds incrementally. It updates MacPorts and outdated ports, upgrades pip, and installs Stagehand in a separate Python 3.12 environment named `.venv-stagehand315` for compatibility with the browser bridge.

#### Native llama.cpp rebuild on Intel

The Intel installer builds `llama-server` and `llama-bench` from pinned llama.cpp revision `1579b0254` (the revision benchmarked below). It uses a Release build with `GGML_NATIVE=ON`, Apple Accelerate, and Metal disabled, targeting the local CPU's instruction set. Source and build outputs live in the Git-ignored `.native-runtime/llama.cpp/` directory. Both the Intel launcher and the macOS app prefer this build; the MacPorts installation remains untouched as a fallback if the native executable is absent. A build failure stops installation rather than reporting success.

On the test iMac, this build substantially outperformed the MacPorts binary. This measures the combined build differences, not AVX enabled versus disabled; it does not establish which individual optimisation caused the gain. Native binaries should be rebuilt on their destination Mac rather than copied to a CPU with different capabilities.

| Build | Prompt processing (tokens/s) | Answer generation (tokens/s) |
| --- | ---: | ---: |
| MacPorts llama.cpp | 153–165 | 7.88–7.95 |
| Native CPU build + Accelerate | 259–265 | 14.89–15.48 |

Benchmark conditions: same llama.cpp revision, E2B Q4_K_M model, six CPU threads, no GPU execution (`--device none --gpu-layers 0`), Flash Attention enabled, Q8 key/value cache, 128 prompt tokens, and 32 generated tokens. Each measurement used three repetitions; the table spans two benchmark sets run in opposite build order. Generation was approximately 1.9× faster with the native build. These short synthetic runs are not end-to-end chat or web-browsing latency guarantees.

To build the Intel app wrapper after installation:

```bash
.venv-app/bin/python setup_local.py
```

Open `dist/Voice Assistant.app`. Keep the actual bundle in this checkout; use a Finder alias for Applications or the Dock. Intel app launches automatically select CPU inference, ONNX Kokoro, and the native runtime path. Quit the app to stop services it started; separately started Terminal services are left alone. No app rebuild is needed for ordinary Python changes because this is an alias-mode bundle.

### Start or switch profiles

After installation, find **Voice Assistant.app** in this project's `dist` folder (`my_voice_project/dist/Voice Assistant.app`). Double-click it in Finder to open Gemma in your Mac’s default browser. When Chrome is the default, the launcher focuses an existing Gemma tab if it finds one. Choose **Quit Voice Assistant** from the Dock to stop the app and the server and workers it started.

Alternatively, start the server yourself and open <http://127.0.0.1:8765>:

```bash
.venv-app/bin/python web_server.py
```

To switch profiles, stop the running `web_server.py` process and rerun the installer with the other profile. Press Ctrl-C if you started it in a terminal, or quit **Voice Assistant** if you started it from the app. The installer saves your choice in `models/gemma-profile`. Git ignores both model directories and the selection file.

### How do I sign in to the browser interface?

Set a browser password once on each computer serving Gemma. The ARM full/core and Intel installers now run the private setup step after configuring the installation. They preserve existing credentials. A fresh interactive install asks for a password; an unattended install stays locked and prints the command to finish setup. For an existing installation, run this in its project folder:

```bash
.venv-app/bin/python configure_web_access.py
```

Enter a password or passphrase of at least 12 characters twice. Nothing appears while you type. The command saves a password hash and session settings in the private, Git-ignored `gemma.ini`. It never accepts a password as a command-line argument. Browser access stays locked until this setup is complete.

Quit and reopen Gemma after setting or changing the password. If you started `web_server.py` separately in Terminal, stop and restart that process too: quitting the app leaves a separately started server alone. Open <http://127.0.0.1:8765/login> and sign in. There is no elapsed-time or idle-session lock, so a signed-in “Hey Gemma” session keeps working. Use **Sign out** to end that browser session; restarting the server also invalidates existing authenticated sessions. The browser uses a session cookie, which it may clear when you close it. Old `web.session_hours` values are ignored; passwords and other private settings do not need changing.

To check setup or verify a remembered password without changing it:

```bash
.venv-app/bin/python configure_web_access.py --status
.venv-app/bin/python configure_web_access.py --verify
```

Verification prompts privately and reports whether the password matches. Forgotten it? Run the setup command again and restart the server. Keep passwords, session secrets and the active INI out of GitHub.

### How do I open another Mac's Gemma page?

Start Gemma on the Mac that will do the work. On the other Mac, complete the [SSH setup above](#optional-rag-helper-and-ssh-across-computers), then open a Terminal and run this command, replacing `user@host` with that Mac's saved SSH destination:

```bash
ssh -N -T -o ExitOnForwardFailure=yes -o ForwardAgent=no -o StrictHostKeyChecking=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=2 -L 127.0.0.1:8766:127.0.0.1:8765 user@host
```

Leave that Terminal open. Open <http://127.0.0.1:8766/login> in your browser and use the **Gemma browser password from the serving Mac**. That is separate from its SSH login password. Each server keeps its own credentials. Port 8766 lets your own local Gemma keep using 8765; choose another unused local port in both the command and browser address if needed. Press Ctrl-C in the tunnel Terminal when you finish. Closing the tunnel does not sign you out; use **Sign out** first on a shared browser.

The web server and the forwarded port listen on localhost. SSH carries the connection between computers; Full Disk Access and router port forwarding are not required. Direct LAN/public web access is not enabled. Keep SSH destinations, keys and browser credentials out of GitHub.

To check a saved helper connection without entering a browser password or sending model work:

```bash
.venv-app/bin/python -m benchmarks.web_tunnel --output .native-runtime/web-tunnel-first.json
```

Use a new result filename each time. Add `--peer <registered-peer-id>` to select another saved peer. This checks the login form, anonymous API denial and unexpected Host rejection, then closes and reopens its own tunnel. It preserves failures in private results. Local API protection and isolated Chrome sign-in have been checked on Apple Silicon and Intel Macs using synthetic credentials. Complete signed-in browser/tunnel workflows with voice, streaming and files remain pending.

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
.venv-app/bin/python -m native_build --pcm-backend c
```

The `--ignore-requires-python` flag is needed because Misaki 0.9.4 declares an older Python range; this combination has been tested here on Python 3.15. Whisper remains installed for weight conversion and explicit Python comparisons. Full voice installers cache and convert base/small checkpoints sequentially and build both native helpers locally; recording requests never compile or download models. On macOS26+ installers also build Apple speech and prepare English assets. See [native small setup](docs/APPLE_SPEECH.md#native-whisper-small-for-fallback-and-cli) when updating an existing checkout. macOS will ask for microphone permission when you record.

For all model profiles, Kokoro streams spoken replies to the Gemma window and clears its MLX cache to limit memory use. **Speak replies in this window** starts on by default; switch it off under **Her voice** if you prefer silent replies.

For locally generated pictures:

```bash
python3.15 -m venv .venv-image
.venv-image/bin/python -m pip install -r flux/requirements.txt
```

The first `/draw` request downloads the FLUX model. Gemma drafts the image prompt, then unloads before FLUX starts. Chat waits until FLUX finishes.

Image attachments load the selected profile’s vision projector on demand. The next text-only chat returns to the text runtime. The medium and full profiles use MTP draft models during text generation. If the full model or its projector is missing, image requests can use the optional local Ollama model tagged `gemma4-26b-16k:latest`.

MP3 export also needs `ffmpeg` (`brew install ffmpeg`).

For web browsing, install the separate Stagehand environment and follow the [browser agent guide](browser_agent/README.md). General searches try DuckDuckGo first, then Google and Bing; Gemma uses local Chrome to read source pages. **Browse when needed** is on by default. Turn it off to disable web search, page browsing, and online image search in chat. Gemma remembers that setting in the app window. The guide also covers the optional monthly LaunchAgent that refreshes the browser's hosts list.

### Optional macOS launcher

The repository does not include a built `.app`. Run the setup script to build the local alias-mode wrapper. It checks that the bundle uses `Gemma.icns` and that the web avatar is present in `web/static`:

```bash
.venv-app/bin/python setup_local.py
open "dist/Voice Assistant.app"
```

The built app is at `my_voice_project/dist/Voice Assistant.app`. It starts the local web server and opens the chat in your default browser. If Chrome is the default, it reuses an existing Gemma tab or opens one in your regular Chrome profile. If macOS prompts for permission to control Chrome, allow it so the launcher can find existing tabs. Quit Voice Assistant to stop the server and workers it started. It leaves a server you started separately in Terminal alone. Gemma looks for `llama-server` on `PATH` and in Homebrew’s standard locations, so it can also start from Finder. This is an alias-mode app tied to the checkout: keep the actual `.app` in `dist` with the project and its Python environments. To launch it from Applications, create a Finder alias of `Voice Assistant.app` and move that alias into Applications; do not move the actual app bundle there. You can also double-click `Voice Assistant.command` after building. The command-line voice assistant is available with `.venv-app/bin/python assistant.py`; use `--no-listen` for typed input.

If you also want the monthly browser filter schedule, create the Stagehand environment first, then build the app and write your personal LaunchAgent plist in one command:

```bash
.venv-app/bin/python setup_local.py --install-launch-agent
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.gemma.pihole-update.plist"
```

The script writes absolute paths for your checkout. The schedule is optional and is activated only by the `launchctl` command. See the [browser agent guide](browser_agent/README.md) before enabling it when an older Gemma schedule is already installed.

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
