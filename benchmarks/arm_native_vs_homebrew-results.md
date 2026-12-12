# Apple Silicon native llama.cpp comparison

On 12 December 2026, an Apple M5 Mac ran Homebrew llama.cpp 1.1.1 and a local native build of the same upstream revision, `1579b0254`. The native build used CMake Release mode with `GGML_NATIVE=ON`, `GGML_ACCELERATE=ON`, and `GGML_METAL=ON`. Its source and binaries are in the Git-ignored `.native-runtime/llama.cpp/` directory.

Both binaries ran `llama-bench` on `models/12b/gemma-4-12b-it-Q5_K_M.gguf` with 128 prompt tokens, 32 generated tokens, three repetitions per test, 99 GPU layers, Flash Attention on, and Q8 key/value cache. Tests ran sequentially in Homebrew, native, Homebrew, native order. Values are the average tokens/s reported by each run.

| Build and run | Prompt tokens/s | Generation tokens/s |
| --- | ---: | ---: |
| Homebrew 1 | 204.45 | 4.67 |
| Native 1 | 193.29 | 4.54 |
| Homebrew 2 | 188.00 | 4.46 |
| Native 2 | 199.98 | 4.43 |

The ranges overlap. The native build did not show a reliable performance advantage on this Metal workload, so the ARM app and installer still use Homebrew's `llama-server`. This short synthetic benchmark does not measure MTP drafting, full chat latency, or other model profiles.

To repeat a native run, use this command. Replace the executable path with `/opt/homebrew/bin/llama-bench` for the Homebrew run:

```bash
.native-runtime/llama.cpp/build-native/bin/llama-bench -m models/12b/gemma-4-12b-it-Q5_K_M.gguf -p 128 -n 32 -r 3 -ngl 99 -fa on -ctk q8_0 -ctv q8_0 -o json
```

Checkpoint: The approved scope was to try the Intel native-build approach on ARM and compare it with the current runtime. The only tracked edit is this result file. CMake was installed locally, and the pinned source plus Release binaries were built under `.native-runtime/`; no installer, app launcher, or running service was changed. Checks completed: both benchmark passes, native `llama-server --version`, MTP option availability, and Git ignore status. No follow-up is required for the current result; a future decision to switch runtimes should use an app-level comparison on the chosen model profile.
