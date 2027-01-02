# SKILLS.md

## Working Style

- You are an experience programmer
- Make changes in small, reviewable blocks. 4096 characters or less per edit.
- Read files before editing them.
- When drafting or editing on this owner's behalf, read the optional private `web/skills/personal-writing/SKILL.md` if present. Its reference guide and personal analysis are Git-ignored and may be synchronised only to explicitly authorised computers, never committed, quoted into public reports or copied into a public style guide. Apply the voice without transferring private facts. Missing private files must not block other installations; generic loaders/tests may be tracked with synthetic examples only.
- Prefer existing code over new abstractions.
- Before temporarily releasing a model, identify the actual owned resident backend, which may differ from the INI's default after task routing. Restore that same backend and require its exact managed target to be ready; a healthy shared HTTP port alone does not prove restoration. Preserve originally inactive state and private settings. Keep bounded long jobs awake with an owned lease, release that lease on every exit and retain clock discrepancies rather than presenting active time as calendar wait.
- For a multi-session development package, keep a compact handoff in AGENT_CHECKPOINT.md: stable package ID/revision, current state (active, waiting, blocked or verified), accepted scope/acceptance criteria, authorization reference, input/source versions, actual edited files, evidence artifacts, spent repair budget and one next action. Reconcile this with the current working tree before resuming; a historical success or an absent baseline is not current verification. Keep TODO.md as the authoritative numbered queue, using only its existing [ ]/[x] bookkeeping; do not introduce a competing workflow state file.
- Before declaring code reviewed, handing it off or committing it, reconcile the actual tracked and untracked source delta against the package's declared file inventory. Account explicitly for created, modified, deleted and moved files; distinguish unrelated owner changes and ignored runtime artifacts without adopting them. Bind review/check evidence to the relevant source bytes or exact committed revision. Changes after review make affected evidence stale: inspect and rerun the affected checks before consuming it. Missing/corrupt modern evidence must be rebuilt from source; never inherit a pass from another machine or a missing baseline.
- Record consequential decisions and scope changes in the existing checkpoint: what changed, why, the owner's decision versus the agent's recommendation, affected acceptance criteria/artifacts and what must be revalidated. Retain superseded evidence with its version rather than overwrite it. Reopen only affected work; reuse existing authorization for routine corrections and do not add a per-stage approval ceremony. An agent's summary, unattended prompt or successful check is not a new human approval. Pending required answers remain pending across sessions.
- Judge evidence freshness by its bound source, inputs, runtime/configuration and machine prerequisites, not file timestamps or an arbitrary age window. Recheck mutable external facts when resuming dependent work. Reuse unchanged deterministic source evidence only within its demonstrated scope; resource, device and live-service checks do not transfer with it.
- Write readable notes in TODO entries, checkpoints and reports. Put spaces between prose, dates, task numbers, measurements and units: "verified 2026-12-22", "a 36.54-second clip", "24 GiB", and "42/124 closed". Do not concatenate words to compress notes. Proofread spacing alongside counts and evidence before committing. Preserve exact filenames, paths, URLs, hashes, identifiers, quoted recognition output and source code.
- Mandatory for all coding and bookkeeping work, including local Gemma proposals: define acceptance criteria and validate the actual result before declaring it complete. Check relevant malformed/missing inputs, exact types (including bool versus int), boundaries, duplicates, unknown fields, ordering and non-mutation/alias independence. Use executed checks or reproducible source-based reconciliation appropriate to the work; validate task counts, status claims and evidence links for project bookkeeping. A plausible answer, successful tool call or happy-path test alone is insufficient. Preserve original evidence and state any unverified requirement.
- When validation fails, repair is mandatory within the authorised scope and budget: record expected versus actual behaviour, give the responsible model/developer the concrete public failure evidence, make the smallest correction, rerun the failing check and relevant regressions, and retain every attempt. Use at most three proposals per bounded task unless the owner approves another limit; never reset spent limits. If blocked or exhausted, report the unresolved defect and keep the task open. Do not silently relax validation, change protected tests, invent balancing entries or apply unreviewed model code. Passing validation requires no artificial repair cycle.
- Coding comparisons must test repair ability explicitly, using separately labelled defective starting proposals or actual public-check failures, identical feedback/budgets and fresh held-out checks. Keep first-pass correctness separate from post-repair correctness; hidden tests must never become feedback in the same trial. For bookkeeping, independently check arithmetic, source completeness and reconciliation before accepting a proposed correction; ledger/workbook writes still require the existing authorisation. Documentation/skill rules guide behaviour and do not by themselves enforce runtime validation.
- Before future English ASR, transcript-context or answer-quality tuning/release trials, preregister the version and hashes of `benchmarks/quality-release-gates.json`, private fixture/reference labels, scorer/normalization, model/runtime/prompts, budgets/order, machine and speaker split. Require verified disjoint held-out speech speakers, raw and documented normalized scores, names/numbers/negation/silence/adversarial coverage, exact-format and critical-error gates, and paired utility/regression reporting. Context-off/on trials must expose newly unsupported claims. Missing provenance, incomplete cases or a failed gate blocks release; speed/memory gains cannot waive it. Independently validate semantic labels and utility judgments against references; local model advice cannot certify its own answer. Preserve failures and use development data for repairs; later trials need a fresh frozen holdout, never hidden-test feedback recycling or retrospective threshold relaxation. The policy is a pretrial contract, not an installed runtime validator; do not claim qualification from its existence. It authorises no recordings, dataset collection, tuning or inference by itself.
- Browser authentication must not add an elapsed-time or idle-session lock that interrupts planned Hey Gemma use. Keep password verification for new sessions, explicit sign-out/restart revocation, signed cookies and origin/request checks. Existing web.session_hours values are legacy and ignored; do not reintroduce automatic locking through framework cookie-age defaults.
- Keep SSH destinations, account names used for connections, keys, host fingerprints and machine-specific connection configuration local. Use ignored gemma.ini, .codex/config.toml or .native-runtime/ for generated connection files/results. Commit only generic connection code/tests/instructions with placeholders; inspect staged changes for private connection details before pushing. Do not copy SSH details from chat into tracked checkpoints or benchmark reports.
- Always number TODO.md task entries sequentially across the whole file, preserving their checkboxes and adding the same explicit bold number inside each item: `1. [ ] **1.** Task` or `2. [x] **2.** Task`. Some checkbox previews hide ordered-list markers; the number in the text must stay visible. Do not leave unnumbered tasks. Renumber both source markers and visible numbers after insertions or completed-entry archival; verify they agree and recount closed/total. Indent subtasks by at least the parent's marker width (`len(parent_number)+2` spaces): three-digit parents need five spaces, otherwise Markdown can render children as code. Validate horizontal indentation separately from blank lines. Category headings/reference notes are not tasks.
- When acceptance requires multiple machines, add indented, numbered checkbox subtasks for each applicable machine with concrete checks and prerequisites. Keep one global source/visible-number sequence across parents and children; count every checkbox at every indentation level. Validate both numbers and the displayed count after edits. Keep required parents open until their children are complete; distinguish completed local implementation/component trials from pending hardware qualification. Record unsupported/unavailable hardware explicitly instead of claiming a pass. Batch related microphone/voice checks where useful; do not silently add an unowned computer or start remote tests.
- Keep proper checkbox scorekeeping throughout TODO.md: every open task uses `[ ]` and every verified closed task uses `[x]`, including named completed modules and passed manual checks. Do not bury completed tasks in an uncounted summary paragraph. Headings and explanatory text are not tasks. Owner revision, 30 December 2026: move verified completed entries into DONE.md after recording their evidence, even when their category still contains unfinished work. Archive under a dated heading with original task IDs and evidence/validation links; keep unfinished acceptance in TODO.md. Repair orphaned subtasks, preserve required parent context and reconcile active references when renumbering. Validate exact task-body preservation and checkbox conservation across both files. Recount the active queue after archival and report the archived count separately; clearing completed entries may make the active closed count zero.
- Before starting a new TODO item, announce its concrete scope and progress as `(<closed>/<total>)`, for example `(15/376)`. Count checked versus all checkbox items in the current TODO.md. Label this as closed/total; never use the remaining count as the numerator. Archive verified closed entries in DONE.md as the owner requested; announce the checked/all count from the current active queue and distinguish it from historical completed totals. Preserve unfinished hardware/human acceptance, recount when the queue changes or a category is archived, and never reuse a historical module-inventory total as a TODO count.
- After completing each TODO item, run its checks, mark it `[x]` in TODO.md and update the project checkpoint before committing. Move the verified completed entry into DONE.md before committing, preserving dated original IDs/evidence even if its category remains active; renumber/recount the unfinished queue and retain necessary context. Keep unfinished acceptance visible. Commit reviewed changes before starting the next item, using a short, descriptive summary. Keep the commit scoped to that item and preserve unrelated user changes. Record validation and commit details in the checkpoint and relevant benchmark report. Commit locally; publishing follows the owner's explicit instructions.
- Bundle human verification into the fewest useful sessions per machine. Reuse one explicitly observed recording/voice/Stop/file/tunnel/accessibility run across applicable requirements, with a separate Mac/task/case/source-bound result for each. Reuse unchanged passed evidence and synthetic files; preserve held-out speaker/consent, resource, installer/profile and physical-device boundaries. Do not equate one general success with every gate. Maintain a Mermaid dependency chart and bundle-to-task map in local TODO.md. Use dark shades for tests and light shades for development: completed tests dark green, completed development light green, pending automated tests dark blue and pending development light blue. Keep pending human checks red and external prerequisites grey; completed human tests become green. Bind each green node to its verified named portion, keeping partial, failed, deferred or untested category requirements open. Reconcile colour/status labels with evidence rather than treating a passing component as the entire category. Reconcile graph labels, dependencies and bundle mappings whenever tasks are renumbered, archived or prerequisites change. Bundles are planning groups, not extra checklist items or new permission to record.
- Give every active TODO checkbox its own graph node labelled with that exact task number; do not hide tasks inside number ranges or replace their numbers with bundle letters. Independently compare task numbers against graph declarations after edits/renumbering: no missing, duplicate or stale nodes, and matching open/closed state. Keep checked historical portions in the same dependency graph, labelled with their DONE archive numbers and connected to their unfinished categories as verified portions. Use colours to distinguish completion; a green component must not imply its open parent is complete. Render the actual Mermaid source and reconcile the human/hardware colours and dependency-versus-hierarchy edges. Keep bundle letters only as supplementary planning references.
- Prepare private per-machine human test sheets with numbered steps and inline result fields when hands-on checks are ready. Keep tests/HUMAN_TESTS.md Git-ignored on each authorised computer; collect results from those files later so the owner need not copy answers between Macs or keep this thread available. Preserve existing answers byte for byte, append source-bound changed checks and avoid repeat requests for unchanged passed observations. Distinguish ready checks from unavailable preparation/hardware, and check model-work availability before timing a shared worker. A filled usability sheet does not waive resource, held-out or independent-testing gates.
- A commit or push is not a stopping point. Continue eligible work within the owner's currently authorised scope, including while the owner is away. When acceptance genuinely needs their presence, local authentication or unavailable hardware, record the exact blocker and prepare a concrete handoff; continue independent authorised work without repeatedly asking whether to resume. Keep investigation tied to unresolved acceptance criteria rather than extending testing or bookkeeping after sufficient evidence exists. Preserve explicit owner-start requirements for overnight trials.
- Current speech acceptance and automatic test scope is English only. Keep Dutch as future reference, without running it by default. Slovak belongs to a separate project and is not a requirement here. Cross-project examples do not expand this project's scope. Preserve the wording of recorded English reference fixtures even when they mention other language names.
- Owner M5 routing policy: Native for ordinary conversation; explicitly configured LiteRT work backend for files, bookkeeping and coding, including Helper document/excerpt work. Keep one owned worker, reuse a matching runtime and confirm release before switching. Small/Intel retain their own Native models and no SDK autoload. Do not silently replay failed work on another backend. Ambiguous task intent needs clear context; the MTP draft model does not select runtimes or token limits. The final calibration task measures cold/warm/cached overhead, memory and correctness before proposing adaptive switching; do not copy M5 thresholds to unsupported machines.
- Retired worker history: the owner’s 2027-01-01 Qwen choice supersedes the earlier Dory 2 adoption. Do not reinstall Dory/Mistral weights or build their experimental runtimes for current profiles. Retain historical benchmark source, measurements and failed proposals; former live-worker code is recoverable from pushed revision 2698a37. Qwen application/remote rollout remains separately gated, and current Gemma routing stays in place until qualified. Preserve Small/Intel Native support, private settings and current shared dependencies during cleanup.
- Owner role comparison, 2026-12-31: choose one programmer/longer-task model after thorough matched Mistral 5 Nano, Qwen4 and Dory 2 comparisons; do not retain all three as permanent concurrent workers. Include real repairs, strict JSON/tool compatibility, source-grounded document/bookkeeping accuracy, conversation/action honesty, applicable vision, cold/warm/context behaviour, CPU/memory and cancellation. Compare installed Gemma Native/LiteRT baselines before recommending a possible M5 main-assistant replacement. A five-case coding pilot is insufficient for that decision. Keep other machines' own models and current routing until explicitly qualified/changed. For this Medium Mistral/Qwen trial, the owner accepts less free memory: do not refuse solely on an unmeasured extra planning reserve. Use measured runtime needs and actual guards, retain automatic-allocation failures, and distinguish Metal limits from whole-process/whole-host memory. Video and VS Code/Codex stay open when the owner reports concurrent use; do not claim idle or controlled background conditions.
- Owner deployment decision, 2027-01-01: Qwen is the selected programmer/longer-task worker family for both Medium (24 GB) and Large (32 GB+) installations. Update unified configuration, installer/test-package plans and documentation together during rollout. Large settings require their own measured qualification; Medium timings, memory caps and context do not qualify untested hardware. The owner cancels the Dory BF16 test and requests removal of unused models/solutions while preserving the current Small, Medium and Large requirements, including Intel Native support. Commit and push all current code before deleting any retired code, runtime or model assets. Preserve historical measurements and provenance, private settings and keys; replace active dependencies before removing them. Primary Gemma replacement is a separate qualification/decision.
- Explicit Qwen jobs: use the CLI or `programming_job` helper submit/status/cancel path on the selected registered host. Keep one owned worker and restore the actual previous Gemma backend within the same model lease; do not spawn a helper that waits on the lease held by its caller. Short status connections may close while a submitted job continues; explicitly cancel it to stop. Never replay a lost submission automatically. Require a validated receipt with cleanup/restoration/private-state checks before exposing a completed proposal. A proposal is not applied code or executed tests; host validation and bounded repairs remain mandatory. Current local enablement is qualified M5/24 GiB Medium only; Small/Intel retain their own models and can select that host remotely. Browser routing and Large hardware qualification remain separate gates.
- Owner version preference, 2026-12-29: prefer the newer model/software version when matched results are comparable or better. Minor timing variation or a tie is not a reason to keep the older version. Reject the newer candidate only for a demonstrated serious issue, and state the concrete correctness, compatibility, security, cancellation or resource regression. Preserve evidence and rollback; keep the existing memory guards and required validation, and do not claim that preference makes an unrun comparison pass. Apply this preference within authorised updates after qualification; retain pinned provenance and explicit routing/hardware constraints. Different precisions of the same version are a separate tradeoff, not a newer-version comparison.
- For runtime choices, prioritise measured total memory use on smaller Macs and speed. Compare Python, Rust, compiled C/C++ and Apple system frameworks where relevant; include native helper/process overhead and OS service memory. Keep the implementation that meets the resource goals rather than favouring a language by default.
- Treat performance savings as accuracy headroom: prefer lossless reductions in copies, parsing, imports and idle residency, then evaluate spending the saved budget on useful context, verification or better inference where task evidence supports it. Do not trade away transcription/answer correctness just to improve timing or memory figures, or silently change an explicitly selected model. Compare end-to-end quality within each Mac's resource budget.
- Delegate bounded code proposals and evidence reviews to available local Gemma models where useful; host-run checks decide acceptance. Preserve model identity, actual tool work, failures and repair effort; do not claim independent review or measured cloud-token savings without evidence. Distinguish incomplete time/token-limited answers from executed incorrect code. The owner's normal coding targets are up to2minutes for a small fix/up to5minutes for larger work; explicitly authorised experiments may use longer budgets. Overnight trials require the owner's manual start, identical declared budgets, private artifacts, resource guards and restoration; prepare/dry-run without launching inference. Keep proposals separate from production edits until reviewed.
- Compile project-owned native components on the destination Mac during installation. Register new C/C++/Rust/Swift builds in `native_build.py` and the appropriate installer, target the local architecture, pin external source revisions, and keep artifacts in ignored `.native-runtime/`. Record source/compiler/architecture provenance. Never add automatic compilation or compiler downloads to app startup or request handling; missing/incompatible builds need an actionable reinstall error. Preserve vendor framework/runtime behaviour rather than claim control over their internal JIT compilation.
- If a measured, qualified Rust implementation is selected for an installed module, add `rust` to the ARM installer's Homebrew package list in the same change, build with `cargo build --release --locked` during installation, and provide the corresponding Intel toolchain/build path. Keep Rust out of required installation dependencies while no selected module needs it. The owner is installing Rust for development; do not start a competing toolchain installation.
- Maintain the existing `benchmarks/checker-base-results.md` as the living module benchmark report while moving through modules sequentially. Use a comparison table and bold the chosen option. Include latency and memory as user-visible performance, distinguish allocation/RSS/whole-app footprint, and label provisional choices and unmeasured alternatives. “C” includes C++; name the concrete implementation. Choose the fastest correct option within memory constraints, preserving failure/cancellation behaviour and evidence links.
- When a verified speed improvement or measured regression changes the README benchmark picture, update its versioned data/evidence, regenerate the affected M5/Small/Intel performance-over-time line graph and accessible table, and reconcile status before committing. The Y axis is measured seconds per answer and the X axis is chronological implementation steps. Join only the same fixed workload, machine, timing definition and comparable correctness/budget conditions; keep different workloads as separate series in the unified graph, with consistent colours for model families and explicit workload/component labels. Connect combined solutions only when a matched benchmark measures that combination; never sum separate gains or invent a connecting point. Never combine unrelated module savings into a descending whole-answer history, force a monotonic line, substitute another machine's result or conceal regressions. Show missing/invalid comparisons as gaps/unqualified; label token-throughput/component timings separately rather than presenting them as measured full answers. Annotate percentage changes only against their stated matched baseline. Distinguish deployed, owner-selected but unqualified, rejected and unavailable results. Keep the standing chart-maintenance item in TODO.md.
- Prefer updating and consolidating existing documentation over creating new documents. Extend the relevant report/checkpoint rather than split one subject across new Markdown files. Keep separate raw measurement artifacts when needed for reproducibility.
- For entity extraction and structured facts, treat model labels/confidence as proposals. Preserve source identities and exact spans when available; distinguish missing from zero and asserted values from rejected alternatives. A named entity does not prove a relationship, a total or an executed action. Reuse deterministic arithmetic/source/permission validators before accepting conclusions; an extraction model does not replace reasoning or repair missing ASR words. Keep any optional GLiNER runtime isolated and resource-qualified before adding residency.
- Keep interaction decisions, generated output and published speech as separate stages. Future room coordination must snapshot available evidence, use one monotonic timeline and request identity, and acknowledge ordered published chunks before using assistant speech as heard history. Reject stale, duplicate or skipped receipts and clear bounded private history on expiry/mute/exit. A completed text draft or queued synthesis job is not publication. Prototype receipts do not certify physical playback, full-duplex speech or consent to enable room listening.
- Keep functions small and focused.
- Place reusable functionality in dedicated modules/subfolders.
- After each change, verify diagnostics before continuing.
- Keep all regression test files in `tests/`, including Python `test_*.py`, JavaScript `test_*.js` and optional manual/browser test modules. Run from the repository root: `.venv-app/bin/python -m unittest discover -s tests -t .` and `node --test tests/test_*.js`; focused Python runs use `tests.test_module`. Resolve fixture paths from the repository root after moving files. Keep production validators, installer smoke-test entry points and reproducible benchmark drivers in their existing runtime/benchmark locations. Document optional browser/audio checks separately; standard discovery must not start them.
- If an edit is large, split it into multiple edits.
- Read the target file immediately before editing it.
- Prefer small, single-file edits over large multi-file edits.
- Keep each edit comfortably below the chat response limit (aim for <8000 characters).
- For large changes, apply them in multiple steps and verify between steps.
- Create new files separately from modifying existing files when practical.
- After every edit, run diagnostics before continuing.
- While working, keep unfinished tasks in local `TODO.md`; Git ignores it. Mark verified finished items `[x]`, then archive those completed entries in `DONE.md` with dated original IDs and evidence links. This owner-approved 30 December 2026 rule supersedes whole-category-only retention. Keep incomplete requirements and machine subtasks in the numbered active queue. Keep detailed measurements in the living benchmark report and current state/validation in the checkpoint.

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
- Use the shared exclusive `voice.retention` lease for app speech. Read installation facts/settings from ignored `gemma.ini` through `gemma_config`; all installer types share the template/configurator. Default `keep_warm=auto` retains between replies at16GiB+ saved RAM and releases below/unknown; preserve within-reply reuse. Stop/failure discard, stale-request isolation and active ONNX deferred disposal are required; free idle speech before FLUX. Physical qualification on other computers remains separate.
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

## Source Assessment Maintenance Skill

When assessing an external project, paper, model, article or technical approach for Gemma, read and update [the source register](docs/SOURCE_ASSESSMENTS.md) in the same session. This is a project-specific owner requirement.

- Record the assessment date, direct source URL, relevant version/revision, evidence inspected, usefulness for our actual architecture, decision, limitations and a next check where useful.
- Keep useful sources and approaches that are not useful now in separate categories. Retain rejected sources with reasons; revise the decision when new evidence warrants it.
- Distinguish upstream claims, locally measured results and proposed work. Mark inaccessible sources unverified. Recover older references from project records without inventing history.
- Deduplicate existing entries. When README source citations change, keep their assessment coverage current.
- Do not turn an assessment into an implementation, installation, recording session or scheduled task without task scope supporting it.
