# A smaller KV cache made short generation 7.5 times slower on my M1 MacBook Air

My 8 GiB MacBook Air seemed like the obvious place to try a smaller cache. With Gemma 4 E2B, I changed one setting, the precision of the cached values. Generation fell from **24.15 to 3.24 tokens per second**. At the slower rate, 32 tokens take about ten seconds instead of 1.3, before counting prompt processing.

The surprise was where the work went. The startup log showed Metal buffers for both keys and values. The scheduler showed the CPU doing the attention calculation.

## One change, three Macs

The [suggestion I tested](https://www.xda-developers.com/my-gpu-fits-twice-the-context-for-my-local-llm-after-one-llamacpp-change/) was to store keys at Q8_0 and values at Q4_0. A KV cache keeps information from earlier tokens so the model can reuse it as it writes. Reducing the precision of values can make room for more history. The question for a local assistant is how much speed that extra room costs.

Here are the generation rates in tokens per second. Each pair reads **Q8/Q8 → Q8/Q4**. Compare within each row. The Intel run used CPU inference, the Apple Silicon runs requested GPU offload, and the M5 ran a different model.

| Mac and model | Short generation | At 8,192 tokens of history |
| --- | ---: | ---: |
| M1 Air, 8 GiB, E2B | 24.15 → 3.24 | 16.23 → 5.61 |
| Intel iMac, 32 GiB, E2B | 7.36 → 7.10 | 6.03 → 5.92 |
| M5, 24 GB, 12B | 13.51 → 11.97 | 11.25 → interrupted |

The Intel differences were small enough to warrant caution. The M1 slowdown also showed up when processing a 512-token prompt after 8K of history. Throughput fell from 341.29 to 42.68 tokens/s. That matters when you paste a new passage into an ongoing conversation.

## Follow the calculation

I ran a separate short diagnostic on the M1 using llama.cpp build 12977. The log reported Flash Attention enabled. In the scheduler trace, the first Metal segment handed the query and both cache views to a CPU segment for `FLASH_ATTN`. The next matrix multiplication ran on Metal again. Every Flash Attention entry in this mixed-cache trace was assigned to CPU.

I then asked the installed ggml backend which operations it supported, without loading the model. For both E2B head widths (256 and 512), with either one or 128 query tokens and 256 cached positions, Metal accepted Q8/Q8 and rejected Q8/Q4. That gives a concrete reason for the CPU fallback. The probe checks support only. It doesn't time the transfers or tell us how much of the slowdown came from switching devices.

## What did the smaller cache buy?

The diagnostic allocated two Q8/Q4 cache buffers of **0.61 and 1.22 MiB** at 256 positions. The model reported three full-attention cache layers with width 512 and twelve sliding-window cache layers with width 256. Using ggml's tensor sizes for that same layout gives 2.39 MiB for Q8/Q8 versus 1.83 MiB for Q8/Q4. That's a **23.5% reduction** in KV storage. Keys stayed at Q8, and both formats store scale information.

Even if KV storage were the only limit, that ratio would fit about 31% more identical cache rows in a fixed budget. It doesn't predict the maximum conversation length. Sliding-window layers retain limited history, and weights and working buffers also need memory.

At 8K the M1's peak process RSS was 1.11 GiB for Q8/Q8 and 1.15 GiB for Q8/Q4. Those figures cannot isolate the cache. Other apps were open and swap was already heavily used. I couldn't repeat the timing under low pressure or measure the maximum usable context. Both settings completed the 8K depth test, which adds tokens beyond the app's 8,192-token limit. The model's advertised 131,072-token context remains unverified on this Mac.

## What I'd use

I'd keep Q8/Q8 for E2B on both machines and F16/F16 for 12B on the M5, where it generated 13.82 tokens/s in the short test. None of these runs measured answer quality or MTP drafting.

If your conversations already fit, check generation speed before trading away precision. If they don't fit, try the same long conversation with each cache, reserve space for the reply, and check whether the model can still retrieve a detail from the beginning. A useful win is a conversation you can finish at an acceptable speed.

## Reproduce the diagnostic

The [test guide](kv_cache_test-guide.md) and [full measurements](kv_cache_quantization-results.md) cover the timing runs. For the placement check, run this from the repository root on an Apple Silicon Mac with Homebrew ggml and llama.cpp installed. Keep scheduler logging off during timing runs.

```sh
clang++ -std=c++17 -I/opt/homebrew/include benchmarks/kv_cache_support.cpp \
  -L/opt/homebrew/lib -lggml -lggml-base -o /tmp/kv-support
/tmp/kv-support

GGML_SCHED_DEBUG=2 llama-bench -v \
  -m models/e2b/gemma-4-E2B-it-Q4_K_M.gguf \
  -ngl 99 -fa on -ctk q8_0 -ctv q4_0 -p 8 -n 2 -r 1 2>&1 |
  grep -E 'KV buffer size|FLASH_ATTN\)|## SPLIT'
```

Check the device name and repeat after runtime upgrades. Backend support can change.
