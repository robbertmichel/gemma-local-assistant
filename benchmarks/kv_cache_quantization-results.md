# KV cache quantization results

## Apple M5 medium-model trial — 16 December 2026

On 16 December 2026, the 24 GB Apple M5 Mac ran Homebrew llama.cpp build 12977 (`1579b0254`) with the installed Gemma 4 12B Q5_K_M model, 99 GPU layers, Flash Attention, 128 prompt tokens, 32 generated tokens, and three repetitions. `llama-bench` reported these average rates:

| Key / value cache | Prompt tokens/s | Generation tokens/s |
| --- | ---: | ---: |
| F16 / F16 (medium app default) | 356.0 | 13.82 |
| Q8_0 / Q8_0 (small app setting) | 354.1 | 13.51 |
| Q8_0 / Q4_0 (article setting) | 235.6 | 11.97 |

Q8/Q4 started successfully on Metal, but was 33% slower on prompt processing and 11% slower on generation than Q8/Q8 in this short run. Against the medium app's F16 default, it was 34% and 13% slower, respectively. These rates are synthetic and do not test MTP drafting, answer quality, or end-to-end app latency.

An 8,192-token filled-context run with Q8/Q8 completed at 293.6 prompt tokens/s and 11.25 generation tokens/s (two repetitions). The corresponding Q8/Q4 run had not produced a result after more than two minutes and was interrupted. Thus this trial does not establish a long-context speed or memory benefit. The small E2B model is not installed locally, so its runtime was not measured. No app settings were changed.

## Intel iMac small-model results — 16 December 2026

Machine: iMac19,1, Intel x86_64, 32 GiB RAM. Runtime: `/opt/local/bin/llama-bench`, version 1.1.1, build 12977, commit `1579b02`, AppleClang 17.0.0.17000013. Model: `models/e2b/gemma-4-E2B-it-Q4_K_M.gguf` (2.88 GiB; active `small` profile). All variants used `-ngl 0`, six default threads, and `-fa on`. The runtime initialized the AMD Radeon Pro 580X Metal backend, but model layers were not GPU-offloaded. Other apps were not closed or inventoried.

Short tests used `-p 128 -n 32 -r 3`; long tests used `-d 8192 -n 32 -r 2`. All completed successfully.

| Cache K/V | Short prompt tok/s | Short generation tok/s | Prompt at 8K depth tok/s | Generation at 8K depth tok/s | Long-run elapsed | Long-run max RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F16/F16 | 140.30 ± 26.77 | 7.65 ± 0.21 | — | — | — | — |
| Q8/Q8 | 154.22 ± 1.75 | 7.36 ± 0.06 | 72.14 ± 0.84 | 6.03 ± 0.00 | 106.88 s | 3,555,401,728 bytes (3.31 GiB) |
| Q8/Q4 | 136.13 ± 9.76 | 7.10 ± 0.60 | 68.37 ± 0.64 | 5.92 ± 0.04 | 110.23 s | 3,548,934,144 bytes (3.31 GiB) |

The first Q8/Q8 short run overlapped with a runtime-help invocation that unexpectedly compiled Metal kernels. Its 133.93 prompt / 4.49 generation tok/s result was discarded; the table uses the clean sequential repeat. Long-run memory checks reported zero swap used and 88% system-wide memory free. Maximum RSS differs by only about 6.2 MiB between the quantized variants; this is whole-process memory, not isolated KV-cache size, and one run per variant does not establish a reliable memory saving.

### Advice and final-machine follow-up

- **Keep Q8/Q8 for small on this iMac.** Q8/Q4 was approximately 12% slower for short prompts and 4% slower for short generation; at 8K depth it was approximately 5% and 2% slower, respectively. No memory-pressure benefit was demonstrated.
- F16/F16 had the highest short generation mean, but the small difference and prompt variability do not justify changing the app default without repeated app-level latency and memory checks. F16 long-context performance was not tested.
- **Small on the final machine is still pending.** Select the E2B model above and repeat all three short variants, then both long variants, sequentially. Use `-ngl 99` for Apple Silicon or `-ngl 0` for Intel, and record the hardware, build, background workload, elapsed time, memory pressure, and swap use. Do not extrapolate these Intel results or the M5 medium-model results to that machine.
- Before changing a cache setting, compare representative real prompts and multi-turn conversations for answer quality and end-to-end responsiveness at the app's actual context limit. Consider Q8/Q4 only if that machine demonstrates a useful memory/context benefit with acceptable quality and speed.

No app configuration was changed by these tests.
