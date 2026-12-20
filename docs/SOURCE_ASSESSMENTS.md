# Source assessments for Gemma

Last assessed: 2026-12-20. Living register; decisions apply to this project and can change.

## Latest advisory assessments — 2026-12-20

- **Native inference cancellation/runtime settings:** inspected installed llama-server1.2.0 build13368/7b923e60a help/logs and pinned local llama.cpp1579b0254 source (`common/arg.cpp`, `common/log.cpp`, `tools/server/server-queue.cpp`). Extra RAM prompt-cache snapshots differ from live KV-prefix reuse; HTTP result polling delays cancellation detection before task release. Actual12B three-trial comparison selects512 logical/physical batch and cache-ram0, preserving22-token follow-ups after2440-token prefixes. Two startup/image-handoff defects fixed; native prefill receipt→release~466ms, but client Stop→observed idle~3s remains. Incomplete swap-guard/timeout runs retained, no universal throughput/whole-app-memory claim. [Methods/raw evidence and install smoke](../benchmarks/checker-base-results.md#actual-inference-stop-and-mode-switching--2026-12-20). All installer types now validate their installed profile; this is runtime validation, not training. Next:8GB/Intel, whole-app/energy and broader workload qualification; no vendor patch, model download/profile change or FLUX inference.
- **Mistral 5:** inspected the [December17 preview announcement](https://mistral.ai/news/mistral-5/) and official [Nano](https://docs.mistral.ai/models/mistral-5-nano)/[Flash](https://docs.mistral.ai/models/mistral-5-flash) specifications. Nano95.2B/6.7B active and Flash422.1B/24.1B active are multimodal MoE previews with1M advertised context. Ideal4-bit weights alone calculate to47.6/211.05GB decimal, excluding metadata, context and runtime; these are arithmetic lower estimates, not measured allocations or available GGUF sizes. Active parameters are computation counts, not full resident weight sizes. Strong upstream reasoning/coding claims do not establish matched quality or speed against our Gemma4 tasks. Decision: neither is a practical local replacement on the24GB development Mac or8GB targets; keep current Gemma profiles/Kokoro. Optional hosted comparison or larger-hardware assessment requires separate scope. No download, API call, model change or licence audit. Revisit if a substantially smaller compatible release appears.
- **OpenAI coding model/cost advice:** inspected [model recommendations](https://learn.chatgpt.com/docs/models), [GPT6.3 Astra](https://learn.chatgpt.com/docs/whats-new/gpt-63-astra), official API model pages for [Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) and [6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol), plus [Codex plan usage](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan). At assessment, standard API per1M tokens: Sol$2 input/$0.10 cached/$10 output; Astra$8/$0.40/$40 (up to272K input). Unit price is4x; task cost depends on tokens/retries, and ChatGPT plan allowance differs from API billing. This is not a6.1 Sol price quote or access to the owner's bill. Decision: retain owner's current6.1 Sol working session; Astra is an optional difficult-review choice. No local Gemma or Codex configuration change; recheck current prices before purchasing.

## Scope and evidence

This review covers the four requested sources, every distinct external source URL in the root README, and older references recoverable from that README and DONE.md. Localhost addresses are app endpoints, not research sources. No earlier conversations are available here; do not infer missing assessment history.

The four main assessments use upstream documentation and the Archon paper (v6). They are design reviews, not installation, security audits, or measured comparisons of these products. Existing-dependency assessments below also use our README and architecture. The pinned E2B tree could not be retrieved by the browser; its role is recorded from our README, without fresh weight verification. Repository main branches can change; pin a revision and review licences before copying code.

## Useful ideas to investigate

### OpenAI Intelligent UI — borrow interaction principles, extend current renderer

Assessed 2026-12-19: [engineering article, published December18](https://openai.com/index/how-we-built-intelligent-ui/). Evidence: article plus local `web/visualizations.py`, `web/static/visualizations.js`, and chat event/render paths. Architectural assessment only; no implementation or performance experiment.

Upstream describes composable components with strong defaults, progressive rendering, stable interaction state during streaming, and model-authored code isolated behind a limited API. It also describes model training for interface judgment. The article provides no reusable compiler/runtime package or evidence that our Gemma profiles can match its generated interfaces. Its performance claims concern OpenAI's stack, not our Macs.

Project fit: we already validate JSON visualization specifications, emit typed events and draw local canvas figures. Build on that boundary. Suggested first scope is one document Original/Revised/Diff view or a chart selector with an accessible data table. Prefer reusable layout primitives with application-owned styles and controls, sized for short local-model outputs. Preserve a concise spoken/text answer alongside the visual. Let simple answers stay simple; use visual interaction when it helps compare, inspect or adjust information.

Proposed implementation constraints: versioned bounded JSON schemas; stable answer/component IDs; UI state stored separately from incoming content and restored history. Validate complete blocks before rendering, without executing partial generated code. Keep keyboard/focus support and text/table fallbacks; existing canvas aria labels are a useful start. Controls manipulate local view state; document writes and other real actions continue through existing application tool contracts. Arbitrary generated JS/HTML in the privileged app page is outside this proposed scope.

Decision: useful product/design reference; defer a custom JSX compiler, general generated-code runtime and platform-native renderer rewrite. Next check if implementation is requested: prototype one control with current E2B/12B, compare correctness and output tokens/time against current figures/text, and measure first useful display, event/update cost, history growth and many-message memory on an8GB target. Include malformed blocks, Stop, interrupted streams, history reload, edited state and keyboard use. No UI, dependencies, models or execution permissions changed by this assessment.

Execution follow-up2026-12-19, owner-authorised after the Google trials: built a standalone document comparison with bounded versioned data, stable controls/state, source-preserving Diff, keyboard operation and a text fallback. Chrome tests pass for partial/stale/malformed/oversize events, Stop, identity/focus, session reload and literal markup;16 actual E2B/12B card specs render. No live-chat integration or generated-code runtime was added. [Prototype](../benchmarks/intelligent_review.html), [preview](../benchmarks/intelligent-review-preview.png).

32 real model responses compare full plaintext/card JSON and compact variants with application-owned sources. All16 structured answers are strict JSON with exact sources/bindings.12B card4.196s full versus2.599s compact; equally compact text1.741s. E2B1.382/0.770/0.270s respectively. Compact metadata does not make interfaces free: summary lengths and wrapper tokens differ.100-card render/layout3.8ms versus1.4ms plaintext; retained JS67,600vs3,380bytes, excluding native DOM/GPU/process memory. No8GB/whole-app memory claim.

Decision after initial trial: useful optional document-review component; keep app-owned source text and control state, generate only the summary/new data. Keep ordinary replies as text and defer the general compiler/runtime architecture. Full app-stream/history/voice/screen-reader/8GB integration remains qualification work; standalone browser/model checks do not prove production integration. [Methods/raw evidence](../benchmarks/checker-base-results.md#intelligent-ui-document-comparison--2026-12-19). The initial no-implementation note above describes the pre-test state.

### LiteRT desktop accelerators — promising E2B Neural Engine experiment

Assessed 2026-12-19: [Google announcement, published December 17](https://developers.googleblog.com/run-gemma-4-faster-on-desktop-with-new-litert-accelerators/), [NPU quickstart, updated December 17](https://developers.google.com/edge/litert/next/litert_lm_npu#apple-neural-engine-core-ai), and [repository README](https://github.com/google-ai-edge/LiteRT-LM). Documentation review only; no pinned implementation revision or local inference measurements. The raw README browser result was crawled four months ago, so its release summary is not current-release verification.

Google reports E2B summarization finishing 1.5x faster with 13.2x less above-idle SoC energy on Core AI/ANE versus LiteRT Metal: M4 Pro,48GB,macOS27.2.1,16K input/128 output,INT4 QAT,MTP disabled. These are upstream results, not llama.cpp comparisons, whole-device battery figures, memory measurements or interactive voice results. NVIDIA's 26B gains use RTX hardware and different quantized artifacts; Intel's NPU figures concern Core Ultra Windows systems, not Intel Macs.

The quickstart requires Apple silicon/macOS27+/Python3.11+ and nightly runtime/dispatch packages. It lists E2B ANE files around3.2GB with4K or up-to32K context; decoder/MTP drafter use ANE, vision GPU, audio CPU. File size does not establish runtime footprint. First-use chip specialization is documented at about27s/149s on M4 for4K/32K variants. This Mac reports27.2.1; compatibility of its chip, packages and installation remains untested. No documented Apple ANE12B/26B path was established by this review.

Decision: retain llama.cpp and prioritise a bounded E2B ANE comparison as a candidate for the small profile and battery-sensitive document tasks. Existing GGUF files cannot simply be substituted for the documented `.litertlm` assets. Current small context is8K: the4K asset would reduce it; compare the32K-capable asset at an8K workload. Medium/full retain their current models/MTP. E2B MTP is an additional experiment, separate from the article's no-MTP results. Offloading may relieve GPU contention with Kokoro/FLUX but does not demonstrate lower shared-memory use.

Next check, if implementation is requested: pin runtime/model revisions and review component licences/build provenance; isolate an adapter and compare identical English tasks/context/output budgets against current E2B. Measure answer/tool/image correctness, first token, decode, cancellation/unload, cold specialization versus warm startup, total physical memory/swap and energy, then speech overlap and8GB hardware. Preserve application-owned tool execution and validate HTTP streaming/cancellation rather than assume API equivalence. Vendor on-device specialization remains vendor behaviour; project-owned native code still builds during installation. No installation, model download, runtime change or benchmark performed.

Execution follow-up2026-12-19, explicitly authorised by owner: tried current12B/26B GGUF first (LiteRT rejects that format), then downloaded pinned E2B ANE/GGUF and the [12B GPU](https://huggingface.co/litert-community/gemma-4-12B-it-litert-lm/tree/605165c0f60f56592983fdf2a4a46af608ff37a0) and [26B GPU](https://huggingface.co/litert-community/gemma-4-26B-A4B-it-litert-lm/tree/788bd329d7d49457da2750fc83897fb99abce641) artifacts after separate owner direction. Vendor SDK/runtime installed in an isolated project venv; production remains llama.cpp. All new model SHA-256 values verified; versions/revisions recorded in [provenance](../benchmarks/litert-provenance.json).

On this24GiB M5, repeated fixed English text tasks show a tradeoff: E2B ANE/MTP document0.522s versus native0.946s, but higher measured process footprint/RSS and slower cached startup.12B LiteRT Metal/MTP generation3.372s versus native/MTP8.480s; charged footprint6.52 versus2.14GiB, with different mapped/GPU RSS accounting. Separate short host-memory passes left minima2.95GiB available with LiteRT versus6.01GiB native, despite LiteRT's higher starting availability. Not an exact allocation attribution or memory-saving result.26B default/INT8 LiteRT and current native/MTP all hit the new-swap guard before a completed answer under this desktop load. No26B speed/quality winner or universal hardware-limit claim.

Decision after initial trials: **retain current production runtimes**.12B Metal/MTP is a promising speed candidate with a memory tradeoff; E2B ANE/MTP may help document/battery workloads but energy remains unmeasured. Facts/negation/reference fields pass bounded fixtures; both stacks fail strict JSON-only formatting by adding fences. MTP must be enabled at engine creation for GPU models;26B has no audio encoder. Initial harness failures retained. Full near-capacity/tool/image/voice-overlap/energy/8GB/32GB qualification remains before integration. See the [living report](../benchmarks/checker-base-results.md#litert-versus-installed-model-equivalents--2026-12-19) and [raw summary/guard evidence](../benchmarks/litert-summary.json). The earlier assessment-only paragraph above describes the pre-test state.

### OpenJarvis — high relevance, borrow selectively

Sources: [repository](https://github.com/open-jarvis/OpenJarvis), [README](https://raw.githubusercontent.com/open-jarvis/OpenJarvis/main/README.md), [Python package configuration](https://github.com/open-jarvis/OpenJarvis/blob/main/pyproject.toml).

Its local-first framework combines shared agent primitives, resource-aware evaluations and learning from traces. It includes Python and Rust components, rather than demonstrating that a Python assistant needs a rewrite.

For us: compare answer quality alongside latency, memory and energy; keep model/runtime adapters separate from tool execution. Add a diagnostic summary for missing workers and model files. Our separate llama.cpp, speech and image workers already provide useful boundaries.

Decision: use as architectural and evaluation guidance. Adopting its entire framework would add migration work without a demonstrated benefit. Trace-based learning is a later experiment: local storage alone does not establish training quality or appropriate retention. Next check: benchmark one document task and one voice turn with timestamps and peak memory before changing orchestration. No integration performed.

### Archon — useful for deliberate work, conditional for voice

Sources: [paper abstract](https://arxiv.org/abs/2409.15254), [full paper v6](https://arxiv.org/html/2409.15254v6).

The paper searches combinations of generation, ranking, critique, fusion and verification under inference budgets. The lesson is to select extra inference by task and measure its benefit; a second model call is not automatically an improvement.

For us: trial a bounded generate/check/revise path for document synthesis or a complex workbook explanation. Prefer executable checks and source evidence where available. Keep ordinary spoken replies on a low-latency path. Compare single-pass and checked answers on held-out Gemma tasks, measuring correctness, total time, tokens and memory.

Decision: promising optional quality mode; broad architecture search is deferred. Its reported benchmark gains do not predict gains for our models, Macs or voice workload. MTP speculative decoding is a different mechanism: it accelerates token production rather than independently reviewing an answer. No Archon experiment performed.

### Microsoft JARVIS — useful decomposition and evaluation

Sources: [repository](https://github.com/microsoft/JARVIS), [README](https://raw.githubusercontent.com/microsoft/JARVIS/main/README.md).

HuggingGPT separates planning, model selection, execution and response synthesis. The repository also points to EasyTool and TaskBench. This supports a clear tool contract and evaluation of task dependencies.

For us: retain explicit intermediate results, expose partial completion and ground the final answer in actual tool outputs. Compare tool choice, argument validity and successful completion separately. Concise tool descriptions are worth testing with our smaller model profiles.

Decision: borrow the workflow and benchmark ideas. Its original ChatGPT/Hugging Face deployment and large expert-model installation are a poor fit for our local Mac resource budget. We already have specialist workers; replacing them with this stack has no demonstrated benefit. EasyTool and TaskBench are follow-up leads, not independently reviewed papers in this assessment.

### isair/Jarvis — strongest interaction reference

Sources: [repository and README](https://github.com/isair/Jarvis), [Python dependencies](https://github.com/isair/jarvis/blob/main/requirements.txt).

Its README describes a temporary rolling transcript of nearby speech and addressing Jarvis by name within a sentence. This is the concrete basis of the “third person in the room” experience. Its app uses Python; it is not evidence that Rust is required. Privacy and memory descriptions remain upstream claims, not independently verified guarantees.

For us: study conversational participation separately from transcription accuracy. Our desktop README describes press-to-record; the CLI already exposes wake-word/always-listen options, and `voice/wake_word.py` handles follow-ups. These are starting points, not proof of room awareness or speaker identification.

Decision: high-value interaction inspiration. Prototype the proposal below before considering code adoption. Avoid treating “unlimited memory” as literal capacity or a reason to save ambient conversation. No room mode implemented or evaluated here.

## Proposed third-person mode for Gemma

This is our design proposal, not a claim about isair's implementation. Keep press-to-record available and make room participation an explicit session choice.

1. Show an obvious listening state and provide a quick mute. Explain capture to everyone present.
2. Use voice activity detection and a bounded in-memory transcript. Start with a configurable short window (for example 60 seconds); test whether it provides sufficient context. Expire it on timeout, mute and session exit; avoid routine transcript logging.
3. Detect direct address, then attach recent discussion as context. Mentioning Gemma in a quotation or discussing her should not reliably trigger a reply. Uncertainty should favour silence.
4. Allow an addressed follow-up window. Start with replies when invited; unsolicited participation needs separate evaluation and controls.
5. Stop speech promptly when interrupted; cancel stale synthesis/generation. Prevent Gemma's own speakers from retriggering her through echo control or an initially simpler half-duplex mode.
6. Treat nearby speech as conversational context, not permission to execute tools. Do not assign named speakers without evidence. Saving a memory should be an explicit, inspectable action.

Acceptance experiment: replay opt-in recordings with invitations, ordinary mentions, overlapping people, TV speech and Gemma playback. Measure missed invitations, false replies/hour, response delay, interruption stop time, resource use and transcript expiry. Test English and Dutch if both are intended. Speaker diarization is a separate capability; transcription does not establish who spoke. These criteria need agreement and measurements before shipping.

## Python versus Rust for this project

Sources: [Rust introduction](https://doc.rust-lang.org/book/ch00-00-introduction.html), [Python free-threading documentation](https://docs.python.org/3/howto/free-threading-python.html), [PyO3 guide](https://pyo3.rs/).

| Concern | Python | Rust | Implication for Gemma |
| --- | --- | --- | --- |
| Iteration and integrations | Direct fit for our ML, document and MCP libraries; quick experiments | More integration and porting work for this codebase | Keep application orchestration in Python |
| CPU loops and buffers | Interpreter overhead in Python loops | Compiled code with explicit memory control | Consider Rust only for measured CPU hotspots |
| Concurrency | Threads suit I/O; processes isolate workers; default CPython has a GIL | Ownership and types catch many memory/concurrency errors | Rust can help a long-lived audio/service component |
| Free threading | Optional builds can run Python threads in parallel; extensions may re-enable the GIL | Native threading without a Python interpreter | Do not assume our installed dependencies support free threading |
| Distribution | Current multiple environments need maintenance | A native component can simplify part of packaging | Models, browser and native libraries still need distribution |
| Development cost | Existing code and skills are reusable | Borrowing/lifetime constraints and another build pipeline | A full rewrite has a substantial verification cost |

Recommendation: keep Python and existing native inference. llama.cpp already performs generation outside Python; MLX/ONNX/PyTorch also execute heavy kernels natively. Changing the orchestration language does not shrink weights or establish faster token generation. Profile audio, transcription, prompt processing, first token, generation, speech synthesis and playback separately. If a Python loop or audio service dominates, compare a small Rust implementation via a subprocess or PyO3; include startup, copying and packaging costs. No Python/Rust benchmark was run.

## Useful existing sources and recovered references

Each row assessed 2026-12-18. These are brief dependency/provenance assessments, not equivalent to the architecture reviews above. “Used” follows the local README; checking the upstream page does not revalidate our installation.

| Source | Assessment for us | Decision / limitation |
| --- | --- | --- |
| [Google DeepMind Gemma](https://github.com/google-deepmind/gemma) | Reference implementation and model guidance | Keep as a reference; our execution path is GGUF/llama.cpp rather than this library |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | Our native local inference server | Used; runtime flags and build choices need model-specific measurements |
| [Unsloth E2B pinned tree](https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF/tree/e3a2496ed4c0f928c7df4f62aba7d5174c28cd0a) | Small-profile weights cited by README | Used per local records; browser retrieval failed, so pin availability not freshly verified |
| [Unsloth 12B](https://huggingface.co/unsloth/gemma-4-12b-it-GGUF) | Medium-profile GGUF source | Used; preserve exact weight/projector/draft compatibility when updating |
| [Unsloth 26B A4B](https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF) | Full-profile GGUF source | Used; does not remove our memory constraints |
| [Whisper](https://github.com/openai/whisper) | Local speech recognition | Used; accurate transcription alone does not provide turn-taking, diarization or echo cancellation |
| [MLX Audio](https://github.com/Neywa-Labs/mlx-audio) | Apple Silicon speech integration | Used; keep the Intel speech path separately supported |
| [Kokoro MLX weights](https://huggingface.co/mlx-community/Kokoro-82M-bf16) | Upstream speech-model source acknowledged by README | Useful provenance; README describes local FP16 preparation, not necessarily running BF16 unchanged |
| [MFLUX](https://github.com/mflux-community/mflux) | MLX image generation implementation | Used; useful optional worker, not a reason to require image dependencies for chat |
| [FLUX.2 Klein weights](https://huggingface.co/mlx-community/flux2-klein-4b-4bit) | Local illustration model source | Used; memory scheduling and first-use downloads remain relevant |
| [Stagehand](https://github.com/browserbase/stagehand) | Browser extraction and actions | Used through our separate browser environment; upstream changes do not establish local compatibility |
| [StevenBlack hosts](https://github.com/StevenBlack/hosts) | Source list for page filtering | Used; a domain list is not proof a page is trustworthy or free of prompt injection |
| [Pi-hole Docker](https://github.com/pi-hole/docker-pi-hole) | Historical provenance for default-list choice | Reference only; Gemma's page filtering does not run system DNS blocking |
| [Vane](https://github.com/ItzCrazyKns/Vane) | README records influence on search and source attribution | Useful design precedent; retain links and grounding without importing its whole stack |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | Local document/Excel tool interfaces | Used; schemas and bounded tool results matter more than language migration |
| [Ollama](https://github.com/ollama/ollama) | Optional local vision fallback and older chat integration | Keep optional; ordinary chat now uses llama.cpp directly |
| [Open WebUI](https://github.com/open-webui/open-webui) | Optional interface; DONE.md records an earlier v0.13.5 review | Useful optional UI reference; historical version is not a current release recommendation |
| [Homebrew](https://brew.sh/) | ARM installation dependencies | Used; convenience is not evidence that every packaged binary is fastest |
| [MacPorts installation](https://www.macports.org/install.php) | Intel installation dependencies | Used; preserve tested native-build preference and fallback |

## Not useful for us now / approaches declined

**Slovak speech qualification is out of scope:** the owner clarified that it belongs to a separate project. The preliminary local probe and asset-readiness records are historical observations, not current requirements. **Dutch is future reference only.** Current speech work and acceptance are English-only; do not infer current language requirements from another project's examples. The word “Slovak” in the recorded English script remains an English vocabulary test, not a Slovak-language requirement.

These verdicts apply to a proposed use, not to the quality of the whole source. Preserve them so we do not repeat rejected experiments without new evidence.

| Source or approach | Why not useful for the current goal | Revisit when |
| --- | --- | --- |
| Microsoft JARVIS original full deployment (linked above) | Large expert-model stack and original cloud-controller setup do not fit our constrained local Mac app | A specific missing task justifies a specialist worker |
| Archon search on every spoken turn (paper linked above) | Extra generation/ranking calls consume a latency and memory budget; local benefit is unmeasured | An optional deliberate mode demonstrates a held-out quality gain |
| OpenJarvis wholesale framework migration (linked above) | Would replace working integration boundaries without evidence of better app outcomes | A small adapter experiment shows concrete maintenance or performance gains |
| isair ambient diary / “unlimited memory” as a default (linked above) | Our desired room interaction only needs recent context; automatic durable capture adds unrelated retention and correction problems | Explicit user-controlled memory has a tested purpose and deletion flow |
| Full Rust rewrite (language references above) | Heavy inference is already native; porting orchestration has no measured return | Profiling shows substantial Python-owned cost that targeted changes cannot solve |
| [ARM native build experiment](../benchmarks/arm_native_vs_homebrew-results.md) | Same-revision short Metal tests showed overlapping rates and no reliable advantage | Runtime, model or relevant workload changes; include app-level latency |
| [Q8/Q4 KV-cache experiment](../benchmarks/kv_cache_quantization-results.md) | Short run was slower; long-context comparison was interrupted, so no established benefit | A new runtime or measured memory need warrants a controlled retry |
| Pi-hole Docker as an app dependency (linked above) | Provenance for a list does not justify adding a DNS service to browser page filtering | System-wide DNS filtering becomes a separately requested feature |
| Open WebUI as a wholesale replacement (linked above) | Our document review, job resume and desktop controls would need a migration assessment | A feature-by-feature comparison shows a clear advantage |

## Follow-up priorities

1. Measure the existing voice pipeline, including first audible reply and cancellation latency.
2. Prototype opt-in room context and invitation detection with the acceptance experiment above.
3. Evaluate one bounded answer-checking pass on document/Excel tasks against single-pass answers.
4. Add resource and worker diagnostics inspired by OpenJarvis.
5. Consider Rust only after profiling identifies a suitable component.

These are research recommendations, not completed features or an authorised background capture session.

## Maintenance

For each future assessment, update this register in the same work session. Record the date, exact URL (paper version or repository revision when relevant), evidence inspected, project-specific usefulness, decision, caveat and next check. Use the existing categories; keep rejected sources and explain reconsiderations. Distinguish documentation claims, local measurements and proposals. If a source cannot be accessed, mark it unverified rather than treating it as assessed evidence. Deduplicate URLs and check newly added README citations. Do not invent historical sources or schedule recurring work from this rule alone.

New-entry template:

```text
### Source name — relevance / decision
Assessed: YYYY-MM-DD. Source: URL. Version/revision: ...
Evidence inspected: ...
Useful for Gemma because: ...
Limits / why not useful now: ...
Decision and next check: ...
```

## Implementation follow-up — 2026-12-18

Owner priorities: memory use on smaller Macs and speed are both primary criteria. Evaluate Python, Rust and compiled C/C++ by measured whole-app peak/resident memory, idle overhead, startup, first audible reply and sustained latency. A native helper beside a Python process can add memory; replacing that process is a different experiment. Include FFI/copying and packaging costs. Native code does not reduce model weight memory automatically. Reuse existing compiled backends before porting application code.

[isair/Jarvis licence](https://raw.githubusercontent.com/isair/jarvis/main/LICENSE) assessed directly: non-commercial use and same-terms derivatives are required. Decision: do not copy its implementation into our MIT project under those terms. Retain the interaction ideas as design references. Source browsing also failed to expose a complete current file tree; no source-code audit is claimed.

[Whisper transcription implementation](https://raw.githubusercontent.com/openai/whisper/main/whisper/transcribe.py) assessed alongside the installed openai-whisper package. Its documented segment fields and decoding controls support a small local adapter: deterministic wake decoding and conservative no-speech/log-probability/repetition filtering. This uses the existing dependency API; no upstream code was copied. Thresholds require real-microphone validation and are not a replacement for VAD. Explicit dictation remains available for review without this filter.

Applied first package: tab-local bounded browser timing samples, transcription-stage timing fields, wake confidence filtering and a stale-listening-session result guard. Tests use synthetic metadata and mocked browser state; the offline benchmark separately measures cached CPU Whisper. Room participation and native implementation choices remain experiments, not shipped capabilities.

### Native speech backends — assessed 2026-12-18

[whisper.cpp](https://github.com/ggml-org/whisper.cpp/tree/c331e9ca30b539cb5104150cabd654b6d6cd011c) and its [MIT licence](https://github.com/ggml-org/whisper.cpp/blob/c331e9ca30b539cb5104150cabd654b6d6cd011c/LICENSE): built unchanged in the ignored runtime directory; reused its converter, native CLI and bundled speech sample. The trial showed lower process peak RSS, without a demonstrated CPU transcription speed gain. See [measurements and limitations](../benchmarks/voice_transcription-results.md). Useful candidate for memory-constrained Macs; no production backend switch yet. Preserve notices when redistributing.

[Apple SpeechAnalyzer](https://developer.apple.com/documentation/speech/speechanalyzer), [SpeechTranscriber availability](https://developer.apple.com/documentation/speech/speechtranscriber/isavailable), [WWDC25 explanation](https://developer.apple.com/videos/play/wwdc2025/277/), [AssetInventory](https://developer.apple.com/documentation/speech/assetinventory): high-priority Mac-native candidate. The framework is available from macOS 26, with runtime hardware/locale checks. Models are downloaded and managed by the OS, shared between apps, and execute outside app memory. Lower app RSS must not be presented as lower total system memory without measurement. A Swift helper can bridge our Python app; no rewrite is required. The initial sandboxed probe returned empty locale lists and a legacy recogniser permission status. Later out-of-sandbox helper tests successfully transcribed files; see the follow-up below. Whole-system physical footprint remains unverified.

Swift fit assessed2026-12-19: [official language/platform overview](https://www.swift.org/about/), [C++ interoperability guide](https://www.swift.org/documentation/cxx-interop/) and [official ARC chapter source](https://github.com/swiftlang/swift-book/blob/main/TSPL.docc/LanguageGuide/AutomaticReferenceCounting.md). Documentation review only; the rendered ARC page required JavaScript, so its official Markdown source was inspected. Swift offers compiled native execution and direct Apple integration, with safer defaults than manual C memory handling. ARC manages class lifetimes but strong-reference cycles can leak; interop has constraints and can introduce copies. Swift itself supports non-Apple platforms; Apple frameworks do not thereby become portable. OS/hardware availability still applies on Intel Macs.

For Gemma: keep Swift at the Apple speech/audio/native-app boundary, C/C++ for selected inference/PCM engines, and Python where current libraries/orchestration justify it. Replacing a Python wrapper around existing native kernels does not establish faster inference or smaller weights/KV caches. A native app layer could reduce interpreter/bridge overhead if it actually replaces those processes; a second helper can instead add overhead. No Swift-versus-C/Rust memory/speed winner measured here, no full rewrite or new implementation authorised by this assessment. Next check only for a proposed migration: identical end-to-end tasks, dependencies/processes, startup, total physical memory and supported Intel/Apple-silicon targets.

[DictationTranscriber](https://developer.apple.com/documentation/speech/dictationtranscriber): useful candidate for older devices or locales unsupported by SpeechTranscriber. Its on-device language coverage differs; check each target Mac rather than assuming Intel compatibility or Dutch support. [AVSpeechSynthesizer](https://developer.apple.com/documentation/avfaudio/avspeechsynthesizer): useful optional system TTS experiment against Kokoro for memory, latency and voice quality; no measurements yet. It exposes available system voices, not a guarantee of Siri's particular voice.

Suggested Swift experiments2026-12-19, recommendation only: first compare a small Swift [AVSpeechSynthesizer](https://developer.apple.com/documentation/avfaudio/avspeechsynthesizer) helper with current Kokoro, using the existing English reference and [voices available on the device](https://developer.apple.com/documentation/avfaudio/avspeechsynthesisvoice/speechvoices()). Apple documentation Markdown was inspected for synthesis, buffer callbacks, stop/pause and voice enumeration. Compare cold/warm first generated buffer, synthesis time, cancellation, pronunciation/voice quality and total process/OS-service memory. Current Kokoro worker baseline is about465MiB peak RSS, excluding complete system memory. Any improvement would compare synthesis backends, not establish a Swift-language advantage; voices differ and the selected voice must not change silently.

Second, a small Swift [AVAudioEngine](https://developer.apple.com/documentation/avfaudio/avaudioengine) playback helper using the exact same saved Kokoro audio can isolate transport/playback from voice generation. Measure startup/scheduling, true audible latency only if separately observed, Stop/queue cleanup, copies and complete memory including an extra helper. Existing codec/pipe timings are small, so this is lower priority for raw speed than synthesis. Start with saved fixtures; no recording, new voice download or production switch is implied. Preserve browser/Intel paths and verify each target Mac; do not begin a broad Swift UI or inference rewrite without a measured bottleneck. No test implementation or TODO priority change authorised by this question alone.

Follow-up2026-12-19 supersedes the proposed order: owner prefers Kokoro and authorised only same-voice Swift playback tests, then chose to retain current playback and clean up. AVAudioEngine prototype tested on M5/macOS27.2.1 using existing49.425s Bella WAV, Swift6.4.2; [results and limitations](../benchmarks/checker-base-results.md#kokoro-playback-through-swift--2026-12-19). Local-file preparation improved21.6ms to6.2ms, but render observation42.2ms versus38.6ms is not physical audible latency. Base64 pipe34.3ms; helper adds27.7–31.0MiB charged footprint while Kokoro/browser remain. No total-memory gain established; retain browser playback, park Apple TTS. Source documents inspected include [AVAudioEngine](https://developer.apple.com/documentation/avfaudio/avaudioengine) and [buffer scheduling callbacks](https://developer.apple.com/documentation/avfaudio/avaudioplayernode/schedulebuffer(_:completioncallbacktype:completionhandler:)); generation checks handle completion callbacks caused by Stop. Exact native PCM and queue/cancellation checks pass; Chrome's tiny PCM scaling difference is quantified in the report. No live integration, new voice/model downloads, microphone capture,8GB or Intel qualification. Archive prototype in Git for future laptop tests; remove temporary binary and installer hooks. Revisit only for a measured playback bottleneck or a native UI that replaces existing processes.

[App Intents](https://developer.apple.com/documentation/appintents): useful for letting Siri/Shortcuts invoke Gemma actions. This would require native packaging and separate action integration. It is not part of SpeechAnalyzer and does not provide our room-participation logic. No integration performed.

### Not useful now: Siri as Gemma's web-search backend

Assessed 2026-12-18 at the owner's request: [SiriKit](https://developer.apple.com/documentation/sirikit), [Apple Intelligence and Siri AI](https://developer.apple.com/documentation/appintents/apple-intelligence-and-siri-ai), [custom actions and content](https://developer.apple.com/documentation/appintents/bringing-custom-actions-and-content-to-siri).

The documented integration direction lets Siri discover and call app-provided actions/content. No supported arbitrary query-to-Siri/results-with-citations API was found in the inspected public interfaces. Decision: cannot substitute Siri as our programmatic search backend based on those APIs; retain the working browser search path. A user-facing Siri handoff would be a different feature and would not reliably return research sources to Gemma. Revisit if Apple exposes a suitable query/results API. Do not equate opening Siri or scraping its UI with a verified search service integration.

### Apple integration and recording-cache follow-up — 2026-12-18

[Apple permission guidance](https://developer.apple.com/documentation/speech/asking-permission-to-use-speech-recognition) distinguishes legacy SFSpeechRecognizer permission from SpeechAnalyzer's on-device modules. Correction: the earlier legacy permission result was not proof that SpeechAnalyzer could not run. A signed helper now supports optional reviewed browser dictation; English transcription, silence, synthetic Dutch fallback and the real upload path were exercised. Dutch omitted “Gemma” from the synthetic sentence; room mode remains unqualified. See [measurements](../benchmarks/apple_speech-results.md) and [setup](APPLE_SPEECH.md).

[Model retention](https://developer.apple.com/documentation/speech/speechanalyzer/options/modelretention-swift.enum) assessed against the local SDK and 18 recordings per policy in each process pattern. Retention helped a reused-helper trial by roughly 10 ms but did not meaningfully improve the app's one-shot path (about 185 versus 184 ms). Decision: keep release-after-use by default, expose lingering caching as an opt-in recording experiment, and avoid arbitrary memory reservation. Helper RSS excludes Apple's model services; sampled service RSS is not total physical memory. A persistent helper remains a possible later optimisation, not an implemented service.

### Apple primary plus multilingual Whisper base — 2026-12-18

Owner evidence: another Mac project already transcribes several European languages successfully with Apple. This supports investigating Apple's speech framework, rather than importing that project's language requirements. Current scope is English only, Dutch future reference, Slovak a separate project. Apple is the primary browser transcriber on macOS 26+; hardware/locale dispatch selects SpeechTranscriber or DictationTranscriber. Older macOS and an explicit override retain Whisper small.

Rechecked [OpenAI's model table](https://github.com/openai/whisper#available-models-and-languages) and used the existing local multilingual `base` weights as an independent checker, as requested. The checker receives the recording and locale, not Apple's text as a recognition prompt. A one-shot worker peaked at about 803 MiB RSS and exits afterwards; the prior small-model process peaked around 1,766 MiB. This supports a lower-overhead design, but does not establish a total system saving including Apple services and the chat model.

The first transcript can start the conversation immediately. The later check reports word differences without a separate semantic-model call that would queue behind the active reply. Both versions and their disagreement steer Gemma, which can ask for clarification when meaning might differ. The alternate line in chat starts **🤬 Whisper heard:**. Automatic revisions use a conversation-only path and cannot repeat tool actions; a completed answer stays visible when a late check adds a follow-up. Neither recognition model is automatically authoritative.

Validation: the public sample returned Apple text in 300.79 ms and an agreeing base check after 2,088.50 ms; the largest child process peaked at 801.88 MiB RSS. Browser regression checks exercise immediate sending, active/late steering, marked alternatives, draft preservation metadata, manual Stop precedence and stale results. These are integration checks, not broad multilingual accuracy measurements. Continue with real microphone/name recognition and smaller-Mac footprint qualification rather than replacing the pipeline based on the single synthetic Dutch name omission.

### JetBrains Qwen4 / Junie Local — assessed 2026-12-18

[Article](https://blog.jetbrains.com/junie/2026/12/qwen4-35b-junie-local/), [Junie requirements](https://junie.jetbrains.com/docs/junie-local.html), [Qwen architecture](https://github.com/QwenLM/Qwen4).

Useful architectural reference; not a current deployment recommendation. The article describes expert caching, reduced duplication, SSD streaming, selective precision and speculative decoding, evaluated on coding workloads. Its headline NVIDIA memory/speed results are not Mac measurements. Borrow the evaluation discipline: compare task completion and latency alongside memory, rather than choosing a quantization from file size alone.

Junie's documented Mac package requires M4+ and at least 48 GB RAM, beyond our 8/24 GB profiles. Qwen's sparse activation reduces compute, not the need to account for all stored weights, embeddings, KV state and runtime overhead. No installation or local benchmark was performed.

Documentation caveat: the Junie setup page currently lists older Qwen3.6/Qwen3.8 models and a Windows llama.cpp backend, while the article describes Qwen4 and Strata. Treat the setup page as published package guidance, not confirmation of the article's exact release configuration. Verify the actual release and requirements before any trial.

### Splash — useful Mac runtime lead, model compatibility conditional

Sources inspected: [README](https://github.com/incoai/splash), [performance details](https://github.com/incoai/splash/blob/main/docs/performance.md), linked from Junie's documentation. Current main-branch documentation, not a pinned-code review.

Splash lists Apple Silicon support, speculative drafting, prefix reuse, memory/context controls and compatible HTTP APIs. Our existing local HTTP boundary makes a later adapter experiment plausible. The published model list does not list our Gemma 4 profiles, so it is not established as a drop-in replacement. Its Apache-2.0 repository licence is shown; weights and bundled components retain their own terms.

The standalone runtime's smaller-model tests include 24 GB configurations. Its Qwen4 Q4 claim is narrower: checked under a 24 GB budget on an M5 Max, without a measured native 24 GB throughput result. Do not equate that with our 24 GB Mac running chat, Apple speech, Whisper checking and Kokoro together. Interesting future candidate, not an 8 GB or Intel solution established here.

### Not useful now: copying the article's deployment or headline settings

[JetBrains Strata fork](https://github.com/JetBrains-Hardware/Strata): repository overview inspected; the article's optimized NVIDIA path is not a demonstrated Gemma-on-Metal speedup. Runtime portability claims are not a benchmark of our hardware or model.

Decline an immediate Qwen4/Junie migration for Gemma. Our local memory and short voice-turn workloads differ; the 500K-context target is not a present requirement. Keep existing MTP and context settings pending an equivalent task/quality comparison. Prior [KV-cache results](../benchmarks/kv_cache_quantization-results.md) already show why a smaller cache representation should not be assumed faster locally.

Next check, after the recording regression is fixed: inspect a compatible small Splash/model configuration, then compare cold/warm first token, generation, task correctness and whole-app memory against the current profile. Include the speech/checker load, disable parallel model loading and preserve the existing backend. No source code was borrowed for this assessment. The generic Junie marketing page, third-party summaries and feed mirrors were discovery leads only; decisions above use primary documentation.

### Python / C/C++ / Rust priority follow-up — 2026-12-18

Owner moved profiling/refactoring ahead of the recording regression and Splash investigation. Reused the existing [pinned whisper.cpp source](https://github.com/ggml-org/whisper.cpp/tree/c331e9ca30b539cb5104150cabd654b6d6cd011c), converter and CPU build with cached multilingual base weights; no upstream code copied into application files. The first matched short-speech trial supports a native checker candidate: median 379 ms / 245 MiB peak child RSS versus Python/PyTorch 1,479 ms / 802 MiB. All normalized speech outputs matched. Native digital-silence output was nonempty in 3/3 runs versus Python empty in 3/3; CLI JSON also lacks our required confidence fields. Do not substitute it yet.

Useful next step: a small adapter to the pinned C API's confidence accessors, followed by behaviour/failure qualification. Not useful now: a broad Rust rewrite of orchestration or an additional parallel model process without a measured hotspot. Rust was initially unavailable; the owner then installed Homebrew Rust/Cargo 1.100.1. A measured Rust exec boundary over the same C/C++ Whisper engine gave no improvement (383 versus 381 ms, both about 245 MiB peak child RSS); this is not a Rust inference-kernel benchmark. Python already uses compiled inference kernels. Detailed controls, limitations, refactoring and raw evidence: [living module comparison](../benchmarks/checker-base-results.md).

Follow-up: project-owned PCM arithmetic was compared directly in NumPy, C and Rust through the same FFI boundary. C and Rust were close; C won complete-WAV medians in the latest run and was selected. Both reduced isolated 60-second encoding peak RSS from roughly 61 to 50 MiB, with matching sample/WAV bytes. The shared helper is compiled locally by the installers, not during requests. No Rust installation dependency is added unless a later adopted module selects it. Plain-PDF and Excel-streaming fixtures support keeping the existing pypdf and streaming openpyxl paths; these do not establish full multilingual/layout/formula quality or whole-app physical memory. Existing documents are updated in place, with bold choices and latency/memory evidence in the report. Source register decision remains evidence-driven rather than a blanket native-language preference.

### Owner-provided ASR samples — useful, with evidence limits

Assessed 2026-12-18: [YouTube sample](https://www.youtube.com/watch?v=WkFM5k7GzEY), described by the owner as a British speaker. Consented live system-audio capture, 20.053 seconds, no microphone, not seek-aligned to the reported 18:57. Three-run median wall times: Apple en-US 509 ms, C++ Whisper base 736 ms, Python base 2,028 ms. Apple en-GB assets failed the exact-module readiness check, so en-US was tested explicitly. Useful for latency/component RSS and disagreement testing; unavailable captions/reference and unverified title mean it cannot establish transcription accuracy. [Raw results](../benchmarks/youtube-british-asr.json).

The owner's initial screenshot of a recitation of our [English script](../benchmarks/owner-english-reference.txt) is useful for failure cases: Apple 40% versus intended 30%, Whisper matching 30%, and both mistranscribing “shopping list.” Original temporary audio was not retained, so that screenshot is not an audio benchmark. After adding explicit one-shot retention, the owner's next clip was saved: 36.54 seconds, ending after the first three paragraphs (95 intended words). Three-run median wall times: Apple 556 ms, Python base 2,136 ms, C++ base 1,047 ms. Python/C++ text matched in every run; C++ process memory was substantially lower. Original, quieter and seeded-noise variants were tested without modifying the saved clip. See [raw baseline](../benchmarks/owner-english-asr.json), [robustness](../benchmarks/owner-english-robustness.json) and the [existing report](../benchmarks/checker-base-results.md).

Useful for repeatability, speed, component memory, currency mistakes and checker disagreement. Not sufficient for a verified accuracy winner: the owner reports possible stutters, and script edit distances cannot distinguish them from recognition errors. Direct independent hearing was unavailable: Video Understanding failed on both audio-only WebM and a blank-picture MP4 wrapper; this session also rejected audio input. Those routes were not useful for establishing a spoken reference. No agent-heard transcript, voice identity or accent determination is claimed. Saved test recordings now use manual Stop with a two-minute cap, preventing normal paragraph pauses from cutting off the test; ordinary dictation's pause endpoint remains.

Owner decision after these tests: **adopt the pinned whisper.cpp C++ confidence bridge as the default base checker**. The matched owner-voice outputs and quieter/noisy variants showed no Python recognition advantage in these cases, while C++ reduced measured checker latency and process memory. This is evidence for this backend choice, not a general claim about Python or accuracy on every language. Both installers now compile the checker locally by default. A fresh real Flask upload confirmed `whisper.cpp` checking without importing `torch` or `whisper`. Converted native weights are sufficient at runtime; Python checkpoint conversion happens during installation. Keep explicit Python override for comparisons, with no silent fallback. Apple remains primary; legacy Whisper-small primary fallback is a separate, unchanged assessment boundary. Multilingual, Intel and smaller-Mac qualification remains open.

### Local English control, diagnostics and Kokoro boundary — 2026-12-18

Legacy small follow-up2026-12-19: matched24-process/48-request CPU trial using existing cached small.pt and converted F16 weights plus pinned CLI. Native cold/two-request owner5.273s versus Python6.891s and Kokoro6.254s versus8.466s, with655–660MiB native child versus1,772–1,786MiB Python process peak. Different numeric execution/decoder boundaries remain explicit. Owner script distances5 native versus3 Python are not independently verified recognition errors; synthetic full-control distance1 each. Native CLI lacks wake confidence fields, while the base-only bridge rejects small weights; unfiltered native substitution would break existing wake handling. Retain Python small legacy browser/CLI pending a small-specific confidence adapter and qualification. Existing Python Flask cold/warm uploads and CLI recorded-input replay pass; Apple/base-checker defaults unchanged. [Evidence, compatibility decision and limits](../benchmarks/checker-base-results.md#legacy-whisper-small-assessment--2026-12-19). No download/build/runtime switch;8GB/Intel/whole-app and spoken-reference acceptance remain pending.

Follow-up2026-12-19: next authorised TODO qualification added six synthetic English name/negation/amount cases with current Bella/speed1.2 and the installed Apple/C++ engines. Thirty-six fresh recognizer runs preserve all selected names/negations/numbers; format-normalized full-script matches15/18 Apple and12/18 C++. Both sometimes emit Hey for synthesis-text Pay; independent pronunciation/hearing unavailable. Agreement cannot verify the intended instruction. Existing comparison asks for clarification on all six amount pairs; shared selected-token errors were not observed in this small control. Retain the current pipeline and normalization; real microphone, verified owner reference,8GB/Intel and complete physical-memory/energy checks remain pending. Local measured evidence only, not a new upstream claim or general ASR accuracy result. [Fixtures/results and limits](../benchmarks/checker-base-results.md#english-names-negation-and-amounts--2026-12-19). Median full-request205.76ms Apple/427.34ms C++; component RSS excludes Apple services and cannot establish whole-app savings. No additional downloads, playback or production switch.

The owner requested Kokoro reading the full English reference as a secondary control. Existing Bella generated a 49.425-second WAV. Three Apple/C++ runs each were stable: Apple differed only in neighbour/neighbor spelling; C++ also changed Would/Do and Slovak/slowvoc. The language name is English test vocabulary. Useful for repeatability and separating spontaneous stutters from script-based comparison, not for proving real-accent accuracy or independently adjudicating TTS pronunciation. [Synthesis](../benchmarks/kokoro-reference-synthesis.json), [ASR results](../benchmarks/kokoro-full-asr.json).

Read-only diagnostics now reuse existing profile/helper/worker paths without inference imports, worker starts or downloads. Three fresh CLI processes had median45.72ms wall and19.81MiB peak RSS; free/inactive OS pages remain separate counters rather than a promised model budget. Useful for setup triage, with explicit file-readiness limits. Exact Apple locale checks additionally revealed en-GB's preferred module missing despite broad installed-locale lists; the locally compiled helper now supports `status LOCALE ENGINE` without recording or preparation. [Diagnostic measurements](../benchmarks/diagnostics-results.json), [historical locale checks](../benchmarks/apple-locale-readiness.json).

Kokoro's native MLX/Metal path plus Python orchestration remains selected provisionally. Three worker trials measured median 269 ms readiness, 1,312 ms first synthesis and 252 ms second synthesis; worker peak 465 MiB excludes full GPU/physical footprint. C-backed standard-library codecs took 5.8 ms for a minute-sized WAV roundtrip. These baselines do not establish an orchestration bottleneck or a Rust/C++ speed winner. [Boundary results](../benchmarks/tts-boundary-results.json). Current acceptance is English-only; earlier foreign-language probes are historical, with Dutch solely future reference.

Follow-up 2026-12-19: **adopt bounded Python framing around the existing C codecs**. Real-pipe payloads matched; for the minute-sized response, median read/parse was 2.804 versus 3.055 ms and process peak 36.47 versus 42.19 MiB, with slightly higher traced allocation. Timeouts/cancellation now clean up readiness and synthesis workers and suppress stale completed audio. [Pipe comparison](../benchmarks/worker-ipc-results.json), [real worker validation](../benchmarks/tts-response-validation.json).

**Keep the native llama-server and interrupt cancelled HTTP body reads/shared-runtime waits.** A real urllib loopback fixture returned from cancellation in 31 ms with peer disconnect and no surviving watcher; the legacy control waited for its fixture timeout. This improves the client boundary without unloading shared model weights. [Transport comparison](../benchmarks/chat-transport-results.json). Nine socket/stream/lock tests and the full 271-test suite passed (one skip). Useful for responsiveness and avoiding cancelled model launches; not a measurement of actual native inference abort, headers/connect, model loading or whole-app physical memory. Existing Python orchestration is retained here; no unmeasured Rust/C++ port is labelled a winner.


### Local DOCX/image extraction strategies — useful, assessed2026-12-19

Python3.15.3/ElementTree and installed MuPDF kernels, existing local attachments implementation as baseline (Git65e3350). Adopt size-aware DOCX streaming above256KiB uncompressed XML: exact output hashes preserved, large12,000-paragraph peak135.94→67.83MiB at59.36→107.30ms. Small XML retains the original full parser. This is a deliberate memory/latency trade, not a language speedup; individual/nested paragraphs can still allocate. No new library or build. Direct image Pixmap shortcut is **not useful now**: transparency and144-DPI dimensions/pixels differ, large-image RSS increases despite similar latency. Retain the current MuPDF page renderer. [Evidence, selected dispatcher, fidelity/error checks and limits](../benchmarks/checker-base-results.md#docx-and-image-extraction--2026-12-19). Local fixture assessment only; no external upstream performance claim, user files, inference or downloads. Revisit image changes only with exact alpha/DPI/size qualification; smaller-Mac whole-app memory remains unmeasured.


### Local browser transport/search/filtering — useful, assessed2026-12-19

Baseline Git0bdedd2, actual repository bridge/HTMLParser/provider selectors and Chrome/Stagehand probe, no live provider/model calls. Adopt bounded18K static text retention: exact output, large traced3.03MB→64KB and process28.05→25.80MiB at effectively similar31ms parse. This fallback is used only without the browser environment. Correct Google over-escaped self/ad-domain matching and Qwant false suffix exclusions; fixed actual-source Node regressions preserve HTTPS/ad/result/origin policy. Retain the current Chrome lifecycle and DOM ad filter: startup413–1,440ms, RPC1.39ms and200/10,000-anchor filtering2.72/25.30ms. Driver/browser charged snapshots406/573MiB exclude unrelated/OS services and are not whole-app physical memory. Qwant's fixed2s wait is a separate readiness cost, not removed without provider qualification. [Evidence, regressions, raw snapshots and limits](../benchmarks/checker-base-results.md#browser-transport-search-and-filtering--2026-12-19). No inference, downloads, public navigation/writes or new library/build. Persistent browser and alternate-language transport are unmeasured alternatives; revisit only with cancellation/session/readiness evidence.


### Native Whisper-small confidence integration — adopted2026-12-20

Owner accepted the measured gains and authorised resolving the native CLI confidence gap. Reused the already-pinned whisper.cpp C API (c331e9ca30b539cb5104150cabd654b6d6cd011c) in a separate small-specific guarded helper; base checking remains separate. Emit native no-speech probability and text-token log probability, compute compression ratio, retain existing wake cutoffs and fail-closed missing-confidence behavior. Scores differ from Python's decoder average; local qualification, not mathematical equivalence or an upstream accuracy claim. Thirty fresh workers/60 requests preserve speech, reject silence/noise and activate a saved wake phrase in every repeat. Six short English name/negation/amount cases and real Flask/CLI recorded-input replay pass; wrong-model/invalid-PCM guards and the base checker's previous output pass. Native process imports no Torch/Whisper/MLX inference framework.

Select native small for legacy browser/CLI, retaining explicit cached Python override. Owner cold/two-request5.46s versus7.03s Python, full Kokoro6.35s versus8.67s; native helper650–659MiB plus23MiB supervisor versus Python1,766–1,813MiB high-water process RSS. Short already-warm Python remains about0.3s faster; native releases residency between calls. Owner wake-script distances5 native versus3 Python remain provisional due stutters; dictation5 each, synthetic full control1 each. [Measurements, provenance, setup and limitations](../benchmarks/checker-base-results.md#native-whisper-small-with-confidence--2026-12-20). Both installers compile locally/cache models sequentially; no request-time build/download or implicit fallback. Apple primary/Kokoro unchanged. Supersedes earlier retained-Python small decisions. Verified microphone/8GB/Intel/whole-app/energy qualification and hands-free UI remain pending.
