# Apple speech with a Whisper base checker

On macOS 26+, Gemma defaults to Apple SpeechAnalyzer for browser dictation and uses multilingual Whisper base as an independent background checker. The Flask app does not import Whisper or PyTorch; the checker uses a temporary subprocess. Older macOS keeps Whisper small as the primary transcriber. This is a file-transcription integration: microphone capture stays in the browser, and hands-free/room mode is not enabled by this change.

## Recording endpoint and review

Press Record, speak, then pause for about 1½ seconds. Manual Stop remains available. A browser energy monitor uses a small WebAudio buffer; it requires about 200 ms above its initial RMS threshold, ends after 15 seconds without detected speech, and caps a recording at two minutes. These trial values are not trained speech VAD. An unavailable/suspended audio monitor falls back to manual Stop while the independent two-minute cap remains. Capture starts before monitoring, so waiting for an AudioContext does not discard the beginning of a question.

Both the unsent composer and chat use **🤬 Whisper heard:** for an alternative. The composer names the choices Keep Apple text, Use Whisper text and Use my edited text. A coherent Apple reading is preferred over an implausible checker reading; plausible differences in meaning can prompt clarification. Empty/identical or failed checks do not restart a reply. Typed edits made while capture/transcription runs remain intact, with a choice to restore Apple's text. New Chat stops/discards a capture and ignores its pending permission/upload result.

Four Node harnesses exercise endpoint timing, cleanup, source labels, draft/Stop precedence and stale results. A separate `test_recording_chrome.py` probe runs real Chrome MediaRecorder/WebAudio on a synthetic generated stream with fake API responses, never a microphone or model; it passed auto-stop, track release and the unsent-label scenario. Actual microphone levels, WebKit/embedded-app permissions, noisy rooms and short words still need the consolidated human-test phase. No hands-free switch is restored by these checks.

## Build and prepare

Requires macOS 26 or newer and Command Line Tools with the macOS 26+ SDK. Build on each target Mac; Intel compatibility must be tested there. From the project root:

```bash
.venv-app/bin/python -m native_build --apple-speech
".native-runtime/Gemma Speech.app/Contents/MacOS/GemmaSpeech" status
".native-runtime/Gemma Speech.app/Contents/MacOS/GemmaSpeech" prepare en-US auto
.venv-app/bin/python -c 'import whisper; whisper.load_model("base")'
```

The build creates a locally signed helper bundle with privacy metadata under the Git-ignored `.native-runtime` directory. Ad-hoc signing is for local use, not notarised distribution. `status` only queries capabilities. `prepare` explicitly asks Apple to prepare the chosen language model and may download assets; normal transcription never requests a model installation. Models are managed by macOS and may be shared with other apps.

Full installers on macOS 26+ perform the helper/English/base setup. To start the default pipeline manually:

```bash
.venv-app/bin/python web_server.py
```

Stop the existing app/server first using its normal Quit or Ctrl-C action. Use **Record** as usual and review the returned transcript before sending it. Restarting avoids retaining a Whisper model previously loaded in that process. Finder launches also select Apple by default on macOS 26+. To use Whisper small as the primary transcriber explicitly, launch with `GEMMA_STT_BACKEND=whisper`. That primary fallback does not run the Apple/base comparison.

Current speech work and acceptance are **English only**, using `en-US` by default. Dutch is future reference: a later explicit Dutch setup would prepare `nl-NL` and set `GEMMA_APPLE_LOCALE=nl-NL`; it is not part of current automatic tests. Apple recognition uses an explicit locale rather than Whisper's language autodetection. `GEMMA_APPLE_SPEECH_ENGINE=auto` chooses SpeechTranscriber when hardware/locale support it, otherwise DictationTranscriber. It can also be set explicitly. Readiness is checked after module selection; a missing preferred model prompts preparation rather than silently switching engines.

## Diagnostics and limits

`GET /api/speech/status` reports the configured backend. In Apple mode it also queries supported/installed locale lists, which do not prove exact module readiness. Use `GET /api/speech/status?locale=en-GB&engine=auto`, or helper command `status en-GB auto`, to check the selected module's `installed` value without recording or downloading. The local test found en-US/transcriber installed and en-GB/transcriber missing despite broader locale listings. A failed analysis returns an actionable error without silently loading Whisper or substituting a different configuration.

Apple mode deliberately rejects automatic wake requests until real microphone, wake-phrase, noise and echo behaviour are qualified. It works only for explicit dictation. It does not expose Siri search or Siri's assistant engine.

Do not use the older `SFSpeechRecognizer.authorizationStatus()` as a gate for SpeechAnalyzer. Apple's documentation says that legacy authorisation process applies to SFSpeechRecognizer; SpeechAnalyzer modules process audio on-device. The helper does not request legacy recognition permission or microphone access. Browser microphone permission is still needed when the user presses Record.

Sandboxed developer tools may return empty language lists because they cannot contact macOS speech services. Test the helper from a normal local app/Terminal context before concluding a locale is unsupported. Do not change TCC settings or enable Siri to work around that result.

The Flask process, helper and Apple speech/ML services all contribute to memory use. Helper RSS alone excludes the model; selected-service RSS can double-count shared pages and is not total physical footprint. See [measurements](../benchmarks/apple_speech-results.md) for what was actually tested.

## Repeat measurements

```bash
.venv-app/bin/python -m benchmarks.apple_speech_benchmark \
  --audio .native-runtime/whisper.cpp/samples/jfk.wav \
  --observe-services --output /private/tmp/apple-speech.json
```

The benchmark uses existing assets only and never captures audio. The public sample exists only if the earlier whisper.cpp experiment was fetched. Use a consented local recording otherwise; reports omit transcripts. `--observe-services` adds a separate memory-observation pass so latency trials avoid its polling overhead.

## Recording cache setting

By default, the helper uses Apple's `whileInUse` model-retention policy: resources may be released when each analyzer is deallocated. To allow extra cache residency for repeated recordings, add `GEMMA_APPLE_RETENTION=lingering` to the launch command. Apple manages that cache; this is not a RAM quota or a reservation of all free memory.

The matched experiment found essentially identical one-shot helper wall times, about 185 ms with release-after-use versus 184 ms with lingering caching. A reused-helper experiment improved by about 10 ms, but the app does not keep a persistent native helper. The default therefore stays `while-in-use`; caching is an explicit opt-in rather than an assumed speed improvement. `process-lifetime` is exposed only by the native benchmark command, since that policy offers no useful persistence when the app's helper exits after one recording.

The recording setting is validated before decoding. It does not change Whisper, Kokoro, chat-model memory limits or the system's resource limits. SpeechAnalyzer itself manages memory needed for the active recording; there is no artificial low-memory cap in this adapter. Full-device footprint and smaller-Mac testing remain useful qualification work; Apple is now the primary browser backend by owner preference.

## Independent check and clarification

Apple's first pass appears in the composer immediately. The same recording is copied to a temporary file for one multilingual Whisper `base` check. Only one checker runs at a time; it uses cached local weights, never downloads models while recording, and exits after the check. Missing models or a busy/failed checker ask for manual review instead of claiming agreement.

Case and punctuation differences count as agreement. Changed amounts are flagged; other changed wording is reported without pretending the checker knows the intended meaning. The main Gemma conversation receives both transcripts and the disagreement as uncertain evidence. Gemma can ask for clarification when meaning could materially differ, while minor wording differences need no question. Neither transcript is automatically treated as correct, and agreement is not proof of accuracy.

Send can start Gemma on the Apple text while the check is pending. The **🤬 Whisper heard:** line shows only different words, separated by ellipses across unchanged passages. Omitted words are explicit (`[omitted: not]`); case/punctuation-only differences add no line. Composer, chat and restored history use the same formatter. Complete transcripts still reach Gemma and the source-choice buttons. Both versions can steer an active reply or add a late follow-up without removing the previous answer. Edited drafts and explicit Stop are preserved. Revisions use a conversation-only server path and cannot repeat tools or undo completed actions. New recordings/chats discard stale review results. Reload the app window to load the updated display assets.

The independent worker peaked at about 803 MiB RSS on the public speech sample, compared with about 1,766 MiB for the earlier small-model PyTorch process. It releases its process memory afterwards. Apple speech services and the Flask app still contribute to total memory, so this is not a measured whole-system saving. The test returned Apple text in 0.30 seconds and completed the check in 2.09 seconds; the initial reply does not wait for the checker. A disagreement can add latency by steering the response afterwards. There is no separate Gemma classification request competing with the reply already running.

Check results are available through the existing job API for five minutes after completion; expired results are pruned on subsequent job access. The temporary recording copy is deleted when the checker job finishes, including failure paths. There is no separate transcript log. Disagreement evidence and the marked alternative stay with the chat in browser history until that chat is cleared. `GEMMA_TRANSCRIPTION_CHECK=0` explicitly disables the independent check for a session; use that only when Apple-only review is intended.

## Native Whisper small for fallback and CLI

The legacy browser fallback (`GEMMA_STT_BACKEND=whisper`) and CLI now use the multilingual **small** model through a separate locally compiled C++ helper. Apple remains the browser default on macOS26+. The base background checker and Kokoro voice are unchanged. Each small request starts/exits its helper, releasing model residency; the Python app retains only a lightweight wrapper. Four CPU threads and greedy decoding are used. Native converted F16 weights and Python FP32 are different numeric executions of the same small checkpoint.

Both full installers cache/convert base and small weights and compile their separate guarded helpers on the target Mac. For an existing prepared checkout, build with `.venv-app/bin/python -m native_build --whisper-small`; `--prepare-whisper` additionally prepares pinned dependencies/converts the already-cached small checkpoint. No transcription request compiles or downloads anything. Missing/incompatible setup reports a reinstall error. `GEMMA_WHISPER_SMALL_BACKEND=python` explicitly restores the cached-checkpoint Python path; no automatic fallback loads PyTorch.

The small helper emits no-speech probability and average text-token log probability; the adapter computes compression ratio. Browser and CLI wake requests use the existing0.6/-1.0/2.4 confidence cutoffs, rejecting missing/invalid confidence. Native text-token log probability is not numerically identical to Python's average, so this is an empirically checked policy, not a proof of score equivalence. Reviewed dictation retains uncertain words for review. Saved speech/wake, silence/noise, six short English controls and real Flask/CLI replay pass; real microphone/room-mode/8GB/Intel acceptance remains pending. Hands-free UI is not restored by this change.

Small-mode status reports `engine=whisper.cpp-small`, `native_ready`, and `model_loaded=false` because model weights are not retained between requests. Transcription timing includes actual native load/decode/normalization stages. Restart the app to load the new implementation. [Measured tradeoffs and qualification](../benchmarks/checker-base-results.md#native-whisper-small-with-confidence--2026-12-20).

## Default C++ Whisper checker

The owner selected C++ after the matched real-recording tests. Both full voice installers now compile the C++ confidence checker on the destination Mac by default; `--with-native-whisper` is a compatibility flag. ARM voice installation includes Homebrew CMake; Intel already includes CMake. Installation converts cached multilingual base weights locally using pinned whisper.cpp. Python/OpenAI Whisper is used for installation-time weight preparation and retained comparison/legacy paths; production checking does not import it or PyTorch, and does not require `base.pt` once native weights are prepared. No recording request compiles code or downloads models.

After installation, launch normally:

```bash
.venv-app/bin/python web_server.py
```

Omitting `GEMMA_WHISPER_CHECK_BACKEND` now selects `cpp`. Remove any previously explicit `GEMMA_WHISPER_CHECK_BACKEND=python` setting to use C++; `python` remains an explicit comparison/rollback override. Missing native files report an actionable reinstall error instead of silently loading Python. The same one-worker limit, source-copy cleanup, evidence handling and job expiry apply. Restart a running app to load the new default.

On the owner's saved 36.54-second English clip, native/Python medians were 1,047/2,136 ms, with largest measured process peaks about 246/822 MiB. Their normalized text matched in all three trials, including quiet/noise probes, but script distances are provisional because of possible spoken stutters. A fresh real Flask upload confirmed `whisper.cpp` background checking without importing `torch` or `whisper`. These are component measurements, not whole-app physical memory. Digital-zero input skips native model loading; real room noise is a separate problem. Native confidence differs from Python's decoder score. See the [living benchmark report](../benchmarks/checker-base-results.md); multilingual/Intel/smaller-Mac qualification remains pending.
