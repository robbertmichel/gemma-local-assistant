# Detailed use and development

[Back to the README](../README.md) · [Installation](INSTALL.md)

Commands below run from the project checkout. This guide keeps the detailed controls, privacy limits, test workflows and archived experiments out of the introductory README.

## Source facts and speech history

For bookkeeping, Gemma's [review skill](../web/skills/bookkeeping-review/SKILL.md) asks for supported parties, amounts, currency, dates and source references before classifications. Unknown values stay unknown; an amount explicitly rejected in the source is not another transaction. An entity extractor can propose labels, but totals, relationships and permission to write still need independent checks. No GLiNER model is installed or loaded by this change; its optional extraction trial remains separate from adopting these review rules.

The inactive [room-session prototype](../voice/room_session.py) separates generated text from speech reported as published. A future coordinator must call `commit_audio` only after publication, using the active request token and consecutive chunk number. Duplicate, skipped, expired and stale receipts are rejected. The next invitation gets an immutable snapshot of previously committed speech; queued or generated-only text is absent. User transcript and committed-output history share the existing 64-entry/8,000-character limits, expire after 60 seconds and clear on mute/exit. The prototype uses a monotonic session clock.

This borrows the intent/publication distinction in [Duo's architecture](https://github.com/inclusionAI/Duo/blob/inference/vllm-omni-duo/docs/architecture.md), without its weights, codecs or fixed chunk duration. It does not enable room listening or certify physical audio delivery. The current press-to-record and Kokoro workflow stays as installed; live coordination, microphone/echo/interrupt tests and explicit opt-in controls remain required.

## Structured model replies

When code needs JSON, request it explicitly: `local_gemma.chat(..., format="json", think=False)`. The equivalent wire field is `response_format={"type":"json_object"}`. This constrains JSON-object syntax; the caller must still check required fields, source values and arithmetic. The visualization planner uses this path.

For exact fields, pass a schema dictionary through `format`, or use the named OpenAI `json_schema` response format with `strict: true`. The shared subset supports objects with every property required and `additionalProperties: false`, bounded arrays with explicit `maxItems` up to 128, scalar types, nullable scalar unions and scalar enums. It limits nesting to eight levels and 128 schema nodes. References, arbitrary schema keywords, tools combined with JSON constraints, and thinking-on structured requests are rejected explicitly.

The LiteRT adapter enables LL_GUIDANCE and forwards the response format to the SDK. It validates completed output before reporting success; Markdown fences, duplicate keys, non-finite values, missing fields and wrong types fail. Output exhaustion remains incomplete. Source mistakes can still be valid JSON. Request validation, cancellation and source checks remain separate. This does not change ordinary conversation formatting or strip fences from historical benchmark answers. [Repair results and remaining gates](../benchmarks/litert-json-repair-summary.json).

## Native components and staging

Native project components compile on the destination Mac during installation. Full ARM and Intel installers build the selected C PCM audio converter with `python -m native_build --pcm-backend c`, plus the Swift speech helper with `--apple-speech` on macOS 26+. Intel also builds its pinned CPU llama.cpp locally. Native helper builds verify the local architecture and record source/compiler details in ignored `.native-runtime/builds.json`. App startup and requests do not compile these helpers. Apple Command Line Tools are required; missing builds should be repaired by rerunning installation. Package-manager dependencies and Apple's internal runtime/shader compilation retain their own behaviour. Rust joins the Homebrew installation requirements only when an adopted module needs it. Follow the [module benchmark table](../benchmarks/checker-base-results.md), where the chosen implementation is **bold** and both latency and memory are recorded.

Apple speech rebuilds are signed and checked in a separate folder before replacing the working helper. Compilation, signing or verification failures leave the old helper in place. Publication failures trigger rollback; if that also fails, the error gives the location of the retained recovery copy. You can check the current toolchain and build fresh native helpers and an app wrapper in a private staging folder:

```sh
.venv-app/bin/python -m benchmarks.installer_staging --directory .native-runtime/install-check-1
```

Use a new folder name each time to preserve earlier results. This uses the dependencies already installed on that Mac. It does not replace the live app, download models or test a clean installation.


## Charts and diagram controls

Ask Gemma to **show me a diagram of the models used by Gemma** to see this diagram in chat. For bar charts, line charts, scatter plots, and two- or three-set Venn diagrams, provide the values or set relationships in chat or in a readable attachment. Gemma prepares the labels and data, and the chat renders the result locally. Flowcharts and Venn diagrams use a hand-drawn style. FLUX handles illustrations and photos.

Once a bar or line chart is finished, use its **Bar**, **Line** or **Data** buttons. You can also send “show bar chart”, “show line chart” or “show chart data” to change the latest chart. The same route accepts a microphone transcript after you send it. This changes the view locally, with no model request or change to the values. The data table works with a keyboard and keeps the original labels and amounts. Commands against an unfinished chart ask you to retry; quoted commands stay ordinary chat. Remove an attachment before using a view command. Live microphone and independent screen-reader acceptance are still pending on each Mac.

## Voice input

Current speech testing and acceptance are **English only**. Dutch is kept as future reference; Slovak belongs to a separate project.

Kokoro's installed default speech speed is **1.1×**. Adjust it under **Her voice** in the toolkit; explicit slider choices are remembered. The old automatically saved 1.2× default follows the new installed default, while other saved custom speeds are preserved.

Press **Record** to dictate one message. Recording ends after about 1½ seconds of quiet following speech; you can also press the microphone's **Stop**. The limit is two minutes, or 15 seconds without detected speech. If audio monitoring is unavailable, use Stop; the two-minute limit still applies. These are initial energy-detection settings, with real-microphone qualification still pending.

For a repeatable transcription test, select **Save next test recording locally — press Stop to finish** before pressing Record. Use the microphone's **Stop** when finished: test recordings allow pauses and keep the two-minute cap. This saves the original audio under ignored `web/data/asr-tests/` before transcription, including when recognition fails. The option resets after recording starts; ordinary clips are deleted after processing. Saved test clips remain until you remove them. Restart Gemma and refresh the browser after updating to load this option. The [English reference script](../benchmarks/owner-english-reference.txt) and [benchmark report](../benchmarks/checker-base-results.md) describe accuracy, speed and memory comparisons on the same saved clip. Stutters/restarts need a checked spoken reference before script differences can be called recognition errors.

On macOS 26+, Apple speech transcribes first and multilingual Whisper `base` checks the recording through the **C++ whisper.cpp checker**, compiled locally during installation. It exits after each check; production checking does not load PyTorch. Press Send whenever the Apple text is ready. **🤬 Whisper heard:** shows only differing words in the composer and chat; missing words use `[omitted: …]`. Full alternatives remain available to Gemma and the transcript-choice buttons. Gemma favours a coherent Apple reading when the checker is garbled, and can clarify plausible meaning changes. Edited drafts are kept, with an explicit choice to use Apple text. New Chat stops/discards the old recording. Automatic follow-ups cannot repeat tool actions; a failed/empty check does not restart a reply.

See [Apple speech and transcription checking](APPLE_SPEECH.md) for language setup, recording-cache settings and the explicit Whisper fallback. Older macOS versions use Whisper `small` through a locally compiled C++ helper; the CLI uses that helper too. It supplies wake-confidence data and exits after each request. Set `GEMMA_WHISPER_SMALL_BACKEND=python` for the explicit cached-checkpoint Python override. See the [measured results](../benchmarks/apple_speech-results.md) for speed and memory limits.


Automatic Whisper wake handling requires reliable metadata for every nonempty segment. An uncertain negation or amount rejects the whole utterance; it is never removed to assemble a shorter command. Invalid probabilities, log probabilities, repetition ratios and booleans also reject wake input. Reviewed dictation keeps the complete text. The code update loads with the next normal app/CLI restart; current services are left running. Confidence thresholds for valid speech are unchanged, and Apple wake listening remains gated pending microphone qualification.

### Room-session development prototype

`voice/room_session.py` provides an inactive controller for labelled replay tests. It starts only with explicit consent, exposes off/listening/responding/speaking/muted states, retains a rolling 60-second in-memory window capped at 64 entries/8,000 characters, and rejects stale or cross-session reply identities. Quoted mentions, overlaps and own playback favour silence; a labelled follow-up is accepted for 15 seconds after the reply ends. Stop/mute remain usable if clock sampling fails. Mute/exit clear the controller's references; future callers must tick expiry, discard copied snapshots and cancel work whose identity becomes invalid.

Run the model-free checks with `.venv-app/bin/python -m unittest tests.test_room_session`. The current app does not load or enable this controller. Live wake classification, listening/mute UI, microphone, physical playback and transport cancellation still need integration and acceptance before room listening is available. Labelled replay does not establish real-world missed-invitation or false-activation rates. Discussion context never supplies tool-execution permission.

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

The [starter examples](personal-context/) contain comments only, so they add no fictional facts until you replace them. Then edit the existing section in private `gemma.ini`, or add it once if absent:

```ini
[personal_context]
enabled = true
directory = web/data/personal-context
```

Restart Gemma after changing the INI. Later edits to the Markdown files apply to the next normal chat request. Identity notes can personalise chat; writing rules apply to drafting; company notes are included for company, client, team or project questions. Missing files are optional; oversized files produce an error asking you to shorten them. The generic [Gemma skill](../web/skills/personal-context/SKILL.md) keeps these preferences separate from tool permissions and evidence of actions. Existing private writing guidance remains available for drafts.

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

For an app-only saved-server connection failure, open `/api/helper/servers?refresh=1` in that computer's signed-in Gemma browser and allow a few seconds. A forced refresh compares a failed SSH network connection with direct TCP connections from the same app process. It evaluates only the configured SSH target, bounds configuration lookup to two seconds and hostname resolution to a one-second child process, then checks at most one IPv4 and one IPv6 address with half-second socket deadlines, respecting SSH's address-family setting. Automatic polling does not run this extra check. Results stay in ignored per-process presence receipts; the public server status and authentication rules remain unchanged. A successful direct TCP comparison is diagnostic evidence, not proof that SSH or the model is ready.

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

The separate [real-model trial](../benchmarks/tunnel-live-summary.json) passed locally on M5 and twice from each SSH client: 18 checks per connection, 15 actual model requests in total. It checks uploaded text, NDJSON output, active Stop, disconnect/slot cleanup and logout against M5's existing LiteRT work worker. Small keeps its own model; Intel keeps its originally inactive state. These are signed-in browser/API checks with disposable credentials and files, not a physical audio or complete GUI test. The [resident fixture](../benchmarks/web_tunnel_live.py) refuses to start or replace a model. Its explicit `--real-model` client mode requires an externally guarded fixture; the ordinary `--serve` and `--local` commands above remain synthetic.

### Can I leave the coding comparison running overnight?

This is the archived item 119 experiment, retained to reproduce its original scores. New coding comparisons use the version-two checks below with thinking off. Do not start the archived run automatically. It compared the 16K Gemma model with Dory 1.0-4B BF16 at four loops. Dory weights and experimental runtimes have since been retired; replay requires restoring the matching pinned assets and source. Its original plan can still be inspected:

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

The focused comparison now enables LiteRT's optional local-attention ring-buffer cache; the prototype's default remains unchanged. On the M5, both stacks scored 10/12 across two blocks. LiteRT took about 33% less time on matched correct tasks, with less measured server CPU work. Whole-system memory savings were not established. The run was interrupted and resumed after a startup failure; context implementation remained incomplete on both stacks. See the [full results and limits](../benchmarks/checker-base-results.md). A recovered trial can use `--continue-from` only after recovery is verified and no SDK coding proposals were spent; it preserves the completed Native block and records the interruption, rather than replaying failed tasks.

### Coding and longer-task proposals

**Qwen4-35B-A3B Q4** is selected as the single programmer and longer-source worker for Medium and Large. On the M5, the guarded Splash trials pass tested 16K source controls with thinking off and a 9 GiB Metal cap. Following the paired coding trial, proposal jobs default to thinking low; this does not requalify every source workload or change ordinary Gemma conversation. That cap is separate from total process and host memory. Large settings still require their own measured qualification. Set `[programmer] reasoning_effort = low` (or `none`) in private gemma.ini, or use `configure_programmer.py --enable --reasoning-effort low` on the qualified prepared host. Submitted jobs retain their saved mode; legacy jobs/receipts remain off. A completed proposal is not applied code or executed tests. After updating, reopen the app/reconnect long-lived helper clients and reload the page to use the current handlers and assets.

Explicit proposal jobs use the prepared M5 worker. They temporarily release the currently owned Gemma backend and restore that same backend after completion, cancellation or a failed request. The browser still uses Native conversation and the configured LiteRT file/coding/bookkeeping backend; automatic Qwen chat routing and physical voice qualification remain separate. Small and Intel keep their own Native models and receive no extra Qwen weights.

On the qualified M5 with the pinned Splash/Qwen files already prepared:

```bash
.venv-app/bin/python configure_programmer.py --enable
.venv-app/bin/python programmer_work.py --submit "Gemma Files/coding-task.txt"
.venv-app/bin/python programmer_work.py --status JOB_ID
.venv-app/bin/python programmer_work.py --cancel JOB_ID
```

Replace `JOB_ID` with the returned identifier. Submit returns a job ID immediately. The first job verifies the complete model bytes; unchanged file identities reuse that private verification cache. Status reports preparation, loading, generation and restoration separately. A completed answer is labelled `unverified_proposal`, with resource/restoration receipts and `code_applied=false`, `tests_executed=false`. Task text, proposals and logs stay under ignored `.native-runtime/programmer/`. No proposed code executes automatically. Host tests and source/arithmetic reconciliation must pass, retaining failures and at most three proposals per bounded task. There is no automatic replay or fallback.

The SSH helper exposes `programming_job`: use `action="submit"` with `task`, then `action="status"` or `"cancel"` with the returned `job_id`. Select the same registered `peer_id` for every call. A job keeps running if a short status connection closes; explicitly cancel it to stop. Clients may supply a 32-character lowercase hexadecimal `request_id`: retrying the same ID and exact task returns existing work without starting another controller. A changed task with that ID is rejected. Without a saved submission ID, inspect the host's private jobs before resubmitting a lost reply. A disabled or unsupported host declines local submission; remote callers must explicitly select the qualified M5.

Small and Intel have both passed actual M5 submission/polling checks; Small also passed remote cancellation. Keep the worker Mac awake with its lid open during a job. Its owned awake lease prevents ordinary idle sleep. Reconnect/restart the Gemma Helper MCP connection to discover the new tool after updating; no new model installation is needed on either client.

Open **Coding help** in the right menu and choose a reachable, enabled Qwen worker. Ordinary Gemma readiness is separate from worker availability: an on-demand worker can start while its host's chat model is inactive. Submit a task of at most 9,000 UTF-8 bytes. The browser saves its task, worker and submission ID locally; reopening or reloading checks the same job. Closing the panel leaves the job running. Cancel explicitly to request its stop and withhold late output. A failed connection pauses polling; Check progress or Retry same submission keeps the selected host and ID. New task is available after a terminal result. Clear completed details with New task when you no longer want them saved in this browser.

The panel uses `POST /api/programmer/jobs` with the same helper arguments and the signed-in owner's session/request token. It accepts JSON only, rejects malformed/duplicate/unknown fields and never resubmits automatically or chooses another host. Proposals display as literal text after validated cleanup/restoration receipts; they don't change files or run tests. After updating, restart the normal app and reload the page to load the routes and controls. Isolated Chrome checks use synthetic credentials and no inference: `.venv-app/bin/python tests/test_programmer_browser.py` requires the existing optional Stagehand environment. Physical voice/native-app and broader resource qualification remain separate.

For the bundled owner check, restart Gemma normally and reload the page on M5 and one client. Sign in if asked. On the client, choose the prepared M5 worker and request a small Python fix; close and reopen Coding help while it runs, then inspect the same job and proposal. Start a longer task, cancel it and confirm late output stays withheld. Finally send an ordinary chat message and check that Gemma's familiar voice still works. Report the computer, task, visible status and any delay; keep passwords and SSH details private. Automated checks already cover the isolated browser/API path; this session checks normal app launch, permissions and usability.

When a guided check sheet has been prepared, open `tests/HUMAN_TESTS.md` on that Mac and write the results directly underneath the steps. Each computer has its own private copy; answers stay out of GitHub. Updates preserve previous answers and append changed checks. The owner can test without this chat and the saved sheets can be collected later. Job IDs let us retrieve proposal receipts without copying whole answers between computers. Ready checks and deferred prerequisites are listed separately.

Before timing a check, `.venv-app/bin/python prepare_human_tests.py --status` reports whether a local model task holds the runtime lock. For a shared M5 worker, check availability on M5 too and run the coding checks one client at a time. This status command loads no model. Developers prepare sheets from a private, source-bound plan with `prepare_human_tests.py --plan PRIVATE_PLAN.json --machine m5` (or `small` / `intel`); preparation does not run the tests or accept their results automatically.

All settings live in `[programmer]` in private `gemma.ini`. The feature defaults disabled; `configure_programmer.py --disable` prevents new jobs without revoking status/cancel for existing jobs. The current qualification is M5/24 GiB Medium only. Large remains the selected Qwen family, with its own future hardware/settings qualification.

Dory and Mistral are retired candidates, and the Dory BF16 follow-up is cancelled. Their [comparison results](../benchmarks/checker-base-results.md) and benchmark source remain historical evidence. The former `dory_work.py` command and optional installer hooks are recoverable from Git revision `2698a37`; they are no longer part of the current installation. Replaying a historical trial needs its pinned assets and compatible source, rather than a current live-worker claim.

You can try the six local view commands by opening [the visual controls trial](../benchmarks/visual_controls.html) in Chrome. Type “show original”, “show revised”, “show diff”, “show bar chart”, “show line chart” or “show chart data”. You can also paste a confirmed microphone transcript. The page uses the existing review and chart renderers, with buttons and a data table as fallbacks. It makes no model calls. Microphone capture is not connected on this trial page; independent screen-reader use still needs testing.

Run the isolated browser checks with `.venv-stagehand315/bin/python -m benchmarks.visual_controls_browser --output .native-runtime/visual-controls/result-01.json`, choosing a new private result path each time. Use the existing resource observer for hardware memory trials. The check starts its own temporary Chrome profile and closes it afterward; it does not use your signed-in browser or change Gemma's model.

Before a future speech or answer-quality tuning trial, freeze the [quality release gates](../benchmarks/quality-release-gates.json) with the private fixtures, references, scorer and model settings. The contract requires separate held-out speakers, raw and documented normalised scores, names/numbers/negation/silence controls and reporting of every regression. Added context must not introduce unsupported claims. These definitions are not an installed validator or evidence that a model has passed; the [measurement notes](../benchmarks/checker-base-results.md) explain the thresholds and remaining work.

The [development checkpoint](../AGENT_CHECKPOINT.md) records recent changes and verification. The [FLUX notes](../flux/README.md) and [browser agent guide](../browser_agent/README.md) cover those optional workers in more detail.


## Updating the performance history

The unified README graph reads [versioned history data](../benchmarks/performance-history-v1.json). Colour identifies the model family and line style distinguishes workloads/components. Each segment keeps one fixed workload, machine, timing definition and comparable correctness/budget conditions. Dates identify the comparison, including remeasured references; undated Intel steps are explicitly placed last. Missing qualified pairs stay gaps. Intel's 32-token component and MTP first-token wait remain separately labelled. Connect a combined setup only with a matched measurement; do not add independent savings or interpolate missing results.

An isolated plotting environment keeps Matplotlib out of the app dependencies. The tested toolchain is Python 3.12 with Matplotlib 3.11.2. To prepare it on the development Mac:

```bash
python3.12 -m venv .native-runtime/readme-charts-venv
.native-runtime/readme-charts-venv/bin/python -m pip install matplotlib==3.11.2
```

After reconciling new benchmark evidence, update the data with its original reference, implementation step, observed seconds, status and caveats. Source hashes bind JSON files or the exact table row; unrelated additions to the living report do not invalidate a table row. Changed/missing evidence blocks rendering. Reconcile it rather than replacing a checksum to force a pass.

```bash
MPLCONFIGDIR=.native-runtime/readme-charts-venv/mpl-cache .native-runtime/readme-charts-venv/bin/python -m benchmarks.render_performance_history
.venv-app/bin/python -m unittest tests.test_performance_history
```

This regenerates the [SVG](images/performance-history.svg) and [accessible table with evidence links](../benchmarks/performance-history-table.md). The SVG preserves text and has deterministic metadata/IDs. Add new measured steps to the matching series; use a different series for a changed workload. Keep regressions, owner-selected but unqualified choices and missing-machine evidence visible. Before committing, inspect the graph, reconcile the table/README and keep the standing maintenance task open. Rendering starts no model, browser or audio worker.

## Upstream projects and model sources

See the [source assessment register](SOURCE_ASSESSMENTS.md) for what we learned from external projects and papers, sources we decided against adopting, and the Python/Rust comparison.

This project connects existing open-source tools; it does not include their source or model weights. Thanks to the teams behind:

- [Google DeepMind's Gemma repository](https://github.com/google-deepmind/gemma) for the reference implementation and tool-use guidance. Profiles use Gemma 4 GGUF weights from Google or Unsloth through [llama.cpp](https://github.com/ggml-org/llama.cpp).
- [OpenAI Whisper](https://github.com/openai/whisper) for model weights/conversion and [pinned whisper.cpp](https://github.com/ggml-org/whisper.cpp/tree/c331e9ca30b539cb5104150cabd654b6d6cd011c) for native transcription; [MLX Audio](https://github.com/Neywa-Labs/mlx-audio) and the [Kokoro model files](https://huggingface.co/mlx-community/Kokoro-82M-bf16) for speech output.
- [MFLUX](https://github.com/mflux-community/mflux) for local image generation with the [FLUX.2 Klein MLX model](https://huggingface.co/mlx-community/flux2-klein-4b-4bit).
- [Stagehand](https://github.com/browserbase/stagehand) for browser work and [StevenBlack/hosts](https://github.com/StevenBlack/hosts) for the optional page filter, following the [Pi-hole Docker project's default-list source](https://github.com/pi-hole/docker-pi-hole). [Vane](https://github.com/ItzCrazyKns/Vane) informed the search flow and source attribution; this app does not embed Vane.
- The [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) for the local Excel and document servers.
- [Ollama](https://github.com/ollama/ollama) for the optional vision path and [Open WebUI](https://github.com/open-webui/open-webui) for the separate optional web interface.

Each upstream project and model has its own licence or terms. Review those before redistributing a bundled build.
