# Performance history data

| Computer / fixed workload | Baseline (s) | After step (s) | Change |
| --- | ---: | ---: | --- |
| M5 / Short fixed replies | 3.378 | 2.325 | 31.2% less time |
| M5 / Gemma coding work | 54.620 | 36.560 | 33.1% less time |
| M5 / Coding repairs | 39.177 | 12.704 | 67.6% less time |
| Small / 8 GB answer history | — | — | No qualified pair |
| Intel / Native CPU build | 4.025–4.061 | 2.067–2.149 | 46.6–49.1% less time |
| M5 / Tradeoff: first token | 0.717 | 0.855 | 19.2% longer |
| Intel / Dory coding repairs | — | — | No qualified pair |
| M5 / Fixed long-source answer: Native / LiteRT / Qwen | 60.535 | 13.177 | 78.2% less time |
| M5 / Qwen coding thinking control | 21.917 | 40.447 | 84.5% longer |

Each row is its own workload, not a cumulative speedup. Intel is a derived 32-token component time; first-token wait is a separate component. Small has no qualified pair. Lower and upper range bounds are not confidence intervals.

**M5 / Short fixed replies** — Median six-request batch divided by six; four processes per mode. All 48 reference checks pass; cached short controls, not general coding or voice.
Evidence: [mtp-current-summary.json](mtp-current-summary.json).

**M5 / Gemma coding work** — Mean matched correct tasks, including tests and repairs. Both stacks 10/12 correct overall; ten matched successes timed. Interrupted comparison, different quantized packages. Short cached follow-ups still favour Native.
Evidence: [checker-base-results.md](checker-base-results.md).

**M5 / Coding repairs** — Median correct seeded repairs; six per version, checks included. Both pass these six repairs; overall final coding 6/12 versus 10/12. Different arithmetic errors remain; quality release gate failed. Interrupted order.
Evidence: [dory-version-m5-summary.json](dory-version-m5-summary.json).

**Small / 8 GB answer history** — No qualified paired answer-time baseline. LiteRT resource rejection is retained in benchmarks/litert-small-summary.json; no valid speed comparison. Native E2B remains selected.
Evidence: [litert-small-summary.json](litert-small-summary.json).

**Intel / Native CPU build** — Derived time for 32 generated tokens; observed throughput ranges. Same E2B/revision, six CPU threads, 128 prompt/32 generated tokens. These are range bounds, not medians or confidence intervals, and exclude prompt time and the rest of the app.
Evidence: [INSTALL.md](../docs/INSTALL.md).

**M5 / Tradeoff: first token** — Median time until the first token; component, not full answer. Same 48-control MTP comparison. Total replies finish sooner while first-token wait increases; charged model footprint also increases.
Evidence: [mtp-current-summary.json](mtp-current-summary.json).

**Intel / Dory coding repairs** — No qualified calendar-time pair after native/client clock disagreement. Functional/resource trial and proposal repair pass, but calendar latency remains unqualified. Raw 154.01 and 97.70 s active-time medians are preserved in benchmarks/dory2-intel-summary.json; no calendar-time percentage is inferred.
Evidence: [dory2-intel-summary.json](dory2-intel-summary.json).

**M5 / Fixed long-source answer: Native / LiteRT / Qwen** — First model request for the same approximately 8K-token source, after readiness, 16K context; one process per stack. All six source checks per stack pass. Qwen is selected for programmer work; app rollout is pending. This is a fixed-workload stack comparison, not a deployed whole-app history or causal isolated-runtime gain. Fixed order, uncontrolled background; no startup, switching, browser or voice time.
Evidence: [role-context-m5-summary.json](role-context-m5-summary.json), [role-large-context-m5-summary.json](role-large-context-m5-summary.json).

**M5 / Qwen coding thinking control** — Mean task time for eight matched correct task instances, public checks/repairs included. Five tasks, two repetitions, 16K/6144-token policy; overall correctness off 8/10 versus on 9/10. Eight shared successes timed. Thinking low is an isolated component trial, not whole-app latency.
Evidence: [qwen-thinking-m5-summary.json](qwen-thinking-m5-summary.json).
