# Gemma — a local assistant for your Macs

<img src="web/static/gemma-avatar.png" alt="Gemma avatar" width="120" align="left" hspace="16">

The aim is to have a useful assistant running on the computers we already own. Something you can talk to, give a document or spreadsheet, and ask to help with a bit of work. Without sending every question to a cloud service.

Gemma combines local models, speech and file tools in a browser window. The project is also an ongoing attempt to squeeze better answers and shorter waits out of limited memory. Sometimes a smaller model helps. Sometimes keeping a voice ready helps more. We measure the difference rather than assume it.

<br clear="all">

![Gemma chat showing a locally rendered diagram](docs/images/gemma-chat-screenshot.png)

## Three different Macs

We test on three machines, because a solution that works on the newer laptop can be a poor fit for the smaller one.

| Computer | Local model | What we've tested |
| --- | --- | --- |
| M1 Mac, 8 GB | Gemma 4 E2B | Local chat, image attachments, Kokoro speech and shared helper work. Memory is the main constraint. |
| Intel iMac, 32 GB | Gemma 4 E2B on CPU | Local chat, speech and shared helper work, with a locally compiled CPU runtime. |
| M5 Mac, 24 GB | Gemma 4 12B; Qwen4 worker selected | Chat, file tools, voice and guarded coding, context and image comparisons. Qwen application rollout is being qualified. |

These are tested setups, not a promise that every feature has passed every check on every Mac. The planned Large setup combines the Gemma 26B baseline with the same Qwen programmer family as Medium. It needs at least 32 GB of **unified** memory and is still awaiting a suitable Apple Silicon test machine. The Intel Mac's 32 GB doesn't establish that qualification.

If you can help test a larger Mac, the [Large test instructions](docs/LARGE_TEST.md) explain the separate setup, guarded comparison and results to send back. Start with the read-only hardware check. Large model and toolchain qualification remains open.

## Working together

Each Mac keeps its own model and documents. The helper tools can ask another registered Mac to search its documents or review an excerpt, using that computer's model. We've checked all six connection directions between the three machines.

For a larger coding job, open **Coding help** and choose a prepared worker. Small or Intel can ask the M5 while keeping their own Gemma model and files in place. The panel saves the job ID so you can reopen it, check progress or cancel. The returned code still needs review and host tests; the worker doesn't apply it.

Saved connections show whether a computer is reachable and whether its model is ready. A laptop can be asleep or away; it doesn't have to be permanently available. You can use one Mac on its own, then add the others when useful.

Connections use SSH. The web page stays local, with a browser password; remote browser access goes through an SSH tunnel. The [installation guide](docs/INSTALL.md) explains Remote Login, key setup and registering the computers. Full Disk Access is not needed. Private addresses, keys, passwords and machine settings stay out of GitHub.

## Getting more out of the hardware

We compare useful answers, waiting time, CPU work and memory. A faster wrong answer doesn't finish the job. We keep failed tests and rollbacks, and record which changes actually help each machine.

On the M5, conversation uses the Native runtime and file work can use LiteRT. We've now chosen **Qwen4-35B-A3B Q4** as the single programmer and longer-source worker for Medium and Large. It reached the same final correctness as Mistral on the harder coding checks, with shorter waits after local tests and repairs. Mistral was stronger on the first attempt; neither model gets to approve its own work.

We keep **Gemma's thinking off** for a quick front end. Qwen uses low thinking for the slower, more considered technical work in the back office. In the broader Gemma coding trial, bounded thinking doubled the median wait against Native without thinking, while still leaving most runs short of complete correctness. It helped some tasks, but that is not enough to slow down everyday conversation. Both models' coding proposals still need tests and repairs. [Trial results](benchmarks/checker-base-results.md#broader-gemma-coding-comparison--2-january-2027).

Qwen runs through **Splash**, with a C++ inference engine, Metal GPU kernels and a Python launcher/API server. The M5 tests pass with a 16K context and a 9 GiB Metal cap. That cap is not the whole process's memory use. Explicit proposal jobs support submission, status and cancellation through the browser, CLI or SSH helper. Each job restores the previous Gemma backend. Automatic chat routing and voice qualification remain open; everyday Gemma routing is unchanged. The Dory BF16 follow-up has been cancelled.

The [benchmark report](benchmarks/checker-base-results.md) keeps the timings, memory measurements and limitations. Results from one task or Mac don't automatically apply to another. Compiling Splash and its Metal kernels on the M5 gave essentially the same speed and memory as the packaged build, so we keep that package. Both passed all six coding checks. [Local build comparison](benchmarks/qwen-local-build-m5-summary.json).

The paired Qwen coding trial favours thinking for first-pass reliability: 9/10 correct first proposals versus 4/10 without it. After permitted repairs the scores are 9/10 versus 8/10. Median task time rises from 22.7 to 41.7 seconds, with similar measured worker memory and no new swap. Qwen proposal jobs now use thinking on at low effort. Each submitted job keeps its chosen mode, and older thinking-off receipts still work. Proposals still need host checks: a live trial needed one formatting repair before passing. [Comparison](benchmarks/checker-base-results.md#qwen-thinking-onoff-coding-comparison--1-january-2027), [rollout checks](benchmarks/programmer-thinking-adoption-summary.json).

![One performance graph: Gemma 12B in blue, Qwen in purple, historical Dory in orange and Intel E2B in green](docs/images/performance-history.svg)

The colours identify the models; each connected line keeps the same task and computer. The new long-source line compares Native, LiteRT and Qwen on the same correctly answered question. It is a model-level trial, not a deployed whole-app speedup. Separate tests aren't added together. Timings exclude switching, browser and voice delays. Small has no qualified pair yet. Intel's dashed green line estimates 32 generated tokens; its historical Dory timing stays unqualified because the clocks disagree. The dotted blue line shows MTP's longer first-token wait. [Values, conditions and sources](benchmarks/performance-history-table.md) and [the generator](docs/REFERENCE.md#updating-the-performance-history) stay with the graph.

## What you can use it for

Talk to Gemma or type a question. Attach a PDF, image, document or spreadsheet, search files in **Gemma Files**, or ask for a chart. Kokoro speaks the reply. Optional browsing reads pages in Chrome and shows the sources; FLUX makes images locally.

For spreadsheet changes, the tools preview the cells and save a new workbook, preserving the original. Code and bookkeeping proposals need independent checks. Gemma has no calendar or payment-account connection, and a model saying it changed something is not proof that it did.

The models have different jobs:

```mermaid
---
config:
  look: handDrawn
---
flowchart TD
    A["Gemma Local Assistant"] --> B["Gemma 4 · Conversation and image understanding"]
    B --> N["Native · All three Macs"]
    B --> L["LiteRT · M5 file work"]
    I["MTP draft · Proposes tokens for Native Gemma to check"] --> N
    A --> V["Apple speech / Whisper · Listening"]
    A --> K["Kokoro · Speaking"]
    A --> F["FLUX · Making images"]
    A -. "Explicit coding / longer-work jobs" .-> D["Qwen4 · M5 worker / Large qualification pending"]
    D --> T["Host tests and reconciliation"]
    T -. "Repair · Up to 3 proposals" .-> D
    T --> P["Accept only after validation passes"]
    A -. "Selected helper over SSH" .-> M["Another reachable Mac · Its own Gemma and documents"]
```

The guarded worker releases the normal model temporarily and restores it afterwards. Its answer is a proposal: it hasn't changed files or run tests. Small and Intel keep their fitting Native models; Qwen is not automatically downloaded onto them. Dory and Mistral are retired worker candidates. Their measurements remain in the benchmark history; current installations need only their selected models and speech components. [Job commands and setup](docs/REFERENCE.md#coding-and-longer-task-proposals) explain what is ready and what still needs qualification.

<a id="install"></a>
<a id="verification-on-the-8-gb-m1"></a>
<a id="native-llamacpp-rebuild-on-intel"></a>

## Installation

Start with the [manual installation and setup guide](docs/INSTALL.md). It covers Apple Silicon and Intel, model sizes, browser sign-in, SSH and adding other Macs. An 8 GB Mac should start with the Small profile; the default Medium profile is intended for a 24 GB Mac.

Already installed? [Start or switch profiles](docs/INSTALL.md#start-or-switch-profiles), [set the browser password](docs/INSTALL.md#how-do-i-sign-in-to-the-browser-interface), or [open another Mac through a tunnel](docs/INSTALL.md#how-do-i-open-another-macs-gemma-page).

The microphone stays off until you press **Record**. Current voice testing is English only. Chats, uploads, work files, model weights and private settings remain outside Git. Browsing and model downloads use the network when selected.

## Making it yours

Three optional private Markdown files let you give Gemma some context. For example:

| File | Something you could write |
| --- | --- |
| `about-me.md` | “Use metric units and explain unfamiliar terms.” |
| `anti-ai-writing-style.md` | “Use plain English. Don't invent personal experiences.” |
| `my-company.md` | “Our current priority is finishing the two projects listed below.” |

These are instructions for a request, not training or tool permissions. The feature starts disabled; each file stays under 1,000 characters. [Setup and examples](docs/REFERENCE.md#can-gemma-use-my-preferences) show where to put them and how to enable them. Keep credentials and sensitive details out.

## Further reading

- [Detailed controls, file work and developer tests](docs/REFERENCE.md).
- [Speech setup and transcription checking](docs/APPLE_SPEECH.md).
- [Measured comparisons](benchmarks/checker-base-results.md) and [source assessments](docs/SOURCE_ASSESSMENTS.md).
- [Development checkpoint](AGENT_CHECKPOINT.md), [FLUX notes](flux/README.md) and [browser agent](browser_agent/README.md).

This project brings together existing tools and models, including Gemma, llama.cpp, Whisper, Kokoro, MFLUX, Stagehand and the MCP SDK. [Credits and upstream links](docs/REFERENCE.md#upstream-projects-and-model-sources) identify their sources. Their licences and terms remain their own.

## Licence

Original code and documentation © 2026 Robbert Michel. Licensed under the [MIT License](LICENSE). [Third-party notices](THIRD_PARTY_NOTICES.md) identify the components used, their upstream projects and the parts they supply. Apache components share one [Apache 2.0 licence file](licenses/Apache-2.0.txt); model weights and other third-party material retain their own terms.

This is a personal project. It is not affiliated with or supported by my employer.

The project is provided as is, without warranty. Test it in a safe environment before relying on it.

If you use it, I’d love a comment saying where you’re from—perhaps with a link to a nice photo of your pet, town or region. Think of it as modern postcardware 😊 This is an invitation, not a condition of use.

Feedback and suggestions are appreciated.
