# Model architecture

Native (llama.cpp) remains the portable installation default and rollback backend. The optional M5/24 GiB experiment can select the pinned 12B LiteRT GPU bundle through private `gemma.ini`; it uses speculative decoding and local-attention ring buffers, with one bundle for text and images. Small and Intel retain their own Native models. App-owned tools, speech recognition and Kokoro are shared across the backend choice. See the [backend selection and rollback instructions](docs/INSTALL.md#can-i-use-litert-instead) and [measured limits](benchmarks/checker-base-results.md); a local trial is not general release qualification.

Gemma runs on my Mac. I use Gemma 4 for chat and image understanding, Apple speech with a Whisper base second pass for browser recordings on macOS 26+, Kokoro to speak the reply, and FLUX to make new images. Dory 2.0 now handles explicit coding and longer-task proposals on the prepared Macs, with tests and repairs before acceptance. Each model has its own job.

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
    B --> I["LiteRT · M5 file / bookkeeping work"]
    G["Native MTP draft · Medium and full text chat"] --> H
    A -. "Explicit guarded job" .-> J["Dory 2.0 · guarded coding and longer tasks"]
    J --> K["Host tests and reconciliation"]
    K -. "Repair · up to 3 proposals" .-> J
    K --> L["Accept only after validation passes"]
```

## Which Gemma model to run

| Profile | Model | Context |
| --- | --- | --- |
| `small` | Gemma 4 E2B Q4_K_M | 8,192 tokens |
| `medium` | Gemma 4 12B QAT Q4_0 | 16,384 tokens |
| `full` | Gemma 4 26B A4B UD Q4_K_M | 16,384 tokens |

Start with `small` on an 8 GB Mac. The installer defaults to `medium`, intended for a 24 GB Mac. Use `full` with at least 32 GB of unified memory if you want to run speech and keep other apps open. The selected profile supplies the model and the vision projector.

## The "intern"

I call the **MTP (Multi-Token Prediction) draft model** the "intern". When Gemma writes a reply, the "intern" proposes a short run of tokens. The main Gemma 4 model checks the proposals and accepts the ones that fit. If a proposal fails the check, Gemma continues from the last accepted token. This can speed up text generation by letting Gemma check several proposed tokens together.

| Profile | "Intern" model file |
| --- | --- |
| `medium` | `mtp-qat-q4_0.gguf` |
| `full` | `mtp-gemma-4-26B-A4B-it.gguf` |

The small profile runs without a draft model. Image requests use the vision projector and skip draft generation.

## What happens when I ask Gemma something

**Dory jobs are explicit, not browser auto-routing.** The current command is `dory_work.py --prompt-file <task-file>`. It uses Dory 2.0, four loops, thinking off and a 4K context, runs one guarded worker, then restores the previous model state. Code and bookkeeping remain unverified until host checks pass; arithmetic needs independent checking. This path is separate from the M5 browser's Native conversation/LiteRT work split. Small and Intel retain their everyday E2B models; completed Dory 2 resource trials permit explicit guarded proposals, with exact-text and arithmetic failures retained. [Results and limits](benchmarks/checker-base-results.md#dory-20-versus-10-on-m5--2026-12-27), [usage](docs/REFERENCE.md#coding-and-longer-task-proposals).

- **Chat.** The app sends the conversation to Gemma 4 through local llama.cpp. If I attach an image, Gemma uses the vision projector to read it.
- **Voice.** Apple speech transcribes a browser recording on macOS 26+. A temporary multilingual Whisper base worker checks it. Gemma can start responding to the Apple text while the check runs. Different wording is marked in chat with 🤬 and both versions steer the conversation; Gemma can ask for clarification when meaning could differ. Automatic follow-ups do not rerun tools. The checker exits to release its memory. Older macOS, the CLI and an explicit fallback retain Whisper small. Gemma answers with the available speech evidence, then Kokoro 82M reads the reply aloud when enabled.
- **Images.** Gemma writes the prompt, then gives the memory back before FLUX.2 Klein 4B renders the image. Gemma Vision can then look for visible anatomy and lettering issues.
- **Charts and diagrams.** Gemma prepares the labels, values, and connections. The chat draws them locally. Flowcharts and Venn diagrams have a hand-drawn look. A chart uses the values supplied in the conversation or attachment.
- **Web.** With browsing enabled, Gemma can check public sources and put up to three links below the answer. Chrome reads pages in the background. Gemma answers locally and leaves the links out of the spoken reply.

Ask **“Show me a diagram of the models used by Gemma”** to see the architecture in chat. For installation and switching profiles, see the [README](README.md#install).
