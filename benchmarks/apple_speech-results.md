# Apple speech integration and memory trial — 2026-12-18

Environment: arm64 Mac, macOS 27.2.1, Swift 6.4.2, local SDK 27.2. Built with optimisation and a macOS 26 deployment target. These tests use files, not a live microphone. Native helper sources are in `voice/apple_speech`; build/setup instructions are in [the guide](../docs/APPLE_SPEECH.md).

## Working transcription

The signed helper correctly enumerated models outside the developer sandbox. English was available through SpeechTranscriber; Dutch through DictationTranscriber. Explicit `prepare` calls resolved English assets and prepared Dutch assets. A sandboxed probe had returned empty locale lists. Its legacy SFSpeechRecognizer permission status was unrelated to SpeechAnalyzer readiness and must not be used as an authorisation gate.

| Test | Result |
| --- | --- |
| Public 11-second whisper.cpp JFK recording, three fresh helper processes | 242.11 / 187.39 / 184.63 ms wall time; expected words in 3/3 after case/punctuation normalisation |
| Three seconds of synthetic silence, three trials | Empty transcript in 3/3; 131.62 / 97.83 / 97.61 ms wall time |
| Synthetic Dutch sentence, installed Xander voice, about 3.18 seconds | Dictation fallback worked; 494.26 / 149.47 / 166.17 ms; missed the word “Gemma” in 3/3 |
| Real Flask upload, FFmpeg conversion and native helper | HTTP 200; about 419 ms request wall time, including 172 ms conversion and 217 ms helper time |
| Flask upload imports | Neither Whisper nor PyTorch imported; Flask test process peak RSS 118.72 MiB |

Dutch reference: “Hallo Gemma. Morgen gaan we met de trein naar Amsterdam.” The recogniser returned the remaining words but omitted the name. This is a pipeline check with synthetic speech, not a human Dutch accuracy benchmark. English exact matching on one public sample is also not a general accuracy claim.

## More memory for recording: measured caching policies

Apple exposes model retention, not a user-selected RAM allocation. Compared `whileInUse` (release on analyzer deallocation), `lingering` (cache for compatible subsequent sessions), and `processLifetime` (keep until helper exit). Each policy had 18 transcriptions across three policy orders, using the same English sample and matching words in all trials. OS caches were already warm; no cold-cache claim is made.

| Policy | Six sessions in one helper: median internal total | Fresh helper per recording: median wall time |
| --- | ---: | ---: |
| Release after use | 128.27 ms | 184.94 ms |
| Lingering cache | 118.09 ms | 184.36 ms |
| Process lifetime cache | 118.70 ms | 185.36 ms |

Caching helped the reused-helper experiment by roughly 8%, about 10 ms. It did not establish a useful speed gain for the app's one-shot recording path. Keep release-after-use by default. `GEMMA_APPLE_RETENTION=lingering` permits an opt-in trial; no arbitrary RAM reservation or cache enlargement is added. A persistent helper could be investigated later, but these results alone do not justify adding its lifecycle complexity.

## Memory observations and limits

English helper high-water RSS was about 17.4–17.5 MiB. A separate service-sampling pass observed an active `localspeechrecognition` process reaching about 64 MiB RSS. In the repeated-session retention passes its observed peaks were 64.84 / 66.17 / 68.92 MiB for release / lingering / lifetime. In the one-shot passes they were 62.92 / 62.12 / 63.34 MiB. There were no observer errors in the one-shot report.

These are selected-process RSS observations, not the total physical cost of the Apple models. Shared/mapped/accelerator memory and other services can be missed or counted repeatedly; snapshots can miss short peaks. No confirmed whole-system memory saving, 8 GB Mac qualification, Intel test or live microphone latency measurement is claimed. Earlier [Whisper results](voice_transcription-results.md) used different backends and measurement boundaries.

Repeat with `benchmarks.apple_speech_benchmark` and `benchmarks.apple_retention_benchmark`; both provide `--help`. The latter accepts `--one-shot` to match the app and `--observe-services` for a separate memory pass. No benchmark captures audio or installs models. All policy tests use `.userInitiated` priority. Those initial measurements preceded the later Apple-primary/base-checker decision described below.

Numeric trial records and per-process RSS ranges are preserved in [the measurement data](apple_speech-measurements.json). Repeated service snapshots are aggregated by PID/name to avoid storing hundreds of duplicate rows. The later upload check with the explicit lingering option also returned HTTP 200 without Whisper/PyTorch imports: 54.67 ms conversion, 206.08 ms helper and 260.76 ms combined adapter time. Conversion/startup variance means these isolated upload runs do not establish a cache speedup; use the ordered retention comparison above.

## Apple primary plus a background Whisper base check

The owner subsequently selected Apple as the macOS 26+ default and multilingual Whisper base as an independent checker. The earlier Apple-only measurements exclude that second pass. In a real Flask upload using the new default, Apple text was ready after 300.79 ms; the background base check agreed and finished after 2,088.50 ms total. Worker-internal time was 1,411.92 ms, and the largest child process peaked at 801.88 MiB RSS. A standalone base trial measured 1,621.47 ms wall time and 802.92 MiB peak RSS. The parent Flask process did not import Whisper or PyTorch.

The checker process exits after each recording. This reduces retained model overhead between checks; it does not prove a specific whole-system memory saving. The old small-model high-water RSS is not its steady-state resident size. Starting Gemma before checking finishes can overlap chat-model and checker memory. Do not add peaks from different stages or treat the approximately 803 MiB checker figure as total app memory.

Sending Apple text now starts the reply without waiting. Different wording is marked in the original chat line with **🤬 Whisper heard:** and supplied to Gemma as uncertain context. There is no separate Gemma classification call behind the active generation. Automatic revisions use a conversation-only path to prevent duplicate tool execution; a late result adds a follow-up while preserving the completed reply. Numeric differences are flagged, and Gemma can ask which meaning was intended. This conversational behaviour is regression-tested with controlled transcripts; live microphone, broader language accuracy and total physical memory still need qualification.
