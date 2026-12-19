# Voice transcription baseline — 2026-12-18

Mac: arm64, macOS 27.2.1 build 26B131; Python 3.15.3; openai-whisper 20250625. These are exploratory process measurements, not end-to-end voice benchmarks or an 8 GB Mac qualification.

## CPU speech comparison

Input: whisper.cpp's bundled 11-second `samples/jfk.wav`. Three transcriptions per process, same multilingual small model: cached `small.pt` converted by upstream `models/convert-pt-to-ggml.py` using installed Whisper assets. No model download. Four CPU threads, language autodetection, temperature zero, wake vocabulary prompt, no temperature fallback; native CLI greedy decoding with beam/best-of 1. Python uses `condition_on_previous_text=False`. Native weights use the converter's default F16 representation; PyTorch runs FP32. This compares implementations/configurations, not programming language alone.

Native source: [whisper.cpp](https://github.com/ggml-org/whisper.cpp/tree/c331e9ca30b539cb5104150cabd654b6d6cd011c), built locally under `.native-runtime/whisper.cpp` with CMake Release, `GGML_NATIVE=ON`, `GGML_METAL=OFF`, tests disabled, two build jobs. No changes were made to the app's chosen backend. The upstream MIT source and notices remain in that checkout.

| Metric | Python / PyTorch | whisper.cpp CPU |
| --- | ---: | ---: |
| Peak process RSS | 1,766.06 MiB | 655.12 MiB |
| Model load | 669.32 ms | 104.38 ms |
| Transcription | 1,214.94 / 1,166.61 / 1,112.45 ms | Aggregate total 4,052.21 ms for three files, including load |
| Additional startup | Imports 852.43 ms | CLI wall time including startup: 4.067 s |

Native peak RSS was about 63% lower in this trial. It did not demonstrate faster transcription: its aggregate processing excluding reported load averages roughly 1.32 s/file, versus Python's 1.17 s median transcription. These timings have different instrumentation boundaries and are not a rigorous latency ranking. Native output was intelligible and consistent across repeats; no reference-based WER or equivalent confidence filtering was evaluated. Metal, Intel, Dutch, room noise, smaller machines and steady-state footprint remain untested. Python import-time allocation may contribute to its high-water RSS; this does not establish a sustained 1.77 GiB resident cost.

The initial synthetic-silence Python run used default PyTorch thread settings (not the matched four-thread comparison): three seconds of zero audio returned nonempty raw text in 3/3 runs, while the new confidence filter returned empty text in 3/3. Transcription took 949.67 / 777.53 / 772.11 ms and peak RSS was 1,758.98 MiB. This is a useful hallucination regression, not evidence about real microphone accuracy.

## Repeat and inspect

Run `python -m benchmarks.voice_transcription --help` and `python -m benchmarks.native_speech_benchmark --help` with `.venv-app/bin/python` from the repository root. Both require existing local models/binaries and never install or download them. Reports omit transcripts. Native RSS is the child process high-water mark; Python RSS includes its interpreter and imports. Neither counts the browser, model server, speech worker or OS services.

Browser hooks retain at most 30 numeric timing samples in tab memory. Inspect `GemmaVoiceMetrics.snapshot()` and clear with `GemmaVoiceMetrics.clear()`. Chat timestamps are relative to send: first token, first received audio, playback scheduling, server completion and stop calls. Playback scheduling is not measured audible output, and stop-call timing is not verified acoustic silence. Dictation records capture and total time; `/api/transcribe` also returns queue/preparation, model-load and transcription durations. Playback can be scheduled after request completion, so inspect after playback starts.

## Apple capability probe

`benchmarks/apple_speech_probe.swift` compiled with Swift 6.4.2 / local macOS SDK. The initial sandboxed run reported hardware availability, legacy recogniser authorisation status 1 (denied) and empty locale arrays. No microphone capture or installation occurred in that probe. Follow-up established that the legacy permission status does not gate SpeechAnalyzer: a signed helper successfully transcribed files outside the developer sandbox after explicit asset preparation. See the [Apple integration and memory results](apple_speech-results.md); whole-system physical footprint remains unverified.
