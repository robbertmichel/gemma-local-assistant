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

### Advice for the Intel iMac

- **Keep Q8/Q8 for small on this iMac.** Q8/Q4 was approximately 12% slower for short prompts and 4% slower for short generation; at 8K depth it was approximately 5% and 2% slower, respectively. No memory-pressure benefit was demonstrated.
- F16/F16 had the highest short generation mean, but the small difference and prompt variability do not justify changing the app default without repeated app-level latency and memory checks. F16 long-context performance was not tested.
- Before changing a cache setting, compare representative real prompts and multi-turn conversations for answer quality and end-to-end responsiveness at the app's actual context limit. Consider Q8/Q4 only if that machine demonstrates a useful memory/context benefit with acceptable quality and speed.

No app configuration was changed by these tests.

## Apple M1 MacBook Air small-model results — 16 December 2026

**Keep Q8/Q8 for small on this 8 GiB MacBook Air.** In the short test, switching to Q8/Q4 cut prompt throughput by 60% and generation throughput by 87%. F16 had the highest short generation mean, but its spread overlaps Q8/Q8 and it was only tested at short context.

The MacBookAir10,1 ran Homebrew `llama-bench` 1.1.1, build 12977 (`1579b0254`), with `models/e2b/gemma-4-E2B-it-Q4_K_M.gguf` (2.88 GiB), Metal, four threads, `-ngl 99` and `-fa on`. Runs followed the [guide](kv_cache_test-guide.md) sequentially. Short runs used three repetitions of pp128 and tg32. At 8K depth, two repetitions measured pp512 and tg32 after filling 8,192 tokens. Elapsed time covers the entire command.

| Depth | Cache K/V | Prompt tok/s | Generation tok/s | Elapsed | Max RSS (GiB) |
| --- | --- | ---: | ---: | ---: | ---: |
| Short | F16/F16 | 795.39 ± 32.08 | 25.80 ± 2.09 | 10.84 s | 1.19 |
| Short | Q8/Q8 | 822.40 ± 5.18 | 24.15 ± 0.96 | 8.16 s | 1.63 |
| Short | Q8/Q4 | 330.14 ± 16.47 | 3.24 ± 0.75 | 39.27 s | 1.33 |
| 8K | Q8/Q8 | 341.29 ± 1.89 | 16.23 ± 0.18 | 32.97 s | 1.11 |
| 8K | Q8/Q4 | 42.68 ± 4.38 | 5.61 ± 0.09 | 219.69 s | 1.15 |

At 8K depth, Q8/Q4 processed prompts 87.5% slower and generated tokens 65% slower than Q8/Q8. The command took 6.7 times as long. Both completed, and Q8/Q4's peak process RSS was about 43 MiB higher. RSS cannot isolate KV allocation.

Code, ChatGPT and Codex remained open. Before F16, system swap use was 9,245 MiB and `memory_pressure -Q` reported 29% free. F16 completed with OpenMP warning #179 about setting a temporary file size. Swap use reached 10,496 MiB during short Q8/Q8 and fell below 7,500 MiB during short Q8/Q4. At 8K, swap use rose from 7,650 to 8,102 MiB for Q8/Q8 and from 8,102 to 8,464 MiB for Q8/Q4. The lowest sampled free percentages were 17% and 18%, respectively. These system-wide changes make small memory differences hard to interpret.

This trial showed no practical capacity gain. The 8K test adds tokens beyond the small app's 8,192-token limit and does not measure maximum context or answer quality. Revisit Q8/Q4 only if real conversations hit a memory limit, then compare quality and latency under a stable workload. No app settings changed.

See [the M1 scheduler investigation](kv_cache_lessons.md) for the CPU fallback trace, cache sizing and reproduction steps.
