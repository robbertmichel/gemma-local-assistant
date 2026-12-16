# KV cache test guide

Source article: [My GPU fits twice the context for my local LLM after one llama.cpp change](https://www.xda-developers.com/my-gpu-fits-twice-the-context-for-my-local-llm-after-one-llamacpp-change/).

Use this guide on each Mac with a local `llama-bench` build and an installed project model. Run from the project root. Close memory-heavy apps first, and run cache variants sequentially. This benchmark does not change the app configuration or start its server.

## Record the machine and runtime

```bash
uname -m
sysctl -n hw.memsize
llama-bench --version
```

Record the Mac model, memory size, llama.cpp build, model profile, and whether other apps were open. The model path and all benchmark options must match when comparing cache types on one machine.

## Choose the model

For `small` (Gemma 4 E2B Q4_K_M), use:

```bash
MODEL=models/e2b/gemma-4-E2B-it-Q4_K_M.gguf
```

For `medium` (Gemma 4 12B Q5_K_M), use:

```bash
MODEL=models/12b/gemma-4-12b-it-Q5_K_M.gguf
```

Check that the chosen file exists with `ls -lh "$MODEL"`. The small app currently uses Q8/Q8; the medium app defaults to F16/F16. The full model uses MTP drafting and has a larger memory footprint, so its app behavior needs a separate test.

## Run the short comparison

Run all three commands. Each reports prompt and generation tokens per second over three repetitions. `-fa on` is required for a quantized value cache.

```bash
llama-bench -m "$MODEL" -p 128 -n 32 -r 3 -ngl 99 -fa on -ctk f16 -ctv f16
llama-bench -m "$MODEL" -p 128 -n 32 -r 3 -ngl 99 -fa on -ctk q8_0 -ctv q8_0
llama-bench -m "$MODEL" -p 128 -n 32 -r 3 -ngl 99 -fa on -ctk q8_0 -ctv q4_0
```

On an Intel Mac, use `-ngl 0` in every command. Keep the same value throughout the comparison. If a command fails, record its error and stop that variant; do not treat a failed run as a speed measurement.

## Check long context if the short run succeeds

The article concerns context capacity, so the short test alone cannot establish its benefit. These commands benchmark a 512-token prompt and 32-token generation at an existing depth of 8,192 tokens (`pp512 @ d8192` and `tg32 @ d8192`). The reported prompt rate is not the throughput of filling the initial 8K context. They may take several minutes. Use the same `-ngl` setting as above.

```bash
llama-bench -m "$MODEL" -d 8192 -n 32 -r 2 -ngl 99 -fa on -ctk q8_0 -ctv q8_0
llama-bench -m "$MODEL" -d 8192 -n 32 -r 2 -ngl 99 -fa on -ctk q8_0 -ctv q4_0
```

For the small profile, 8,192 tokens is its configured app context limit; the benchmark's depth plus additional prompt/generation tokens exceeds that limit, so this is not an exact app-limit validation. For medium, 8K is half of the configured 16,384 tokens. If both 8K runs work and more context matters on that computer, repeat at `-d 16384` for medium, with the same caveat. Record elapsed time and any memory pressure or swap use. On macOS, prefix a command with `/usr/bin/time -l` to record elapsed time and maximum resident set size, and check `sysctl vm.swapusage` and `memory_pressure -Q` before and during the run. Resident memory is not a direct measurement of KV-cache allocation, and throughput does not establish answer quality.

## Results to fill in

| Machine / RAM | Profile | Cache K/V | 128-token prompt tok/s | 32-token generation tok/s | 512-token prompt at 8K depth tok/s | Generation at 8K depth tok/s | Errors / memory pressure |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| | | F16/F16 | | | — | — | |
| | | Q8/Q8 | | | | | |
| | | Q8/Q4 | | | | | |

Compare Q8/Q4 with the app's current setting for that profile. A smaller cache is useful only if it resolves a real memory or context limit without an unacceptable speed or answer-quality cost. See [the recorded trials and advice](kv_cache_quantization-results.md) for local baselines; compare *within* each machine because different builds and hardware affect absolute speeds.
