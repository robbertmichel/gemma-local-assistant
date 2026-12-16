# KV cache quantization trial

On 16 December 2026, the 24 GB Apple M5 Mac ran Homebrew llama.cpp build 12977 (`1579b0254`) with the installed Gemma 4 12B Q5_K_M model, 99 GPU layers, Flash Attention, 128 prompt tokens, 32 generated tokens, and three repetitions. `llama-bench` reported these average rates:

| Key / value cache | Prompt tokens/s | Generation tokens/s |
| --- | ---: | ---: |
| F16 / F16 (medium app default) | 356.0 | 13.82 |
| Q8_0 / Q8_0 (small app setting) | 354.1 | 13.51 |
| Q8_0 / Q4_0 (article setting) | 235.6 | 11.97 |

Q8/Q4 started successfully on Metal, but was 33% slower on prompt processing and 11% slower on generation than Q8/Q8 in this short run. Against the medium app's F16 default, it was 34% and 13% slower, respectively. These rates are synthetic and do not test MTP drafting, answer quality, or end-to-end app latency.

An 8,192-token filled-context run with Q8/Q8 completed at 293.6 prompt tokens/s and 11.25 generation tokens/s (two repetitions). The corresponding Q8/Q4 run had not produced a result after more than two minutes and was interrupted. Thus this trial does not establish a long-context speed or memory benefit. The small E2B model is not installed locally, so its runtime was not measured. No app settings were changed.
