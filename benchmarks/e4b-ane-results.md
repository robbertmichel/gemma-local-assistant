# E4B Neural Engine trial — 27 December 2026

E4B runs on the M5, but this test gives us no reason to replace the current 12B model. On the M1 it hits the memory guard before completing an answer. Both original model services and all private settings are restored.

We tested the [pinned community bundle](https://huggingface.co/KamilPyc/gemma-4-E4B-it-coreai/tree/669dbaf13b98ecd08aa8a73ac384fe99bcb0d854), with thinking off, the drafter on and 8K context. The separate runtime uses LiteRT-LM/API 0.22.0.dev20261225 and CoreAI dispatch 2.6.0.dev20261225. No Torch or export toolchain was installed. See the [package and model hashes](e4b-ane-provenance.json), [measured results](e4b-ane-summary.json) and [reproducible candidate worker](e4b_ane.py).

## M5, 24 GiB

| Check | E4B / ANE | Installed 12B / GPU component baseline |
| --- | ---: | ---: |
| First engine initialization | 41.33 s | 1.41 s |
| New process with E4B compilation cache | 3.79 s | Not repeated |
| Exact-format passes | 1/14 | 1/14 |
| Expected content after allowing JSON fences | 12/14 | 13/14 |
| Mean reply, 11 shared content-correct cases | 0.984 s | 0.915 s |
| Process CPU for those 11 replies | 1.947 CPU seconds | 1.045 CPU seconds |
| Stop to stream return | 52.6 ms | 65.0 ms |
| Recovery and silent Kokoro overlap | Pass | Pass |

Most exact-format failures are unwanted JSON fences. Both models also change the supplied tool note. E4B fails the 200-row archive receipt extraction; 12B gets it right. The warm E4B process completes 14 repeated short rows: 2 exact-format passes, 14 content passes, Stop in 58.5 ms and successful recovery. It does not repeat the full image/document/tool suite.

This is one cold run and one warm E4B run, using existing synthetic development probes. It is not a held-out quality release, coding benchmark or robust speed ranking. The installed 12B component baseline retains 16K context and uses the existing SDK version. Its reused qualification driver leaves the ring-buffer option at the SDK default; the production HTTP adapter sets that option explicitly. This is not a measurement of the exact production app configuration or Native conversation backend. These are different model sizes, quantisations and runtimes. Near-capacity prompts are therefore different lengths and excluded from the reply comparison. The failed document answer earns no speed credit. First-answer overhead is included in reply times; engine initialization is separate.

| Observed resources | E4B first load | E4B cached load | 12B baseline |
| --- | ---: | ---: | ---: |
| Peak process-tree RSS | 4.81 GiB | 6.57 GiB | 0.83 GiB |
| Peak charged/physical footprint | 2.87 GiB | 1.05 GiB | 7.81 GiB |
| Minimum whole-host available memory | 5.96 GiB | 6.68 GiB | 1.66 GiB |
| Sampled new host swap, peak | 0 MiB | 0 MiB | 137.13 MiB |

RSS and charged memory overlap. They exclude memory held by external ANE services, and the phases cover different context lengths and work. These are observations under desktop load, not a controlled whole-app memory-saving claim. CPU figures cover the inference process, excluding external ANE services and Kokoro children; they do not measure energy or total system CPU. The 12B baseline's near-capacity 16K probe contributes to its resource peak.

## M1, 8 GiB

The engine reports ready after 149.05 seconds. At 156.73 seconds the unchanged guard stops the process: new host swap reaches 266.75 MiB, over the 256 MiB limit. No answer completes, so accuracy, speed, Stop and voice remain unmeasured. There is no warm retry or additional baseline load.

The retained log also contains an Apple ANE compiler failure, “Invalid parallel execution layers”, and a Metal warning that 6,665 MiB allocated exceeds its 5,461 MiB recommended working set. The test does not establish an ANE-only execution path on this M1. Neither a larger swap allowance nor a higher GPU wired-memory limit was tried.

Sampled process-tree peaks are 3.12 GiB RSS and 1.81 GiB charged footprint; minimum host available is 0.98 GiB. Cleanup is confirmed and the original Native E2B service is healthy again. Only the trial's own weights and cache were removed, recovering about 6.7 GB; raw evidence, runtime pins and existing models remain.

## Decision

Keep the current routing and models. E4B is a working M5 experiment with useful short replies, images and Kokoro coexistence, but weaker content results here and no overall short-answer speed gain. This particular M1 configuration is rejected for resource fit. The old E2B ANE failure remains separate. Intel was not tested. No experimental result is added to the README as an adopted performance improvement.
