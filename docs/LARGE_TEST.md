# Testing a larger Mac

We have tested an 8 GB MacBook Air, a 24 GB M5 and an Intel iMac. We still need someone with a larger Apple Silicon Mac to try the Large setup. This package compares Gemma for conversation and Qwen for programming, with each model running on its own. It keeps the failed answers too.

You need an Apple Silicon Mac with at least 32 GB memory, Python 3.13 or newer, Git, CMake, and full Xcode with the Metal toolchain installed and its licence accepted. Qwen's current Splash runtime also needs an M3 or newer GPU and macOS 26.4 or newer. An M1 or M2 can test the Native Gemma baseline; Qwen is recorded as unsupported there.

Use a fresh copy of the source package or a separate checkout. Don't run setup in your working Gemma installation. Quit other model applications before the trial. Keep your normal browser and voice configuration in their existing installation.

Open Terminal in that source folder. After the hardware check, this single command prepares the isolated installation and starts the trial:

```bash
python3.13 -m large_trial --setup-run --output .native-runtime/large-results-1
```

It downloads and builds before testing. The separate steps below let you prepare first and run the test later.

First, check the machine. This command downloads nothing, builds nothing and loads no models:

```bash
python3.13 -m large_trial --preflight
```

To prepare the test, run:

```bash
python3.13 -m large_trial --setup
```

Setup builds the Native and supported Splash engines locally and downloads the pinned Gemma 26B and Qwen weights. Allow plenty of time and disk space: model files, a second copy for repacking, the build tools and caches all take space. Setup checks the actual free disk before the model downloads. It does not update Homebrew or MacPorts, ask for a browser password, enable SSH, register peers or change a working installation. Keep the resulting `gemma.ini` private.

Then start the trial manually:

```bash
.venv-large-test/bin/python -m large_trial --run --output .native-runtime/large-results-1
```

Allow up to ten minutes per coding task, with two repetitions of three tasks per supported model, plus loading and Stop/recovery checks. That gives a maximum coding budget of two hours when both models are supported. Each task allows up to three proposals, using only public failures for repairs. Held-out scoring happens after all answers have been generated. No model code is applied to the project.

The trial measures answer correctness, loading, elapsed time, process memory, remaining host memory and new swap. The 256 MiB swap-growth guard remains active. Native also checks Stop, recovery and switching between text and vision; Qwen checks active cancellation and recovery. No microphone recording, physical voice judgement or energy measurement is included. This is a coding and runtime trial, not permission to enable an unqualified Large default.

When it finishes, open `results.zip` in the output folder and review `summary.json`. Send that ZIP to Robbert yourself. It contains only the validated summary and a short explanation. Raw answers, server logs, private settings and paths stay on your Mac; nothing is uploaded automatically. A completed trial can still contain failed answers or an unsupported model. Those results are useful too.

If setup or the trial fails, keep the output folder and report which step stopped. Do not send the raw logs without checking them for private details. The current three-Mac results do not qualify this hardware; the purpose of this package is to establish that separately.
