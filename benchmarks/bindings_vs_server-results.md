# Gemma binding versus server benchmark

Run on the 24 GB Apple M5 MacBook Air with `gemma-4-26B-A4B-it-UD-Q4_K_M.gguf`, Metal offload, Flash Attention, 4,096 context tokens, one request at a time, 48 output tokens, and the same user prompt. The benchmark script is `benchmarks/bindings_vs_server.py`. The production Gemma server was stopped before the binding run; the temporary comparison server was stopped afterward.

| Runtime | Run | Wall time | Prompt tokens/s | Generation tokens/s | RSS after runs | macOS physical footprint after runs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `llama-cpp-python` 0.3.38 | 1 | 1.99 s | 464.6 | 26.2 | 16,982 MiB | 1,124 MB |
| `llama-cpp-python` 0.3.38 | 2 | 1.50 s | reused prompt | 32.2 | 16,982 MiB | 1,124 MB |
| `llama-server` 1.1.1, no draft | 1 | 1.76 s | 308.0 | 32.1 | 16,651 MiB | 622 MB |
| `llama-server` 1.1.1, no draft | 2 | 1.73 s | 325.9 | 32.3 | 16,651 MiB | 622 MB |

The binding reused most prompt tokens on run 2, so that run's prompt speed cannot be compared directly with the server, which processed the prompt again. RSS includes mapped GGUF pages; macOS physical footprint does not fully represent Metal GPU allocation. Neither is a complete total unified-memory measurement. The server used about 331 MiB less RSS and 502 MB less reported physical footprint in this run.

A binding attempt at the production 16,384-token context loaded the model but failed on first decode (`llama_decode returned -3`); 4,096 worked. A raw `/completion` request against the already running production server timed out at 180 seconds while the Mac had roughly 11 GB of swap in use. The matched 4K measurements were made after unloading that server. These results are small-sample measurements under the machine's current load, not a general speed ranking.
