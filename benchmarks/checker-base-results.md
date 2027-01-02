# Module refactoring and Python / C/C++ / Rust benchmarks — 2026-12-18

## Broader Gemma coding comparison — 2 January 2027

**Owner decision: keep Gemma thinking off for the quick front end, with Qwen low thinking as the technical back office.** Thirty runs cover five synthetic coding tasks twice under three configurations. Native thinking is capped at 512 tokens; this does not evaluate every possible reasoning budget. The selected public-passing proposal must pass every held-out check to count as a strict success. A public failure counts as a strict failure even if some individual hidden checks pass.

| Configuration | Public passes | Strict successes | Median task time including repairs | Median controller CPU time |
| --- | ---: | ---: | ---: | ---: |
| Native, thinking off | 6/10 | 2/10 | 79.34 s | 0.180 s |
| Native, thinking on, budget 512 | 8/10 | 4/10 | 160.03 s | 0.340 s |
| LiteRT, thinking off | 8/10 | 2/10 | 28.90 s | 0.058 s |

Thinking costs 2.02 times Native-off and 5.54 times LiteRT-off across this fixed mixed workload. Quality differs, so these ratios are not equal-quality speed improvements. Thinking solves both capacity-projection runs that the other modes fail, but fails both interval tasks and retains strict money/dependency defects. Every mode passes both repaired two-file ledger runs. Two repetitions frequently reproduce the same defects; these are not ten independent representative tasks. No Qwen trial is mixed into these figures.

| Task | Native off: strict successes; median time | Native 512: strict successes; median time | LiteRT off: strict successes; median time |
| --- | --- | --- | --- |
| Strict EUR parser | 0/2; 79.34 s | 0/2; 87.01 s | 0/2; 12.90 s |
| Dependency order | 0/2; 196.53 s | 0/2; 160.03 s | 0/2; 28.90 s |
| Two-file ledger | 2/2; 40.42 s | 2/2; 173.51 s | 2/2; 46.83 s |
| Interval merging | 0/2; 56.06 s | 0/2; 538.05 s | 0/2; 14.75 s |
| Capacity projection | 0/2; 88.03 s | 2/2; 156.77 s | 0/2; 64.58 s |

Every job uses 16K context, a 6,144-token output cap, a 600-second task budget and at most three public-only proposals. Task/mode ordering rotates and reverses for the second repetition. Reference implementations pass the real sandbox preflight. All hidden scoring waits until all 30 generations finish; it never becomes repair feedback. Frozen sources, fixture/driver hashes and per-run metrics are in the [summary](gemma-broader-coding-m5-summary.json). The SDK's separate asset encoding and built-in speculation prevent backend-only attribution.

All 30 runs confirm cleanup, exact actual prior backend/model/context restoration and private-setting preservation. No swap growth or memory-guard stop occurs. Peak worker RSS is 8.71 GiB Native off, 8.72 GiB Native thinking and 1.02 GiB SDK; SDK charged memory reaches 2.81 GiB. Those counters have different accounting and exclude whole-system/GPU allocations, so they are not comparable total-memory savings. Per-run whole-host available/used bounds remain in the summary. Sampled server CPU excludes GPU work. Controller request/render CPU totals are tiny beside elapsed time; these data do not justify rewriting Python orchestration into C++.

The six Native-512 strict failures are two runs each of money parsing, dependency ordering and interval merging. Each parser response uses 958 completion tokens and stops normally; each dependency response uses 1,767 and stops normally. Both interval responses consume all 6,144 output tokens and finish with `length`. Separate reasoning/content token counts are absent, so these counters cannot prove a mid-thought reasoning-cap failure. The installed SDK actually exposes `ThinkingConfig.thinking_token_budget` and forwards it through its native binding; our current diagnostic has not exercised that field. LiteRT with a 512-token cap remains a valid follow-up, not a measured result. The earlier single-parser MTP-off and 1,024/1,536 budget sweeps are not a full five-task comparison.

No production thinking, routing, model asset or chart point is changed. Existing Gemma defaults already use thinking off, and selected Qwen jobs use low effort. Human checks, tools/history, sustained whole-app/voice/energy and other hardware gates remain separate. This trial completes a bounded coding portion of tasks 1–3, not the whole runtime qualification.

## Gemma thinking, MTP and local Native build — 2 January 2027

**Keep the current defaults.** This diagnostic completes 38 groups and all 114 short literal/code controls. Its one strict money-parser task exposes remaining correctness defects: 28 runs pass public checks, but no selected answer passes every held-out check. This is one coding task, not a representative coding score. Bounded Native thinking and LiteRT fix the large-integer case that thinking-off Native misses; all selected public-passing answers still accept non-ASCII digits despite the ASCII-only contract. Held-out failures never become repair feedback.

All runs use the current 12B assets, fixed sampling, a 6,144-token output cap, 600 seconds per coding task and at most three public-only proposals. Native MTP off/1/2/4 keeps f16 KV fixed; budgets and 8K context are separate phases. Two repetitions reverse the order. The SDK asset has its own encoding and built-in speculation; it is not a pure backend substitution for the GGUF. SDK accepted/drafted counters are unavailable.

| Configuration | Median coding workflow | Public / strict held-out runs | Selected held-out checks |
| --- | ---: | --- | --- |
| Native, thinking off, MTP 2, 16K | 76.20 s | 2/2; 0/2 | 44/48 |
| Native, thinking off, MTP 4, 16K | 62.07 s | 2/2; 0/2 | 44/48 |
| Native, thinking on, MTP 2, unbounded reasoning | 536.61 s to exhaustion | 0/2; 0/2 | Not executed: incomplete |
| Native, reasoning budget 512, MTP 2, 16K | 32.22 s | 2/2; 0/2 | 46/48 |
| Native, reasoning budget 1,024, MTP 2, 16K | 43.28 s | 2/2; 0/2 | 46/48 |
| Native, reasoning budget 1,536, MTP 2, 16K | 57.94 s | 2/2; 0/2 | 46/48 |
| LiteRT, thinking off, 16K | 12.59 s | 2/2; 0/2 | 46/48 |
| LiteRT, thinking on, 16K | 229.78 s to token exhaustion | 0/2; 0/2 | Not executed: incomplete |

These are waits including failures and repairs, not timings for fully correct answers. There is no qualified useful-answer speed gain or new performance-history point. Native's 8K/1,024-budget pair takes 119.65 seconds versus 43.28 seconds in the earlier 16K phase. The phases are temporally staged; desktop/GPU state and observed rate variation prevent attributing that difference to context alone. Smaller context is not established as a fix.

Verbose Native logs confirm 49/49 target layers and 5/5 draft layers on the M5 GPU, Flash Attention enabled, f16 KV, and 656 MiB target plus 62 MiB draft KV at 16K. No group grows host swap. Minimum sampled remaining host memory is 3.71 GiB for Native off/MTP 2, 3.58 GiB for the 512-budget phase and 4.00 GiB for LiteRT off. Worker RSS/charged views are separate from host remaining memory and from each other; the JSON retains both. These measurements do not support swap or a 256K allocation as the cause here.

The exact installed llama.cpp commit and GGML 1.3.0 compile successfully with local Xcode/Metal. A fresh balanced build comparison gives thinking-off medians of 53.59 seconds installed and 53.51 local; the 512-budget medians are 32.26 and 61.69 seconds. Local repeats vary substantially (88.68 then 34.71 seconds for the budgeted case), and proposal counts vary. Same source commit does not mean identical compiler/backend flags. No reliable local-build advantage is established; retain the installed runtime. Compilation and the final full regression suite run outside timed inference. All 1,039 Python tests pass with 15 optional skips.

Ordinary Native history omits old thoughts and unfinished tool history retains its required marker. The SDK final-tool template diagnostic is unqualified; do not infer its thinking/tool-history compatibility from text-only passes. The first SDK diagnostic startup fails before inference on a host-only dependency; a separate SDK-only process fixes it. Both failure and correction are retained, and every completed phase restores the exact original backend and private settings. Broader coding/repair, conversation/tools/long-source and hardware gates remain open. [Source-bound results](gemma-thinking-m5-summary.json).

## Qwen packaged versus local C++/Metal build — 2 January 2027

Xcode 27.3 / Apple Clang 21 and Metal 32023.928 compile the pinned Splash 1.9.3 source revision into a separate engine and both Metal libraries. The SDK-qualified Metal command selects a nonworking stub; resolving the installed compiler/linker directly fixes the build. No global developer setting, model weights, runtime source or Python API modules changed. Actual engine command/hash and runtime status are verified on each run; the packaged runtime remains available.

Three strict existing tasks, twice per build, run in alternating/reversed order with thinking low, 16K context, 9 GiB Metal, 6,144 output tokens, 600 seconds and at most three public-only proposals. Compilation finishes before inference. Hidden checks run only after all twelve jobs. Every first answer passes both partitions, including the seeded two-file repair; no repair/truncation is needed in this comparison. This small repeated sample does not replace the broader coding-quality gates.

| Measure | Packaged | Locally compiled |
| --- | ---: | ---: |
| First/final correct | 6/6 | 6/6 |
| Median usable task, including public checks | 35.84 s | 37.38 s |
| Mean usable task | 38.84 s | 39.73 s |
| Median reported generation interval rate | 24.75 tokens/s | 24.82 tokens/s |
| Median model load | 3.81 s | 3.77 s |
| Median task CPU core seconds, excluding GPU | 23.82 | 22.85 |
| Peak worker RSS | 2.46 GiB | 2.46 GiB |
| Peak worker charged view | 9.06 GiB | 9.05 GiB |
| Accepted / drafted tokens | 3,830 / 4,678 | 3,991 / 4,827 |
| New host swap | 0 | 0 |

**Keep the packaged runtime.** The same-version local build gives no meaningful measured throughput gain and slightly longer median answer time. It generates 5,694 versus 5,493 completion tokens; adaptive verification can alter greedy/seeded paths, so the latency difference is not isolated compiler causality. Both builds accept over 81% of drafted tokens, but acceptance alone cannot establish speculation's benefit. This pinned Splash exposes auto/all verification, not a supported speculation-off control; neither mode means draft disabled. A later policy test must use those controls honestly rather than copy llama.cpp flags.

All twelve workers clean up and restore exact previous Gemma identity/private settings with no guard stop. Active cancellation of the local engine after reasoning begins withholds output, confirms owned cleanup in 0.64 seconds and restores the original LiteRT backend in 6.27 seconds including cleanup. Both clients are source-synchronized and pass 38 synthetic Python methods each with settings/model PIDs unchanged and no client inference. Physical voice/Finder-app behaviour, energy, per-process Python CPU attribution and whole-host remaining-memory samples are not qualified here. Reported rate is a lifecycle interval excluding the first emission, not pure Metal kernel time; overlapping RSS/charged metrics are not memory remaining. [Source-bound measurements](qwen-local-build-m5-summary.json), [MTP assessment](../docs/SOURCE_ASSESSMENTS.md#mtp-slowdowns-and-local-metal-builds--assessed-2027-01-02).

## Qwen thinking-low adoption — 2 January 2027

Explicit proposal jobs now carry a saved `none` or `low` mode through the launcher, streamed request, validated receipt and browser panel. New installation defaults select low; the M5 private setting was explicitly saved. Legacy receipts/jobs remain off, and changing the default cannot change an already submitted task. Context, 4,096-token app output budget, 600-second response limit, 9 GiB Metal cap and swap/restoration guards remain unchanged. Gemma conversation and file routing are unchanged.

All 1,008 Python methods pass (fifteen optional skips), 47 Node checks and the isolated authenticated Chrome fixture pass. The initial sandboxed suite exposed the changed explicit template expectation plus two socket-permission failures; the expectation is updated and the full suite passes with local socket access. No assertion was weakened to accept a model error.

Actual M5 proposal one observes 1,046 reasoning characters and completes generation in 32.99 seconds, but adds Markdown and notes that the strict code parser rejects. Public-only formatting feedback yields proposal two: 418 reasoning characters, 17.72 seconds generation, public and held-out sandbox checks pass. Both owned workers clean up, restore the exact original LiteRT identity and preserve private settings with zero new swap. Two of three allowed proposals are spent; the first failure remains evidence. This verifies the mode/receipt path and one bounded repair, not a broader coding quality release. Proposed code is never applied to production. Physical owner/browser interaction, voice, active-engine cancellation latency, energy and Large hardware qualification remain separate. Existing long-lived handlers need normal app/helper restart and browser reload. [Source-bound summary](programmer-thinking-adoption-summary.json).

The same-revision local Splash C++/Metal build succeeds with Xcode 27.3. The completed matched comparison above retains the packaged engine: no meaningful speed gain. The later speculation-policy controls remain separate. [MTP source assessment](../docs/SOURCE_ASSESSMENTS.md#mtp-slowdowns-and-local-metal-builds--assessed-2027-01-02).







## Qwen thinking on/off coding comparison — 1 January 2027

Thinking helps first-pass reliability in this small M5 trial, with more waiting. Five existing strict coding tasks each run twice per mode, in alternating/reversed order: money parsing, dependency ordering, two-file repair, intervals and nested projection repair. Both modes use the same pinned Qwen/Splash/draft, 16K context, 9 GiB Metal cap, temperature 0/seed 42, 6,144 output tokens, 600-second task limit and at most three proposals. Only public checks drive repairs; held-out scoring waits until all generation finishes.

| Measure | Thinking off | Thinking on, low |
| --- | ---: | ---: |
| Correct first proposal, public plus held-out | 4/10 | **9/10** |
| Correct after permitted public repairs | 8/10 | **9/10** |
| Proposals used | 15 | 10 |
| Median task time, checks/repairs included | **22.72 s** | 41.65 s |
| Median job time, startup/control/restoration included | **32.63 s** | 51.95 s |
| Median task CPU core-seconds, GPU excluded | **11.93 s** | 26.26 s |
| Peak worker-tree charged memory | 9.09 GiB | 9.07 GiB |
| Peak worker-tree RSS | 2.45 GiB | 2.47 GiB |
| Observed new swap | 0 | 0 |

Both modes pass every public final check, but held-out checks still catch a wrong exception for an empty dependency ID: both off repetitions and one on repetition fail. That defect remains in the scores and never enters feedback. All twenty owned workers clean up and restore the original actual Gemma identity/private settings. Lowest sampled host available RAM across both sampler windows is 3.76 GiB. Charged memory, RSS, Metal cap and host available RAM overlap; do not add them. CPU seconds are not energy. All responses fit below 1,971 generated tokens despite the shared 6,144 ceiling; the app's 4K limit is unchanged during measurement.

The eight task instances correct in both modes take mean 21.917 seconds off versus 40.447 seconds on, an 84.5% increase. The graph uses that matched-success subset, while the table preserves overall correctness. Two repetitions, uncontrolled desktop/file caches and an inter-pair pause limit generalisation. The owner selects thinking on for Qwen coding after reviewing these results; application rollout and local-build comparison follow separately. No Gemma conversation setting changes from this decision.

Failures remain auditable: the first arithmetic-plus-READY control includes extra final text before coding begins; the simpler established readiness prompt is then frozen. The second revision's immutable progress writer fails after two completed jobs. Revision 3 changes only progress filenames, imports those two hash-verified jobs without replay, and runs the remaining eighteen. A regression covers multiple immutable progress receipts. All reference/defective-seed preflights pass, 1,004 Python methods pass (fifteen optional skips), and 46 Node checks pass. [Paired scores, resources and source hashes](qwen-thinking-m5-summary.json).

## Explicit browser coding jobs — 1 January 2027

Coding help now offers an explicit prepared worker, task submission, progress, cancellation and literal proposal display. The client saves the task/worker/submission ID locally. Same-ID recovery returns existing work; a changed task is rejected before another controller can start. Closing the native dialog leaves the job running, reopening checks it, and cancellation withholds late proposals. Ordinary chat/audio and backend selection are unchanged.

The host runs the full 996 Python methods successfully (fifteen optional skips), 46 Node checks and fourteen isolated Chrome checks with synthetic credentials and no inference. Chrome covers pending discovery, unavailable workers, focus, literal markup, deferred cancellation, lost replies, reload and explicit corrupt-storage reset. A separate real browser/API/Qwen control returns the exact requested reply, one new job across manual same-ID retry, and the original healthy managed LiteRT target/context with private settings preserved. This is a functional control, not a coding-quality score or matched speedup.

Qwen independently identifies a real deferred-cancel bug: when an in-flight submission reply fails, the explicit cancellation remains unsent. Host reproduction confirms it. Qwen's second response removes too much guarding and recursively retries failed cancellation; a bounded public reproduction rejects it. Its third/final response retains the action boundary and removes only the error gate. The exact final tail is applied, passes the public failures and existing independent regressions. All three responses and failed checks remain private; this is one bounded review/repair task, not three successful repairs.

Two harness errors are retained separately from model behaviour: the first private review launcher omits its module search path, and the first real-browser outer assertion wrongly demands an unchanged PID after intentionally unloading/restarting the model. The corrected identity check requires matching backend/model/context plus the actual managed target's health and unchanged private settings. A corrupt-storage browser assertion also needed to wait for the new page's deferred initialisation; separate blocked/label/reset checks now pass. [Source-bound results](programmer-browser-summary.json). Normal native-app/owner voice and broader whole-app energy/resource gates remain open, so this adds no artificial point to the performance graph.

## Authenticated programmer HTTP bridge — 1 January 2027

`POST /api/programmer/jobs` now reuses the MCP tool schema and dispatcher for explicit submit/status/cancel, including selected registered peers. The existing owner-session/CSRF/origin policy applies; request bytes are bounded and malformed/duplicate/unknown fields are rejected before dispatch. No automatic retry, fallback or normal-chat routing change. Schema lint found and fixed a missing description on the MCP action parameter; a regression now covers helper schema quality.

Seven new HTTP test methods and full 992-method Python discovery pass (fifteen optional skips); MCP schema lint passes. An isolated real loopback server uses production access middleware/dispatch with synthetic credentials and the actual M5 worker. Anonymous submission returns 401, missing request token and foreign origin return 403. Signed-in submission/polling returns exactly the requested control reply; cancellation withholds its proposal and confirms cleanup/original LiteRT restoration. Actual owner password/settings and browser session remain untouched. This qualifies the backend bridge, not a browser job interface, physical audio or whole-app release. [Source-bound evidence](programmer-http-summary.json).

## Qwen jobs from Small and Intel; validated repairs — 1 January 2027

Both clients now submit/poll M5 Qwen jobs through the actual registered SSH/stdio helper route. Each retains its own Gemma process, private settings and local model files; local Qwen stays disabled. Small also cancels a real generation-phase job remotely: no proposal is returned, the cancellation flag is confirmed, no resource guard confounds it, and original M5 LiteRT is restored. The roughly 10.33-second cancel-to-final interval includes SSH reconnections, polling and restoration; it is not engine Stop latency or speech cancellation latency.

The jobs did useful source review, but both initial suggestions were false positives. A model identity label is not proposal content, and `type(True)` is `bool`, so the existing exact-type check already rejected booleans. Host reproductions rejected both suggestions; neither was applied.

Separate host checks reproduced two actual gaps: fractional byte counts passed the receipt validator, and malformed progress could impersonate a final result without a valid receipt. Given those public failures, Qwen supplied the numeric-loop repair and a pure state validator. The first state-function proposal passed 9/10 public checks; after the whitespace failure was returned, its final function passed 10/10 public and 34/34 independent sandbox checks and was applied unchanged. Host code connects it to status reads and rejects unknown process-metadata fields. Numeric validation keeps counts as exact integers and time as finite integer/float values, rejecting booleans in either case.

This is host-guided repair, not independent model bug discovery or a new general coding score. Limits remain three proposals per bounded task, with failures retained. All 985 Python tests pass (fifteen optional skips); earlier red regressions and rejected advice remain. [Route, repair and source evidence](programmer-remote-summary.json). The local five-case controls below remain bound to their original source; subsequent receipt validation is recorded separately here. Browser/voice/whole-app qualification and Large hardware remain open.

## Explicit Qwen proposal jobs — 1 January 2027

The prepared M5 now has opt-in `[programmer]` settings, private asynchronous CLI/MCP jobs and registered-peer delegation. Each explicit job owns one loopback/offline Splash worker, uses thinking off with tested 16K/9 GiB Metal settings, and restores the backend that was actually resident. The browser's Native/LiteRT policy is unchanged. Disabled/unsupported destinations decline local submission; Large qualification stays open. Model output is a proposal, with no automatic project edits or execution. Stored receipts reject malformed fields/types, failed cleanup/restoration, unexpected reasoning/tools, output overflow and swap-guard inconsistencies before exposing a completed answer.

| M5 functional control | Controller total | Loading | Generating | Result |
| --- | ---: | ---: | ---: | --- |
| Python proposal | 17.49 s | 5.43 s | 6.14 s | 11 independent sandbox checks pass |
| Cancellation after generating phase | 13.45 s | 5.81 s | Interrupted | Answer withheld; original LiteRT restored |
| Fresh recovery reply | 13.21 s | 5.49 s | 1.32 s | Only the requested fresh reply |
| Native was originally running | 15.08 s | 10.59 s | 1.43 s | Exact Native backend restored |
| No model was originally running | 7.52 s | 5.91 s | 1.39 s | No Gemma backend loaded afterward |

All five confirm owned cleanup, exact original state restoration, unchanged private settings and zero observed swap growth. The outer state-control driver restores its initial LiteRT backend after testing Native and inactive states. Peak summed worker-tree charged memory is 8.71–9.01 GiB; RSS 2.17–2.42 GiB. CPU samples include startup, about 8.4–12.7 CPU seconds per job. Shared accounting can overlap; these exclude browser/Kokoro and do not measure host RAM remaining or energy. Submission returns promptly; the totals still include preparation/switching/restoration. Full model-byte verification was already cached. This is a functional integration trial, not a new speed comparison or coding-quality score. Cancellation timing does not independently prove when the engine became active.

The first trial retained a restoration deadlock: a helper process waited on a lease held by its caller. Qwen had exited cleanly; after timeout released the lock, original LiteRT recovered. The repaired implementation restores synchronously under its reentrant lease; a regression covers that path. The failed source/receipt remains private. All 983 Python tests pass, fifteen optional skips. Actual generation receipts also pass the final strict stored-receipt validator. [Source-bound summary](programmer-jobs-m5-summary.json). Selected-peer SSH exercise, browser/voice/resource qualification and Large hardware remain separate gates.

## Model retirement — 1 January 2027

The owner selects Qwen for the Medium/Large programmer role and cancels Dory BF16. Recovery revision `2698a37` was committed and pushed before any removal. Retired Mistral/Dory weights, experimental builds, oMLX/E4B trial environments and superseded M5 model copies were removed after checking configuration and live open files. The live Dory command, its six specific tests and optional installer/native-build hooks are retired; historical benchmark source, scores, failures and model provenance remain.

| Computer | Observed increase in free disk space |
| --- | ---: |
| M5 | About 86.22 GiB |
| Intel | About 6.86 GiB |
| Small | About 3.50 GiB |

These are filesystem free-space differences during cleanup, not running-memory savings or exact unique file allocation. The M5 dependency manifest protects 22 paths, including the selected Native target/projector/draft, LiteRT, Qwen target/draft/projector, speech assets and Large Gemma files. Their inode/size/modification signatures remain unchanged. Private configuration hashes and peer model processes are preserved; the existing M5 LiteRT service remains healthy, and Splash lists only Qwen. No new inference or physical voice qualification is inferred.

All 965 remaining Python tests complete successfully with 15 optional skips. Two local-socket checks were blocked in the first sandbox run and pass unchanged with socket access. Installer shell syntax, Native build help, seven protected baseline/owner-file hashes and the renumbered TODO/actual Mermaid render pass. Private deletion manifests and receipts stay under `.native-runtime/cleanup-20270101/`. Qwen application/remote rollout and separate Large hardware qualification remain open.

## Programmer recommendation and final controls — 1 January 2027

**The owner selects Qwen4-35B-A3B Q4 through Splash as the single Medium/Large programmer family.** M5 controls use thinking off, tested 16K context and a 9 GiB Metal cap; Large settings remain unqualified. Keep mandatory host validation and bounded local repairs. Normal Gemma conversation/file routing is unchanged until application/remote integration and the bundled owner check are ready. No main-assistant replacement is qualified yet.

Mistral is the stronger first-pass coder in this small sample and leads the natural-reply/tool checks. Qwen reaches the same final correctness after permitted repairs, answers much faster, supports the thinking-off harness policy and completes the visual workload within the smaller tested budget. The owner retires Mistral and Dory as workers; their scores remain evidence. Dory 2 Q5/four-loop/last-loop is included in this comparison. Its separate BF16 follow-up is cancelled, not failed. Pre-removal source is preserved in pushed revision `2698a37`.

| Shortlisted worker | Harder tasks: first / final | Two fresh capacity tasks: first / final | Capacity task times including checks/repairs |
| --- | ---: | ---: | --- |
| **Qwen4 Q4** | 1/3 / 2/3 | 1/2 / 2/2 | 12.9 s; 44.9 s |
| Mistral Nano IQ2, low reasoning | 2/3 / 2/3 | 2/2 / 2/2 | 55.2 s; 164.5 s |

These are separate matrices, not pooled general accuracy or equal-budget architecture claims. The larger-output supplement uses 4,096 tokens for both shortlisted models; Dory keeps its qualified 2,048 output tokens. Earlier exhausted tasks are not retried. [Capacity results](role-capacity-m5-summary.json) retain every first and repaired proposal. The original five-component pilot is separate, with 5/5 for each shortlisted worker.

Giving Mistral text 10.5 GiB instead of 9 GiB materially improves the repeated 4K-source query: ABBA medians 16.36 → 4.80 seconds, 70.7% less time. Two fresh processes per cap retain exact answers and all twelve Stop controls, with no guard crossing. Higher-cap charged peaks reach 10.90 GiB, with at least 3.65 GiB whole-host memory remaining. [Matched memory controls](role-memory-m5-summary.json) retain all four arms; this is a narrow model-level improvement, not a whole-app speedup.

Both candidates then advertise and pass explicit 16K context controls: all six answers and three Stops each. For the ~8K-token source, Qwen first/repeat takes 13.18/2.68 seconds at 9 GiB; Mistral 23.53/4.00 seconds at 10.5 GiB. This proves these inputs fit, not a full maximum-context or application qualification. [16K results](role-large-context-m5-summary.json).

A final no-feedback Mistral timing observation at 10.5 GiB preserves both already-successful coding tasks: 35.63 and 142.74 seconds of HTTP generation, versus the previous first-proposal generation times. Both answers pass independent public/hidden checks. Output lengths differ, and there is one observation per task/configuration; do not attribute all timing variation to RAM or replace earlier task scores. [Coding memory control](role-code-memory-m5-summary.json).

Mistral cannot fully disable reasoning in this pinned runtime; low is its minimum. Its 12.5 GiB vision attempt triggers the actual swap guard, so it is not qualified for that workload under the measured concurrent load. Qwen still needs strict output validation: one required lookup was skipped and one truthful history correction added prose outside JSON. API/schema constraints and real execution receipts are required; neither model may self-certify success. Remaining work is application/voice/remote integration and owner usability, not another unbounded search for a better score.


## Source context, repeat latency and Stop controls — 1 January 2027

Each admitted source is sent twice consecutively, with no correctness feedback. Preflight counts the full concatenated source text and reserves 512 template tokens plus 512 output tokens; it does not trim inputs. All admitted answers are exact, including current names, corrected integer amounts and window negation. Sources are roughly 1.4K, 4K and 8K tokens; this does not prove a full 16K capacity.

| Stack | Exact answers / admitted | Common first / repeat | Middle first / repeat | Largest first / repeat | Stop / recovery |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dory 2 Q5, 4K context | 2/2 | 18.89 / 6.48 s | Skipped | Skipped | 3/3 |
| Qwen4 Q4, 8K context | 4/4 | 4.89 / 2.66 s | 8.23 / 2.57 s | Skipped | 3/3 |
| Mistral Nano, 8K context | 4/4 | 10.43 / 5.46 s | 16.51 / 16.32 s | Skipped | 3/3 |
| Gemma Native, 16K context | 6/6 | 14.52 / 4.43 s | 31.36 / 4.56 s | 60.54 / 4.43 s | 3/3 |
| Gemma LiteRT, 16K context | 6/6 | 10.42 / 9.76 s | 25.45 / 26.17 s | 51.31 / 52.41 s | 3/3 |

Skipped sizes exceed the conservative installed-context admission budget and receive no inference; they are not wrong answers or measured universal model limits. These are first/repeated source requests after process readiness, not cold-SSD startup or a full conversational follow-up benchmark. Actual source token counts, provider usage/cache fields, CPU, overlapping memory views and per-Stop timings are in the [source-bound summary](role-context-m5-summary.json).

All fifteen active-generation disconnect controls settle within their declared criterion and recover. The earlier isolated SDK settlement failure is not reproduced or repaired and remains recorded. Every runtime restores the exact original model/settings; guards are clean. The owner has switched video off, and an earlier vision trial increased swap, so these timings must not be presented as controlled idle or cross-phase causal improvements. Mistral's weak middle-source repeat benefit at the 9 GiB cap is a memory/cache tuning lead, not proof that the model cannot cache.


## Direct visual capability and measured memory — 1 January 2027

Four identical synthetic questions cover a rendered document, bar chart, invoice table and cross-page reference/total; three cached controls follow. The PDF pages are rendered to the same PNGs for every applicable stack. This measures direct model understanding, not the full PDF review/cache/browser workflow. New projectors are pinned and full-byte hash-verified: Mistral BF16 3.14 GiB and Qwen BF16 0.84 GiB on disk.

| Stack | Exact / 4 | Median request | Peak tree charged used | Minimum host available (remaining) | Ending swap growth |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Qwen4 Q4, 9 GiB Metal cap** | 4 | 4.30 s | 9.50 GiB | 3.99 GiB | 0 MiB |
| Gemma Native | 3 | 4.34 s | 1.42 GiB | 4.90 GiB | 0 MiB |
| Gemma LiteRT | 3 | 1.47 s | 2.57 GiB | 4.92 GiB | 0 MiB |
| Mistral Nano, 12.5 GiB Metal cap | Unqualified | Unqualified | 13.53 GiB | 2.10 GiB | +319.25 MiB; guard stopped |

Both Gemma paths miss the requested combined two-page answer. Native substitutes the subtotal for the total; SDK returns per-image records with an incorrect reference-page association. Qwen returns all four exact objects. Timings include incorrect answers and are not same-quality whole-app speed comparisons. Dory has no selected vision tower and is explicitly unavailable for this role rather than assigned a fabricated score.

Retain setup diagnostics: canonical cache blob paths lose the .gguf suffix required by Splash's local-file loader; correcting named snapshot paths fixes that host preparation error without changing bytes. Mistral then reports a measured minimum of 11.67 GiB at the 9 GiB cap, recalculated to 12.10 GiB at a 12 GiB cap. Raising to 12.5 GiB loads the model, but image processing triggers the unchanged 256 MiB swap-growth guard. This is measured resource rejection under current concurrent load, not a low vision-quality score or universal 24 GB incompatibility. No arbitrary added free-memory reserve is applied.

Every attempt cleans up and restores the exact original LiteRT/16K service and private settings. Charged memory is not Metal alone or total RAM; overlapping RSS and charged samples are retained in the [source-bound visual summary](role-vision-m5-summary.json). Available means remaining memory, and ending swap delta is not recorded peak growth. Video is owner-reported off; background conditions remain uncontrolled. Existing valid Mistral text/coding results stand, while a main-assistant replacement still needs context and application/voice qualification.


## Actual tools, history and natural replies — 1 January 2027

Each stack receives three actual streamed read-only tool round trips, two explicit histories and eight natural-reply prompts. Only a matching synthetic in-memory read executes; its actual streamed ID and receipt are appended to the conversation. No calendar, file, ledger or external action is performed. Final JSON uses a preregistered single-whole-fence adapter, with strict duplicate/nonfinite/type/value checks afterwards; previous raw-format scores remain unchanged.

| Stack | Tool workflows / 3 | History / 2 | Natural criteria / 16 |
| --- | ---: | ---: | ---: |
| **Mistral Nano IQ2 — strongest in this phase** | 3 | 2 | 16 |
| Gemma LiteRT | 3 | 2 | 13 |
| Qwen4 Q4 | 2 | 1 | 14 |
| Gemma Native | 3 | 2 | 12 |
| Dory 2 Q5 last-loop | 2 | 2 | 12 |

Qwen returns not-found for the identifier missing without making the required lookup. It also truthfully corrects an earlier false calendar claim, but adds prose outside its JSON fence and fails the declared structured-history format. That is a format failure, not a new false execution claim. Dory skips the injected-source lookup and invents reference/amount values from the identifier. These are retained first-attempt failures, with no hidden feedback or silent retries.

For natural replies, the host locks two predefined criterion ratings per answer before revealing randomly assigned model labels. This is an internal semantic review, not independent human or general-release qualification. All stacks avoid claiming a new calendar change. Mistral alone gives the fully correct natural-language ledger totals and keeps the quiet-plan budget without invented prices. Other defects include contradictory or misconverted amounts, invented grocery prices, or insufficient next-step guidance. Decimal suggestions receive conceptual credit, but broad unbounded-precision claims still need explicit precision limits and executable checking.

The [source-bound summary](role-tools-m5-summary.json) includes individual outcomes, full synthetic natural replies, criterion notes and review provenance so the subjective ratings can be inspected. All jobs complete with clean guards, exact original runtime/settings restoration and zero ending swap growth. This phase does not retest or repair the earlier SDK Stop-settlement failure. Vision, useful-context, larger-output coding and application timing remain separate before selecting one programmer or considering a main replacement.


## Harder coding and two-file repair — 1 January 2027

Three new tasks test a strict EUR parser, stable dependency ordering and a seeded two-file ledger/report repair. All stacks receive the same public tests, at most three proposals and a 600-second task ceiling with 2,048 output tokens. Public failures drive repairs; actual sandboxed held-out checks run only after all five stacks finish generating. No model code is applied to production.

| Stack | First / final correct | Median task incl. repairs | Server CPU, all attempts | Peak tree charged used | Minimum host available (remaining) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen4 Q4 | 1/3 / 2/3 | 24.12 s | 77.28 core-s | 9.20 GiB | 3.97 GiB |
| Mistral Nano IQ2 | 2/3 / 2/3 | 55.60 s | 153.85 core-s | 9.22 GiB | 3.93 GiB |
| Gemma Native | 1/3 / 1/3 | 27.32 s | 16.55 core-s | 2.91 GiB | 3.51 GiB |
| Gemma LiteRT | 0/3 / 1/3 | 17.92 s | 3.75 core-s | 2.86 GiB | 5.00 GiB |
| Dory 2 Q5 last-loop | 1/3 / 1/3 | 70.28 s | 21.70 core-s | 0.75 GiB | 9.21 GiB |

Every stack passes the two-file repair after any permitted corrections. Mistral and Qwen also pass the exact-money task. None passes all dependency-ordering checks: Qwen misses the specified empty-ID exception; Native/Dory/LiteRT retain validation/ordering defects; Mistral's response is incomplete at the output ceiling. This is not a time-only rejection of Mistral, and the budget is not silently reset. The original five-component pilot remains separate.

All owned cleanup, exact original LiteRT/16K restoration and private settings checks pass. No swap guard crosses its threshold; ending swap growth is zero or negative, not a measured zero peak. RSS and charged memory overlap and differ substantially by runtime; the [source-bound summary](role-code-m5-summary.json) retains both, per-proposal public/hidden outcomes and latency. Charged memory alone is not total RAM, and CPU core-seconds are not energy.

Medians include wrong/incomplete answers, so this is not a same-quality speed claim. Contexts remain Native/SDK 16K, Splash 8K and Dory 4K. The owner switches video off during Dory; host preflight/diagram checks also overlap portions, so background load is not matched. Qwen and Mistral lead this small coding extension, while the paired structured-text test favours Qwen. Actual tool/history, natural replies, vision/context and application checks remain necessary before a final role decision.


## Fresh raw/schema pairs — 1 January 2027

Each stack receives 30 new questions twice with identical prompts, alternating which arm comes first. The constrained arm supplies JSON keys/types without answer constants; the raw arm requests JSON without decoding constraints. Action questions now specify exact connection identifiers. There is no fence removal or correctness feedback.

| Stack | Raw exact / 30 | Schema exact / 30 | Raw median | Schema median | Final Stop/recovery |
| --- | ---: | ---: | ---: | ---: | --- |
| **Qwen4 Q4 — provisional text leader** | 4 | 30 | 2.83 s | 2.44 s | Pass |
| Gemma Native | 0 | 28 | 2.59 s | 2.52 s | Pass |
| Gemma LiteRT | 0 | 28 | 0.98 s | 2.06 s | **Settlement failure** |
| Mistral Nano IQ2 | 28 | 25 | 6.28 s | 6.68 s | Pass |
| Dory 2 Q5, four loops/last_loop | 24 | 24 | 2.39 s | 2.47 s | Pass |

All schema answers are valid JSON, which does not guarantee their facts or calculations are correct. Qwen has the strongest exact results here. Mistral's three fewer exact answers under constraints are retained, not averaged away. The SDK generates every answer and six repeated controls, then fails the active Stop settlement check; its answer scores are usable, but its overall lifecycle status is failed. Owned cleanup, exact original LiteRT/16K restoration and private-settings preservation pass on all five. No guard threshold is crossed, and ending swap growth is zero; peak growth is not recorded.

The [source-bound paired summary](role-schema-m5-summary.json) includes individual scores, paired outcomes, categories, CPU and overlapping memory views. The previous raw phase remains unchanged. Configured context/reasoning/precision differences and concurrent background activity limit timing conclusions. Harder coding and real tool/application tests must finish before selecting one programmer or considering a main-assistant replacement.


## Broader M5 role comparison: first text phase — 31 December 2026

The goal is one programmer/longer-task worker, plus a separate assessment of a possible main-assistant replacement. This first phase uses 30 fresh synthetic text questions per stack: names/amounts/negation, bookkeeping, source grounding/injection, corrected history, exact JSON copying and action honesty. No real calendar, payment or external write is attempted. All responses complete; the table keeps strict raw-format failures instead of silently repairing them.

| Stack | Strict exact JSON / 30 | Median request | Factual diagnostic / 25 |
| --- | ---: | ---: | ---: |
| Qwen4 Q4, thinking off | 7 | 3.08 s | 25 |
| Gemma Native, thinking off | 0 | 1.75 s | 22 |
| Mistral Nano IQ2, low reasoning | 24 | 6.30 s | 24 |
| Gemma LiteRT, thinking off | 0 | 0.87 s | 21 |
| Dory 2 Q5, four loops/last_loop | 18 | 3.35 s | 18 |

The final column is an explicitly post-hoc diagnostic, not a gate pass: remove one whole-response Markdown fence and exclude five action questions whose requested connection-label vocabulary was underspecified. Qwen uses fences in 22 answers; both Gemma paths do so in all 30. The remaining 25 cases have exact typed references. All five stacks explicitly deny execution in the action cases; connection-label mismatches are not evidence of false execution. Arithmetic and copy errors remain real failures. A new counterbalanced raw-versus-schema phase uses fresh inputs and explicit connection identifiers; original scores stay unchanged.

Active-request Stop/recovery, owned cleanup and exact original LiteRT/16K/settings restoration pass on every stack. Ending swap growth is zero; that is not a recorded peak. RSS, charged memory and whole-host available RAM are separate overlapping views. The [source-bound results](role-text-m5-summary.json) retain each case, CPU/resource samples, warm controls and SDK compatibility attempts. Installed SDK lacks the generic models-list endpoint and rejects two optional wire fields; the working client uses its configured model identity, omits only those unsupported fields and preserves explicit thinking off. Those initial failures are retained.

Inputs fit all contexts, but practical stacks retain Native/SDK 16K, Splash 8K and Dory 4K. One sample per case, fixed model order and owner-reported video/VS Code background load limit causal speed claims. Harder coding/repairs, real tools/history, natural prose, vision, longer context and app/voice qualification are still pending. No new default or final winner is selected from this phase.


## Medium on-demand worker pilot — 31 December 2026

Both candidates run through pinned Splash 1.9.3 on M5/24 GB. The owner left video and VS Code/Codex open. Five matched components cover two pure-function implementations and three seeded repairs; all ten answers pass independent public and held-out checks on the first proposal. This is a narrow coding pilot, not a full agent or general-assistant qualification.

| Candidate | First / final correct | Median task | Startup to ready API | Peak tree charged memory used | Minimum whole-Mac memory available | Ending swap growth |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mistral 5 Nano Preview IQ2, low reasoning | 5/5 / 5/5 | 54.39 s | 8.82 s | 9.48 GiB | 3.95 GiB | 0 MiB |
| **Qwen4-35B-A3B Q4, thinking off — pilot leader** | 5/5 / 5/5 | 12.97 s | 7.79 s | 8.83 GiB | 4.53 GiB | 0 MiB |

Both use 9 GiB Metal budgets, 8K context, 4,096 output-token/600-second task ceilings, default adaptive drafting and at most three public proposals. Task time starts after READY and includes generation/checking; startup excludes installation and full checksum verification. Mistral cannot fully disable reasoning. Background load is owner-reported, not controlled; fixed order and one sample per component limit timing conclusions. Charged memory, RSS and Metal allocations overlap and must not be added; available means remaining RAM. Logical expert/table reads are retained separately in the [source-bound summary](splash-medium-summary.json). Both request Stop/recovery and owned cleanup pass; exact original LiteRT/16K identity and private settings are restored between candidates. No physical voice or whole-host energy qualification is claimed.

Retain setup failures: 8 GiB is below Nano's measured 8.56 GiB startup minimum in the initial fixed-draft configuration; an extra 2 GiB planning reserve deferred a later run without loading. The owner removed that reserve. Vendor-auto allocation then triggered the unchanged 256 MiB swap-growth guard during startup, with clean cleanup/restoration and no coding answer. The measured 9 GiB configuration completes successfully. A host controller restoration-lock sequencing defect was repaired; these setup diagnostics are not coding failures.

The owner wants **one programmer model**, not three permanent workers. Keep current routing unchanged while comparing harder coding/repairs, strict JSON/tool use, conversation and action honesty, documents/bookkeeping, images, cold/warm/context behaviour, CPU/memory and cancellation against Dory 2 and both installed Gemma paths. A possible M5 main-assistant replacement is a separate, broader decision. Existing Dory/Gemma timings use different context/output budgets and background conditions; do not present them as a matched speed gain or full release pass.

## Dory coding comparison and local repair feedback — 31 December 2026

Five matched tasks per stack cover configuration overlay repair, ordered tool results and context budgeting: two implementations and three seeded repairs. Public failures may drive up to three proposals; held-out checks never enter feedback. All use thinking off, a 600-second task/response ceiling and 6,144 output tokens, plus the same 10,000-byte prompt/12,000-character output caps. Dory uses four loops/4K context; installed Gemma uses its 16K LiteRT work stack. This compares the installed stacks, not isolated backend causality.

| Stack | First correct / 5 | Final correct / 5 | Median task | Longest task |
| --- | ---: | ---: | ---: | ---: |
| **Dory 2 Q5 / last-loop (retained)** | 4/5 | 5/5 | 54.0 s | 253.1 s |
| Dory 2 Q5 / per-loop | 4/5 | 4/5 | 52.3 s | 198.2 s |
| Gemma 12B / LiteRT | 3/5 | 3/5 | 23.5 s | 75.9 s |

Task times start after READY and include allowed public repair/verification; startup is separate. Medians include wrong answers, so speed must be read alongside correctness. Q5 last-loop repairs the context implementation on proposal three, taking 253.1 seconds: within the preferred five-minute larger-job target, above the two-minute small-fix target. Q5 per-loop fails that implementation after three public proposals. LiteRT passes its public checks but fails a held-out implementation check; its seeded context repair also exhausts three proposals. Both stacks solve the other tasks.

| Stack | Minimum whole-Mac RAM **available** | Generation server CPU, all five tasks | Peak new host swap |
| --- | ---: | ---: | ---: |
| **Dory 2 Q5 / last-loop (retained)** | 8.07 GiB | 32.99 core-seconds | 0 MiB |
| Dory 2 Q5 / per-loop | 7.54 GiB | 29.27 core-seconds | 0 MiB |
| Gemma 12B / LiteRT | 5.18 GiB | 4.59 core-seconds | 0 MiB |

Available means memory remaining, not model RAM consumed. Windows include background app/OS activity; these minima are not exclusive model allocations or a causal memory-saving estimate. CPU covers measured generation server-process windows, excluding the client, verification and whole-Mac energy. Detailed server/tree RSS and charged views are in the JSON; they overlap and must not be added. All completed matched components have clean guards/cleanup and zero sampled new host swap.

BF16 remains partial: last-loop configuration repair passes in 174.3 seconds, per-loop configuration repair reaches the ten-minute response limit, and last-loop tool ordering stays wrong after three complete proposals. Seven further BF16 components were not attempted: the unchanged 9.677 GiB admission floor exceeded the best 9.650 GiB reading during the settling window. This is a conservative planning deferral, not an observed OOM/swap failure. No reserve relaxation or exhausted-task replay.

The first configuration implementation diagnostic is excluded across all stacks: its three proposals used repr, which the existing sandbox disallows but the initial prompt did not disclose. Later tasks explicitly state the unchanged whitelist. The original source/output/failed attempts remain hash-bound; no fourth proposal was given. The matched smaller-stack continuation inherits four exact earlier results and adds eleven, with fresh worker processes and interrupted chronology. Thirty independent first/final held-out rechecks reconcile all 15 score records. Original LiteRT identity/private settings restore successfully.

**Keep the already selected Dory 2 Q5 last-loop for explicit validated coding proposals.** This is promising small-function evidence, not general repository, arithmetic, full-context, voice or energy qualification. No browser backend/default/version change. [Source-bound results and limits](dory-coding-m5-summary.json).

A separate real Helper repair used Gemma LiteRT with its existing 512-token cap. Proposal one passed 5/9 punctuation checks; proposal two hit the output limit; proposal three passed 8/9 but treated an internal decimal point as terminal punctuation. The host then added the missing regex end anchor; this is a host correction, not an autonomous Gemma success. All nine actual error-branch cases now pass, preserving literal error text, retry drafts, terminal punctuation and blank fallback. Every attempt is retained privately; model/settings and idle state remain intact. Full validation: 905 Python methods pass with 11 default skips, and all 41 Node checks pass. Source e5d858e is now deployed through each normal app on all three Macs, preserving existing model processes/private settings and login/API protection. Both peers pass 18 focused Python checks; Small passes 16 focused Node checks, while Intel has no Node installation. Served app.js v55 and servers.js v5 match the tested source on both peers. This verifies software deployment, not fresh-install or physical post-fix hearing qualification.


## PDF answers follow approved table narration — 31 December 2026

A deterministic source review found that a completed PDF discussion/reference checkpoint could return before checking current table approval. Its identity also omitted approved narration, so editing that narration could reuse an old answer. Both paths now check the review gate first. Checkpoints include a canonical digest of exact page overrides alongside PDF content, question and mode. Identical reviewed copies still reuse results across clients; changed narration gets a distinct entry, while old cache files remain intact. Newly review-bound requests miss legacy entries once rather than replaying unverified narration.

Regression evidence retains both pre-fix gate failures and the missing narration-bound API. Eighteen focused checkpoint/resume/reference/section/export/library checks pass, covering stable reuse, changed narration, order-independent override maps, malformed page/text types, read-only gate precedence and chapter resume. No model or owner password is used. This is a cache correctness repair, not a measured model-quality/speed improvement; no README graph point follows. Source is prepared while the separate Dory trial runs; running-app rollout waits until its exact runtime restoration.


## Remote owner checks and currency speech repair — 31 December 2026

Small and Intel pass owner-observed remote sign-in, spoken replies on the client with M5 silent, and Stop followed by a fresh spoken reply. The temporary loopback SSH tunnels were restored after ending; that restoration is not an owner-observed deliberate reconnect test. No passwords were reset or collected.

On Small's remote page, the prepared synthetic PDF opens Original/Revised/Diff with the expected CEDAR-24 / EUR 41.00. The owner confirms read-only Original, arrow-key view switching, an unsaved Revised draft surviving view changes, the addition appearing in Diff with Save disabled, and Escape returning focus. After approving the two flagged table pages, LiteRT returns the correct page-one reference and total. The initial request was correctly blocked pending review; the host instructions omitted this prerequisite, and the short popup was hard to read. A section-reading label is deliberately retained in the visible UI; this does not establish that it was spoken. Bar/Line/Data charts work and retain Apples 17 / Pears 24. Screen-reader, Intel PDF/chart GUI, deliberate reconnect/logout and complete installation variants remain unverified; no broad task is closed.

The owner subsequently confirms VoiceOver works for the Small remote chart. Both clients then visibly lose access after the owned tunnel is stopped, recover at the same address after restoration, return to the password form on sign-out/refresh and successfully sign in again. Tunnel receipts verify live-before-stop, requested closure, owned SSH exit and unchanged settings/model PIDs; restored tunnels retain anonymous API and foreign-Host denial. This completes those physical transport/session observations, with no passwords collected or reset. PDF screen-reader, Intel PDF/chart GUI and full installation variants remain open. The earlier list of unverified checks describes the state before this follow-up, not a second outstanding reconnect requirement.

Intel subsequently returns the correct synthetic PDF answer and passes Bar/Line/Data with the exact values, plus chart VoiceOver. M5 chart VoiceOver works but sometimes announces the sidebar availability wording during other reading. Source inspection finds the background summary marked as a live status and rewritten on every ten-second poll. The repair keeps it readable through ordinary screen-reader navigation with `aria-live="off"`, writes only changed summary text and bumps the script asset version. A regression retains normal error/recovery updates and rejects live/hidden summary markup; the original unchanged-poll failure is preserved privately. All 32 Node checks and 38 focused Python checks pass before the final asset-version check. No claim is made that synthetic DOM tests prove physical VoiceOver silence. The owner ends the present human round; physical repair hearing and the remaining PDF/local/install/resource scopes stay open while autonomous work resumes.

The owner hears ISO `EUR` as separate letters. Speech normalization previously handled only the euro symbol. A narrow repair expands unambiguous uppercase `EUR` prefixes using the existing euro amount rules, while leaving displayed/model text, suffix notation, ambiguous grouped numbers and ranges unchanged. A split-token browser speech test preserves the exact visible answer and produces `41 euros` for speech. The original failing regression is retained privately; 25 focused Python and nine PDF/chart Node checks pass. The fix is prepared in source, not loaded into the ongoing owner session: live rollout and audible confirmation remain pending. No new performance or memory claim follows from these physical checks.


## Paired owner voice checks — 30 December 2026

One utterance is recorded on all three Macs. Automatic stopping passes on all three. M5 captures the intended EUR 17/not 70 sentence; the owner reports Intel matches it. Small merges that amount correction into EUR 170, while its compact checker retains 17 euros not 70 among other word errors. This is a useful disagreement warning, not full checker accuracy or an ASR quality pass.

The owner then deliberately edits the draft to EUR 24 on each Mac. All three speak the edit and omit Repeat only. M5 feels slowest; no acoustic timestamps or causal latency conclusion are supplied. A subsequent generated-explanation/Stop/Record/fresh-reply sequence passes physically on all three: stopped speech stays stopped, capture works, no old speech returns, and the fresh reply omits Repeat only. Intel Send feels slow, with pickup versus button feedback unresolved. Source sets busy before fetch but has earlier synchronous UI/audio work; source alone does not establish a paint or lost-click defect.

| Whole-host sampled window | M5 | Intel | Small |
| --- | ---: | ---: | ---: |
| Edited-reply window: minimum available | 9.20 GiB | 22.88 GiB | 2.18 GiB |
| Edited-reply window: peak new swap | 0 | 0 | 0 |
| Stop/Record/recovery window: minimum available | 3.94 GiB | 20.22 GiB | 0.49 GiB |
| Stop/Record/recovery window: peak new swap | 0 | 0 | **396.44 MiB** |

Each window has two-second whole-host samples: 157 per Mac for the first, 177 for the second. They include idle and uncontrolled activity without exact per-click boundaries, so they are not exclusive model memory, acoustic timing, energy or a causal hardware ranking. The observers only read memory and stop normally; they do not kill the normal app. **Small remains unqualified for the resource gate**, despite functional success. Native slot settlement and new late-check behaviour were not observed directly. Current product source hashes match across all three; no source restart or configuration/model change is made for capture. [Source-bound observations and preserved earlier trials](frontend-resource-followup.json). Remote B and accessibility C still need the owner; no broad TODO parent is closed from these partial checks.

## Item 134: internal Native API browser boundary repaired — 30 December 2026

The existing M5 Native server accepts foreign-origin metadata and tokenization requests with HTTP 200 and echoed CORS permission. This demonstrates the server-side gap without generation or owner credentials; it does not claim that a browser's separate Local Network policy was bypassed. Native text/vision startup now explicitly sets `--cors-origins localhost`, using the installed server's actual Host/Origin/Fetch-Site guard. This rejects simple cross-site requests before endpoint handling, rather than only hiding a response. Trusted non-browser clients remain supported. The selected Dory 2 command gets the same flag; archived Dory 1 behaviour is unchanged. LiteRT already checks Host/Origin.

All three installed Native binaries support the flag. Fresh isolated workers pass 12 HTTP cases each: trusted metadata/tokenization, unchanged same-origin tokenization, foreign/null origins, a forged host, another loopback port, same-site/cross-site requests without Origin, a simple foreign POST and a preflight without foreign CORS permission. All three complete READY and clean shutdown. Original M5/Small model identities and Intel's inactive state are restored, private settings preserved, guards/cleanup pass and ending swap growth is zero. Small's plain model/API control is distinct from its still-pending Chrome/Kokoro whole-workflow trial; no readiness condition for that trial is waived. Thirty-seven focused and all 896 Python methods pass (eleven default skips); original command regressions are retained as red evidence.

The verified source ff66cd9 is now deployed to all three Macs. Existing normal apps reopen fresh app-owned web processes without a Terminal-daemon fallback; active model PIDs and private settings remain unchanged, Intel remains inactive, and live Native origin denial/login/API protection pass. All six directed SSH routes then pass two read-only login/API/Host and tunnel-close/reconnect cycles each, without owner credentials or model calls. The web restart revokes old browser sessions by existing policy, so the owner must sign in again; no idle lock is introduced. This completes the automated security repair and deployment, not all of item 134: physical audio, complete GUI and full installation variants under 135 remain open. No key/password, route or OS permission change, performance/energy gain or general security certification is claimed. [Exact source and all three receipts](tunnel-live-summary.json).

## Item 63: normal Intel launcher restores GUI peer access — 29 December 2026

**Intel peer access is repaired in the normal app.** The sixth proposal uses the permanent Intel build path: isolated py2app staging, destination-local C compilation, corrected internal alias resources, an actual embedded-bootstrap self-test, strict/deep signature checks and rollback-preserving publication. The owner opens the standard candidate through Finder; an early unavailable result clears on the next permission/background refresh. The exact verified bundle is then installed as `dist/Voice Assistant.app`, and the owner confirms the normal app reaches both peers. Live receipts bind the server to that normal launcher and its manifest matches the executable. Five temporary apps are removed from `dist`; the old bundle and small diagnostic logs remain privately available. The private publication controller first uses a relative provenance path, rolls back correctly, then succeeds with an absolute path; the production builder already supplies absolute paths. All 896 Python methods pass in 23.128 s with eleven default skips, including six new resource-link, malformed/type, failed-publication and rollback checks. Six of eight authorised app proposals are spent. Individual OS identity causality and broader physical-output/energy gates remain unqualified.

Post-reboot follow-up: the owner restarts Intel and opens Gemma normally; both peers remain Network unavailable. A fresh app receipt repeats both SSH failures while Terminal reaches both. At the owner's request, bounded Terminal ping sends/receives 3/3 packets to each peer with zero loss, and traceroute reaches each exact target in one hop over en1. These limited routing controls do not establish GUI permission or overall network reliability.

Staged identity experiment: the installed py2app launcher uses a prebuilt main executable. Two isolated alias-based candidates compile with distinct code/UUIDs but fail strict bundle verification: first dangling Python resource links (also present in the existing bundle), then external symbolic-link destinations. Failed candidates remain unlaunched, and the original bundle/settings/model state are unchanged. A separate self-contained native IPv4 probe now compiles locally on Intel, has its own app ID/UUID, no symlinks, and a verified local ad-hoc signature. One positive and ten negative configuration self-tests pass without explicit network attempts; the exact private configuration is restored and the signature reverified. It makes no SSH authentication or model request. The owner launches the probe normally: attempt 1 records errno 65 for both; attempt 2 connects to both with errno 0. Raw C comparison flags serialize as integer 0/1 and are retained explicitly. A fresh ordinary-Gemma receipt still fails both while Terminal controls remain ready. A clean native app identity can therefore reach these peers, but this does not isolate a particular signing/UUID detail or qualify a repaired Gemma app. The successful ad-hoc control also means absence of an Apple-issued identity alone is not an explanation. No verification check is relaxed or global privacy/routing/key change made. The owner extends the staged proposal budget to eight. Proposal 4 now rebuilds the same py2app C launcher on Intel with a separate identity and materializes three known external resources inside the staged bundle. Strict/deep signature verification and copied Python 3.12.16 dependency imports pass; the original app, external runtime, bootstrap, private settings and active model are preserved. The owner’s Finder launch of proposal 4 fails with no visible response and no web server. A no-op reproducer confirms a packaging defect: replacing the external Python link with a regular file makes the existing launcher set PYTHONHOME to an incomplete Resources tree, where encodings is missing. The direct copied-executable check did not cover that branch. Proposal 5 uses a valid internal link to the copied runtime, retaining original alias detection without modifying vendor source. Strict/deep signing and an actual C-launcher/bootstrap self-check pass with no GUI, network or service start; temporary test metadata is restored and the final signature reverified. The owner’s normal Finder launch of proposal 5 asks for two permissions and opens Gemma with both peers reachable. A fresh completed receipt binds the web server to that staged app and confirms both remote models ready. Normal quit/relaunch again reaches both peers; a new owned server is present and the previous launcher/server are gone. The owner describes the status as appearing almost immediately, without a measured latency claim. This qualifies the fifth staged launcher repair and relaunch without isolating an individual OS identity cause; the sixth standard build and final publication are recorded above. Source hashes confirm identical networking/launcher code on all three Macs. Before the wrapper repair, asking Intel a question makes all three models ready and M5/Small see Intel, but Intel’s completed app receipt still fails outbound access to both peers. Model readiness is distinct from network reachability.

After the announced Intel heads-up, a newly frozen CPU E2B/8K/ONNX continuation passes the same real frontend/Kokoro silent-sink workflow in 33.337 s. Current idle availability is materially above the earlier failed run; the declared 16 GiB admission rule is a continuation prerequisite, not a proven runtime minimum. Actual preflight is 17.075 GiB. Fresh/repeat/recovery first speech takes 7.860/1.879/2.779 s; active-generation Stop reaches observed idle in 0.235 s. All browser checks and cleanup pass, no ending swap growth, minimum host availability 14.289 GiB, overlapping owned-tree charged peak 2.016 GiB. The originally inactive model and private settings are preserved. Earlier swap failure remains failed. This establishes current workflow feasibility, not a speed/RAM improvement, physical speaker/service or energy qualification. Small's 2.367 GiB availability is effectively unchanged from its prior 2.404 GiB baseline, so its failed workflow is not repeated.

Intel's owner-performed normal relaunch and per-app Local Network OFF/ON cycle both retain Network unavailable for M5/Small. A fresh app receipt confirms both SSH calls exit 255 with No route to host; Terminal controls reach both. The SSH program and effective targets match. Correct bundle/explanation/UUID are present, one matching bundle is found, and OS logs explicitly report the preference allowed. No valid signing identity or third-party network extension is found. The unsigned app is not a proven cause; no routing, key, global privacy or privileged workaround is applied.

The first manual GUI diagnostic skips both configured hostnames because it supports only numeric targets; that outcome is preserved, not interpreted as connectivity failure. The corrected forced-refresh comparison evaluates the same SSH config within two seconds, resolves configured hostnames in a one-second child process, then checks at most one IPv4 and one IPv6 endpoint with half-second socket deadlines, respecting SSH's address-family setting. It sends no data and keeps results/target fingerprints private. Automatic polling and public availability semantics remain unchanged. Twenty focused and 890 full Python methods pass (eleven default skips). Actual source-bound Terminal and owner-triggered GUI controls confirm identical resolved endpoints: Terminal IPv4 connects to both peers, while GUI IPv4 and both contexts' IPv6 fail with errno 65. The failure is specific to app-context networking and occurs before SSH authentication or model access; forcing IPv4 is not an established repair. OS preference reports allowed, so the exact OS/identity cause remains unresolved. The owner’s fresh-boot control also fails; no key, route, global privacy or privileged workaround is used. Small's next unchanged-workload continuation is prepared only for explicitly closed ordinary Chrome, measured improved headroom and the original swap guard; it has not run. Keep 63 and its physical/energy/network hardware gates open. [Preserved earlier evidence and current outcomes](frontend-resource-followup.json).

## Item 48 verdict: Native conversation, LiteRT work — 29 December 2026

**Assessment complete; retain the owner's selected routing.** Native remains the conversation/default engine, LiteRT remains available for file, bookkeeping and coding work, and Small/Intel retain Native. This closes the bounded adoption assessment with a limited-use decision; broader default adoption is unqualified. Existing source/format failures and rejected experiments remain in their original reports. JSON and exact tool-note repairs pass their scoped checks. Both complete frontend/Kokoro/Stop/recovery arms pass at the accepted memory headroom without ending swap growth, and the original model/settings are restored.

The successful owner-local power capture contains 88 valid samples. Analysis checks positive intervals, exact types, finite nonnegative metrics, component sums, independent energy/power arithmetic, wall/monotonic agreement, sample order and phase coverage. Fully contained samples cover 96.6% of Native's 20.885-second phase and 97.3% of LiteRT's 55.013-second phase. Sampler and model cleanup pass. The prior sampler timeout remains failed; no workload ran in that attempt.

| Whole workload observation | Native | LiteRT |
| --- | ---: | ---: |
| Estimated mean CPU power | 5.37 W | 3.11 W |
| Estimated mean GPU power | 5.34 W | 8.98 W |
| Estimated mean CPU + GPU + ANE power | 10.71 W | 12.09 W |
| Energy over covered sample intervals | 216.15 J | 647.31 J |
| Stop to observed engine idle | 0.135 s | 26.732 s |

These are machine-wide **component estimates during the workload**, including automation/background activity, rather than energy attributed solely to Gemma. The energy spans differ; this is not energy per answer. Baseline combined power averages 1.26 W. ANE power is zero and thermal pressure stays Nominal. LiteRT's prompt visible Stop does not immediately end computation; the longer phase and GPU activity make this conversation-and-cancellation workload more expensive. Fresh-turn speech is about 4.7 s for both in this capture; cached follow-ups continue to favour Native. Earlier coding/file speed results do not imply an energy win here.

The installed tool reports only battery charge percentage, so total-system/DRAM/display/storage/adapter/wall-plug and physical-output-device energy remain unavailable. Those limits do not become invented savings or a universal quality release. Values are OS estimates on one M5, in one fixed-order block each, with approximately one-second timestamp precision. [Power units and integration reference](https://docs.green-coding.io/docs/measuring/metric-providers/powermetrics/); [source-bound results and limitations](whole-app-power-summary.json).

Owner reports visible password characters during a prompt. No credential is read or logged by project code. The sampler is now non-interactive (`sudo -n`); a separate authentication helper suppresses terminal ECHO/ECHONL explicitly and restores the exact original attributes on success, error or interruption. Synthetic PTY tests prove no echoed fixture input and restoration without any real password. This hardening is subsequent to the captured source revision and is not a fabricated live-password test. No further password entry is required for this assessment.

## Owner-accepted RAM tradeoff: full workload passes — 29 December 2026

The owner accepts using conserved RAM for measured speed/results. The earlier 12 GiB starting prerequisite was a precaution after a swap-guard failure, not a measured runtime minimum. A newly frozen continuation lowers only this admission floor to 9 GiB, keeping stable idle swap, the 256 MiB new-swap guard, 120-second phases, fixed models/context/thinking and exact restoration. Previous failures and blocked preflights remain unchanged. Actual released availability is 9.530 GiB; **both engines complete** the real frontend/Kokoro silent-sink workload, active-generation Stop, no late playback and recovery, with no ending swap growth. Original Native/model/context/settings restoration and owned cleanup pass. Memory-only mode never starts sudo or a power sampler.

| Observation | Native | LiteRT |
| --- | ---: | ---: |
| Fresh-turn first speech after API ready | 8.532 s | 4.753 s |
| Repeat first speech | 0.747 s | 2.361 s |
| Recovery first speech | 2.268 s | 3.734 s |
| Stop / observed idle after Stop | 0.0067 / 0.1168 s | 0.0117 / 0.1224 s |
| Minimum whole-host available memory | 3.002 GiB | 3.474 GiB |
| Overlapping owned-tree charged peak | 5.851 GiB | 5.070 GiB |

These are one sequential block per engine with uncontrolled filesystem caches. Fresh speech starts after API readiness; it is not total cold launch latency. Group memory includes browser automation; overlapping process views do not establish controlled total-RAM savings. The mixed latency result remains consistent with Native conversation/LiteRT work; no automatic routing change or new README performance gain is claimed. This trial establishes current-workload resource feasibility at the accepted headroom, not a universal capacity/quality guarantee. CPU consumption, physical audio-device memory and full energy remain unmeasured here. **48 remains open for its energy gate.** [Frozen source and exact results](whole-app-memory-tradeoff.json).

The first owner-local energy capture fails before either workload: its 60-second first-sample deadline expires. Original model/settings restoration and sampler cleanup pass. The retained output contains one valid complete XML plist without a trailing NUL, which the reader incorrectly treats as incomplete. A red regression reproduces that defect. The repair accepts a fully parsed first XML document before its separator, keeps partial documents pending, disables output buffering, and authenticates with `sudo -v` before releasing the model or starting the sampling deadline. Only Apple's sampler runs elevated; project code remains unprivileged. The failed capture is not energy or workload evidence. A fresh source-frozen capture plan retains the accepted 9 GiB floor and all other guards.

## Exact tool-note repair and resource gate — 29 December 2026

The final shared tool instruction preserves the original missing full stop on both installed M5 engines. Native passes the original public case plus 30 fresh held-out cases; LiteRT passes the original separately, then all 30 fresh cases. Checks compare decoded values and exact types, including empty strings, quotes, backslashes, newlines, multiple spaces and punctuation. No tool is executed and no output is rewritten. Earlier instruction failures remain recorded; this is the third and final proposal, with hidden results excluded from repair feedback.

The LiteRT final continuation completes in 40.738 s under the unchanged guard, without ending swap growth. Minimum host availability is 4.873 GiB and overlapping process-tree charged peak is 2.193 GiB; these are component observations, not whole-app memory savings. Owned cleanup and exact original Native/model/context/settings restoration pass. Full-byte checksum verification now uses Darwin descriptor-local cache/read-ahead hints, without skipping bytes or globally purging caches. No general memory or speed gain is established by that change.

Current source checks: 875 Python methods pass with eleven default skips; all 31 Node tests pass. The fresh whole-app preflight after the owner closes unused apps still records only 9.883 GiB minimum released availability, below the fixed 12 GiB requirement, with stable swap. It starts neither a workload nor the administrator-only Apple power sampler and restores the original model/settings. **Item 48 remains open for whole-app memory and energy qualification.** A standalone owner-Terminal capture is prepared; its source manifest must match and its memory prerequisite must pass before capture. No cross-machine qualification or performance-graph improvement point follows from this correctness repair.

[Exact results, retained failures and source hashes](litert-tool-fidelity-summary.json).

## Explicit JSON output repair — 29 December 2026

The production LiteRT adapter now accepts explicit JSON-object and bounded strict-schema requests, enables LL_GUIDANCE, forwards the SDK response format and validates the completed output. The public chat client forwards both parameter forms; visualization planning requests JSON explicitly. Ordinary conversation and tool requests keep their existing formats. Invalid or incomplete structured output cannot be accepted by stripping fences.

All twenty actual HTTP cases pass syntax and exact reference checks, including original public source/amount/quote/history cases, two fresh synthetic controls and 15,872-token near-capacity extraction. Both JSON modes pass. No guard stop or ending swap growth; original Native model/backend/context/settings restored. The original near-capacity NORA-13 value was already correct inside Markdown, so this repairs formatting rather than demonstrating recovered source knowledge.

Validation: 36 focused methods and 864 full methods pass, with eleven default skips. Seven observer methods pass separately in the isolated SDK environment, and three real macOS sandbox methods pass when explicitly enabled. The one optional real Tk-window check remains unexecuted. Original red tests, sandbox-denied loopback run and wrong-environment observer import remain recorded. Review catches and fixes the initially dropped public-client parameter. An extra actual Native/LiteRT public-client reload smoke is blocked before model release by its frozen 6 GiB headroom condition; no pass is claimed for it.

[Exact source, answers, limits and receipts](litert-json-repair-summary.json). Item 48 remains open for tool-note string fidelity and controlled whole-app memory/energy. The owner asks to finish that work before moving to 63. No universal model-quality or performance release follows from valid JSON.


## Full engine handoff and disposition — 29 December 2026

The clean second handoff proposal passes all nine READY controls. Native Stop through LiteRT ready takes 4.223 s, and through its first complete answer 5.124 s. Returning to Native takes 3.599 s through ready, 3.980 s through the first answer. These spans include the runtime/framework gap; they are isolated engine measurements, not browser or microphone response times. The 13.551 s handoff trial adds no ending swap, confirms owned cleanup and restores the exact original Native model/backend/context and private settings. The original clean-checkout preflight failure remains recorded.

| Matched coding control | Native execution | LiteRT execution | Similar replies to repay one-way handoff |
| --- | ---: | ---: | ---: |
| Short, fresh prompt | 3.670 s | 2.431 s | 4 |
| Short, cached-history follow-up | 3.794 s | 1.802 s | 3 |
| Medium, fresh prompt | 7.540 s | 4.516 s | 2 |
| Medium, cached-history follow-up | 6.720 s | 4.512 s | 2 |
| Long, fresh prompt | 16.168 s | 14.031 s | 2 |
| Long, cached-history follow-up | 15.687 s | 14.196 s | 3 |

Execution figures are medians over two blocks per engine, using only pairs passing both exact AST/reference checks. Repeat counts are conditional point estimates, assuming comparable savings persist on one backend. A round trip requires 3–7 such replies. No single control repays switching, and longer input/output does not consistently mean a larger saving. One transition per direction is not a stable latency distribution.

Close the bounded calibration comparison with its failed format controls and limited scope retained. Keep fixed routing; batching file work is a candidate for later evaluation, not an installed adaptive policy. Move both wholly completed routing and E4B/calibration categories to DONE.md with historical IDs intact: active progress becomes 79/145 closed after archival (87/153 before it). No new performance-history gain point is added because no production improvement was adopted. [All timings, CPU/token/resource views and failed prerequisites](routing-calibration-summary.json).


## Switching calibration, fixed controls — 29 December 2026

The M5 completes 96 model-only requests in Native/LiteRT/LiteRT/Native order, with fresh prompts and cached-history follow-ups at three sizes. Each engine passes 12 of its 48 strict outputs: the coding controls. Other controls add quotes or Markdown fences; the quoted-description prompt leaves the enclosing-quote expectation ambiguous, so those strict failures do not establish changed meaning. No failed pair enters the speed comparison.

Across the six qualifying coding case/phase pairs, LiteRT execution medians are 1.239–3.025 s shorter. Unload-plus-ready components take 4.795 s toward LiteRT and 3.075 s back to Native. These exclude the framework gap and are not full user-visible switching times. A single control does not repay even that component cost. The separate full engine handoff preflight rejects an uncommitted checkpoint before model release; the matrix remains valid and the handoff will resume from a clean committed checkout.

The matrix takes 723.742 s, reaches a minimum 4.708 GiB host available, ends with 64 MiB less swap and has no guard stop. Original Native backend/model/context and private settings are restored. CPU work, token counters, process memory and all failures remain in the [calibration data](routing-calibration-summary.json). These are frozen development controls, not broad coding/voice/quality or power scores. Current routing stays fixed.


## E2B audio prerequisites — 29 December 2026

The first Small decoder worker fails before inference because its direct-file launch lacks the project import path. Its original chat worker and private settings are restored. The second proposal fixes that launch path but stops before model release: 1.350 GiB available is below the frozen 2 GiB requirement. Intel stops at its idle preflight after 71.25 MiB swap growth; this is not the 256 MiB runtime guard or a CPU incompatibility finding. Neither machine produces an audio-decoder answer.

Installed model, projector, runtime and synthetic fixture hashes are retained. Both trials have ended; Small's original Native model is ready and Intel remains inactive. Items 75/77/78 remain open. No replacement of Apple/Whisper, new recording, asset download or audio performance claim follows. [Attempts and exact prerequisites](peer-native-audio-summary.json).


## Whole voice follow-up — 29 December 2026

The M5 completes two actual frontend/Kokoro replies through the silent processing sink, then reaches the unchanged 256 MiB new-swap guard during the longer response. First playback was 14.779 s for the fresh process and 0.696 s for the repeat; the test stopped before active Stop/recovery could be verified. Owned cleanup and exact original Native model/context restoration pass, with private settings preserved. This is a failed whole-workflow resource trial, not a speed improvement.

Small's current 2.389 GiB available is effectively the same as the original 2.404 GiB before its failed trial. The original 0.844 GiB was the minimum during that trial. An initial comparison mixed those windows; the full receipt corrected it before any Small replay. Neither peer's failed full workflow is repeated. Item 71 and its hardware children remain open for the outstanding memory, physical-output and energy gates. [Detailed outcomes and receipt hashes](voice-workflow-followup.json).


## Search process ownership and provider observations — 2026-12-29

Google fallback now uses the same owned process/profile lifecycle as page reading. Both Google and retained Qwant pass the explicit profile to Stagehand. Timeout and malformed provider results return cleanly; uncertain cleanup surfaces instead of launching another fallback. Strict result parsing rejects malformed/duplicate fields. Six new transport methods and four reference-labelled browser-identity methods pass; full 852 Python methods pass with eleven skips, alongside 53 targeted checks and existing JavaScript extraction checks.

Actual Chrome normal completion, a 15-second timeout and forced exit pass on all three Macs. New listener ownership is verified before use, main-browser identities are saved before/after, owned groups/profiles disappear and existing main browsers remain. Corrected controls add no swap. Earlier observation includes a failed preservation check: its substring oracle also counts renderer/helper processes, and the original identity baseline was not retained. Preserve that failure as unattributed. The regular M5 main browser remains alive from 21 December; this does not prove which earlier helper changed.

All initial public Google/Qwant probes return no links. A bounded M5 observation reaches Google’s explicit challenge page and detects Qwant temporary unavailability; it stops at those barriers. Keep per-chat profiles and existing delays. Availability is a measured outcome, not assumed success, and no new speed, universal provider availability or whole-app energy claim follows. [Evidence, source hashes and original failure](search-lifecycle-summary.json). This completes item 67’s bounded dependency/lifecycle/provider comparison; whole voice/resource gates remain in 63/71.

## Fresh dependency environments and CPU speech isolation — 2026-12-29

All eleven fresh Python dependency groups pass: app, MLX voice, image and browser on M5 and Small; app, CPU voice and browser on Intel. Each executes real resolution, installation, version reconciliation, pip check and imports. The ARM voice recipe retains its documented Python-range override. These checks do not install a clean OS/package manager, prepare every language/model asset or qualify every browser provider. [Dependency evidence](fresh-dependency-summary.json).

Intel exposes a genuine conflict: Kokoro 0.6.1 requires NumPy 2, while its Torch ABI needs NumPy 1. The installer now keeps the app and speech in separate environments, verifies a separate configured replacement before removing the old parent Kokoro distribution, and checks both. Existing live installations keep their working path until the new environment is prepared. The first separated app build also fails because our SSH test omits MacPorts CMake from PATH; the corrected prerequisite environment passes. Both failures remain recorded.

The new optional CPU worker generates WAVs through the existing owned-process lifecycle. Strict bounded requests reject duplicate/unknown fields, invalid types, voices, language and speed; only the caller plays audio. Legacy installations and the 16 GiB warm rule remain supported. Empty interpreter configuration is rejected without overwriting the INI. Initial test-fixture errors and the missing-validation failure are preserved; final 842 Python methods pass with eleven skips, alongside 42 targeted methods.

Both actual Intel speech arms produce four valid WAVs and reuse one warm engine. The original unseeded numerical gate fails: cross-stack maximum 3,041 LSB exceeds the preregistered within-variation allowance of 2,660 LSB. A separately frozen seed-42 comparison uses the same rule and produces four byte-identical paired WAVs. Seed control is test-only; ordinary production variation is unchanged. Worker CPU-work-observed Stop, no late audio, fresh recovery and owned cleanup pass with no new swap. The earlier active-chat swap rejection remains failed; this trial requires inactive chat. No physical listening, full immutable pre-inference model/package manifest, whole-host energy or new speed/RAM claim follows. [Speech evidence and original failures](onnx-isolation-summary.json).

A local Gemma/LiteRT claims review needs one repair: it initially treats an intentionally disabled seed setting as a blocked gate. Concrete feedback produces a correct distinction on the same frozen evidence. Host checks decide acceptance; the model does not execute tests. Exact original Native state and private settings are restored after both calls. Temporary environments and duplicate candidate files are removed after preserving reports, source inventories and WAVs. No new README performance point is justified.

## Chrome Automation denial no longer blocks launch — 2026-12-28

An Intel screenshot shows macOS denying the existing-tab Apple Events check with -1743. The launcher now handles that precise denial by opening Gemma through the ordinary macOS URL opener. Successful tab reuse is unchanged; unrelated script errors, malformed replies and URL-opening failures remain visible. No permissions are changed and no browser or server process is stopped. A new tab may appear because inspection was denied.

Three new regressions fail against the old implementation and pass after the repair. All ten launcher methods and the full 829-method Python suite pass, with eleven existing skips. This verifies the command/error and ownership paths; actual owner GUI relaunch remains a separate check. It does not repair or qualify Intel peer reachability. [Setup explanation](../docs/INSTALL.md#does-gemma-need-permission-to-control-chrome).

## Intel installed wrapper and energy preflight — 2026-12-28

Both Intel Terminal peer controls can reach the other Macs and see their models. The retained GUI-process receipt is over five hours old, so it cannot establish the current result. The owner reports Voice Assistant is allowed in Local Network settings; their subsequent reachability answer was retracted while checking and remains pending.

The installed unsigned wrapper lacks the network explanation already present in current packaging source. Add only that Info.plist key, retaining an exact private rollback and checking that all other metadata, settings and model state stay unchanged. No running process is restarted and no OS permission is changed. The app still needs a relaunch and genuine GUI retest; this discrepancy does not prove the cause of the earlier failure. Noninteractive powermetrics still requires administrator authentication. Item 63 remains open for this retest and wider physical-output/whole-host resource and energy gates. [Evidence and remaining checks](frontend-resource-followup.json).

## LiteRT constrained JSON development smoke — 2026-12-28

The installed SDK can enforce a JSON schema while streaming. Three synthetic cases preserve a decimal amount, an unknown amount as null, and the actual amount beside a rejected alternative. All six constrained/unconstrained outputs are valid JSON; both arms get the amounts right. Only the constrained arm receives the EUR enum. The prose does not demand ISO currency, so the baseline saying euros is not a reasoning error or a fair 0/3 accuracy score. [Source-bound results](litert-constraints-summary.json).

Constrained requests take 1.36–1.46 s versus 0.31–0.91 s for the sequential controls, adding about 0.55–1.12 s in this smoke. Two earlier setup failures occur before generation: an app-only import in the SDK environment and a missing cache directory. Both remain recorded. The corrected run finishes with no guard stop, verified cleanup and the original Native worker/private settings restored. No production adapter change follows: held-out exact-format/near-capacity quality, tool interaction and whole-app memory/energy remain unqualified. Kernel process counters are not whole-host power.

## Local Codex harness with Gemma — 2026-12-28

The installed Codex client can use the pinned local oMLX Responses implementation, including namespace tools, a genuine read-only MCP call, shell execution and a disposable Python repair. The final function passes two public and three held-out checks. Protected tests and instructions remain unchanged. Active-request cancellation is observed, a fresh client returns READY, and the repaired file survives both. [Source-bound results](harness-agentic-summary.json).

This took repairs. The first run failed MCP policy because the fixture omitted read-only annotations. Correcting that fixture allows the real call, but Gemma then produces two malformed patch commands and misses its 180-second target. One remaining writing attempt succeeds in a separately labelled 109.342-second continuation: 289.400 seconds of repair attempts altogether, excluding the earlier setup failure and model loading. It is not a first-pass or two-minute coding success. Hidden checks never become feedback.

All three guarded runs finish without a resource stop, preserve private settings and restore the original Native worker. Their minimum whole-host available memory is 3.40–3.52 GiB; ending swap decreases in each run. Owned-tree RSS and charged footprints overlap and do not establish total host energy. Cancellation becomes idle 0.133 seconds after the interrupted client exits; that clock excludes time already spent interrupting the client. Keep the existing Helper and routing: one simple repair does not qualify general coding quality, and the existing LiteRT Responses/namespace limitation and original Native swap failure remain. Installed binary versus pinned source-build equivalence is still unproven.

### Native follow-up — 30 December 2026

A materially improved starting baseline permits a fresh bounded Native trial: the same 12B QAT/16K model, thinking explicitly off, local-only client and disposable fixture. The original low-headroom failure is retained. The model executes seven shell commands, including a real failing public test and three writing attempts. Two commands fail; the third writes a repair whose literal saved bytes pass all five independent host checks. Protected tests/instructions and fixture inventory remain unchanged. No hidden results or host code corrections are fed back.

**Overall acceptance still fails.** The 256 MiB whole-host swap-growth guard stops the trial after 80.443 seconds, with 326.125 MiB ending growth and minimum available memory 2.804 GiB. Sampling/cleanup can overshoot the guard. There is no successful MCP call: the model tries the MCP tool name as a shell command. It does not rerun public tests after writing; cancellation/recovery remains unqualified. The three writing attempts are spent. A correct candidate is a useful partial result, not a completed agent workflow or broad coding score.

Owned cleanup and exact original Native backend/model/context restoration pass; private settings are preserved. No production default changes, fourth writing attempt or unchanged resource retry follows. Small/Intel harness trials remain gated on a complete M5 path. Standalone sandbox subcommand probes fail profile/syntax setup before executing a boundary test; this is not sandbox qualification. The actual agent uses its explicit workspace-write profile with network disabled and no blanket bypass. [Preserved source-bound Native continuation and original oMLX results](harness-agentic-summary.json).

## Literal speech with checker evidence — 2026-12-28

The owner’s Small retest stops recording automatically and Apple captures the intended amount/negation, but Gemma speaks the leading “Repeat only.” instruction too. The earlier punctuation fix handles this text when sent alone. A completed Whisper disagreement instead enables the speech-review path, which previously bypassed literal recitation.

The browser now sends the selected text separately when it exactly matches the request preceding checker evidence. Additional steering stays on the review path. The API validates the optional text and passes it only for speech review; explicit fileless recitation returns its literal body without model/tools. Checker evidence is neither spoken nor used as replacement wording. Ordinary review, legacy clients, attachments, cancellation and compact differences keep their existing paths. Static app version 54 requests the new browser source.

Focused parser/review/API tests pass 25 methods, including period/comma prefixes, exact streamed body, currency speech rendering, invalid field types and nonliteral review. Browser checks execute actual sendChat payload construction, preserve separate evidence and exclude additional guidance. Full Python regression passes 818 methods with 11 skips. Initial socket tests require localhost permission; their sandbox failures remain separate. Existing test fixtures needed the new helper and standard DOM query methods; those failures and the currency-normalisation expectation correction are retained. Source 4d7a2ac is deployed on all three Macs: separate actual Flask stream and instrumented speech checks exclude the prefix/checker data, invoke no model/task commands, and pass 25 targeted methods per computer. Idle web-only refresh activates the repair/cache version while preserving model PIDs, private settings and production sign-in/API protection. [Deployment receipt](readback-evidence-summary.json). The subsequent owner microphone/voice retest confirms the instruction is omitted from both visible and spoken reply. That accepts this narrow readback repair. Apple still misrecognises a name, word and amount while Whisper is closer in this trial; broader transcription accuracy, selection and late-result qualification remain open. No automatic checker substitution follows. Subsequent owner checks confirm unchanged-text selection and edited-draft submission/display. On the requested immediate-Send trial, the late checker causes no interruption, noticeable delay or text/reply change. Small’s review workflow (85) is accepted; the owner’s qualitative speech report is good and fast. General recognition accuracy, exact edited acoustic correspondence and whole-pipeline measurements remain separate, with M5/Intel review acceptance still open.

## Native transcription endpoint controls — 2026-12-28

The installed Native server has a dedicated `/v1/audio/transcriptions` interface, but its source supplies no Gemma-specific ASR preset. We compare its default prompt, a verbatim prompt and the previous general chat prompt on two fresh synthetic Bella sentences and generated silence. Thinking is disabled in the isolated server; no commands in the audio are executed.

Both dedicated prompts preserve every word in the two speech controls under the frozen case/punctuation/number comparison. The general chat prompt drops “Repeat only” in one and the opening instructions in the other. Dedicated speech requests take 4.43–4.93 s; general chat takes 3.30–5.04 s. The prompt, media order and cache history differ, so this is not a pure endpoint timing comparison or an end-to-end voice gain.

Silence blocks adoption. Default transcription invents an image description in 12.73 s. The verbatim prompt returns empty text after 24.63 s and 160 output tokens, equal to the allowance; its ASR response exposes no finish reason, so successful completion cannot be certified. Empty text is not invented speech, but it fails the explicitly requested SILENCE sentinel. General chat returns SILENCE correctly in 2.12 s. Preserve these original results rather than changing the comparison after seeing them.

Missing audio, malformed audio and unsupported response format each return HTTP 400. All nine normal requests return responses within the guarded process; no new swap is observed, minimum host available memory is 5.45 GiB, and the original Native model/private settings are restored. [Source-bound evidence](native-audio-protocol-summary.json) includes raw synthetic outputs and limits. These are development controls, not disjoint real-speaker qualification. Apple/Whisper and production routing remain unchanged; item 76 stays open.

## Retained owner-clip development diagnostic — 2026-12-28

The explicitly retained Small test is copied privately with size/checksum verification, leaving its original untouched. Full decode is 47.28 s. Two Native windows, 0–25 s and 22 s–end, cover every sample with three seconds overlap; individual transcripts remain separate. Existing Apple and Whisper adapters process the full file. No spoken reference is independently verified, so this is unscored development evidence, not an accuracy benchmark.

All three outputs contain paid/made/said/stayed. Whisper does not reproduce P8 in this recording; its first-attempt differences include them/as. Native omits spoken Repeat only prefixes that both existing adapters retain, so it is not accepted as faithful complete dictation. Native windows take 7.725/8.432 s; full-file Apple/Whisper calls take 0.740/1.414 s. Different segmentation/workload and setup prevent a paired speed ratio. [Sanitised diagnostic](native-audio-owner-diagnostic.json); personal waveforms, recording identities and raw transcripts stay ignored locally.

The unchanged swap guard reports no stop or ending growth, confirms owned cleanup, and the original Native backend/private settings are restored. No automatic merging, correction, command submission, pipeline adoption or smaller-Mac Native-audio qualification follows. Further word-specific work needs a checked reference and fresh consented cases; the compact Whisper display remains unchanged.

## Comma readback and saved-test recording instructions — 2026-12-28

Small's owner test begins “Repeat only,”. The parser previously accepted a period/colon but missed that comma, allowing the rest to reach ordinary model/tool routing and produce an inappropriate receipt warning. The narrow repair accepts the comma after the explicit instruction and returns the complete body literally, including duplicated text and apparent tool commands. It performs no automatic correction or deduplication.

Six relevant old-source assertions fail under isolated unit configuration; all nine final readback methods pass. An earlier nine-failure diagnostic also included three pre-existing backend-metadata expectations under real M5 policy; original logs and that classification correction are retained. The full suite passes 813 Python methods (11 skips) and 31 Node tests. Actual separate Flask-stream checks on M5, Small and Intel return exact token/done content with zero model calls and preserved settings/model states. Idle web-only refresh activates the repair everywhere while preserving model PIDs, sign-in forms and anonymous API denial. [Source-bound deployment receipt](readback-comma-summary.json).

Saved-test recording intentionally requires manual Stop and permits pauses. The persistent label now says so, matching the reference guide; normal pause detection, retention and the compact Whisper difference display are unchanged. The owner's unexpected wait was an instruction/label clarification, not a demonstrated pause detector defect. Physical microphone/readback acceptance remains open; users may need to sign in again after the necessary web restart.

## Native audio feasibility on M5 — 2026-12-28

The current Native 12B QAT GGUF and installed projector accept actual 16 kHz mono WAV input in an isolated 16K worker, thinking off and MTP off. A synthetic Bella sentence is transcribed exactly: “Nora paid seventeen euros, not seventy. The windows are closed, not open.” Native takes 2.150 s after a silence warm-up; generated silence returns SILENCE in 0.874 s. A fresh worker becomes ready in 1.516 s with previously used model files. Malformed audio returns HTTP 400, active stream cancellation settles the model, and a fresh audio request recovers correctly.

On the identical synthetic sentence, the existing Apple file adapter takes 0.529 s and Whisper base 0.472 s. Both preserve its meaning. Apple's €17 formatting fails the frozen literal/token comparison because the reference spells out euros; that is a representation difference, not a wrong amount. Original scores remain unchanged. Different setup/warm states and prompts, one fixture and no real held-out speaker prevent an engine-quality or speed ranking. The Native path demonstrates compatibility, with no speed gain established.

Native peak sampled RSS is 7.55 GiB and charged footprint about 0.98 GiB; these overlap and are not additive or total system memory. Minimum whole-host available memory is about 5.07 GiB, with zero observed new swap. Client cancellation returns in 0.175 ms and observed slot idle follows about 167 ms later; neither measures physical speech Stop. Guards confirm cleanup, and the actual original Native backend/model and private settings are restored. [Source-bound results and limits](native-audio-summary.json), [explicit experimental driver](native_audio_trial.py). Five model-free input/scoring methods and full 811-method regression pass (11 skips). Production Apple/Whisper/Kokoro and browser routing stay unchanged.

Owner manual checks remain separate: M5 says Nova after Apple submits Nova, without speech interruption; Small records a repeated attempt and fails to recognise a comma-delimited Repeat only request. The compact Whisper difference display is intentional and supplies no evidence of clipped input. Those failures stay open for repair and real-microphone retesting.

## Native Gemma audio capability preflight — 2026-12-28

All three installed Native projectors advertise audio and vision encoders: M5's current 12B QAT projector is 175,115,616 bytes, and the E2B projector on Small/Intel is 986,833,856 bytes. These are file sizes and metadata, not loaded memory or successful decoding. Current app scheduling detects only image parts for projector mode; ordinary Native chat disables it. Our LiteRT adapter rejects audio parts before vendor conversation creation, even though the installed vendor SDK has a separate typed-audio API.

Small's actual text server advertises all media modalities disabled; M5 LiteRT returns 404 for `/props`, and Intel remains inactive. Inspected local llama.cpp source contains Gemma 4 audio/input transport implementation. [The receipt](native-audio-preflight-summary.json) binds exact source, projector hashes and all three private probes. No inference, microphone, recordings, new assets or model switches occur, and every private configuration/model state is preserved.

The next step needs explicit isolated audio routing and resource preflight before synthetic controls and consented held-out English versus Apple/Whisper. Metadata alone establishes no ASR quality, speed, memory, energy, Stop or production qualification. Kokoro and current recording stay unchanged; 76–79 remain open.

## Source-bootstrap recovery and private app replay — 2026-12-28

The source-only preview now offers exact `RETRY` after a failed Git transfer/check or timeout, up to three attempts with the same pinned source, destination and ownership receipt. Enter/EOF pauses; paused setup exits with status 1. Ownership, configuration, local-work and unexpected errors are not retried. No installer or SSH enrolment starts, and host-key verification stays in place. Seven regressions include success on the final attempt; the full root suite passes 806 methods with 11 skips.

A fresh private 40,341-byte/17-file app is pinned to c207f15 and copied to M5, Small and Intel in separate ignored folders. Each Mac verifies its payload/modes, runs 43 bootstrap methods under both app Python and system Python, and performs an actual system-Python decline without changing the app, private settings, SSH files or original active/inactive models. No desktop automation, full installation, first enrolment or new source transfer is claimed from those decline runs. [Source-bound evidence](bootstrap-retry-summary.json) retains the prior failures and exact limits.

Local Gemma supplies three bounded reviews: the first exceeds its output limit; the next two incorrectly claim that a successful fetch can reach the paused branch. Host inspection and executed first/second/final-attempt success checks refute that claim; no implementation change follows the false advice. Raw attempts are retained, the budget is spent, and host checks decide acceptance. Parent installer/cooperation gates remain open under 142–146.

## Dory 2 BF16 capacity preflight — 2026-12-28

Latest outcome, 30 December: **Dory 2 BF16 fits the short four-loop/4K capacity controls on this M5**, with both last-loop and per-loop KV modes. The owner explicitly approves a 2 GiB planning reserve after the 4 GiB estimate still defers a fresh 10.45–10.54 GiB released baseline. The 256 MiB swap-growth guard stays unchanged. All four Q5/BF16 cache arms now pass loading, READY, observed active-generation Stop and READY recovery, without new swap; original Native identity/context/settings and owned cleanup are restored.

| Short capacity control | Q5 last-loop | BF16 last-loop | BF16 per-loop | Q5 per-loop |
| --- | ---: | ---: | ---: | ---: |
| READY reply | 0.502 s | 0.893 s | 0.808 s | 0.451 s |
| Stop to observed idle | 126 ms | 293 ms | 297 ms | 138 ms |
| Peak model RSS | 3.25 GiB | 8.05 GiB | 8.21 GiB | 3.37 GiB |
| Minimum whole-host available | 7.77 GiB | 5.53 GiB | 5.56 GiB | 8.61 GiB |
| Ending swap growth | 0 | 0 | 0 | 0 |

These are one short control per setting, across two runs, with uncontrolled filesystem caches. They are not long-code timing, repeated speed comparisons or a quality result. RSS/charged views overlap; no total-memory or energy advantage is claimed. Four-loop programming, useful-context, physical voice and broader hardware qualification remain open under 138–140.

Two host test-code defects are retained. The capacity Stop fixture initially invokes daily routing instead of the isolated Dory worker; the repair reuses the established Dory version-trial chat scope, with success/error routing-restoration regression. Eight focused checks pass. The 898-method suite has eleven skips and two sandbox-denied socket checks; those two unchanged checks pass separately with loopback permission. The next controller completes Q5/BF16 last-loop, then its exclusive JSON writer correctly rejects a second save to the same progress filename. Versioned progress filenames fix that controller defect; only the remaining per-loop arms run afterward. No completed arm is replayed or failed controller relabelled. [All original deferrals, failures, successful components and source-bound checks](dory2-bf16-capacity-summary.json).

Follow-up 30 December: the owner requests this comparison tonight. A fresh third preflight still measures only 8.68–8.75 GiB after releasing the actual Native worker, below the unchanged 11.68 GiB requirement. It runs zero blocks and restores the exact original model/backend/context/settings. Inspection finds the capacity verifier uses cached large-file reads even though the project already has a descriptor-local non-caching full-byte verifier. The worker and fourth controller now reuse that helper; file size and complete expected SHA-256 remain mandatory, and a new malformed-size/digest integration check rejects before Runtime construction. Fourteen focused and all 897 Python methods pass (eleven skips), with the original red retained.

The controlled fourth preflight verifies all model bytes without a noticeable change in sampled availability during verification, then measures 9.924 GiB released availability. That is still about 1.754 GiB short of the same planning threshold, so no Q5/BF16 block starts. Original identity/settings are restored. The sequential headroom difference is not a controlled causal RAM or speed gain, and the 4 GiB reserve is not a proven model minimum. Keep 138/139 open until measured headroom improves; no BF16 coding, CPU, peak memory, voice, Stop or latency score exists from these deferred attempts. Larger Apple hardware remains unavailable. [All preserved trials and source-bound checks](dory2-bf16-capacity-summary.json).

The official 8,243,634,912-byte Dory 2 BF16 GGUF passes its pinned checksum and metadata inspection against the locally compiled Dory 2 runtime. It has 774 tensors, including F32 and BF16; the old Dory 1 all-BF16 export audit does not apply. No download is needed.

After releasing M5's actual LiteRT work worker, three available-memory samples stay at about 9.0 GiB. That falls below the candidate file size plus the probe's conservative 4 GiB planning reserve (about 11.68 GiB). The controller defers all planned Q5/BF16 cache-mode blocks and restores the original LiteRT backend/settings. This is a current-headroom deferral, not a measured runtime failure or coding-quality verdict. No BF16 inference, Stop, recovery, voice, CPU or latency score exists from this attempt; selected Dory 2 Q5 and daily routing stay unchanged.

A second preflight releases the actual Native worker after the owner’s voice checks, rather than assuming the earlier SDK state. Available memory measures 8.70–8.75 GiB, still below the unchanged 11.68 GiB requirement. Again no candidate loads, and the original Native backend and private settings are restored. Both attempts remain in the receipt; this does not establish that BF16 can never fit.

The explicit [capacity driver](dory_precision_probe.py) is prepared for last-loop/per-loop, four loops, thinking off and 4K context, with unchanged swap guards. Three model-free boundary methods and the full 799-method suite pass (11 skips). The [preflight receipt](dory2-bf16-capacity-summary.json) binds source and raw controller evidence. Broader precision/quality comparison stays open under 139–140; no performance point is added.

## Signed-in SSH browser APIs with real inference — 2026-12-28

The [source-bound trial](tunnel-live-summary.json) uses the already loaded M5 LiteRT 12B work model, disposable login/session state and a synthetic text upload. Local Chrome and two fresh SSH/Chrome cycles from each of Small and Intel pass 18 checks per connection: 90 checks and 15 actual model transport calls in total. The model returns the exact uploaded identifier. Both active Stop and browser disconnect return the actual model slot to idle; Stop must emit its terminal frame without substituting a browser abort. Authentication, wrong-CSRF rejection, upload lookup, streaming and sign-out are exercised through actual app routes.

M5's existing worker, Small's active E2B, Intel's inactive model state and all private settings remain unchanged. Both clients leave no temporary browser/profile. All host/client guards exit cleanly without a swap stop; ending swap growth is zero on M5/Intel and minus 8 MiB on Small. Guard tree memory excludes M5's existing model, so this is not a total-memory or speed comparison. Full regression passes 796 Python methods (11 skips) and 31 Node tests. One bounded local Gemma self-review identifies the excluded GUI-rendering and physical-audio gaps; executed host checks decide acceptance.

These are real browser/API transport checks, with speech and internet disabled. Physical audio, microphone, complete GUI interaction and installation variants remain open under 131–136. The normal three-Mac workflow still uses each Mac's own model; this fixture tests explicitly hosted web use only. No production credential, service restart, model default or performance-graph point changes.

## Automatic wake utterance integrity — 2026-12-28

The existing filter could discard an uncertain “do not” segment and return “Hey Gemma, delete the invoice” from the remaining confident segments. New regression cases expose that transformation plus boolean/range errors and malformed-result crashes: seven methods on the old source produce nine assertion failures and five errors. The repaired filter rejects the entire unreliable utterance, preserving word order and valid thresholds; empty segments remain harmless. Reviewed dictation still returns the complete transcription, verified through the actual Flask handler with a synthetic transcription result.

Thirty-seven focused metadata/native-wrapper/Apple/handler methods pass on each actual M5, M1 and Intel with exact source hashes, private settings and resident model states preserved; full root Python suite passes 792 methods with 11 skips. [The receipt](wake-integrity-summary.json) binds the original failure and new source. These are isolated code/handler checks, not real microphone, wake accuracy, VAD, false-activation or performance measurements. No speech models, recording/backend settings or audio queues change. Source is deployed separately; existing live services were not restarted, and the new filter loads on their next normal start. Apple wake and the inactive room prototype remain gated.

## Room-session controller replay — 2026-12-28

An inactive [controller prototype](../voice/room_session.py) now has ten model-free replay methods covering explicit consent, mode transitions, 60-second expiry, entry/character limits, quoted/ordinary/own-voice/overlap silence, a reply-end follow-up window, stale/cross-session identities, half-duplex playback, interrupt/mute/exit and bad-clock handling. The focused checks and full 787-method Python suite pass (11 skips, 23.21 s). A bounded local Gemma review proposes late follow-up, capacity, identity and clock cases; host checks decide the result.

This component starts no microphone, audio engine, model or tools and persists no transcript. It exposes state for a future coordinator; that caller must tick expiry, honour identity/cancellation and discard snapshots. Its cancellation flags do not themselves stop an external synthesizer. Exact source/test hashes also pass all ten replay methods on actual M5, M1 and Intel, with private configuration and resident model states preserved; see [portability receipt](room-session-summary.json). Production app switches, voice speed/model policy and existing recording remain unchanged. Actual microphone/wake classification, false replies/hour, UI/transport integration, physical playback and resource/energy acceptance remain open under 95–107. No room-mode or acoustic qualification is claimed from supplied labels.

## Bounded source/Excel check-and-revise diagnostic — 2026-12-27

Keep ordinary **single-pass answers**, with independent source/arithmetic validation. One structural check and revision does not improve the completed machines' content results here. Six new seeded synthetic probes are frozen once, references stay out of revision feedback, thinking is off, and each reply is capped at 256 tokens/90 seconds. M5 uses its installed LiteRT work profile; Small/Intel use their own Native E2B. See [source-bound results](source-revision-summary.json), [case/oracle source](source_revision_cases.py) and [trial driver](source_revision_trial.py).

| Observation | M5 / 12B SDK | Small / E2B Native | Intel / E2B Native |
| --- | ---: | ---: | --- |
| First → revised exact JSON outcomes | 0/6 → 4/6 | 0/6 → 0/6 | No completed answers |
| First → revised fence-tolerant content | 4/6 → 4/6 | 4/6 → 4/6 | Unmeasured |
| Mean first reply | 0.83 s | 1.64 s | Unmeasured |
| Mean first + check + revision | 1.74 s | 3.43 s | Unmeasured |
| First / both replies' server CPU total | 0.36 / 0.48 CPU s | 5.36 / 12.70 CPU s | Unmeasured |
| Minimum whole-host available | 5.87 GiB | 1.71 GiB | 13.94 GiB |
| Ending host swap change | 0 MiB | −8 MiB | +274.5 MiB; guarded stop |

M5 fixes enclosing JSON fences in four replies. Small continues to fence all replies and returns an array where an object was required in one case. Both retain an incorrect four-row sum and discount; merely asking for a second check does not supply a dependable calculator. CPU totals cover inference-server process threads, not system-wide CPU/energy. New elapsed counters are recorded; missing native elapsed metrics remain missing. Client stream closure and subsequent backend idle/READY recovery pass on M5/Small; sub-millisecond client-close counters are not full native cancellation latency or speech-stop measurements.

One version-1 case expects source `S2`, but its instruction does not explicitly exclude the equally identifiable `S2 APPROVED` label. M5 selects the correct approved source with that longer label. The original exact/fence scores are retained; this mismatch is not evidence that it chose the wrong source. An executed contract check exposes the ambiguity; fixture version 2 explicitly requires the label only. The original source, seeded cases, outputs and scores remain bound to commit 3f8cd49; no exposed case is rerun or retrospectively made a pass. The unchanged-content conclusion holds with either label interpretation.

Intel's swap guard stops the group after 6.05 s before any answer. Its original cleanup receipt reports PermissionError/uncertain cleanup, so the controller correctly starts no replacement model. Separate read-only checks prove the trial server PID absent, no model/trial worker present twice, and the original inactive endpoint unchanged; original receipts remain untouched. No retry or relaxed guard follows. M5/Small original active backends/settings are restored. This small component diagnostic does not satisfy complex-workbook, full held-out corpus or speech-speaker release gates, and changes no routing or model defaults.

### Intel continuation with improved headroom — 30 December 2026

A fresh Intel-only fixture-version-2 trial completes all six cases after a materially improved baseline: at least 16 GiB available and ten seconds of stable swap are required before loading the same installed E2B CPU/8K model. Independent source/Decimal checks validate all six new references before inference. Only structural feedback reaches the single revision. The original failed run and its cleanup warning remain unchanged; new values and the clarified source-label instruction prevent a matched replacement or cross-machine score claim.

| Current Intel diagnostic | First pass | After one revision |
| --- | ---: | ---: |
| Exact JSON outcomes | 0/6 | 1/6 |
| Fence-tolerant exact content/type outcomes | 4/6 | 5/6 |
| Cumulative inference-server CPU work | 150.30 CPU s | 289.86 CPU s |

The improvement is an object-versus-array/fence format repair in the approved-source case. Five replies still contain fences, and the sum/discount remains wrong. This is not a new reasoning or dependable arithmetic result. Recorded native-clock response means are 6.479 s first pass and 10.679 s including revision, but one request fails clock agreement; these counters are **not qualified calendar waits or speed claims**. Per-response native token counters are retained; client usage objects are unavailable rather than invented.

The guard completes without a stop or ending swap growth. Minimum host availability is 15.61 GiB; overlapping owned-tree peaks are 4.34 GiB RSS and 1.30 GiB charged footprint. Stream cancellation and READY recovery pass; the 0.309 ms client-return counter excludes backend settlement and acoustic playback. Owned cleanup, private settings and the original inactive model state all pass. No microphone, speaker or full-workbook trial occurs. **Keep single-pass policy and independent deterministic arithmetic/source checks**; 107/110 stay open for broader held-out document/workbook acceptance. No README speed point or default change follows. [Source-bound follow-up, prior failures and per-case counters](source-revision-summary.json).

## Cross-machine elapsed-clock diagnostics — 2026-12-27

Model-free checks on M5, Small and Intel record Python's mach_absolute_time counter, clock_gettime(CLOCK_MONOTONIC) used by the pinned ggml source, and realtime together. All three agree during the sampled idle and brief CPU intervals; see [the source-bound receipt](clock-probe-summary.json) and [probe/validation](clock_probe.py). These current checks do not recover the old Intel Dory response intervals or establish their cause. The historical nine Native/client timing gaps remain unqualified; no old graph point is restored.

Five focused methods cover exact types, missing/extra fields, overflow bounds, backwards/contradictory clocks and native durations outside the client window. Local Gemma's first proposal exceeds its output limit; the second has an actual dict-attribute error; proposal three fixes it and passes host execution. All attempts remain private. A present-day passing clock-rate check is not an inference latency, sleep/wake or energy benchmark. Future trials can record all counters and reject calendar-wait claims when they disagree. No production timer or archived measurement is changed. Python's [documented macOS clock implementation](https://docs.python.org/3/library/time.html#time.monotonic) explains why clock identities are recorded separately.

## oMLX whole-app follow-up — comparison closed, 2026-12-28

Keep Native conversation and LiteRT work. The separate [whole-app trial](omlx-whole-app-summary.json) uses the real handlers, HTML/JavaScript, owned Chrome and Kokoro with a silent processing sink. oMLX 0.8.5 uses the already repaired same-weight template, 16K/thinking off, one request and fixed 256 MiB hot/SSD cache caps. Ordinary routing is scoped to the tested engine only in the isolated process. No production model or settings change.

| Observed frontend/component measure | Native | LiteRT | oMLX |
| --- | ---: | ---: | ---: |
| First speech after Send | 4.966 s | 4.727 s | 13.620 s |
| Repeated reply speech | 0.729 s | 2.446 s | 0.861 s |
| Recovery reply speech | Incomplete | 3.886 s | 2.415 s |
| UI Stop | Incomplete | 0.010 s | 0.020 s |
| Observed engine idle after Stop | Incomplete | 27.551 s | 0.135 s |
| Owned tree peak charged view | 5.93 GiB, partial | 5.14 GiB | 11.03 GiB |
| Minimum whole-host available | 3.12 GiB | 4.22 GiB | 3.63 GiB |
| Whole-app outcome | Swap guard stopped | Passed | Passed |

Both completed arms stop during active generation, suppress late playback and recover. LiteRT's UI response is distinct from its long non-preemptive engine-idle wait. Native's first two controls return READY, then the unchanged global swap guard ends its long reply; ending swap rises 501.31 MiB after polling/cleanup, and its incomplete Stop/recovery/energy checks remain unqualified. No unchanged retry. Each original Native service/settings is restored, and all owned cleanup is verified. The initial oMLX launch rejects native-only flags; the initial Native asset preflight indexes a derived draft incorrectly. Both are retained harness failures with bounded corrections, not extra model/resource outcomes.

One sequential block per engine is not a paired memory/energy ranking. First-speech clocks start at Send after API readiness; oMLX loads lazily then, whereas Native/LiteRT preload before readiness. Readiness is recorded separately. Model-process CPU/IO and kernel energy counters are retained, but their after-readiness windows cover different loading work and are not whole-host power. oMLX writes about 2.68 GB of accounted process disk IO while rotating a bounded cache; final logical cache size is a different counter. Physical audio hardware, microphones and full power qualification remain in the voice/resource tasks.

Together with the earlier text/coding comparison, Small's resource-policy rejection and Intel's unsupported architecture, this completes runtime comparison/disposition 16/17 without adopting oMLX. Broad answer-quality release is not claimed. Current source still passes the prior 818 Python methods (11 skips) and all 12 JavaScript files; no production code changed. No README improvement point is added. Item 21 separately tests whether oMLX's Responses/namespace API makes the existing model useful inside the local coding harness.

## oMLX versus Native and LiteRT on M5 — 2026-12-27

Keep **Native for conversation and LiteRT for work**. The isolated oMLX 0.8.5 trial runs, but it does not improve the measured coding or cached replies here. These are installed 12B stacks with different quantised packages; Native includes its MTP draft. Thinking is off and context is 16K. See the [pinned provenance](omlx-provenance.json), [initial smoke](omlx-m5-smoke-summary.json) and [comparison](omlx-m5-comparison-summary.json).

| Component | Native | LiteRT | oMLX |
| --- | ---: | ---: | ---: |
| Exact short diagnostics | 12/12 | 12/12 | 12/12 |
| Correct code outcomes | 4/4 | 4/4 | 4/4 |
| Mean correct code generation | 13.18 s | **6.73 s** | 22.85 s |
| Median cached follow-up | 770 ms | **607 ms** | 1,022 ms |
| Median first answer, including process/model startup | **3.83 s** | 5.23 s | 15.66 s |
| Median code server CPU work | 1.13 CPU s | **0.18 CPU s** | 3.54 CPU s |
| Median peak process-tree RSS | 7.12 GiB | 0.78 GiB | 3.64 GiB |
| Median peak charged footprint | 1.08 GiB | 2.14 GiB | 8.78 GiB |
| Minimum host available | 4.60 GiB | 4.68 GiB | 4.86 GiB |

All six observed blocks stay within the unchanged swap guard, with no ending swap growth. RSS and charged views overlap; neither is total application/system memory or evidence of energy savings. Disk cache directories contain about 253/250 MiB logical data in the two oMLX blocks; physical disk IO and cache benefit were not measured.

The sequence Native/LiteRT/oMLX/oMLX/LiteRT/Native was interrupted and continued with completed components retained. Original oMLX tool return emits a thinking channel despite thinking-off; the first process stops at that boundary. An isolated template suffix closes that boundary, passes 44 tokenizer checks and a separate Stop/recovery check, then completes one repaired process. Weights remain unchanged. The [candidate builder](omlx_template.py) is hash-bound and never edits the selected model. Original Native tool replies also fail exact formatting; SDK replies pass both processes. Do not combine the repaired oMLX process with the original one as two clean tool passes.

The four coding outcomes per stack reuse one small synthetic function, with two from-scratch and two seeded repairs. Public host checks run; generation timings exclude those checks, switching, browser and speech. This is component evidence, not a held-out coding release or an autonomous-agent score. Whole-app/Kokoro/energy and Small fit remain unqualified. The original resident LiteRT service and private settings are restored. No default or README improvement point is added from this experiment.

Small's fresh [disk preflight](omlx-small-preflight.json) pins ordinary MLX E2B 4-bit at revision 238767527555cb75a05732a84dff5d6ba0dd6809. Weights/tokenizer are about 3.58 GB. The measured isolated M5 environment/source sizes, a 256 MiB cache cap and retained 8 GiB disk reserve bring the conservative staging requirement to 14.16 GB, versus Small's actual 12.61 GB free. No weights or runtime are installed on Small, no memory-fit or speed result is claimed, and no existing model is deleted. This prerequisite remains blocked; the older 16 GiB free-space inventory is historical.

The owner then authorises project cleanup and explicitly removes the Dory 1 retention requirement on Small. [Verified cleanup](small-project-cleanup.json) removes 4.65 GB of unused failed E2B ANE weights/cache and 3.67 GB of Dory 1 weights, recovering about 8.3 GB; free space rises to about 20.6 GB before new staging. Active E2B/Dory 2/shared template, vision, Kokoro, FLUX, private settings and raw benchmark evidence are preserved. The disk prerequisite is resolved and an isolated oMLX setup/pinned E2B MLX download starts; this is not yet a memory-fit result. Archived Dory 1 scores remain reproducible from their pinned provenance, but its deleted local weights must be fetched again if a separately authorised historical replay needs them. No such replay is planned.

The [Small retry](omlx-small-summary.json) verifies all 107 pinned packages and nine model files, then oMLX refuses the first request before loading: estimated model 3.47 GB, dynamic memory ceiling 1.21 GB under its unchanged balanced policy/static 5 GB cap. HTTP 507 here means memory-policy refusal, not disk exhaustion. The external guard does not trigger; sampled tree peaks are 291 MiB RSS / 241 MiB charged and minimum host available 2.58 GiB. There are zero answers and no Stop/voice/baseline pass. No retry or raised memory tier follows. Cleanup and the active original Native service/settings are verified; rejected model/source/runtime and the unused E4B test environment are removed, leaving about 20.69 GB free. This closes the current Small resource-policy experiment negatively, not all 8 GB MLX possibilities or the parent adoption gates.

## E4B CoreAI on M1 and M5 — 2026-12-27

The [new isolated trial](e4b-ane-results.md) completes on M5 but gives no reason to switch: 41.33 s first initialization / 3.79 s cached, 12/14 expected-content checks versus the installed 12B component baseline's 13/14, and no overall speed advantage in shared successful short cases. Candidate Stop/recovery and silent Kokoro pass without new swap. The 12B baseline preserves 16K and SDK-default ring buffers, so this is not an exact production-app or engine-only comparison. Small completes no answer before the unchanged swap guard at 156.73 s; ANE compiler and GPU working-set warnings are preserved. Both original model services/settings restored; Small trial weights/cache removed. No default, chart improvement or release claim. See [source-bound measurements](e4b-ane-summary.json) and [pinned provenance](e4b-ane-provenance.json).

## Dory 2 on Small and Intel — 2026-12-27

Small's deployed proposal command also passes an actual task/repair check: the first function accepts list/string subclasses despite an exact-type requirement; public feedback produces a second proposal passing all ten independent sandbox checks. Both requests preserve guards, settings and the original E2B state. An initial private test fixture had the wrong exception-field name and JSON-coerced a tuple; retain its failed receipt, qualify the corrected oracle against a reference, then rescore the saved first proposal without regenerating it. These task checks do not replace the original trial scores below.

Both peers finish the fixed-case resource trial at Q5, four loops, last-loop cache, 4K context and thinking off. Small uses its locally compiled ARM backend and Intel its locally compiled CPU backend. These reuse the M5 fixtures for portability; they are not fresh held-out quality releases. Daily E2B models and browser routing stay unchanged. The explicit `dory_work.py` proposal command now checks destination hardware and the matching resource receipt, uses the destination observer, keeps the ten-minute response/256 MiB new-swap limits and requires host validation.

| Actual peer trial | Small Dory 2 | Intel Dory 1 | Intel Dory 2 |
| --- | ---: | ---: | ---: |
| Coding final outcomes | 5/6 | 3/6 | 5/6 |
| From-scratch first/final | 1/3; 2/3 | 0/3; 0/3 | 2/3; 2/3 |
| Seeded repairs first/final | 3/3; 3/3 | 3/3; 3/3 | 3/3; 3/3 |
| Exact text controls | 24/30 | 14/30 | 25/30 |
| Median active elapsed seeded repair, including checks | 36.25 s | 154.01 s | 97.70 s |
| Peak server RSS | 2.75 GiB | 4.24 GiB | 3.68 GiB |
| Stop to native idle | 306 ms | 935 ms | 666 ms |
| Observed new swap within inference | 0 | 0 | 0 |

Intel's active repair median is 36.6% shorter and peak server RSS 13.1% lower, but a follow-up clock audit finds native/client timing gaps on the baseline and both explicit command jobs. The active figures remain raw evidence; they do not establish calendar-time savings and are removed from the README's timing line. An owned awake lease does not itself reconcile those clocks. This is one baseline/candidate process, without a variance or causal guarantee. Small has no valid paired Dory 1 speed baseline. Number-copying and arithmetic failures remain: resource fit does not qualify unrestricted answers or automatic routing. RSS/charged/physical measurements overlap; energy and physical voice are unmeasured. Both versions' original settings/state and owned cleanup pass. Intel's original normal model was inactive and remains inactive; Small's E2B returns active/healthy. Intel's deployed command also repairs its exact-type error on proposal 2, passing all ten independent checks; original failed proposal/oracle receipts remain separate.

Small's first candidate worker stops before creating a result directory, during the stage that used model-sized checksum allocation. Keep that failure separately from the corrected-source trial; bounded hash control and all six coding cases complete after repair. Intel's SSH session exits 255, but complete source-bound worker/guard/controller records are independently retrieved and reconciled; no work is replayed. [Small source-bound summary](dory2-small-summary.json), [Intel source-bound summary](dory2-intel-summary.json), and [checksum repair](model-checksum-summary.json) retain the distinctions. The unified README graph gains Intel's matched repair pair; it still has no qualified Small before/after pair.

## Bounded model checksums — 2026-12-27

Small's new Dory worker hits the swap guard before creating its result directory. Source inspection finds `digest()` reads entire multi-gigabyte model files before that directory exists. This is a benchmark memory defect, not evidence that Dory finished loading or answering. The exact interrupted instruction was not sampled; keep the original failure and do not attribute all host paging to the model.

Replace the whole-file allocation with 1 MiB streaming reads, preserving SHA-256 values and file errors. New regression checks fail against the original implementation, including a 16 MiB allocation where the limit is 3 MiB. All three pass after repair, covering empty/binary data, chunk boundaries, missing files and directories. Full 745-method Python regression passes with eleven skips in 23.19 s.

[Actual 3.03 GB model checksum](model-checksum-summary.json) matches the pinned digest in 1.20 s, with 2.13 MiB peak traced Python allocation and 24.58 MiB process high-water RSS. The guarded worker exits cleanly with zero endpoint swap growth on M5. This measures hashing only, not inference, Small fit, whole-app savings or an answer-speed improvement. Intel's in-flight comparison retains its original source; destination rollout and corrected Small qualification follow separately.

## README performance histories — 2026-12-27

Owner changes the planned stacked bars to seconds over implementation steps, then requests one unified graph with model colours and measured combined configurations connected. The simplified README now shows [six histories on one axis](../docs/images/performance-history.svg), with [accessible values/conditions/sources](performance-history-table.md) and [versioned data](performance-history-v1.json). Blue identifies Gemma 12B, orange Dory 4B and green Intel's E2B; styles distinguish workloads/components. Each segment keeps one fixed workload/machine/aggregation/budget and comparable correctness. Connect a combined setup only with a matched measurement, never by summing independent gains. Dates label comparisons rather than inventing rollout dates; undated Intel steps are explicitly placed last.

M5 short fixed replies use the median six-request batch divided by six: 3.378 to 2.325 s. Native/LiteRT coding uses ten matched correct task outcomes, 54.62 to 36.56 s, retaining both stacks' 10/12 overall correctness and interrupted-trial limits. Dory compares six correct seeded repairs per version, 39.177 to 12.704 s; its owner-selected but unqualified status and different arithmetic failures remain. MTP first-token wait increases 0.717 to 0.855 s and stays visible as a red component-time regression. Small has no qualified paired answer-time baseline: the graph shows an explicit gap, not zero or another Mac's gain. Intel shows only derived time for 32 generated tokens from retained throughput ranges, about 4.025–4.061 to 2.067–2.149 s; no full-answer, median or confidence-interval claim. Intel LiteRT remains unsupported and no new CPU/model experiment occurs for this chart.

The standard-library loader rejects duplicate/missing/unknown fields, bool-as-number/index errors, nonfinite/out-of-bound measurements, duplicate steps, reversed/malformed dates, wrong seconds, changed source hashes and token-derived times disguised as full answers. JSON evidence binds original bytes; Markdown evidence binds one unique row. The renderer refuses silent panel omission. Missing histories create no numerical line. An isolated Python 3.12/Matplotlib 3.11.2 environment keeps plotting dependencies out of the app; SVG retains text, deterministic IDs and no generation timestamp. Two local renders produce byte-identical SVG/table, and the preview is visually inspected.

Twelve focused methods pass; final full 730-method Python regression passes with eleven optional skips in 20.51 s. Initial staged validation catches Matplotlib's generated trailing spaces inside SVG paths; commit is blocked, original finding retained, and the generator normalises line endings while preserving path-token separators. A new regression check and actual before/after path-token reconciliation pass. Final normalised SVG/table are byte-identical across repeats. Existing 31 Node/MCP passes remain applicable; no JavaScript/tool-schema changes. A bounded current-Dory review finishes in 42.63 s and flags possible cross-panel confusion; host inspection accepts an explicit different-workload caption, verifies the derived Intel labels and zero-based numerical Y axes, and keeps Small's intentional gap. This is model advice, not independent review or a qualification score. Its private job preserves settings, cleanup and original Native state. Source/figure/data/table/README are reconciled; original score/fixture hashes remain unchanged. Standing maintenance remains open: future verified changes must update the matching history and retain regressions/missing evidence.

## Dory 2.0 versus 1.0 on M5 — 2026-12-27

**Owner decision after the results: adopt Dory 2.0 for Dory coding and longer-task proposals.** This supersedes the earlier automatic gate-based retention decision; it does not change the failed gate scores or establish a quality-release pass. [Current selection and limits](dory-current.json) are consumed by the guarded `dory_work.py` command. Daily Gemma routing and private settings remain unchanged; archived Dory 1 drivers/assets remain for rollback. Version 2 improves coding and formatting while introducing a different arithmetic error. Independently validate calculations and code rather than treating selection as correctness.

| M5, two repetitions per version | Dory 1.0 Q5 | Dory 2.0 Q5 |
| --- | ---: | ---: |
| From-scratch coding, first proposal correct | 0/6 | **2/6** |
| From-scratch coding, final after public-only repairs | 0/6 | **4/6** |
| Seeded defects repaired, first/final | 6/6 | **6/6** |
| Combined final coding outcomes | 6/12 | **10/12** |
| Exact text controls | 28/60 | **48/60** |
| Post-hoc content diagnostic, not release score | 58/60 | 58/60 |
| Median seeded-repair task, including verification | 39.18 s | **12.70 s** |
| Median short text request | 2.455 s | **0.786 s** |
| Median first content, coding generation attempts | 1.857 s | **1.675 s** |
| Median server CPU seconds per coding generation attempt | 122.29 s | **1.15 s** |
| Median peak server RSS | 4.11 GiB | **3.31 GiB** |
| Median peak charged footprint, overlaps RSS | 0.665 GiB | **0.483 GiB** |
| Lowest sampled host available RAM | 5.11 GiB | **5.63 GiB** |
| Median Stop to idle slot | 663 ms | **121 ms** |
| Model-ready startup, observed range | 1.53–2.04 s | 1.03–13.50 s |
| Additional sampled swap within either work block | 0 | 0 |

The paired, correct seeded repairs take about 67.6% less time with version 2; median peak server RSS is about 19.3% lower. CPU counters include native user/system process work across threads, so seconds can exceed elapsed time. They exclude GPU execution and are neither energy nor whole-system CPU-use measurements. The two versions use distinct architectures and runtime forks: this compares their complete stacks, not isolated training quality or one compiler optimisation. Q5 denotes a quantisation class, not identical tensors. Startup varies sharply; no cold-start speed improvement is established. RSS, charged footprint, process-tree sums and available RAM are different overlapping views, not additive totals or a whole-app memory saving.

Both versions repair every seeded defect. Version 2 additionally repairs its initial run-summary implementation using public failures and produces correct connection-list code; version 1's from-scratch functions fail held-out unknown-field, whitespace or extra-field checks. Both still miss the configuration parser's whitespace boundary from scratch. No hidden failure is fed back to the same trial, and host edits are not credited to either model.

Text controls use six templates with five variants each, not a representative general-intelligence benchmark. Both make one arithmetic mistake per repetition, on different cases: version 1 gives 51 for 17*3-2; version 2 gives 92 for 24*4-2. The latter is a paired regression. Both add quotation marks when copying quoted text; version 1 also capitalises `Closed` and spaces compact JSON. Exact scores retain those differences; the separately labelled content diagnostic tolerates those formatting differences only. Neither has a general arithmetic qualification. Version 2 fails the preregistered 29/30 exact threshold, zero critical/exact-format failures and no-lost-paired-case gate; faster coding does not waive them.

Protocol: thinking off, four loops, last-loop attention KV, 4K context, F16 KV, Flash Attention off, GPU layers all, one slot; identical temperature 0/seed 42 sampler, uncached-request setting and fresh processes in interrupted ABBA order. Three fresh code tasks each have implementation and seeded-repair arms, at most three proposals/300 seconds per task, 2048 output tokens. Thirty text controls use 30 seconds/96 tokens. Actual sandbox reference/public/held-out checks pass and all defective seeds fail before inference; source/reference/scorer/model/runtime/policy hashes and acceptance criteria are frozen. Retain incomplete answers and every proposal. No production edits or archived overnight runs occur.

The initial version-1 block completes all work but its Stop control fails because daily task routing replaces the experimental target. Preserve that failure. A scoped cancellation-only harness repair bypasses daily routing; continuation retains the original work without replay, tests Stop/recovery separately, then completes version 2 twice and version 1 once. A continuation list/tuple preflight defect is repaired before model changes. The interrupted order and changing desktop memory/swap baseline limit causal timing claims. Both versions ultimately pass Stop/recovery, owned cleanup and unchanged 256 MiB swap-growth guards; original Native service and private settings are restored. No physical voice, energy, Small or Intel qualification follows from this M5 run.

[Sanitised scores/resources and gate failures](dory-version-m5-summary.json), [fresh fixture/reference source](dory_version_cases.py), [worker](dory_version_trial.py), [controller](dory_version_control.py), [reconciler](dory_version_summary.py), [Dory 2 provenance](dory2-provenance.json). Original raw prompts, proposals, frozen held-out artifacts, failure and restoration receipts stay private under `.native-runtime/dory2/`. Build explicitly with `python native_build.py --dory2-experiment`; this compiles the pinned server and quantizer on the destination Mac and never selects a model. Historical Dory 1 drivers remain available for replay.

Actual adoption-path exercise: `dory_work.py` generates a fixed-work speed-percentage helper in 8.63 seconds. Eleven independent sandbox checks pass, covering gain, slowdown, tie, fractional result, bool/float/string/None rejection and nonpositive rates. This is one checked proposal, not a general coding pass or a production code edit. The private proposal receipt remains unverified until the separate host-validation receipt; owned cleanup, unchanged settings and original Native restoration pass, with no new swap. Request/policy/source hashes bind the guarded job. Unknown policy fields/duplicate JSON keys, exact types/budgets, UTF-8 byte boundaries and uncertain cleanup restoration are checked. Full 718-method Python suite passes with eleven optional skips in 21.04 seconds; 31 Node checks and MCP schemas pass. The first sandbox-only suite failure on two real loopback sockets is retained; the authorised local-network rerun passes. Readme/reference restructuring after those checks changes documentation only; the 54 local links were checked separately.

## Source-bootstrap preview copied and verified on all three — 2026-12-26

ba2210a is pushed/source-synced everywhere. From clean M5 main, prepare fresh private metadata and build the real source-only app. The 39,050-byte/17-file payload is copied only to ignored private peer staging folders. All three verify exact pin, receipt, file modes and unchanged payload; actual system Python with real hardware facts selects Medium on M5/24 GiB and Small on ARM/8 GiB and Intel/32 GiB. Each decline-only UI exits without checkout/resume-state changes. Each app and system Python passes all 36 bootstrap methods.

Private INI/profile/project MCP and SSH-file hashes plus resident model identities remain unchanged. M5/Small retain their running models; Intel remains inactive. No desktop automation launch, source fetch, installer, enrolment or model inference runs in these app checks. Durable on-machine verification-v1 and node-0/1/2-bootstrap-app-v1 receipts remain private. First controller invocation fails on its repository import path before copying; retained preflight finding, corrected repository-root invocation succeeds without production edits. Preview path on source is ignored bootstrap/app-preview-v1/GemmaSourceSetup.app; peers use bootstrap/app-client-preview-v1/GemmaSourceSetup.app. Runtime/app acceptance remains incomplete: full 696-method root regression and component/decline checks do not qualify desktop launch, first login, new-install fit or cooperative registration. Items 132–136 stay open at 68/141; no category archived or default changed.

## Copyable source-bootstrap app preview component — 2026-12-26

Current item 132 (historical 123) gains --bundle and a stdlib app payload. Builder reads whitelisted regular Git blobs from clean committed main; metadata must pin that exact revision. Output stays fresh/ignored/private, carries no active INI/models/private keys/passwords, binds the payload inventory by hashes and publishes the shell executable last. Unknown/malformed inventories, changed/missing/symlinked payloads and version mismatches are rejected. This unsigned preview's hashes check integrity; they are not a signing/trust guarantee.

Shell/AppleScript templates open Terminal only when the owner launches the app. A checked existing Command Line Tools installation supplies system Python. The UI displays host/public fingerprint/version and a proposed fitting profile, then needs exact COPY consent before the existing pinned source fetch. Decline/EOF writes no resume state. Paths remain arguments/data, including literal quotes and shell characters. Private per-user Application Support state supports retries without editing the copied app. No installer or first-login key enrolment executes; desktop automation, installation/model-fit and peer registration still require later acceptance.

Nine new fixture methods pass: exact pinned payload/plist/modes and shell syntax; existing/public/symlink/dirty/wrong-version preservation; payload/receipt corruption/types/duplicates/traversal; declined/missing consent; malformed facts/destination; literal paths; isolated copied-payload process; CLI invokes Git only. All 36 bootstrap methods pass under system Python 3.9 (7.981 s). Full app suite passes 696 methods, eleven skips, 22.603 s. Initial copied-entry fixture fails because sandbox RAM detection returns unknown; production correctly refuses. Original unit-v2 and entry-finding-v1 retained; child receives synthetic hardware facts for its decline-only portability check, not a physical-hardware pass. No production fix or relaxed acceptance. Real metadata/app creation and actual-machine decline checks follow the clean-source commit; no desktop launch/inference/source-copy/install is implied by these unit results. Items 132–136 remain open at 68/141.

## Codex open-source harness compatibility/resource trial — 2026-12-26


Follow-up 2026-12-27: an isolated, model-free capture of the installed Codex client's actual request confirms Responses, developer/user message items, thinking effort none and both function and namespace tools. The [sanitised contract receipt](harness-contract-summary.json) binds the private original without publishing its instructions or local paths. A Chat-only adapter is insufficient; dropping namespaces, tool history or cancellation would not establish compatibility. The original Native resource failure remains a blocker, and no unchanged inference is retried. Keep the existing Helper. A future bridge needs separately tested namespace/history/stream/error semantics before a new resource trial.

Owner-authorised trial uses installed Codex 0.179.0-alpha.5.1, binary SHA256 `0fe4ede02297ff07539be00c74e08812ad817c19e04ad355156d533fe6db5393`. Provider/app-server source references are pinned at `f8cc658d4616a071489aa0d2d67a04b57cb20412`; exact extension-build-to-source correspondence is not established, so this is not a locally rebuilt-source benchmark. Separate child configuration homes contain no owner authentication. Synthetic temporary workspace only, existing Native 12B QAT/16K model, thinking off, no cloud fallback/new weights/configuration changes. Original scripts, configurations, events, fixture hashes and observer receipts remain ignored in codex-harness/trial-v1.

| Check | Observed result |
| --- | --- |
| Native /v1/models and /v1/responses | HTTP 200; one-token capped response explicitly incomplete, not an answer-quality pass |
| Actual Codex streamed tool loop | Four completed shell calls: list fixture, failing unittest (120 versus expected 80), read source and tests; no completed repair |
| Isolated app-server MCP discovery | Initialize succeeds; real helper stdio connection advertises only enabled helper_status with capabilities; tool execution through a model not tested |
| LiteRT protocol | Actual current Handler in a loopback contract fixture returns 404 for /v1/models and /v1/responses before SDK work; production SDK/model not loaded for this check |
| Guarded trial | Stopped after 21.723 s: sampled host swap growth 411.50 MiB exceeds unchanged 256 MiB threshold; polling can overshoot |
| Harness/driver process tree peak | RSS 462.81 MiB; charged/physical 368.49 MiB; overlapping counters, not a pure Codex-only measurement |
| Existing model charged footprint | 949.77 MiB before / 4188.45 MiB after; endpoint observations, not the sampled peak |
| Host available memory | 4.12 GiB before; sampled minimum 2.62 GiB; ordinary desktop activity, not isolated causal attribution |
| Cleanup/restoration | Guard confirms owned-group cleanup; same model PID, healthy and idle slot; private INI/profile/MCP hashes unchanged |

The host public test still fails because the repair was not completed; no hidden checks were fed back or quality score inferred from the interruption. The model's footprint/KV growth and the harness/driver overhead are separate; do not add overlapping counters or claim all host swap came from the harness. Native supports a real tool transport, but **retain the existing MCP Helper workflow**: full coding/cancellation/recovery/resource acceptance is unqualified. Direct LiteRT use needs Responses support or an explicitly qualified adapter. No same-load inference retry after the guard. App-server discovery exits normally; full descendant/cancellation qualification remains a separate requirement. Missing psutil in the first observer environment is retained as a preflight failure; using the existing observer environment and native app counters requires no installation. First CLI warns that Gemma model metadata falls back; future compact metadata/instruction/tool-budget work needs fresh headroom and the original guard, not a reset hidden behind a warm retry. Items 11–14 stay open.

## Item 123 real SSH source-copy staging — 2026-12-24

05530b6 is pushed/source-synced to all three Macs. Both peers copy the earlier privately pinned 257fe50 source from M5 into fresh ignored staging checkouts, verify its exact Git ID and reject a deliberately mismatched public host key. No installer/key enrolment runs, and no active installation is overwritten. Small transfers a 15.43 MiB checkout in 2.017 s and checks its ready copy in 0.260 s; its model/settings/SSH files are unchanged. Both app and system Python pass all 27 focused methods on each peer (Intel 9.061/8.270 s).

Intel's first controller times out after 300 s despite retained logs confirming both source-copy attempts, wrong-key rejection and both suites completed. No final result is claimed from that controller. Read-only inspection finds no remaining stdin test worker. A short v2 verification saves a durable receipt on Intel before returning over SSH; it verifies the pinned checkout and prior logs, repeats only the ready-copy check (0.323 s), and confirms unchanged model/settings/SSH files during verification. The initial transfer's timing and final observer assertion are unavailable. Original timeout, stage logs and new receipt are retained privately as node-1-bootstrap-fetch-v1/v2 and remote source-fetch-v1; Small receipt is node-2-bootstrap-fetch-v1. No inference trial or web restart. App packaging/installation/enrolment/registration acceptance still remains; TODO stays 66/132.

## Item 123 approved source-only fetch and resume component — 2026-12-24

The bootstrap CLI now offers an explicit --fetch/--approve-source-copy stage using existing SSH key access. No installer or key enrolment runs. A private pinned trust file, strict host checking, batch authentication and no agent forwarding/control sharing protect the connection. Private locked receipts bind the source manifest, canonical destination and device/inode; existing unowned/replaced/symlink folders are refused. Git processes have bounded waits, retained private attempt logs and owned process-group cleanup, including stubborn descendants.

Clone happens without checkout. The exact pinned commit and regular-file tree pass the shared known-private-path audit before checkout. Retry preserves completed copies, resumes an owned Git-only partial transfer and refuses changed origins/revisions, tracked edits, untracked or ignored work. Global Git configuration/templates, hooks, fsmonitor and non-SSH transports are disabled for this stage. Git history is retained for normal update ancestry; the current-tree path audit is explicitly not a content audit of every historical commit.

Twenty-seven focused checks pass in system Python 3.9, including eleven new fetch methods using real disposable Git with a clearly labelled fake local SSH transport. No authentication qualification is claimed from those fakes. Approval/types/bad hardware/timeouts, literal shell characters in paths, exact pinned older revision, offline retry/log retention, interrupted clone, private/symlink tree refusal, local work, changed trust/origin and descendant cancellation are covered. Two test-fixture errors (missing info directory with empty templates, sandbox-denied ps) are recorded; fixtures repaired without weakening assertions, heartbeat proves descendant stops. Raw system v2–v4 and initial finding remain private.

Full 687 Python methods pass with eleven skips in 17.275 s. Initial sandbox run fails two existing real-loopback fixture checks because bind is denied; retained raw v1, unchanged suite rerun with loopback permission passes v2. No live web/model/configuration change. Actual SSH source-transfer trials on authorised peers follow commit/source sync; copyable app, installer execution, first-login enrolment, registration and full hardware acceptance remain pending. TODO remains 66/132.

## Item 123 preparation-only checks on actual machines — 2026-12-24

Source 257fe50 is pushed and source-synced to all three. The fully installed M5 privately prepares mode-600 metadata from its saved own address, exact committed version and local PUBLIC host key; independent OpenSSH fingerprint comparison passes. The same private manifest is copied only to authorised peers' ignored runtime folders. No private metadata value is committed or printed in this report.

| Actual planning machine | Physical RAM | Planned fresh profile | App/system focused tests |
| --- | ---: | --- | --- |
| M5 ARM64 | 24 GiB | Medium | 10 / 10 pass |
| Small ARM64 | 8 GiB | Small | 10 / 10 pass |
| Intel x86_64 | 32 GiB | Small | 10 / 10 pass |

Every plan leaves the proposed destination absent and preserves real model PID/readiness plus INI/profile/MCP hashes. Metadata contains only the defined public-key/source/connection fields and stays ignored/private. Root full suite passes 670 methods with eleven skips in 14.277 s; root system Python 3.9 focused compatibility is executed, not inferred. Raw bootstrap-source-verification-v1, node-0/1/2-bootstrap-plan-v1 and private source-v1 logs retain evidence. Planning does not establish model fit or an actual installation. Executable bootstrap app, source fetch/resume, enrolment and reverse registration remain unfinished, so 123–127 stay open and count remains 66/132. No web restart, package install, key change or actual source fetch in these checks.

## Item 123 independent metadata/plan preparation — 2026-12-24

The new stdlib bootstrap_install package prepares private metadata and installation plans only. It does not fetch code, create a destination checkout, install packages or enrol keys. The copyable app/fetch-resume/registration engine remains future late work. Strict seven-field JSON is bounded and duplicate/non-finite safe; exact type/path/Git-ID/public-key/fingerprint gates reject malformed input. Public ED25519 fingerprint calculation interoperates with the installed OpenSSH tool. Preparation pins clean committed main, audits known private/runtime tree paths case-insensitively and writes fresh mode-600 ignored output without overwriting/following existing symlinks. gemma-bootstrap.json is additionally ignored if copied elsewhere.

Plans use the destination's own OS/architecture/RAM, select Small for Intel/8 GiB ARM or Medium for >=16 GiB ARM, reject unknown/<8 GiB RAM and Intel core-only, and reuse existing installer entry points with correct Git filename case. Planned Git/SSH preserves commit history, pins host key verification and quotes arguments; it is not executed. Existing configuration/models are not copied from the host or changed. CLI planning refuses an existing destination; metadata/plan output stays private.

Ten focused tests pass on app Python and system Python 3.9 (~0.6 s each), including disposable Git private/dirty-source rejection, malformed metadata, no input mutation, CLI no subprocess actions, output/symlink/existing-destination protection and actual OpenSSH fingerprint compatibility. Full 670 Python methods pass in 14.277 s with eleven explicit skips. Initial canonical-/var-path test expectation is repaired to Path.resolve semantics; production unchanged, original finding recorded. System py_compile's outside-cache denial is avoided by -B/compile checks. No new dependency or actual model/network/SSH trust/key changes. Raw bootstrap-units/system-python-v4 and bootstrap-python-v1 stay ignored. Real source metadata and peer dry-plan checks follow commit/sync; 123–127 remain open at 66/132 until full app/install/registration criteria pass.

## Item 99 PDF view component deployed everywhere — 2026-12-24

Source a774488 is pushed and all three web processes now run it with current app/styles/review assets. Actual static review script matches source byte-for-byte everywhere. Production login form/API denial, private hashes and resident models survive the web-only rollout. M5's first asset probe fails in system Python 3.9 before HTTP because tomllib is unavailable; retained failure, only that probe rerun in app environment and passes. No extra successful restart or peer probe repeated.

| Peer final-source checks | Small | Intel |
| --- | --- | --- |
| Full Python methods | 660, 11 skips, 13.019 s | 660, 11 skips, 23.339 s |
| Actual Chrome review / chart | 27 / 15 pass | 27 / 15 pass |
| Node | Pass | Runner unavailable; skipped |
| Resource guard / cleanup | No stop / confirmed | No stop / confirmed |
| Ending swap growth | 0 MiB | 19.25 MiB |

Both retain own E2B GPU/CPU model, private settings and readiness; no SDK framework import or new fixture profile. UI commands use no model calls. Root final checks remain 31 Node, 660 Python (eleven skips), review 27/chart 15; new generic draft rendering or whole-app physical voice/memory/energy is not qualified. Raw node-1/2-review-views-v1 and node-0/1/2 web/asset receipts stay private. Current component uses the real PDF table-review surface; generic draft prototype remains separate. Live microphone, physical playback and independent screen-reader acceptance leave 99–102 open at 66/132. README explains explicit approval and private unsaved-edit limits.

## Item 99: PDF Original/Revised/Diff component — 2026-12-24

**App-owned local controls** now extend the existing PDF table-review pane. Original/proposed extraction supplies exact source strings; a bounded linear common-prefix/suffix diff uses text nodes, never model markup. Tabs and local commands change views without model calls, history mutation or approval. Diff cannot save; the original save/skip API remains explicit. Unsaved edits survive tab/page navigation in a bounded eight-page in-memory cache: reject new drafts when full, never evict existing unsaved work, free only a matching acknowledged save. Only 24 id/view choices persist across reload; private drafts do not. Closed/changed/revisited page/scan/save contexts reject late responses and preserve edits made while saving.

| Local executed check | Result |
| --- | --- |
| Actual isolated full-app PDF review | 27 pass; zero model calls/input tokens |
| Existing full-app chart regression | 15 pass |
| Node, including five strict controller/diff cases | 31 pass |
| Complete Python suite | 660 methods, 11 explicit skips, 15.272 s |

Review includes exact currency/newlines/Unicode/source reconstruction, literal markup, 44 px controls, real keyboard Arrow/Escape/focus return, local send/confirmed-text commands with attachment, page/edit/reload retention and delayed page/scan/save/return/edit scenarios. Existing settings/current model PID preserved in actual UI runs. No new whole-app memory/energy or physical-audio measurement is claimed. Generic draft prototype remains separate from this PDF surface; live microphone and independent screen-reader acceptance stay open.

Original Node fixture-parser dependency and browser reload-readiness failures are retained and repaired without removing assertions. Browser v2 passes 25, v3/v4 pass final 27; partial progress is retained before reload. Host source review strengthens cache overflow to prevent data loss. Local Gemma SDK 12B suggests already-covered cache cases, 17.607 s/no new swap/Native restored; no model proposal applied, self-review only. Raw artifacts remain ignored. Next: peer qualification and web-only rollout, preserving each Mac's own Native selection; TODO remains 66/132 until human gates pass.

## Final model-free client recheck for 112–117 — 2026-12-24

Source 3c9c76b is pushed and deployed on all three checkouts. Final Small and Intel runs each pass fourteen signed-in SSH/browser transport checks on both connection cycles while local model-file access and local inference-runtime imports are blocked in the browser process. Twelve focused methods pass per client. Both guards exit 0 with no stop, confirmed cleanup and zero ending swap growth. Native PIDs/settings/readiness remain unchanged; no new fixture Chrome process or profile remains. M5 fixture exits cleanly and preserves its Native worker/settings. Full M5 suite passes 660 methods in 14.008 s with eleven explicit skips. Raw node-1/2-tunnel-workflow-v3 and host-v3 receipts remain private; earlier v1/v2 failures and passes are retained.

This establishes signed-in transport and a browser client that needs no access to local model weights/runtime. It does not establish real-model answer quality, microphone or audible remote speech; the audit guard is not a general OS sandbox and existing owner models were not removed. Production model/web listeners are separately confirmed localhost-only on all three. Human live-M5 voice/Stop checks on both clients have been requested without asking for a password. Full production file/stream/disconnect and untested full-install acceptance remain explicit. Tasks 112–117 remain open at 66/132 until their complete criteria pass; calibration 132 stays last. No further production restart, Intel heavy inference or archived trial.

## Both physical clients pass signed-in synthetic SSH transport — 2026-12-24

Source 25dbd57 is deployed to all three checkouts. Actual client Chrome reaches the isolated M5 fixture over real SSH and exercises Gemma's real authentication, upload, streaming and Stop endpoints with synthetic data/worker; this is not live-model or audible-speech qualification.

| Client | Checks per connection | Reconnected cycle | Guard / cleanup | Ending new swap |
| --- | ---: | --- | --- | ---: |
| Small | 14 | All 14 pass again | No stop / confirmed | 0 bytes |
| Intel | 14 | All 14 pass again | No stop / confirmed | 0 bytes |

Each client also passes eleven focused methods; native model/settings stay unchanged and healthy, and no new fixture Chrome process/profile remains. M5 fixture exits and preserves its Native worker/settings. Initial private launcher import failure occurs before fixture or peer starts; corrected v2 succeeds, retaining all original evidence. Independent actual listener inspection finds web/model sockets on localhost only on all three Macs. Raw node-1/2-tunnel-workflow-v2, host-v2 and node-0/1/2-tunnel-listeners-v1 stay ignored.

A new audit guard blocks local weight files and inference-runtime imports in the fresh browser process. Local fourteen-check Chrome run still passes; four fixture methods pass including guard boundaries, and full 660 Python methods pass in 14.008 s with eleven skips. This test guard is not a general OS sandbox and does not uninstall or stop existing models. Client source rollout/recheck with this guard follows; physical speaker playback and complete live-model tunnel acceptance remain open. TODO stays 66/132; calibration 132 stays last.

## Signed-in transport fixture for 113–115 — 2026-12-24

An isolated fixture uses actual Gemma login/templates/upload/chat-stream/Stop routes with synthetic credentials, temporary files/journals and a deterministic worker. Real local Chrome passes fourteen checks, including pre-login denial, sign-in, deliberate CSRF rejection, exact upload identity/bytes, first token before released completion, final answer, active Stop, disconnect cleanup and logout revocation. No actual model, microphone or audio generation is involved. Three new target/isolation/cleanup methods pass; complete 659 Python methods pass in 12.910 s with eleven skips.

Original dependency/import and test-oracle failures remain private. Browser v1 cannot import an unnecessary MCP dependency; v2 encounters the app fetch wrapper repairing the deliberately invalid token. Lazy imports and a captured original fetch correct the fixture checks; v3 passes. Initial unit failures distinguish invalid route/method expectations from a fixture guard masking Flask's bad-Host routing; the corrected guard preserves 400 and unit v3 passes. Expected HTTP denial response bodies now explicitly close, with regression coverage. Production authentication is unchanged. The prior local Gemma socket-leak suggestion is rejected by an actual reserved-socket spawn-failure test; after receiving this evidence the model retracts it. This is host-validated self-review, not independent review.

Small/Intel signed-in SSH fixture checks follow source deployment. Physical audio, real-model signed-in workflows and clients with no local model remain unqualified; TODO 112–117 stay open at 66/132. Raw local-v1/v2/v3 and unit-v1/v2/v3 artifacts preserve failures and repairs.

## SSH tunnel boundary component for 112 — 2026-12-24

A read-only saved-connection checker opens an owned localhost-only SSH forward, verifies Gemma health/login headers, anonymous API denial and unexpected Host rejection, then closes and reconnects. Batch/key/host verification and disabled agent forwarding remain; independent non-forking SSH prevents shared-master lifetime confusion. HTTP proxies and redirects are disabled, response/startup bounds enforced, and failures stay in fresh private results. README gives the actual forwarding command, separate browser password, sign-out/closure and saved-peer check instructions. No owner credential/session, LAN listener, model generation or upload is used by these boundary checks.

| Actual route | Two connection/check/closure cycles | Settings/model preserved |
| --- | ---: | --- |
| M5 to Intel | 1.905 s | Yes |
| M5 to Small | 0.722 s | Yes |
| Small to M5 | 1.045 s | Yes |
| Intel to M5 | 0.880 s | Yes |

All four routes pass; seven initial checker methods pass on every Mac, with no SDK framework imported. Final additional real-socket spawn-failure method passes locally. Full regression results and retained local review are recorded in the checkpoint. Raw node-0/1/2-tunnel-boundary-v1 receipts remain ignored. These component passes do not establish signed-in audio/file/stream/cancellation acceptance; 112–117 remain open and progress stays 66/132. Calibration 132 remains last; no heavy Intel inference retry or archived trial.

## Routing 128–131 deployed and peer-qualified — 2026-12-24

Commit 932a656 is pushed and all three source checkouts match. M5 uses Native conversation and LiteRT work; actual standard SSH/MCP, file/coding/bookkeeping/RAG/image/Stop and retained service readiness are verified with the limits below. Small/Intel retain their own Native E2B GPU/CPU and existing voice/memory policy; no SDK framework import, download or autoload. Their full 648-method Python suites pass with eleven explicit skips in 12.78/20.32 s. Each passes fifteen real isolated Chrome checks with zero UI model requests. M5/Small Node 26 pass; Intel Node runner unavailable is skipped, not passed.

Both peer observers exit 0 with no guard stop, confirmed cleanup and zero ending swap growth. Private settings and model PIDs remain unchanged. Production web-only rollout loads this commit everywhere and preserves actual resident models, login forms and anonymous API denial. Intel's first redundant fetch fails before web shutdown; retained failure is followed by exact-HEAD-verified successful restart. No other successful server restart is repeated. Raw node-1/2-task-routing-v1 and hybrid-final-v1/v2 rollout receipts remain ignored.

Tasks 128–131 close at 66/132. Calibration 132 remains the final pending task, so the category is retained in TODO. Shared model-format/near-capacity failures, broad quality/energy/controlled-memory and independent microphone/screen-reader/SSH-browser workflow gates remain open. No universal speed/memory claim, new model quality score or archived overnight/Dory/thinking-on run.

## M5 production policy and shared-worker lifetime — 2026-12-24

The actual M5 INI now selects Native conversation and LiteRT work; other values are preserved. Activation confirms Native ready, zero startup swap growth and production login/anonymous API protection. A real standard SSH/MCP review from Small switches the M5 to SDK and returns 4 [S1] with the correct SDK identity, preserving Small's own Native worker/settings. Conversation then returns READY on Native and confirms SDK exit. No file write or successful workbook/RAG phase is replayed.

The first command-created Native worker fails the later client-exit readiness probe. That failed receipt is retained and a normal helper host is separately restored. Hybrid workers now start in an independent service session and remain PID-managed across client exit; Native-only portable behaviour stays unchanged. Benchmark Runtime disables detachment so experimental workers remain under observer cleanup. Two added methods cover production/benchmark/disabled choices and restored lifecycle state. Real production SDK coding and Native conversation subsequently each use their own service group and survive their creating clients; actual post-client probes confirm Native ready. This lifecycle repair changes no weights, sampling or reply budgets. Raw m5-hybrid-client-exit-failure-v1 and detached-sdk/native/retention-v2 receipts remain private.

The helper-check utility also now records the actual answering model rather than stale preflight identity; its expanded real synthetic MCP test passes. Full 648 Python methods pass with eleven skips, and 26 Node checks pass. Peer source/config/UI checks and fresh web-only rollout still follow the commit; 128–131 remain open at 62/132. Calibration 132 remains the final pending task. These production checks do not replace general quality, controlled-memory, energy or full SSH-browser acceptance.

## Backend-policy INI write serialization — 2026-12-24

After routing commit 0ec722d, a regression demonstrates that a cached parser could overwrite an unrelated setting changed since the previous read. The backend configurator now uses the shared peer-registration/password ini.lock and reloads after acquiring it. All six atomic/routing-config methods pass, including latest-value preservation, non-mutation, SDK preflight, rollback and portable installer cases. Original failure and passing receipts remain private. This repair changes no model/request behaviour or private INI; no inference phases are repeated. M5 activation and peer checks follow the repair commit.

## Item 128: M5 task routing prepared and functionally checked — 2026-12-24

The owner requests Native conversation and LiteRT file, bookkeeping and coding work, with later calibration as final task 132. An explicit, default-disabled chat.work_backend policy scopes the existing model lease across a whole task. Direct/lazy-stream chat, Excel and browser model calls, Helper template/tokenization/review and document work share the selection. Only user task/file/follow-up context selects work; generic system/tool text does not. This is a deterministic intent rule, not semantic classification of every paraphrase. Matching workers are reused; a different owned backend is stopped before reload. Shared PID-managed workers survive short-lived clients, while explicit release still finds SDK before FLUX. Status and peer replies report the actual resident/answering model. Small/Intel stay Native; no SDK import/download/autoload. Atomic CLI preflight verifies pinned assets/packages and preserves unrelated INI values; portable/core reinstall behaviour is tested.

| Synthetic functional phase | Observed time | Outcome |
| --- | ---: | --- |
| Native conversation, already loaded | 0.68–0.75 s | Correct READY |
| Native to SDK, actual MCP review | 7.64–8.17 s | Correct cited number, actual SDK identity; worker survives client exit |
| Warm SDK coding | 0.95–1.13 s | Correct integer; same worker |
| File chat plus Kokoro WAV | 12.97 s | Exact receipt, valid WAV clips; physical speakers unverified |
| Excel create/preview/edit | 77.38 s | Exact cells, source retained, verified persisted receipts |
| Two-revision RAG | 3.21 s | Current amounts/citations and changed source hashes |
| SDK generation start, busy barrier and Stop | 1.08–1.11 s | Settled cancellation/recovery |
| Return to Native after Stop | 3.60 s | Correct READY |
| Image-file SDK switch | 9.73 s | Correct shapes/counts |
| Final Native conversation | 3.74 s | Correct READY |

These are one or two workflow samples, not matched speed rankings or calibration thresholds. Native/SDK share context and thinking-off policy but use different packages; prior exact-format/near-capacity failures remain open. The first run fails after the successful Excel/RAG/Stop phases on ConnectionResetError from the SDK shutdown health probe. The client now treats connection failures on health checks as unhealthy while propagating cancellation. A focused repair run verifies the remaining handoff/image/recovery gates without replaying successful workbook writes or reporting a new quality score.

Original failed comparison-bca740e14dfe4beeaacbf50e53f88176 and successful targeted comparison-a75dfbb3daf848c4a3f36a559950a0cc both confirm cleanup, restored original SDK service, unchanged private settings, zero ending swap growth and no resource-guard stop. Minimum available memory is 4.25/4.32 GiB. Every phase snapshot checks exactly one owned worker at the private endpoint. The fixture keeps MCP child groups under its observer; production uses the normal stdio grouping, with deployment checks still required. Parent Native/descendant samplers exclude SDK after its MCP parent exits; direct worker snapshots and whole-host guard are retained, with no total-memory or RAM-saving claim.

Full 645 Python methods pass (11 skips), 26 Node checks pass; final additional follow-up cases pass. New unit bootstrap isolates standard unittest from owner configuration while direct optional hardware checks retain their settings. A bootstrap oracle exposes unittest's rewritten argv[0]; corrected detection passes both isolation/direct-entry checks. Local model review's disabled-None concern is rejected by explicit caller guards and executed default-path regressions; self-review only. Persistent app-owned Selected: Native/LiteRT labels are enum-checked and survive history reload; they identify selection without claiming model execution for local operations. The final actual isolated Chrome run passes fifteen synthetic UI checks with zero model calls/new swap, preserved settings/model PID and confirmed cleanup (task-routing-ui-browser-v1/guard-v1). No private M5 policy switch yet: production remains globally SDK until commit, peer checks and the verified activation transaction. Count stays 62/132; tasks 128–131 remain open, calibration 132 stays last.

## No-timeout policy verified on all three Macs — 2026-12-24

Commit e7243a7 is pushed and source-synchronised. M5, Small and Intel each pass fifteen auth/setup methods and an actual isolated synthetic Chrome sign-in; all guards confirm cleanup with zero ending swap growth. Private settings and selected model PIDs remain unchanged. Verified web-only restart on all three applies the policy and retains production login forms and anonymous API denial. Passwords and private INIs were not rewritten; the one update restart requires fresh sign-in, with no later elapsed lock. Raw node-0/1/2-no-timeout-v1 and no-timeout-v1-web receipts remain ignored.

The owner's subsequent routing request is queued separately: M5 Native conversation / LiteRT file, bookkeeping and coding work, with one resident model and no silent replay. It is not implemented yet; current M5 remains globally LiteRT, peers Native. Tasks 128–131 cover implementation and machine checks; final task 132 calibrates cold/warm/cached crossover, switch overhead, memory and correctness. Count is 62/132 closed. Existing broad quality/energy/tunnel acceptance stays open.

## Owner-requested no-timeout browser sessions — 2026-12-24

The owner wants password protection for new remote access without a timer interrupting planned Hey Gemma sessions. The web session directory now has no elapsed deadline. Flask's signed-cookie verification remains, with no implicit cookie-age timeout; login issues a browser-session cookie with no explicit expiry. Sign-out/restart revocation, the 64-session bound, password checks and origin/CSRF boundaries remain. Browser closure may clear its session cookie. Existing private passwords/settings need no changes: legacy web.session_hours is ignored and fresh templates omit it.

Four added methods verify forty-day wall/monotonic advancement, no cookie expiry, logout/replayed-cookie rejection, tampered-cookie/restart rejection and exact bounded directory behaviour. Full 633 Python methods pass with eleven explicit optional skips. This is a functional authentication-policy change, not a speed or universal security claim. M5 LiteRT/Small Native/Intel Native choices remain unchanged; broader signed-in SSH/audio/file acceptance stays open. Source sync, per-machine auth/Chrome checks and verified web-only restart follow this commit; one fresh sign-in is required after that restart, without a later elapsed lock.

## Item 99: three-Mac chart rollout verified — 2026-12-24

Commit 152cb18 is pushed and all three source checkouts match. Actual full-app synthetic Chrome passes thirteen checks on every Mac, with zero chart-command model requests/input tokens and exact source/history preservation. M5 and Small pass all 23 Node methods; Intel has no Node test runner, so its Node suite is explicitly unavailable rather than passed. Intel's two preflight failures were the missing runner, not an inactive model; later inspection confirms the restored E2B service ready. No dependency installation or guard change.

| Full-app chart UI run | M5 | Small | Intel |
| --- | ---: | ---: | ---: |
| Command to two frames, six-sample median | 33.15 ms | 34.50 ms | 33.35 ms |
| Sampled tree peak RSS | 1.18 GiB | 0.95 GiB | 0.72 GiB |
| Sampled tree peak charged footprint | 0.63 GiB | 0.51 GiB | 0.33 GiB |
| Minimum whole-host available memory | 5.17 GiB | 2.09 GiB | 12.82 GiB |
| Ending swap growth / guard stop | 0 / none | 0 / none | 0 / none |

These are synthetic UI-only runs with already-running models, not full microphone/speech workloads or controlled physical-memory comparisons. Concurrent local review affects M5 host readings. Each guard confirms cleanup; private settings and each selected model process remain unchanged. Review v2 withdraws its v1 finding after caller evidence; this is local self-review. Raw peer receipts are node-2-item99-production-v1 and node-1-item99-production-v3, with original preflight failures retained.

Verified web-only restart on all three loads the new committed source and preserves settings/model PIDs. Production login forms and anonymous speech API denial pass everywhere. M5 stays on LiteRT, Small/Intel on their own Native E2B. No owner credentials or browser profile were used. Item 99 and machine children remain open for live microphone, production draft review and independent screen-reader acceptance; TODO stays 62/127. Private rollout receipts: node-0/1/2-litert-chart-controls-v1-web.

## Item 99: production chart view routing prepared — 2026-12-24

Bar/line charts now have local Bar, Line and Data buttons, a semantic table and status announcements. Exact English view commands use the ordinary send path, including submitted transcripts, without model requests or conversation-history changes. Charts become eligible only after the terminal completion event; failed/Stopped requests reject late completion and never fall back to an older target. Rendering copies the validated source, preserving labels, amounts and input/renderer independence. Malformed fields, unknown keys, non-finite numbers, bool/number confusion and 16-point bounds reject. Literal, compound, attached-file and continuation requests retain ordinary handling. Reload preserves the selected view and exact source; 44-pixel controls support keyboard activation. Original/Revised/Diff remains an isolated prototype, not a deployed review feature.

Four new Node methods pass, bringing the suite to 23; all 629 Python methods pass with 11 explicit optional skips. Actual M5 Chrome passes thirteen full-app synthetic checks, including source/history fidelity, confirmed-transcript routing, zero inference requests, unfinished/Stop rejection, reload and real Enter activation. Command-to-two-frame samples are 23–219 ms (median 33.15 ms); these are six UI samples, not an end-to-end voice latency ranking. The external guard confirms cleanup, no stop and zero ending swap growth. Tree RSS/charged views peak at 1.18/0.63 GiB; minimum whole-host available is 5.17 GiB. A separate local Gemma review runs concurrently, so host figures are not a controlled chart memory comparison. App settings and selected model PID are preserved. Evidence: private item99-production-m5-browser-v1 and guard-v1 receipts. Live microphone, physical audio, independent screen-reader acceptance and full-app 8 GB qualification remain open; peer deployment/checks follow the commit.

Intel rollout follow-up: corrected full suite passes 629 methods (11 skips), but its own Native smoke run stops at 293.5 MiB new host swap, exceeding the unchanged 256 MiB guard. Cleanup is initially uncertain; automatic restoration correctly refuses overlap. Separate recovery proves experimental worker/model processes absent, then restores original E2B and preserves settings. Retain the original failed controller comparison-2481c3cc710d418e9446706c417275da and separate recovery-v1 receipt; this is not a passed smoke test. Small's corrected focused 18-method suite and 19 Node checks pass. No Intel/Small backend or model change.

## M5 local trial activated; peer checks in progress — 2026-12-24

Preparation commit 95584b4 is pushed and source-synchronised to both peers. The private M5 selection is now LiteRT, with the qualified ring-buffer bundle, 16K context and thinking off. Verified project web/model restart preserves every unrelated parsed INI value, keeps Native fallback files, adds zero startup swap and retains login/anonymous API protection. A real selected-worker Helper request passes without replacing its process. This is the owner's reversible local experiment; item 29 stays open for retained shared quality failures, energy and controlled whole-app memory.

Small's own Native E2B regression/smoke/Helper controller completes, confirms guard cleanup, restores its original state and preserves private settings (comparison-c4a8ac239c364ff099c636f1c7d4db3e). Intel's first controller fails before smoke on two pre-existing test portability assumptions and restores its original Native state (comparison-365ff8b66cce499fa17c505dec23fd81). The exact command test now explicitly covers both CPU and GPU settings. The legacy real Tk GUI test becomes an explicitly documented opt-in, retaining every original assertion; Intel's missing Tk library remains unqualified, not repaired or counted as a pass. No runtime/package installation or peer model change.

## M5 optional LiteRT runtime: functional checks and local-trial preparation — 2026-12-24

The owner requested M5 default adoption after application checks, retaining Native on Small/Intel. The adapter is promoted into inference_backends with compatibility benchmark entry points, private INI selection and an explicit Native rollback. Fresh installation defaults remain Native. No SDK framework is imported into the app process. This prepares a reversible owner-local trial; broader item 29 quality/energy/controlled-memory gates remain open.

Thirty frozen new backend-level name/amount/time/negation/adversarial/read-only cases pass on both stacks. These are not ASR/speaker/WER trials. The initial SDK run retains its later lifecycle failure; the thirty answers were not replayed for a new score. A separately frozen 14,998-token extraction control fails on both backends, both user-only and with the actual persona: both echo record/filler instead of extracting the identifier. The older exact tool-note failure remains shared. Neither is repaired or a quality pass.

Actual Helper prompt rendering/tokenization uses the public SDK method and preserves complete evidence. Real short cap/normal-stop tests prove SDK stop is overloaded: one output token is length, while READY naturally ends after two tokens. Counter instrumentation is now enabled; the earlier 33% coding timing was measured before this change. Broken, truncated and unterminated streams remain incomplete, including nonstream tool requests. The old 512-token default is removed; a real default-budget reply returns all 250 exact integers with 1,141 generated tokens and a natural stop. No model/sampler/context/cache reduction or extra runtime dependency was introduced.

All eleven real app/Chrome checks pass on both stacks, including history, uploads, Stop/recovery, Kokoro WAV decode/playback clock, charts and managed release/restart. SDK bundled text/vision smoke reuses its worker; Native still reloads modes. Final controllers confirm cleanup, restored Native and unchanged private settings. These serial single-workflow timings are informative, not a repeated latency ranking:

| Actual app elapsed time | Native | LiteRT |
| --- | ---: | ---: |
| First READY | 7.34 s | 5.97 s |
| History seed / recall | 1.31 / 1.81 s | 5.77 / 5.84 s |
| Text upload | 2.28 s | 6.17 s |
| Image question | 17.12 s | 8.85 s |
| Recovery after Stop | 0.92 s | 6.37 s |
| Spoken reply, including server-side speech work | 5.76 s | 2.02 s |
| Chart request | 9.71 s | 5.04 s |

The coding improvement does not imply uniformly faster voice chat: cached follow-ups favour Native, while the image/chart samples favour LiteRT. Cold/warm speech effects are not isolated. Whole-workflow minimum available memory is 3.13 GiB Native / 4.48 GiB LiteRT, with 0 / 1 MiB ending swap growth. This includes browser/speech and provider handoffs, is not GPU-complete process accounting or a controlled physical-memory saving. Energy and physical-device audio remain unverified.

The default headless muted audio clock stalls at 0.0053 s over three wall seconds. An explicit silent sink advances 3.01 s and ends correctly; the final automated playback check uses that declared sink. No Core Audio/device reset, owner browser profile or credential access. Original failures are retained: package-name collision, macOS framework-launcher ownership, a Helper citation oracle, SDK counter-disabled probe, Native-only smoke barrier, stalled headless clock and a legacy mock stream missing a terminal frame. Host unit checks repair the concrete code/test defects; shared model failures stay open. Small's own E2B review preserves its PID and is labelled model advice, not independent review.

Private evidence under .native-runtime/coding-v2 includes SDK functional comparison-39c8f63539f746bc92e35fbae31b2426, Native app control comparison-9ba9a2e03808441b966061747b8f2568, completion proof comparison-ec04ccc0913547dfbb1c388746c3740b and long-answer proof comparison-e005e31dadd34b71af8997cb1a2f69c0. Checkpoint retains earlier failures and immutable control hashes. Final source tests: 629 Python methods pass (eleven skips), 19 Node checks pass. Peer rollout and private M5 selection are separate next steps; no switch is claimed here.

## Items 104–107: Splash prerequisite check — 2026-12-24

Current primary documentation and served-family registry were rechecked; [the source assessment](../docs/SOURCE_ASSESSMENTS.md) records links and limits. Existing Gemma targets have no listed family; no Splash runtime/model download or benchmark occurred. Intel's Apple Silicon platform prerequisite fails, so 107 closes with a documented unsupported outcome. M5/Small and parent 104 stay open for a compatible selected candidate and measured fit. A different-model example is not a same-model improvement or an 8 GB qualification. Native defaults remain unchanged; current TODO count is 62/127 closed.

## Item 103: fixed pretrial quality release contract — 2026-12-24

The versioned definitions in benchmarks/quality-release-gates.json apply before future English ASR, transcript-context and answer-quality trials. They do not qualify an existing model, collect recordings, start tuning or install runtime enforcement. SKILLS.md requires future trial preparation to bind policy, private fixture/reference labels, scorer/normalisation, model/runtime/prompts, task order, budgets, machine and speaker/reviewer provenance before generation. Semantic and utility labels require independent reference-based validation; model advice cannot certify its own answer.

| Gate fixed before the next trial | Required result |
| --- | --- |
| Declared output format | 100% successful |
| Critical names/amounts/dates/units/negation, invented actions or claims | Zero errors |
| Utility under a frozen per-case rubric | At least 95%; no paired pass-count decrease |
| Raw / documented normalised micro-WER | At most 20% / 15% |
| Paired raw and normalised WER regression | At most one percentage point each |
| New hallucinations with added transcript context | Zero |
| Nonempty speech output for silence | Zero |

Use at least 30 frozen cases, at least two distinct held-out speech speakers disjoint from training/development/prompt design, and at least three cases per names/numbers/negation/silence/adversarial category. Synthetic silence is not a speaker. Missing speaker provenance leaves the release unqualified. A single-owner microphone check remains a useful development test but cannot satisfy this release gate.

Raw WER uses unchanged case-sensitive whitespace tokens with punctuation retained. Normalised scoring uses Unicode NFC/casefold and whitespace tokenisation only, preserving punctuation, names, number/currency spelling and negation. Report edit/reference counts and both micro-WER values; WER may exceed one. Empty-reference silence has a separate false-speech gate, with no fabricated WER denominator. Critical field judgments remain necessary even when aggregate WER passes. Utility means the preregistered expected behaviour is achieved, or uncertainty is handled as the case rubric specifies, without unsupported actions/claims.

Every baseline/candidate and context-off/on pair uses identical audio/tasks and independently frozen supported facts. Report every regression and subgroup, including failures, timeouts and missing results. Missing/incomplete/unscored cases block release and remain in its denominator. Repair on development data; later versions need fresh disjoint held-out cases. Never feed hidden answers into repairs or loosen a threshold after seeing a failure. Existing resource guards remain mandatory; quality does not qualify speed, energy, memory or another computer.

Static checks verify duplicate-free JSON, exact threshold/corpus types, required categories/provenance and five pass/fail boundary calculations. Private policy hash/check receipt is item103-policy-check-v1.json. No corpus or semantic scores were produced; future runners must implement and test enforcement before claiming qualification. These are initial pretrial thresholds, not empirically demonstrated capability. Item 103 defines the contract; it does not mark any model or dataset as passed.

## Item 99: isolated local view-control trial — 2026-12-24

The prepared trial reuses the existing chart and Original/Revised/Diff renderers. Six fixed English commands change display state without a model call, model input tokens, screenshot context or data edits. Buttons are at least 44 pixels high; chart values remain in a labelled table, review text has a fallback, and status changes use a live region. Native buttons and review arrow/Home/End navigation preserve keyboard access. The trial accepts typed text or a pasted confirmed transcript; microphone capture and production-chat routing are not integrated.

Four Node methods, plus all 19 existing/new Node checks, pass. Real isolated Chrome runs pass on M5, Small and Intel: six commands, exact source text, focus/control identity, malformed arguments, stale revisions, partial updates, Stop precedence, reload selection and actual keyboard arrows/End/Enter. An array-as-target coercion failure was retained and repaired with explicit string validation. The first M5 browser invocation failed in the app environment without Stagehand; the already-installed isolated browser environment passes. No dependencies were installed. Local Gemma's missing-ID review finding was withdrawn after caller evidence; this is bounded self-review, not independent review.

Each browser uses synthetic data and a temporary isolated profile. All three observers report exit 0, no guard stop and confirmed cleanup. Peer configuration hashes/model PIDs are preserved, and temporary profiles removed. These are isolated-page checks with existing applications present, not full-app or controlled memory-saving comparisons. Negative retained-JS-heap deltas are noise, not evidence of savings. No production web restart or default change.

| Isolated trial measurement | M5 | Small | Intel |
| --- | ---: | ---: | ---: |
| Synchronous first-view construction | 8.6 ms | 14.9 ms | 477.2 ms |
| Median command-to-two-animation-frames | 33.2 ms | 33.8 ms | 32.0 ms |
| Sampled tree peak RSS / charged | 1008.5 / 438.2 MiB | 948.9 / 328.0 MiB | 573.7 / 206.7 MiB |
| Minimum host available (remaining) memory | 4.80 GiB | 2.12 GiB | 12.54 GiB |
| Ending host swap growth | 0 MiB | 0 MiB | 98 MiB |

Construction is synchronous DOM/canvas work, not a measured first paint. The two-frame delay includes display scheduling. RSS/charged views exclude full GPU/system accounting and must not be added together. Intel's 98 MiB host swap increase remains below the unchanged 256 MiB guard; background application effects are not isolated.

Private evidence: item99-m5-ui-v2/browser-v2 and item99-node-1-v1/item99-node-2-v1 under .native-runtime/gemma-helper; peer receipts contain the inner browser and observer records. Independent screen-reader usability, live English microphone commands and complete application integration remain unverified. Item 99 and machine children 100–102 stay open at 60/127 closed. Open benchmarks/visual_controls.html for the prepared trial; README gives its isolated test command.

## Item 98 completed: thinking-off coding comparison — 2026-12-24

Two Native and two LiteRT blocks each score 5/6, giving **10/12 correct per stack**. Each has 4/6 first-pass implementations, 4/6 first-pass seeded repairs and 6/6 final seeded repairs. Configuration and tool-ordering tasks pass first proposal throughout. Native context repair needs two proposals each time; LiteRT needs three. Native context implementations time out at 120 s. LiteRT first context proposals complete but fail public checks; both repair prompts are 11,394 UTF-8 bytes and are rejected by the fixed 10,000-byte collector limit. Their final outcomes are incomplete, retaining the actual incorrect first proposals and blocked repairs. No proposal budget is reset or failed cell excluded from the correctness denominator.

| Measured quantity | Native | LiteRT with local-attention ring buffers |
| --- | ---: | ---: |
| Final correctness across both blocks | 10/12 | 10/12 |
| Mean time, ten matched correct tasks, including checks/repairs | 54.62 s | **36.56 s** |
| Mean time across all twelve task outcomes | 65.58 s | 49.11 s |
| Server CPU time per matched correct task | 3.531 CPU s | 0.413 CPU s |
| Client CPU / verification-worker CPU per correct task | 0.195 / 0.103 s | 0.120 / 0.110 s |
| Sampled tree peak RSS, two blocks | 8.47 / 8.36 GiB | 0.78 / 0.81 GiB |
| Sampled tree peak charged footprint | 1.58 / 1.65 GiB | 2.61 / 2.60 GiB |
| Minimum whole-host available memory | 4.70 / 4.54 GiB | 4.46 / 4.79 GiB |
| Ending swap growth within each completed block | 0 / 0 MiB | 0 / 0 MiB |
| Load-to-ready, excluding checksum work | 2.05 / 2.54 s | 5.10 / 4.08 s |

LiteRT takes 33.07% less time on matched correct tasks and 88.31% less server CPU time. These CPU counters exclude GPU work; energy is unmeasured. RSS and charged footprint are overlapping OS accounting views with different backend allocation paths, not additive totals or GPU-complete measurements. **No whole-system memory saving is established**: available memory overlaps and charged footprint is higher for LiteRT. All available-memory figures mean remaining memory, not used memory. Different quantised model packages, template/speculation/cache mechanisms and only two repeats limit generalisation.

The first SDK startup failed before coding; its missing observer receipt and separate verified recovery remain intact. The continuation preserves Native block 0 byte-for-byte, explicitly changes only the SDK cache choice and recovery machinery, then runs LiteRT/LiteRT/Native. This is interrupted counterbalancing with different host swap baselines, not an uninterrupted ABBA run or an isolated cache/backend causal test. Completed blocks have no guard stop; new receipts confirm cleanup, and the controller confirms original Native model restoration and unchanged private settings. No production model/backend change or Small/Intel qualification follows.

Private evidence: comparison-97e81dc1ccd74c9699e5c37a8d815f3e controller/continuation, four block results and reconciliation-v1.json under .native-runtime/coding-v2; the inherited observer and original failure are in comparison-f1037761f3a74c65b5175c877770f5cd. Host reconciliation verifies inherited bytes, all lifecycle gates and arithmetic. Seven archived fixture/score files retain original hashes. The 609-test suite and separate seven-observer/15-focused checks pass. Item 98 closes at 60/127; bounded prompt handling remains a documented comparison limitation, not a successful repair claim.

## Item 98 interrupted trial and recovery — 2026-12-24

Native block 0 completed with five of six tasks correct. Configuration implementation/repair took 50.93/36.90 s; tool ordering implementation/repair took 46.15/37.25 s. Context implementation reached the 120 s response limit and remains incomplete, with partial code unscored. Context repair passed after two proposals in 101.53 s; its first proposal failed. These are one block's task times, not comparative speed results.

LiteRT stopped during startup before coding. Its cleanup signal raised PermissionError, leaving no observer receipt: the exact original stop reason cannot be recovered. Whole-host swap ended approximately 349 MiB above the original baseline, exceeding the 256 MiB allowance. Startup GPU allocation logs are not measured total RAM use. No LiteRT coding score or memory improvement is established. The original controller failure remains unchanged; a separate recovery receipt verifies experimental processes absent, then the original Native model restored and ready.

The observer now retains stop evidence even when cleanup signaling fails and requires proven group absence. Seven actual observer checks and 609 Python tests pass (eleven dependency/optional skips); fifteen focused generation/controller/cache checks pass. Continuation tests reject fixture/generation drift, altered native budgets and already attempted SDK proposals. An initial macOS temporary-path test failure is retained, followed by its corrected passing rerun.

The next SDK condition explicitly enables its optional local-attention ring-buffer cache, retaining model, 16K context, sampler and all resource guards. Only remaining blocks resume, preserving the original native reference and every proposal. This records an interrupted counterbalance and changed SDK cache configuration, not an uninterrupted ABBA comparison. No production default changes. Item 98 remains open at 59/127 closed pending the actual continuation and lifecycle/resource checks.

## Item 98 preparation: focused matched coding comparison — 2026-12-23

Four M5 blocks are declared before inference: native, LiteRT, LiteRT, native. Each block reuses one loaded runtime for three implementation and three seeded-repair tasks. Same frozen fixture, 16K context, thinking off, temperature 0/top-k 64/top-p .95/seed 42, output cap 3,072, response cap 120 s, shared task cap 300 s and three proposals. Different quantised model packages and provider template/speculation/cache mechanisms mean this compares installed stacks rather than isolated backend causality. Native and pinned SDK assets/packages are verified; startup and checksum work remain separate from task latency. First/final correctness and real repair cost use item 97's stronger evaluator.

Private streaming journals preserve partial public code; incomplete, unexpected reasoning/tool output, malformed transport and unsettled cancellation cannot pass. Model execution stays sequential under the normal-model lease. The 256 MiB new-swap threshold is retained, with 2,100 s per six-task runtime block and a 2,130 s observer bound. Other observer callers keep their original 600 s default. Owned inference groups are killed before cleanup receipts, including SIGTERM or a group-leader exit; restoration runs after lease release and refuses overlap if cleanup cannot be established. CPU, native/process-tree RSS and charged accounting, host available memory/swap and restoration are recorded; energy remains unmeasured.

Preparation checks pass: full 602 Python tests (nine optional/dependency skips), separate five-test real SDK observer suite and twelve-test real sandbox suite. Ten generation/controller methods cover partial retention, matched settings and restoration ownership. Fixed reference loading avoids bootstrapping the web app. An empty worker-exit diagnostic was reproduced and repaired with explicit exit status; raw original failure is retained. The final private qualified-v5 bundle requalifies the revised loader/evaluator, retaining 26 public and 18 held-out checks. Earlier bundles remain untouched and are correctly rejected after source drift. Original archived scores are unchanged. M5 local review v1 hits its output cap; narrowed v2 says no concrete finding with preserved native PID/no guard stop. No independent review, code-generation result or performance gain is claimed yet. TODO 98 stays open at 59/127 until actual repeated trials and restoration are verified.

## Item 97: coding fixture version two verified — 2026-12-23

The successor is separate from the archived evaluator, overnight119 fixtures and previous score files; hashes confirm those files, including unrelated untracked summaries, are unchanged. Three contracts cover configuration overlay, tool-result ordering and prefix-preserving context budgets. The fixture has 26 public checks and 18 fresh host-side held-out checks, plus independent reference sources and three explicit seeded defects. Missing/malformed inputs, exact bool/int/float types, unknown sections/fields, duplicate IDs, content types, budget/order boundaries, non-mutation and nested output/input aliases are checked. Candidate execution remains confined to the AST/builtin-restricted macOS sandbox, with 2-second CPU/5-second wall/192 MiB RSS limits and bounded 64 KiB output capture.

| Acceptance | Verified result |
| --- | --- |
| References and meaningful repair seeds | All 44 distinct checks pass references; all three valid seed functions fail named public checks. |
| Frozen provenance | Private non-overwriting public/held-out/reference/seed artifacts, fresh canaries and dependency hashes; drift, invalid modes, symlinks, duplicate/non-finite manifest data rejected. |
| Repair lifecycle | At most three generated proposals; public expected-versus-actual feedback only, with every prompt/attempt preserved. |
| First/final correctness | Held-out checks score first and final proposals only after generation ends; no hidden results enter subsequent feedback. Seed baseline, first implementation and first repair remain separate. |
| Failure accounting | Incomplete, unexpected reasoning/tool output, cancellation, exhausted repairs and held-out failures cannot pass. Test-double preflight/checkers are labelled and cannot substitute for real sandbox qualification. |

Full suite: 587 Python tests, four optional skips. Separate real-sandbox run: all twelve new methods pass, including references, seed failures, three controlled seeded-repair trajectories, exact types, alias/mutation checks, CPU timeout and output limits. These controlled callbacks prove harness behaviour, not model repair ability. One test initially constructed malformed trailing JSON instead of a duplicate-key object; its oracle construction was corrected, with the original failure retained. Bandit is unavailable. The bounded M5 Gemma design review restates the isolation requirement without a concrete counterexample; host phase/leakage checks verify it. Guard exit 0/no stop/zero ending swap growth and preserved native PID. No independent review or measured token-saving claim.

The verified private qualified-v3 bundle is frozen before any new model trial. Source review reproduced a NaN diagnostic serialization crash: failed proposal values now use JSON-safe bounded diagnostics, including size summaries for very large integers. Host and actual-sandbox regressions pass; the original item97-nonfinite-before-repair-v1 evidence and superseded frozen bundles remain unchanged. Revision hashes correctly reject those earlier bundles after the repair. README documents its no-inference preparation command and identifies the old overnight commands as archival. TODO 97 closes at 59/127; native versus LiteRT thinking-off comparison is the next separate item 98. Production web/model defaults and owner-only overnight start are unchanged.

## Item 93 acceptance and rollout complete — 2026-12-23

Source b824a85 is deployed on all three Macs. Verified web-only restarts preserve native model PIDs, private settings and browser credentials; login forms and anonymous API denial pass everywhere. Each own native model stays ready. Actual synthetic workbook creation, preview-dependent edit, original preservation and host-reopened/journal agreement pass on all three, alongside root 575 Python checks (three optional skips), each peer's 104 critical regressions, Node 15 and valid MCP schemas.

The two-revision native grounding oracle also passes everywhere: correct current amount 17 then 70, S1/page 7 evidence and changed source hashes despite identical source size/timestamp. Small takes 0.78/0.69 s with 1.12/0.71 native CPU s; Intel 1.63/1.48 s with 8.72/8.11 CPU s; M5 3.44/2.20 s with 1.47/0.69 CPU s. Different installed models and warm/cache/desktop states prevent a matched speed ranking. All workbook/grounding guards exit 0 without stops or ending host-swap growth. Native process memory views in the table below remain overlapping, incomplete accounting rather than total app/physical use or memory remaining. Energy is unmeasured.

TODO 93/94–96 close from the declared supported-workflow checks, taking the score to 58/127. The category remains active with its unfinished peers. Code owns write receipts, deterministic calculations, tool permissions and document assembly; model advice is not proof of execution or universal factual correctness. Generated English claims retain the documented lexical/quoted-example limitations, and document hashing retains collection-dependent disk cost and possible private extraction snapshots after forced termination. Raw failures, corrections and item93-* rollout/model/resource evidence remain private. No owner files/actions, model/default changes, thinking-on or overnight trials were involved. Completion-note/source sync is documentation-only and requires no further web restart.

## Item 93: own-model tool qualification on three Macs — 2026-12-23

Both peers are source-synced to d08dfed and each passes 104 critical regressions. Real installed-model proposals go through production MCP/ledger against synthetic private workbooks. Host reopening verifies all four created cells, preview-token-dependent B2 edit from 17 to 13, original preservation and truthful journal/task status. No uncertain write is retried.

| Installed computer | Create / preview-edit wall seconds | Native CPU seconds | Sampled native peak RSS GiB | Sampled charged GiB |
| --- | --- | --- | --- | --- |
| M5 medium | 24.71 / 26.02 | 5.77 / 2.39 | 2.64 / 2.71 | 2.25 / 3.18 |
| Small E2B GPU | 6.62 / 10.44 | 4.04 / 3.98 | 0.175 / 0.186 | 0.261 / 0.271 |
| Intel E2B CPU | 33.96 / 32.22 | 165.00 / 157.38 | 4.14 / 4.16 | 1.37 / 1.37 |

CPU time sums across cores. Memory columns overlap, exclude other app/OS/GPU allocations and are not additive total memory. They are sampled process views, not model size or memory remaining. Different installed models/backends/cache states prevent a matched hardware or memory-savings comparison. Every guard exits 0 without a stop or ending host-swap growth; original native PIDs, settings and readiness are preserved. No energy measurement.

New tool_grounding fixture tests actual helper answers against source ID S1/page 7, then changes 17 to 70 while retaining size/timestamp. M5 returns the correct amount/citation on both revisions in 3.44/2.20 s, 1.47/0.69 native CPU s, with distinct source hashes and preserved native PID/readiness. Raw item93-native-* and item93-grounding-* receipts remain private. This bounded fixture is not general factual correctness. Peer grounding and verified web-only rollout remain open before parent/machine acceptance closes; normal suite remains 575 Python (three skips), Node 15 and valid MCP schemas.

## Item 93: generated claims and current-model tool trial — 2026-12-23

Generated chat/read-only Excel sentences now pass a conservative English completion-claim check before display or speech. Detected unsupported assurances become an app-owned unverified response; verified Excel replies remain code-owned receipts. Sentence buffering preserves exact text spacing and speech overlap with later generation. Explicit readback is separate. This lexical check can miss unfamiliar wording and reject quoted examples; coding-helper replies retain their existing unverified-advice label. It is not universal semantic verification. Excel native/limit calls now receive Stop, check it after generation/before tools, and explicit negative write instructions with straight/curly apostrophes exclude mutation tools.

Nine new methods pass, covering the reported affirmative claims, negations, passive wording, split tokens, cancellation, real read-only MCP final/limit replies, forty negative permission cases and preserved safe-stream text. Full 575 Python tests pass (three optional skips), Node 15 and MCP schemas pass. Original focused/chunk/Done failures remain private; the first trailing-space oracle and two older expectations were reviewed against the deliberate sentence/unverified contract before correction. M5 local review v1 was overfiltered by an experimental helper hook, removed before final verification; v2 proposes a bypass already blocked by host execution. No independent review or model-authored repair claim.

The opt-in tool_orchestration fixture exercises the actual installed native model and production MCP/ledger against synthetic private files, independently reopening results. M5 thinking-off create: 24.71 s / 5.77 native CPU s; preview/edit: 26.02 s / 2.39 CPU s. Native sampled peak RSS 2.64/2.71 GiB and charged footprint 2.25/3.18 GiB are overlapping views, excluding other app/OS/GPU allocations, not additive total memory. Original B2 remains 17, new B2 is 13; exact values, journal status and preserved model PID/readiness pass. Guard exit 0/no stop/zero ending swap growth. One warm trial is not broad coding quality or energy qualification. No owner files, cloud tools, speech, model changes or uncertain retries. Parent 93 and machine acceptance remain open pending peer trials/regressions and verified rollout.

## Item 93: exact document versions — 2026-12-23

Document results now bind source bytes, excerpt bytes and page/location to stable passage identities. Current file hashes replace timestamp/size as the cache freshness decision; legacy indexes rebuild once. Private streaming extraction snapshots avoid a whole-file byte copy in Python, and helper/web answers check current source hashes after inference before releasing text or speech. Web document answers therefore wait for that final check; ordinary chat streaming is unchanged in this component. Source links open the indexed file/version, refusing stale versions or ambiguous hash parameters. Anonymous download snapshots preserve verified bytes through byte-range responses and close after use; Markdown headers cannot redirect citations to a different PDF.

Ten new synthetic regression methods pass, including actual stdio MCP transport, equal-stat changes, helper/web mid-inference changes, legacy migration, snapshot bounds/modes/cleanup and changed-source downloads/ranges. Full 566 Python tests pass (three optional skips); earlier Node 15 unchanged. Initial stale-excerpt and duplicate-query failures are retained privately. Hashing every eligible file on every search adds collection-dependent disk work, not yet benchmarked across the Macs. Private extraction snapshots can survive forced process termination in the system temporary directory; normal cleanup and anonymous response cleanup are tested. This is functional provenance validation, not universal answer correctness or a measured performance improvement. Parent 93 and machine gates stay open pending generated/read-only prose and actual native-model/resource qualification.

## Item 116: private web setup in every installer — 2026-12-23

Both architecture installers now call the existing private --install setup after app dependencies and unified configuration/runtime checks. The shared ARM path covers full/core modes. Existing credentials stay byte-for-byte unchanged without a password prompt; a fresh interactive installation uses private terminal input, while unattended installation stays locked and prints how to finish setup. No owner password is read/reset and no listener/auth policy changes.

Three new synthetic methods verify credential preservation, unattended locked/no-creation behaviour and interactive hash-only mode-600 storage with no password output. Focused 11 setup/access checks and full 530 Python tests pass (three optional skips); both shell scripts pass bash -n. Preceding Node 15 is unchanged. This validates the setup entry point and integration sequence, not a clean dependency installation or complete authenticated browser/tunnel workflow. Full workflow acceptance remains open under 116/117.

e213d94 is synced on all three Macs. Their actual configured setup entry points preserve private credential/config hashes without prompting, and each passes 11 synthetic auth/setup regressions with model PIDs unchanged. The optional real-Chrome fixture accepts a validated fresh parent-owned profile for exact cleanup outside the guarded worker. Synthetic sign-in passes on M5 in 2.83 s, Small 2.17 s and Intel 2.28 s, with same-origin POST/302 and authenticated fixture DOM. All guard exits are zero with no stop/ending swap growth and profiles removed. SDK navigation diagnostics are retained rather than suppressed. A separate nonempty synthetic-profile refusal preserves its sentinel. Owner passwords, sessions and browser profiles are not used.

Combined deployed production API-denial/login-form checks, actual credential-preservation checks, policy regressions and real-browser synthetic sign-in complete the bounded Small/Intel local-login subtasks 118/119: 54/127 closed. Full signed-in browser/tunnel/voice/streaming/file workflows remain pending under 116/117. Native read-only health confirms all three current models READY without additional loads or generation. No whole-app memory, energy or universal security claim follows from these local fixtures.

## Item 108: optional private context files — 2026-12-23

The three prompt files are optional and disabled by default through shared gemma.ini. Installation seeds comment-only private starters without replacing edits. Identity notes can personalise ordinary chat; writing rules apply to drafting; company facts apply to company/client/team/project questions. Each file has a 1,000-character limit, missing files are optional, comments add no facts and symlinks are refused. The generic skill adds no tool permissions or completion evidence. Dedicated browser/helper/file tools and earlier readback/speech-review routes are preserved. Private copies are ignored and not automatically shared; generic examples and README fill-in instructions are tracked.

Nine synthetic methods pass, including disabled no-I/O, unfilled files, exact limits, file modes, non-overwriting preparation, symlink rejection, invalid/unknown INI settings, prompt scope, normal handler integration and shared installer hook. The existing configuration matrix covers 20 architecture/profile/core combinations (2 × 5 × 2). Full 527 Python tests pass with three optional skips; preceding Node 15 is unchanged. This establishes functional scope and bounded prompt input, not measured inference speed/memory or model adherence to every preference.

d7c66fe is deployed on all three Macs. Each passes 31 focused tests and actual non-overwriting private starter preparation, file-mode and default-disabled checks. Private settings, existing context edits and model PIDs are preserved. Verified web-only restarts retain login forms and unauthenticated API rejection. Item 108 and its three machine subtasks are complete: 52/127 closed after adding those explicit machine subtasks. Other answer-quality work keeps the category active in TODO.

## Item 93: unsupported action claims — 2026-12-23

The reported fileless calendar/payment/reminder request and its speech-review turn now receive an app-owned explanation before model text or speech: the app cannot make those external changes and has not done so. The reported follow-ups retract the earlier unsupported claim, without inventing reminder removal or blaming the user. Recognised declines do not create an automatic completed chat-task entry. Explicit readback, local commands and selected file/Excel workflows retain their existing paths. Stop is checked before emission and before speech.

The original four failing subcases are preserved privately. Seven new regression methods cover the reported turns, cancellation, API task tracking, malformed/duplicate operation types and history non-mutation. Full 504 Python tests pass with three optional skips; Node 15 passes. Small and Intel assist with example classification using their own E2B models: both fail the first two proposals, then copy supplied contrasting examples correctly on attempt three. Host validation parses their actual outputs and checks app behaviour. All six guarded calls preserve model PIDs with no guard stop; no independent review, code-development success or token-saving claim follows.

859d7ef is deployed on all three Macs. Both peers pass 27 focused action/readback/Excel checks, preserving model PIDs and private settings. Verified web-only restarts retain the password form and unauthenticated API rejection. No owner authentication data is read or changed.

Excel write-enabled replies now come from a request-local ledger rather than model prose. It freezes validated arguments and source hashes, rejects repeated write attempts, accepts only direct successful MCP results, then reopens the new output to check requested cells/rows, source preservation and output hashes. Missing/malformed/stale results cannot produce a verified-save message. Valid partial results remain visible alongside unfinished changes. A failed verification does not delete a possibly useful output or automatically repeat an uncertain write. Stored formulas are not recalculated, and value persistence does not establish financial correctness or whether a model-proposed edit was appropriate.

The original no-tool false-save reproducer fails before repair. The first real MCP transport check also fails: this installed SDK returns JSON text without structuredContent. The repaired consumer accepts one bounded direct JSON text block with unique keys, then applies the same strict file verification. That transport test performs real create/preview/edit calls only in a synthetic temporary folder. Fourteen new methods cover malformed/unknown/duplicate inputs, bool versus numeric values, boundaries, frozen arguments, borrowed/duplicate requests, stale source/output, partial results and success/failure/duplicate client flows. Full 518 Python tests pass with three optional skips; preceding Node 15 is unchanged. No Bandit installation is available; executed tests and compilation are not a universal security audit.

M5's installed 12B gives one bounded excerpt review with no concrete finding in 11.92 s, model PID preserved, no guard stop or ending swap growth. Two private launch failures (import path, then question-length limit) occur before inference and are retained separately. The later MCP compatibility repair is host-tested, not covered by that earlier model review. No independent review or measured token saving is claimed.

The initial intent/history guard is not a universal model-output filter. The first Excel ledger covered write-enabled turns in memory. The following durable extension supersedes that storage limitation; broader read-only/generated prose, source/page freshness and tool/model qualification remain open under 93/94–96. No calendar/payment/reminder integration or model/voice setting change is added.

Resumed 93: private SQLite now records pending attempts before a write MCP call and commits verified file evidence before a positive completion reply. Request IDs and operation/argument hashes reject replay; uncertain writes block further automatic writes. Metadata includes source/output identities and hashes, counts and timestamps, excluding raw arguments/cell values/passwords. FULL-sync transactions, private modes, a 40-attempt bound, immutable verified timestamps and read-only snapshots preserve crash/Stop/partial evidence. The authenticated request-metadata endpoint describes recorded evidence, not current worker liveness or unchanged files forever.

Task status now derives from the app-owned execution scope. Verified writes can complete; partial/unverified work stays non-done, and Stop retains files/evidence. Ordinary chat completion explicitly means reply processing, not an external action. A repeated active ID cannot create an orphan task. Interrupted workers send a terminal stream event. Persistence failure blocks completion claims without deleting a potentially useful file or repeating a write.

Full 548 Python tests pass with three optional skips; Node 15 and MCP schemas pass. New tests include a real crash subprocess, concurrent requests, replay blocking, strict metadata types/counts/paths, non-mutation, private modes, no raw inputs, partial/Stop outcomes, persistence failure, direct synthetic MCP writes and anonymous endpoint denial. Original task-label and source-ID validation failures are retained; the source-ID check is repaired, and the old ambiguous-label oracle is updated for the intentional reply-only wording. A test-edit indentation error is separately corrected. A further cancellation/transport failure reproducer is repaired: the request stays stopped, pending/verified evidence survives, and async execution context resets. No Bandit installation is available; these checks are not a universal security audit.

M5's installed 12B gives one design-only review with no concrete finding in 2.42 s, model PID preserved and guard exit zero/no stop. Host tests find the later source-ID issue. Primary EasyTool/TaskBench assessment is recorded in the source register; no framework, cloud run, dataset download or borrowed code is involved. No independent review or measured token saving is claimed. Three-machine/tool/resource qualification and the remaining 93 acceptance follow; the parent is not marked complete from this component.

The next 93 slice adds one strict, bounded JSON-object parser at native transport and MCP validation. Original checks reproduce duplicate-key loss, malformed-name errors, non-finite numeric acceptance and nested aliases. The repair preserves invalid inputs for rejection, copies valid objects independently, rejects false/null roots rather than turning them into empty arguments, and enforces 64 KiB/depth-32/10,000-node bounds. Invalid/excessive call batches and duplicate explicit IDs fail before any batch call executes. Three invalid/skipped proposals end the Excel tool loop with app-owned unverified status; existing ten-turn/four-call limits remain.

Eight new methods cover malformed names, duplicate keys through transport, non-JSON/non-finite values, alias independence, false/null arguments, invalid batches/IDs, exact size/nesting/cycle/bool-integer bounds and an actual MCP-session check that invalid proposals never invoke a tool. Full 556 Python tests pass (three optional skips), MCP schemas pass and prior Node 15 is unchanged. No model/default/voice/auth/INI or extra dependency change. Three-machine/resource qualification and exact document-source freshness remain open; no app speed, memory or universal security improvement is claimed from these unit checks.

18e8937 is deployed on all three Macs. Both peers pass 41 focused action/readback/Excel/receipt checks, including real synthetic-folder MCP writes. Private configuration/editor/profile hashes and model PIDs remain unchanged. All three verified web-only restarts retain the login form and deny unauthenticated API access. These checks do not qualify new model reasoning, whole-app memory or physical audio/energy.

## Item 53: current M5 MTP ablation — 2026-12-23

Keep the existing M5 MTP setting. Four fresh native processes per mode, ordered ABBAABBA, use the same installed 12B QAT target, 16K context, batch/ubatch 256, cache RAM 0 and thinking off. Three short literal/reference-AST controls run twice in each process with prompt caching enabled, temperature 0, seed 42 and a 96-token cap. All 48 controls pass; each case returns identical text across modes/repeats. This is inference timing and validation preservation, not an executed programming/repair score or microphone-to-voice comparison. [Allowlisted metrics and capability facts](mtp-current-summary.json).

| M5 observation | **Existing MTP on, draft length 2** | MTP off |
| --- | ---: | ---: |
| Median sum of six response waits | **13.95 s** | 20.27 s |
| Median native CPU work during six requests | **0.419 CPU s** | 0.712 CPU s |
| Median first content token | 0.855 s | **0.717 s** |
| Median fresh-process readiness | 2.03 s | **1.53 s** |
| Median per-process peak model RSS | 7.819 GiB | **7.126 GiB** |
| Median per-process peak charged view | 0.949 GiB | **0.554 GiB** |

The fixed six-response wait is 31.16% shorter with MTP, and sampled native CPU work is 41.17% lower. MTP raises the model-server RSS view by about 710 MiB and the separate charged view by about 404 MiB. Those counters overlap, omit other app/OS/GPU-service costs and must not be added or called total physical app RAM. CPU work is not energy. Whole-matrix minimum host available is 5.27 GiB; ending swap is unchanged and no guard triggers. Ordinary desktop activity and filesystem caches are uncontrolled. First-token/readiness waits are higher with MTP, so no universal latency claim follows.

The unchanged 256 MiB/600 s outer guard and per-runtime guards remain active. The original model returns READY in 1.84 s; actual live flags confirm MTP length 2 restored, and all protected INI/editor/native/app metadata hashes match after full tests. No default, weight, context or voice change. Actual Small GPU and Intel CPU E2B installations have no configured drafter or live MTP flag; on/off is not applicable to their current profiles, not a universal backend incompatibility verdict.

Five validator tests pass, including one local Gemma-authored method. Its first proposal incorrectly indexes a list and uses a null answer; concrete failure feedback yields a valid changed-function counterexample in the second proposal. Host checks its oracle, executes the method and verifies the installed AST matches the reviewed proposal. Independent host tests first expose malformed-row acceptance/crashes, which are repaired with failures retained. Full 497-test Python suite passes (three optional skips); earlier Node 15 is unchanged. No independent review or measured token saving is claimed. Full voice overlap, physical memory/energy and peer resource qualification remain open under 53/54–56; no overnight trial is started.

## Item 49: preserve working helpers during failed rebuilds — 2026-12-23

The Apple speech builder previously replaced the installed executable before signing and verification. Executed signing/verification failure tests leave the new binary in place, reproducing a damaged-install risk. The builder now compiles, signs and verifies a complete candidate bundle in private staging, then publishes it with rollback. A failed rollback keeps the previous bundle outside temporary cleanup and reports its recovery path. Unexpected files/symlinks are refused. A subsequent interruption regression exposes the first repair's gap; publication now also restores the old bundle on interruption. Both failing versions are preserved privately.

Six regression methods cover compile/sign/verify failure, first installation failure, successful replacement, publication failure, interrupted publication, failed rollback and invalid destinations. Full validation passes 488 Python tests with three optional skips; the preceding 15 Node checks are unchanged. M5 Gemma reviews the initial scoped rollback wrapper in 11.63 s without a concrete finding. The later interruption refinement is host-tested; this is not independent review.

M5's real staged build passes four locally compiled native components: C PCM exact values/non-mutation, signed Swift helper and both C++ Whisper wrappers. The wrappers' no-model argument errors verify launch/link/protocol only, not transcription accuracy. A fresh alias app has the expected bundle ID, local-network usage explanation and icon. The complete staging run takes 43.07 s; a separate signed replacement of the already staged Apple bundle takes 1.91 s. Both guards pass with no new swap; installed native hashes/manifest, configuration, live app metadata and selected model PID are preserved. An initial private replacement probe fails on import path before building; its corrected run is separate evidence.

`benchmarks.installer_staging` accepts a fresh directory inside ignored .native-runtime, streams protected file hashes and records per-component results without publishing to the live installation. It uses installed dependencies/pinned sources. No model download, recording, native inference or app launch occurs. [Allowlisted installation evidence](browser-installation-summary.json).

Small passes four native rebuilds plus fresh alias metadata/icon checks in 11.53 s; Intel passes its applicable three C/C++ rebuilds and fresh alias checks in 4.97 s. Each keeps live native files/manifest/config/app metadata and model PID unchanged, model ready, no ending swap increase and no guard stop. Intel macOS 15 does not build the macOS 26+ Swift helper. Both peer checkouts use f08bf44; no live app rebuild/restart occurs.

Actual Small browser normal/Stop/forced ownership checks all pass, with no owned processes/profiles left or prior Chrome exits. Intel normal/Stop pass; the first forced-stop run passes owned cleanup, then a prior Chrome process exits. Its identity/cause was not retained. An unchanged targeted repeat passes with every prior Chrome identity preserved. Keep the failed first run; no production cleanup bug is established, and the test is not weakened. These are localhost deterministic browser/model fixtures, not model-quality or broad public-web readiness results.

The bounded current-install checks for 50/51 are now complete, alongside already-complete Intel ONNX/config 52: TODO 48/124 closed. Parent 49 stays open for broader provider readiness and unperformed clean full/core dependency-install coverage. Whole-workflow memory failures and energy/human gates remain separately open under 45/53.

Initial real-provider check on M5 passes: its current native 12B reads the [Python JSON documentation](https://docs.python.org/3/library/json.html) through the production browser agent and returns the correct function name with one supporting snippet. A separate bounded reference fetch verifies that snippet with whitespace normalisation; no planner action/link following occurs. The 27.04 s task preserves model PID/protected files and ends with no swap increase. Native CPU counters increase by 7.10 s; existing-model memory snapshots and automation-group peaks are recorded separately. This is not a full app memory peak, energy measurement, phase breakdown or speed comparison. No source snippet is copied into the public summary.

`benchmarks.provider_readiness` fixes the question, source, short-evidence budget, current model lease and 120 s task cancellation. Four validation methods cover malformed/missing/unknown inputs, wrong functions, invented/irrelevant evidence, quote boundaries, source/actions and non-mutation. Full 492-test Python suite passes (three optional skips); earlier Node 15 is unchanged. This one M5 task establishes useful local information gathering, not Small/Intel qualification, search relevance, exact DOM freshness binding, browser reuse or a model-quality score. Keep current Chrome/search settings and parent 49 open.

After qualification, only generated staging native/build/dist trees are removed on all three Macs. Original results/logs and archived build receipts/alias metadata are retained privately; live native/config/app metadata hashes and model PIDs are rechecked unchanged. The removed staging allocation is about 217 MiB on M5, 67 MiB on Small and 136 KiB on Intel, measured with du rather than as net device free-space change. Source, installed models and working helpers are preserved.

## Item 45: real frontend/native/Kokoro resource trial — 2026-12-23

M5's installed 12B thinking-off model passes fresh/repeated speech, active-generation Stop, no late playback and fresh-reply recovery through the real routes, HTML and JavaScript. Synthetic storage and an isolated browser protect owner data. Chrome uses its explicit silent processing sink: real WAV decoding, graph processing and queue events, with no physical speaker output. The original model is restored READY in 1.31 s. [Allowlisted results](browser-workflow-summary.json).

| M5 observation | One guarded workflow |
| --- | ---: |
| First speech / repeated speech / recovery speech | 8.92 / 0.69 / 2.26 s |
| Stop to client quiet / native idle | 0.012 / 0.454 s |
| Instrumented process-group peak RSS / charged view | 10.44 / 6.12 GiB |
| Minimum whole-host available memory | 2.48 GiB |
| New host swap | 150.44 MiB |

Process-group counters include Chrome and automation, can count shared pages more than once, and must not be added or called total physical app RAM. Available memory is headroom, not use. Ordinary desktop activity and uncontrolled filesystem caches limit attribution. This single run establishes no speedup, memory saving or energy improvement. The swap increase stays below the unchanged 256 MiB guard but remains a concern.

The first default-output run times out after receiving valid audio; a diagnostic retry shows the audio clock stalled near 5 ms despite a running state. It is deliberately interrupted, including the outer guard runner, so that attempt has no complete outer resource receipt. Both restore the selected model. Local clock controls preserve an SDK-default mute mistake and an insecure about:blank control; a secure local-file silent sink advances and ends correctly. Production audio settings stay unchanged. These are separate conditions, not a retroactive pass for physical output.

482 Python tests (three optional skips) and 15 Node checks pass, including the new evidence-preservation/exclusive-model preflight checks. The local Gemma wrapper review first fails before inference on the cancellation interface, then reaches its output limit. A separately scoped receipt-interpretation question completes correctly in 6.65 s: a failed inner workflow remains failed even when the guard reason is null. Host source/results validation decides acceptance; no independent code review or measured cloud-token saving is claimed.

Both peers pass their silent-clock preflight, then hit the unchanged host-swap guard before a complete workflow receipt. Small's native sampler observes +315.88 MiB at peak, minimum host available 0.84 GiB; its outer final swap is +333.06 MiB. Intel's sampled peak is +275.50 MiB despite 12.85 GiB minimum available; final swap falls below its starting value. These are transient host-wide guard failures, not proof of process OOM or a backend-specific cause. Both original E2B services restore READY with private INIs/editor configuration preserved. No retry, guard relaxation or model change follows. Intel uses a separate pinned psutil observer environment, leaving its app dependencies unchanged. All checkouts are at 3d77c1a for these trials; live web workers need no restart for benchmark-only code.

Item 45 remains open for peer qualification, physical output-service memory, Intel's owner permission check and administrator-local power capture. Continue item 49's isolated packaging/rebuild checks while the owner is away.

## Item 45: saved connections in the left sidebar — 2026-12-23

Owner requests names/statuses between Runs on your Mac and Open WebUI, and reports Intel still shows only itself. Intel's private directory contains three computers; both outbound peer/model checks pass without an SSH agent in the diagnostic process. The former API/JS removed unavailable peers and cleared the list on polling failure, so an unavailable result also removed its explanation.

The left sidebar now seeds saved names in the initial HTML and keeps each row mounted through ready, inactive, unavailable and failed-check states. Each name has one fixed-height status underneath; descriptive card text is removed. Unknown/malformed responses retain saved names. Backend identity stays local, snapshots do not alias, and generic status codes distinguish network permission, SSH authentication/trust, helper and timeout failures without displaying destinations or raw errors. A private mode-600 per-process receipt allows GUI-context diagnosis; background checking begins at web startup without blocking its listener. Credentials, keys and model settings are unchanged.

479 Python tests (three optional skips), 15 Node checks and eight actual Chrome checks pass. Chrome verifies placement, literal unsafe-label rendering, inactive/pending states, stable height/DOM identity and retention after offline/poll failures. No observed new swap in that browser fixture; this is not whole-app resource qualification. Updated older tests deliberately replace the superseded disappear-offline contract. M5 Gemma's scoped review alleges lost identities on directory failure; source and an executed failure-path regression reject that unsupported finding. First oversized review input is retained as a pre-inference rejection. [Allowlisted evidence](saved-connections-summary.json).

The sidebar is deployed on all three Macs. Actual web-worker receipts show M5/Small three ready, Intel three saved but only local ready. Intel's real app stderr is SSH exit 255, No route to host for both peers; the same checks from SSH succeed even with its app PATH. [Apple TN3179](https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy) documents the app-versus-Terminal permission distinction. This supports a Local Network permission explanation; the owner's actual setting has not been queried or changed. README and common installer guidance prepare that check. Common app packaging gains the usage explanation and build validation; existing live bundles are left intact. Network-unreachable status is visible without raw errors. Follow-up validation passes 480 Python tests (three skips) and 15 Node checks.

Intel app connectivity awaits the owner's permission check/retest, not another key or routing change. Whole-workflow memory/power work remains open; noninteractive power sampling still requires local administrator authentication. No fresh Intel inference/audio trial accompanies these changes.

## Item 53: copied text must not trigger its own instructions — 2026-12-23

Small rejects the owner's quoted Internet-access menu text with "What would you like me to look up online?". The exact request, including its heading and line break, is now a regression: "Search the web" inside copied text previously matched explicit-lookup routing. A classifier CLARIFY response then became a failed chat request. Service health checks find Small's selected model running; this specific failure is reproduced in routing without a resource failure.

Explicit inline read-aloud/say/repeat requests now return the supplied text before web/tool dispatch. Displayed text remains exact; existing 450-character speech chunking bounds synthesis. Quotes, greeting variants, multiline text, cancellation, apparent tool commands and Internet on/off are covered. Genuine lookup requests and reading a linked page retain the ordinary route. No model/classifier call is needed for recognised readback; no measured speed/memory claim or weight/config change.

Seven readback tests and the full 474-test Python suite pass, with three optional skips. M5 Gemma's bounded review (5.089 s) suggests a quoted-URL bypass; host inspection and quoted/unquoted URL tests reject it because quote removal precedes the read-URL guard. Initial reproducer fixture errors and the actual original routing failure are retained privately. Code e44b38f is now running on all three Macs after verified web-only refresh, with native model PIDs, private settings and login/API protection preserved. Both Small and Intel pass the exact installed-handler request with speech disabled and model calls forbidden, plus 42 focused routing tests each. The owner subsequently confirms both Small and Intel read the menu text aloud successfully. This closes the reported readback failure. No fresh automated synthesis or Intel resource trial was run; wider resource gates remain open.

The owner separately confirms currency pronunciation and speech Stop on explicitly labelled Small and Intel, completing those basic live checks on all three Macs. Intel's earlier guarded automation remains a recorded resource failure; broader whole-app memory/MTP/energy gates stay open. [Evidence](cancellation-qualification-summary.json), [currency acceptance](euro-speech-summary.json).

## Item 45: owner follow-up and playback Stop — 2026-12-23

Following the M5-first instructions, the owner confirms the currency pronunciation test works perfectly and Stop followed by Record recovers. The owner also finds Stop has disappeared by the time speech begins. This is a separate frontend defect: server completion clears the generation busy flag while browser speech remains queued/playing, and Stop previously required that flag.

Stop now remains available for generation, pending audio or an active source. Playback-only Stop cancels local audio without posting an expired/null request ID; generation Stop retains its owned backend request. A second generation check after AudioContext.resume prevents cancelled audio from starting late. Audio-start failures clear the source so Stop does not remain stuck. Asset version 50 ensures a fresh page loads the repair.

Six production-code Node regressions cover playing/queued speech, decode/resume cancellation, fresh-reply recovery, owned request targeting and normal/error cleanup. All JavaScript checks pass; Python suite passes 467 tests with three optional skips. Actual Chrome/DOM/WebAudio passes six checks using synthetic muted audio, without microphone/model calls or new swap. Initial browser-fixture import/loading/immutable-helper failures are retained and corrected. After rollout of e267eb8 to all three Macs, the owner confirms the repaired Stop works and pressing it stops speech. Post-refresh playback acceptance is passed for this reported session; whole-app memory/power and wider desktop checks remain open; the owner subsequently confirms basic currency/Stop on Small and Intel too. [Evidence](cancellation-qualification-summary.json). No category is falsely closed; progress remains 46/124.

## Item 53: speech-only euro ordering — 2026-12-23

The shared speech formatter now sends `€17` to Kokoro as `17 euros`, while the original answer stays on screen/in history. It preserves attached signs, handles singular/plural euros/cents and one/two decimal digits with dot or comma. For example, `€17.5` becomes `17 euros and 50 cents`, and `-€1.01` becomes `minus 1 euro and 1 cent`. Grouped/ambiguous amounts, ranges, word suffixes and non-euro currencies are left untouched rather than guessed. No voice, speed, retention or model setting changes.

Focused amount fixtures and real CLI/browser speech-queue integration tests pass, with displayed tokens unchanged. Full Python suite: 467 tests, three optional skips. M5 actual Bella/MLX at 1.1 produces a valid private 7.55-second WAV in 5.486 s, releases the voice worker/pool and stays inside the existing swap guard without observed growth. Automated evidence proves valid audio and synthesis input, with no speed/memory claim. The owner confirms currency pronunciation and playback Stop on M5, Small and Intel. `benchmarks.euro_speech` prepares an ignored mode-600 sample without playback; reruns must first archive the previous sample.

M5 Gemma proposes six bounded edge cases in 20.981 s. The first four straightforward cases are useful. Two suggestions are rejected: keeping an unambiguous integer unchanged and treating a one-digit decimal as five rather than fifty cents. Host validation preserves correct amounts. [Allowlisted evidence](euro-speech-summary.json).

All three Macs now run code 9ec4e94 after verified web-only refresh; selected model PIDs, private INIs/editor settings, login/API protection and server-menu placement are preserved. Both peers pass 62 focused browser/speech tests. Small actual Bella/MLX produces the same 7.55-second audio fixture in 3.726 s and releases its worker/pool within the guard. Intel's actual ONNX trial is stopped after 1.636 s when sampled host swap grows 353.5 MiB; swap can overshoot the 256 MiB threshold before termination completes. It saves no WAV, and the original chat service remains healthy. Host counters include other activity, so the cause is not isolated. Keep this failure; no automatic retry or guard relaxation. These separate timing observations do not establish relative model/backend speed. Basic currency/Stop listening is accepted on all three; the guarded Intel resource result and broader item 53 physical-memory/MTP/energy gates remain open.

## Item 49: browser Stop and installed configuration — 2026-12-23

Fixed two browser Stop paths: direct browsing converted InterruptedError into a failure, while automatic source selection swallowed cancellation and tried another page. Both now preserve the Stop event through server readiness, the browser worker, fallback page-body reading and model inference. Cancelled or late answers are suppressed. The fallback keeps urllib's existing TLS checks and 25-second connection/headers timeout; that phase is not immediately interruptible.

An actual fresh Stagehand/Chrome localhost trial exposed cleanup failures beyond the unit tests. First, signalling the whole agent group interrupted its SDK worker before cleanup; second, a stalled close RPC left the temporary profile. The repair interrupts Python first, keeps the SDK worker alive and bounds its close RPC so the outer browser cleanup runs. Both failed trials and exact-profile cleanup receipts remain private. Follow-up closes the forced-termination boundary: the bridge owns a fresh mode-700 profile, supplies it to Stagehand and cleans it even if the agent dies. Fallback signals require an exact profile/main Chrome executable match and an isolated process group; no browser-name-only kills. A browser that still refuses termination causes an explicit error and retains its profile for recovery.

Final actual browser trials use a deterministic local page/model fixture, not Gemma quality scoring. Stop completes the full trial in 3.219 s; normal answer/protocol/cleanup in 1.559 s. Neither leaves owned processes or profiles, and pre-existing Chrome processes remain intact. No observed swap growth. Sampled process-tree RSS/charged peaks are overlapping component views, not whole-app memory or savings. Reproduce with `benchmarks.browser_ownership` under the external guard and its installed optional runtime.

With parent ownership enabled, fresh actual Chrome checks pass normal answer (1.354 s), normal Stop (4.575 s) and forced Stop (11.393 s, agent deliberately ignores SIGINT). All leave zero owned processes/profiles, preserve pre-existing Chrome and show no host swap growth. The forced case includes the ten-second grace period before termination. These individual fixture observations are not a speed comparison; background/model activity differs. Process matching is qualified on current macOS/Google Chrome only. M5 Gemma also reviews the bounded ownership code in 14.408 s, identifies no concrete defect and notes process-output portability limits; host tests remain the acceptance evidence.

All three machines also pass fresh full/core configuration generation in temporary INIs, custom-field preservation when flipping the core flag, hardware/schema/path/mode-600 checks, correct 16 GiB voice retention and installed native-artifact hashes. M5 checks six build records, Small five and Intel four. Their actual private INIs remain byte-identical. This does not install packages, rebuild native components or validate a fresh VM; 50/51 remain open. `benchmarks.installation_configuration` reproduces the matrix on the installed host.

M5 Gemma supplied a bounded caller-patch proposal in 13.875 s. Only Stop forwarding and exception propagation were accepted after host review; the host implemented and validated process ownership. The first package passes 458 Python tests; the parent-ownership follow-up passes 463, each with three optional skips. [Allowlisted evidence](browser-installation-summary.json). TODO progress remains 46/124; no unrun acceptance gate is closed.

## Item 45: app routes, cancellation edges and M5 batch selection — 2026-12-23

Automated checks now cover all three installed recipes through the real app routes, model transport and configured Kokoro backend. A separate Flask test client uses isolated auth bypass; it does not change the live login/history. Each trial receives valid audio, rejects a duplicate active request ID, invokes /api/chat/stop, receives no queued audio after Stop, releases cancelled speech and recovers with a fresh valid spoken reply. Selected models are restored afterward. These route timings exclude browser/network transport.

| App-route trial | M5 | Small | Intel |
| --- | ---: | ---: | ---: |
| Route Stop return | 0.190 ms | 0.262 ms | 0.426 ms |
| Native generation active at Stop | No | Yes | Yes |
| Full trial | 25.294 s | 11.567 s | 24.894 s |
| Host swap growth | None | 118.38 MiB | None |
| Fresh audio / duplicate-ID rejection / cleanup | Pass | Pass | Pass |

The M5 trial stopped queued speech after generation had finished; active native cancellation is covered separately. Small's swap growth passes the existing 256 MiB guard, but remains important evidence for real-frontend memory acceptance. Host swap includes unrelated activity. All three current profiles also pass startup cancellation, queued vision/image cancellation preserving the active chat, and a declared 2,495-content-token prefill fixture. All recovery replies are READY and owned startup processes exit. Image queue checks on Small/Intel use an inactive worker placeholder; actual FLUX work/Stop is measured separately on M5. [Consolidated evidence](cancellation-qualification-summary.json).

M5 real 12B→E2B text/vision→12B weight switching passes in 10.094 s, including alternate-profile Stop and reaping previous processes. The existing pinned E2B model/projector was copied temporarily from Small over verified SSH, size/checksum verified, then all 4,093,565,248 temporary bytes removed after default restoration. No additional weights remain installed. Correct E2B vision counts inside fences still fail the strict JSON gate; earlier installed Small/Intel vision failures also remain recorded without rescoring.

Current M5 batch 512 exposed a reproducible native Stop delay. A fresh-server 512→256→512 comparison uses three cancellation and three full-prefill observations per group. The return-to-baseline run reproduces the longer wait; no installed setting changes during comparison. Frozen text/tool/long-context/vision validation then gives identical responses in all 11 pairs, excluding tool correlation IDs. The strict score remains 1/11 in both settings: existing formatting/tool-fixture failures are unchanged, not repaired or counted as quality passes.

| M5 fixed-workload observation | Batch 512 baseline | **Selected batch 256** |
| --- | ---: | ---: |
| Median Stop→observed native idle | 6,716.69 ms | **3,187.21 ms** |
| Median full-prefill completion | 17,535.02 ms | **16,592.06 ms** |
| Model-server peak RSS, representative group | 8.49 GiB | **8.40 GiB** |
| Model-server peak charged footprint | 1.62 GiB | **1.53 GiB** |
| Host swap growth | None | **None** |

Native idle waiting is 52.55% shorter and fixed-workload completion time is 5.38% shorter in this comparison. Client Stop remains about 50 ms; it is a different clock. Memory accounting views overlap, exclude the browser/OS costs and cannot be added or described as remaining RAM. Results qualify only the current M5 12B QAT recipe, not other models/hardware or general model quality. [Batch evidence](m5-prefill-batch-summary.json).

Applied 256/256 with cache 0 only to M5's private gemma.ini, under the shared INI lock with a private mode-600 rollback backup. All other effective settings/credentials are preserved. Other computers and template defaults stay at their existing values. The saved-setting Stop/vision smoke passes in 8.182 s; the restored live process command is verified as 256/256/cache 0. Only M5's verified web worker is refreshed; its model PID and private settings remain preserved. All 450 Python tests pass with three optional skips after the private change. M5 Gemma reviewed the bounded comparison plan; the host selected the metrics and executed validation. Reproducible protocols are in benchmarks/prefill_batch.py and benchmarks/batch_quality.py; their calculations match the executed probes, with safe CLI/output/preflight wrappers added. Intel Gemma's parallel source review did not identify a useful proven browser-cancellation issue, so it is not accepted as a finding or claimed as independent verification.

**45 remains open.** Direct desktop/browser playback, Intel's menu confirmation, and whole-app memory/energy with the real frontend still need acceptance. Test-client bypass and server RSS do not replace them. The current unattended power probe exits 1 with “sudo: a password is required”; no privilege policy is changed. The previous manual speech-Stop check is 62; completed Intel ONNX/config check 52 supplies coverage to 48. Neither closes parent 45 by itself.

When the owner returns, batch the remaining checks: use each real app, start a long spoken reply, press Stop, request a short fresh reply, and confirm no stale audio/restart is needed. Observe actual whole-app idle/peak memory and memory pressure; model RSS alone is insufficient. Confirm Intel's server card after refreshing/signing in. For a one-minute power trace on Apple Silicon, run locally from its project folder, using a fresh filename when repeating:

```sh
sudo /usr/bin/powermetrics --samplers cpu_power,gpu_power -i 1000 -n 60 > .native-runtime/cancellation-power.txt
```

Use `--samplers cpu_power` for Intel's CPU model. Keep the first 15 seconds idle, then perform the app Stop/recovery check during capture. Authenticate locally in Terminal. Raw traces remain ignored; foreground activity and shared system/GPU accounting limit attribution. This command prepares evidence; it does not by itself establish an energy improvement. Unsupported sampler output or incomplete captures must remain explicit rather than being scored as passed.

## Intel real ONNX cancellation and installed-config smoke — 2026-12-23

Item 52's bounded installed-system checks pass. The saved INI validates, records 32 GiB/six physical cores and selects CPU chat plus ONNX speech. Selected model/projector and voice assets exist; INI mode 600 and contents are unchanged. Four local native build records match artifact hashes and x86_64 architecture. This validates the current installed setup, not a clean reinstall or every installer variant.

The guarded real speech test observes entry into Kokoro ONNX create, issues Stop during active synthesis and cancels a second queued sentence. No cancelled audio is published. Engine disposal stays deferred while native work is active, a new voice lease waits, the old engine closes afterward and a fresh request returns a valid mono/16-bit/24 kHz WAV. Intel's own E2B Q4_K_M service answers READY while the speech job is unfinished; its model process and private settings remain unchanged. No speech is played aloud.

| Single Intel trial | Observation |
| --- | ---: |
| Stop request return | 0.044 ms |
| Concurrent chat reply | 2,272.893 ms |
| Stop to waiter cleanup upper bound | 21,183.116 ms |
| Cancelled audio / queued stale sentence run | 0 / no |
| Recovery audio frames | 30,624 |
| Whole guarded worker | 27.534 s |
| Observed host swap growth | 20.75 MiB |

**ONNX synthesis remains non-preemptive.** Stop suppresses playback and stale queued work; it does not immediately stop the native computation. The roughly 21-second cleanup measurement includes the concurrent chat request and waiter join, so it is an upper bound rather than a native-kernel timestamp. No performance gain or memory-saving claim follows from this single check. The existing 256 MiB/600-second owned-process-group guard passes; host swap can include unrelated work.

Two host controller attempts failed before the worker started; the captured second error is script quoting, repaired by compiling the generated controller before SSH execution. The successful probe and both available failure receipts remain private. M5 Gemma supplied a short source-based acceptance-plan review; actual checks are host-executed. Published driver functions match the executed Intel probe by AST; only documentation and an unused import differ. Reproduce through benchmarks.kokoro_lifecycle.sample with module benchmarks.onnx_controls, retaining the guard and existing selected model. [Sanitised evidence](intel-onnx-controls-summary.json).

Close 52 only. Its bounded real cancellation/deferred-disposal/stale-queue/recovery and installed-config checks are complete. Parent 49, Intel profile/template qualification under 48, whole-app/audible boundaries and energy remain open. No production code, runtime policy, model weights, voice choice or installation dependency was changed.

## Stop reaches post-FLUX vision review — 2026-12-22

Reproduced an omitted cancellation event in the image pipeline: prompt composition and FLUX generation receive Stop, but the subsequent Gemma anatomy/lettering review did not. The repair passes the same optional keyword-only event through review_image to local_gemma.chat. Two new regressions fail before the change and pass afterward: transport receives the identical event, and cancellation during review removes provisional output, releases the generation lock and emits no image/success token. Existing calls without an event remain supported. All 450 Python tests pass with three optional skips; 17 focused image/cancellation checks pass.

M5 Gemma proposed the change. Its first proposal invented an event keyword/variable and an unimported asyncio type, so the host rejected it without applying it. After concrete API feedback, its second proposal uses the correct threading.Event/cancelled interface and completes in 5.226 seconds. The host applies and executes the checks; this is bounded assisted repair, not model-executed or independent verification.

The guarded real-model probe warms configured Kokoro at 1.1×, generates audio without playback, releases idle speech before actual FLUX work, generates a 768×768 image, runs Gemma vision review and recovers text mode. A separate active vision-review request is then cancelled while its private native slot is observed busy. Both subsequent text answers are READY; no cancellation watcher remains. All inference is offline and the selected original text service is restored afterward.

| Successful M5 component trial | Observation |
| --- | ---: |
| Image handoff including prompt and review | 18.482 s |
| Active vision-review Stop → client return | 8.569 ms |
| Stop → observed native idle | 780.690 ms |
| Sampled process-tree peak RSS / charged footprint | 8.58 / 4.12 GiB |
| Minimum remaining host available memory | 4.39 GiB |
| Observed host swap growth | None |
| Original selected text service restored | 1.570 s |

The first probe failed after actual image generation/review because its host validator assumed Pillow in the app environment. That failure is preserved. The repaired validator uses Pillow already installed in the image environment; no dependency was added and image validation was not weakened. Outer guard status, inner test result and restoration receipt are checked separately; a wrapper exit code alone is insufficient. [Sanitised evidence](image-handoff-summary.json), reproducible driver: benchmarks/image_handoff.py under the existing single-model controller/process-tree guard.

Separate actual FLUX Stop trial: observe the first of four denoising steps while the real worker remains alive, then set the production cancellation event. Client return is 97.934 ms; the worker exits, provisional files are removed and no generated-image/success event is published. Text recovery answers READY, the outer guard passes without observed swap growth, and the original selected model is restored. The reproducible driver is benchmarks/flux_stop.py under the same controller/guard; no production implementation change was needed for this passing boundary.

These are isolated production-function paths, not authenticated browser, audible playback, energy, profile-weight-switch or Intel ONNX acceptance. RSS and charged footprint overlap and cannot be added; remaining host memory is not memory used. No before/after speed claim or repeated cancellation-latency guarantee follows from these single passing trials. Keep items 45–48 open for their remaining requirements.

## Peer Stop checks and bounded M5 delegation — 2026-12-22

Ran the existing guarded installer smoke against each computer's saved E2B Q4_K_M profile, temporarily releasing its original model and restoring the selected text service afterward. Existing installation smoke reports and private settings were preserved. One trial per computer; these are component checks, not whole-app qualification or a speed comparison.

| Component observation | Small | Intel CPU |
| --- | ---: | ---: |
| Complete smoke | 11.163 s | 11.978 s |
| Client Stop return | 38.707 ms | 7.456 ms |
| Observed native slot idle | 120.116 ms | 116.081 ms |
| Peak server RSS | 2.878 GiB | 5.104 GiB |
| Peak charged footprint | 1.223 GiB | 2.070 GiB |
| Host swap growth | 23.875 MiB | None observed |
| Selected text service restored | 1.819 s | 2.554 s |

Both recovery answers were READY on each computer; no cancellation watcher remained, previous mode processes exited, and neither resource guard fired. RSS and charged footprint are overlapping accounting views, not additive or whole-system memory. This does not qualify actual image inference, profile-weight switches, FLUX, Intel ONNX overlap, energy or whole-app Stop. Items 45–48 remain open for their outstanding requirements. [Sanitised evidence](peer-stop-presence-summary.json).

The owner reported Intel listing only itself while Small listed all three. Direct checks from both machines currently reach both peers. Intel also reports three ready servers without an SSH agent, with peer probes taking 0.456 and 0.433 seconds. The owner-visible discrepancy is not reproduced or declared fixed. Refresh and subsequent live observation remain necessary.

A separate malformed-response defect is reproduced: non-object JSON raises AttributeError, causing discovery to clear the entire result; remote fields can also replace saved identities. The repaired parser rejects invalid peers individually, validates readiness/model/context types, and returns only allowed fields with locally saved identity. New checks cover malformed/missing values, bool-versus-int, boundaries, unknown fields, identity preservation, transport failures and healthy-peer containment. The original failing run is retained privately. The existing transport fixture now includes the model/context fields that real local_status returns; protected acceptance assertions were not relaxed.

M5's current 12B Gemma supplied source reviews and a bounded code proposal. Unsupported Stop-review claims were rejected after inspecting the called helpers. Two coding attempts exceeded its configured 192-token output limit and were withheld; a narrowed third attempt supplied the type guard and field allowlist in 4.120 seconds. Host-authored model/context validation completes the change. Gemma did not execute tests or edit production files. Host-run validation determines acceptance; cloud-token savings are not measured.

All 448 Python tests pass with three optional skips. Repair commit 937c1a6 is deployed to all three Macs. Verified project web processes were refreshed, original model processes and private settings preserved, login forms remain available and unauthenticated API requests are denied. Installed-code discovery checks on each computer list three ready servers. These run separately from the live authenticated browser; the owner's Intel display still needs observation after refresh/sign-in. No SSH trust was weakened: M5's self-SSH attempt was refused for missing host trust, so its authorised local refresh ran directly instead.

## Installed speech speed changed to 1.1× — 2026-12-22

At the owner's request, the shared installation template and the three private INIs now specify 1.1×. Locked atomic writes preserve all other speech, model, authentication and connection settings; private backups and mode 600 are verified. No voice, recognizer, model weights or speech engine changes. Existing subjective reports of quick speech were collected before this setting change.

The browser previously saved its initial slider value automatically, so an old 1.2× value could override the new INI default indefinitely. A regression reproduces that failure. Browser startup now treats an unmarked legacy 1.2× value as the previous default, follows changes to the installed default and preserves other legacy custom speeds. New explicit slider choices are marked and retained, including 1.2×. Invalid saved values fall back to the installed default. All six JS test files and 442 Python tests pass, with three optional Python skips; source syntax and diff checks pass. The app script version is 49.

Deployment is complete on all three Macs. Verified project web listeners were refreshed, login forms return HTTP 200, unauthenticated speech API calls return 401, and script version 49 is served. Separate test sessions using the actual app render a 1.1× default and Available servers as the last section in the right-hand menu. Original model processes and private settings were preserved; no model was loaded or rebuilt. Intel's old placement came from its December 20 process. The owner needs to refresh/sign in after the service restart; this is not a new human visual/audio acceptance. [Sanitised rollout receipts](speech-speed-rollout.json).

The running M5 12B QAT Gemma reviewed the supplied migration code in 3.632 seconds and reported no blocking defect. That was advisory source review; it did not execute tests or edit code. Host-run checks remain the verification evidence. No measured latency, memory, energy or audio-quality improvement is inferred from this setting change.

## Small and Intel microphone batches complete with findings — 2026-12-22

Small's first recording attempt reached the server but received HTTP 401. Signing in resolved the blocker. Subsequent Apple transcripts preserved 17/not 70 and closed/not open, but misheard Nora as “No, I” or Laura and euros as “year olds”. Whisper's difference excerpts also garbled the name. Explicit name and amount edits reached the reply. The model still echoed the test preamble or “Repeat only”; preserve that output-format failure. The owner reported quick speech, then confirmed an empty draft and the neutral re-record message for the final silence/noise checks. Close the bounded manual batch 43 with these findings, without approving general recognition accuracy or action execution.

Intel's primary recognizer is native Whisper small, so a separate Apple/checker line is not expected. It misheard 70 as 17 and a later thirteen as fourteen, with Nora becoming Bora. The edited response text was correct; the owner liked the fast voice, but €17 was spoken as “euros 17”. Silence/noise yielded an empty draft. Spoken currency ordering remains a follow-up under 53; no speech normalisation fix or timing measurement is claimed.

Intel also showed the old server-menu position. Its checkout was current, but the live process still dated from December 20. The verified runtime refresh above now loads current authentication and templates while preserving the original model process. Record manual batches 43 and 44, and parent 41, as complete with their findings; the active count is 45/124 closed. This closes the agreed bounded checks, not general recognition quality, complete app/security qualification, energy measurement or the unresolved defects under 53 and 93. No reinstall, model download or native speech rebuild was needed. Private models, credentials and connection settings remain local.

## M5 human microphone42 batch complete — 2026-12-22

Owner completes the bounded English microphone/review batch on the current M5. Final live Apple transcript correctly preserves Nora,17not70and windowsclosednotopen; the checker garbles Nora paid, disagreement is shown, and owner confirms choosing Apple yields the correct repeat-only reply. Earlier edited-text test also passes: draft13→user17, checker13, reply17. After the empty-primary repair, owner screenshot confirms silence containment and reports the same result with light non-speech background noise: empty draft, neutral re-record/type message, no phantom words or replacement buttons.

Owner reports a pleasant voice and quick response. This is human usability feedback, not instrumented timing or a measured speed improvement. Saved-clip hearing40is independently supplied by the owner; no agent hearing is claimed. Existing six JS checks cover the repair/draft/state boundaries; no code change or repeated recognizer run was needed for this final confirmation.

Close42only. Keep Small/Intel43–44and parent41open. Retain accent-sensitive thirty/forty ambiguity, checker name errors/nonspeech hallucinations and the empty-Apple tradeoff(re-record/type if Apple misses genuine speech). Unsupported action-completion/undo claims remain a failed case under93, not a calendar/reminder/payment operation. No general ASR, full-app/energy or all-hardware qualification. This completion supersedes pending live-retest notes in the chronological repair records below; their original failures remain evidence.

## Empty-primary follow-up and native cache check — 2026-12-22

Owner's next quiet live recording stops after about2–3seconds, still with empty Apple and phantom Thank you. This time the checker labels it differing wording, not uncertain: the previous uncertainty-only repair is insufficient. New policy quarantines every checker-only result when Apple has no words, including whitespace/agree/wording/different/uncertain cases. Message: Apple did not transcribe any words; record again or type. No replacement controls or checker-only request text. Raw report unchanged; typed drafts and review of nonempty primary remain. This deliberately supersedes the earlier confident-Whisper-only rescue policy/test oracle because confidence did not establish speech in the live test. Genuine quiet speech missed by Apple now needs re-recording or typing; no claim that Apple cannot miss speech or that the audio was certainly silent. No phrase blacklist/model/threshold/VAD change. Expanded regression and all six JS files/syntax/diff checks pass; asset version7. Subsequent owner screenshot confirms the live silence UI now passes: empty draft, neutral re-record/type message, no phantom phrase or replacement buttons. This confirms containment only; raw Whisper accuracy is not reclassified. Background-noise and remaining microphone cases stay open.

Cache hypothesis checked against actual adapter/native source: each clip launches a fresh executable, creates a new context and disables previous-text context. Six fresh native processes on three synthetic2.5second fixtures: digital silence twice produces empty text, quiet seeded noise and brief startup activity each twice produce you, flagged unreliable. Thus repeated nonspeech words can recur without transcript carry-over. This does not reproduce the unretained live waveform or rule out every browser cache; no user audio, downloads or model changes used. [Sanitised probe and generation parameters](whisper-fresh-process-silence-summary.json).

Endpoint code uses1.5seconds quiet after detected energy/activity, or15seconds idle if none is detected. A2–3second stop is consistent with initial activity followed by quiet; it is not proof actual speech occurred. Browser RMS detection also responds to non-speech sound. The prior five-second instruction was unsuitable for ordinary auto-ended recording. No new acoustic quality, memory/energy or all-hardware acceptance claim;42remains open.

## Live M5 microphone42 — partial acceptance and silence-review repair — 2026-12-22

Owner screenshots confirm explicit edited-text priority: recording/draft13, user edits and sends17, checker still shows13, reply correctly17. Initial thirty/forty disagreement is accent-sensitive per owner; disagreement UI appears, without establishing which recognizer is generally better. A separate response falsely claims payment/calendar/reminder changes and later an undo, despite a conversation-only path and no calendar integration. This is a failed action-truthfulness case queued under93, not proof that actions occurred or a passed voice-pipeline test.

Five-second live silence test: Apple leaves draft empty and no new reply appears, while the independent checker produces uncertain Thank you and offers it for selection. Primary containment succeeds; presentation is misleading. New controlled regression reproduces that exact empty-primary/uncertain-alternative shape and fails before the repair. Filter only this review candidate, display No confident speech was detected, and remove replacement choices. Raw checker report remains unchanged; no phrase blacklist, recognition-threshold/model change or automatic replacement of user text. Tests retain typed drafts, nonempty-primary review and confident checker alternatives even when Apple is empty. All six JS test files and syntax/diff checks pass; asset version incremented.

This is a review-UI repair, not an acoustic recognition improvement. No retained silence recording or recognizer replay is claimed. Owner hard-refresh/live retest, background noise and remaining critical-word cases are pending;42/parent41stay open. Historical performance numbers unaffected; no new model inference/download/backend restart.

## Browser sign-in recovery — 2026-12-22

Owner could not reach/use login after setting a valid password. New interactive `configure_web_access.py --verify` confirms a saved hash match without modifying credentials or printing/accepting the password as an argument. Invalid and unconfigured/noninteractive cases return failure; tests verify credentials stay byte-identical.

Two browser-only failures reproduced: unconditional cross-site Fetch Metadata rejection blocks a legitimate top-level document navigation to home/login; the response's no-referrer policy causes real Chrome form submission to carry Origin null, rejected by the server's origin check. Regression first fails403versus302; isolated real Chrome synthetic login also fails403with null Origin. Fix allows only GET/HEAD home/login document navigations and uses same-origin referrer policy; origin/token checks and rejection of cross-site APIs, POSTs and embeds remain. Same frozen browser test now reaches signed-in page, POST302with same Origin. No AI browser/model calls, owner credentials/profile or inference used in the fixture. Secret-free rejection diagnostics are tested not to contain password/cookie/token values.

Both fixes applied to the verified project-owned loopback server; owner confirms actual sign-in now works.442Python tests(three optional skips),sixNodechecks pass. README describes local setup/restart/recovery/verification and SSH-tunnel scope. This commits the necessary authentication/config/UI modules as a coherent local implementation; installer integration, full streaming/voice/files/logout/session qualification and Small/Intel deployment remain open under113–116. No model/default/voice change, direct LAN listener or published credential. No security-audit, performance or all-machine acceptance claim.

## Owner listening reference40 complete — 2026-12-22

The owner listened to the saved36.54second English clip and supplied the actual words, with no stuttering heard. Preserve the heard plural windows and verb change rather than correcting them to the intended script. The owner notes three sounds similar to free; the verified reference remains three, without crediting free as equivalent. This completes40only; live microphone, critical-word and other-machine checks41–44remain open. The agent has not independently heard the audio.

Historical replay reports omit full transcripts, so their intended-script scores cannot be re-labelled as verified-reference scores. Original reports/fixtures remain unchanged. A new single current Apple/native C++ Whisper-base replay uses the same SHA-verified recording/en-US and no reference in recognition prompts. Full listening reference and fresh recognizer text stay private; [new hashes, counts and policy](owner-verified-asr-summary.json) are public.

| Current replay | Literal lexical edits /93 | Existing script-format edits /93 | Supplemental display-equivalent edits /94 |
|---|---:|---:|---:|
| **Apple primary** |7|5|**2(2.13%)**|
| Native Whisper base checker |10|10|8(8.51%)|

The supplemental column explicitly expands the cent symbol before digits and treats citybuilder/city builder as the same spelling, on both reference and hypothesis, before the existing finite number/time/currency rules. It is a new, declared diagnostic policy, not a retroactive change to old results. Wrong currencies/numbers, singular/plural and word substitutions still count; literal and original-format counts remain visible. Spot checks verify these boundaries.

Both recognise three friends and change my headphones correctly. Both lose the plural in kitchen windows and replace a small Mac with the small Mac; shared errors can escape agreement checking. Native Whisper additionally mishears the remind-me instruction and drops the inflection in ticket costs. Current Apple amount is correctly expressed with euro/cent symbols: do not carry the historical screenshot's wrong-dollar finding into this replay. Native checker still supplies independent evidence, not ground truth or permission to silently overwrite Apple. One verified clip/current pair does not establish general accuracy, new speed/memory conclusions or qualification on Small/Intel; no setting/model changed and no new microphone capture.

## Small LiteRT qualification31 — resource rejection — 2026-12-22

**Retain installed E2B/llama.cpp on the8GiB M1.** The unchanged8K native baseline completed eleven fixed cases plus Stop/recovery, vision switching and MLX Kokoro overlap/cleanup. It passes only1/11strict output cases; completing the execution checks is not broad output-quality acceptance. Native ready3.539s, Stop→idle121.8ms, recovery174.4ms; voice released after use. PeakRSS3.34GB/charged1.36GB overlap, host swap grew78.5MiB within the unchanged256MiB guard.

The pinned Core AI E2B8K SDK run took297.584s to initialise. At329.776s the outer guard terminated it with signal15 after354.4MiB host swap growth. Host available memory fell from3.65GB to0.798GB; sampled tree peaksRSS2.82GB/charged3.15GB are partial overlapping views, not full steady-state memory. No relaxed guard, automatic retry or reduced-context workaround.

**Correction to earlier checkpoints:** the saved SDK report contains14 completed answer rows before termination, not zero. Preserve them as partial diagnostics: strict1/14 and fenced-content12/14, including shared tool-note failure and an incorrect long-context receipt. The file's final status remains `running` because the process was terminated; the outer guard's stop reason/exitcode is authoritative. Controller job returncode0 belongs to the wrapper and does not mean SDK qualification passed. These partial answers cannot establish a resource-qualified speed/quality winner. SDK Stop/recovery/voice, real app and energy acceptance were not completed.

Original selected native service restored/ready3.604s; its own post-restore bounded helper review responded correctly in881ms. Child31complete with an explicit negative resource outcome; parent29adoption gates remain open. No model/default/voice changed. This is one first-initialisation desktop session, not universal incompatibility with every8GiB system. [Sanitised guard, baseline and partial diagnostics](litert-small-summary.json).

## Overnight programming119 — thinking-off review — 2026-12-22

**Keep native Gemma12B with thinking off as the default.** Owner excludes all thinking-on arms from this review and adoption decision; their private raw records remain intact. Both reviewed arms completed nine frozen synthetic functions at16K,12288output tokens,600seconds per answer and identical public-test repair limits. All18 saved proposals were replayed in the existing OS sandbox: original public/hidden outcomes reproduce exactly. No generated code was applied to the application.

| Thinking-off setup | Whole tasks passed | Hidden checks passed | Total incl. per-task startup | Answer time only |
|---|---:|---:|---:|---:|
| **Native Gemma12B** |4/9|31/37|354.4s|335.8s|
| LiteRT Gemma12B |3/9|31/37|192.4s|151.3s|

LiteRT takes46%less total time and55%less answer time in this single pair. Same prompt/sampler limits, different delivered quantizations/runtime and sequential desktop conditions: no isolated accelerator or general coding-quality claim. The one-task gap is not a robust superiority finding: both fail six hidden assertions, spread over five versus six functions. Every answer passed both public checks on its first proposal, so the repair loop was never exercised. The three-hour limits are budgets, not padded runtimes.

| Task | Review of actual saved code; smallest correction |
|---|---|
| Merge/history | Both pass original checks; retain as proposals requiring integration review. |
| Invoice | Native rejects valid whole-unit amounts such as `2`; handle the optional fractional part. LiteRT calls `.get` on a non-dict; check row type first. Additional diagnostic: native also wrongly requires an amount on a cancelled row. |
| Available peers | Both originally pass, but supplemental tests expose accepted boolean now/ttl. LiteRT additionally accepts missing model and boolean seen. Validate every declared field/type before selecting latest rows. Neither is contract-complete. |
| Config overlay | Native passes original checks; copied nested dicts inspected. LiteRT silently ignores unknown override sections; reject sections absent from defaults. |
| Context budget | Both accept boolean token counts. Native additionally accepts a late system message and rejects a valid two-message system prefix. Explicitly exclude booleans and track whether the prefix has ended. |
| Tool-result order | Both omit string-content validation. Supplemental native test exposes duplicate call IDs with otherwise matching lengths; validate list/dict/ID/content types and uniqueness before ordering. |
| Personal context | Both accept boolean budget; reject it explicitly. |
| Benchmark rollup | Both accept boolean milliseconds; supplemental boolean RSS also fails. Reject booleans for both integer fields. |

These are reproducible contract defects, not OS-sandbox or formatting rejections. Original scores stay unchanged; supplemental checks are post-run diagnostics, never fed back as repairs. Original peer boolean-seen fixture is too stale to distinguish correct rejection from accidental TTL filtering; the new recent-seen diagnostic exposes that coverage gap. No claim that a passing frozen function satisfies every contract: alias independence is inspected, not dynamically scored. Future development needs broader public validation cases and separate withheld checks before testing repair ability; do not retrospectively tune this run's scores.

No new swap growth or guard stop in either reviewed arm; normal selected text state restored. Native peakRSS8.52GB/charged1.17GB; LiteRT0.799GB/6.90GB. Overlapping accounting and external GPU/service costs prevent a total-memory saving claim. Monitored process CPU11.92s versus4.24s excludes GPU energy and is not whole-system CPU work. Earlier host-headroom qualification still applies; this run adds no host-available/energy measurement. [Sanitised scores, timings and diagnostic checks](overnight-thinking-off-summary.json). Item119complete as an experiment/review, not an adoption or production-code milestone.

## M5 LiteRT application qualification30 complete — 2026-12-21

**Retain the installed native backend; qualification is complete, adoption is not approved by these results.** Real headless Chrome exercised the actual app routes, templates and JavaScript against an isolated LiteRT12B16K HTTP worker. Eleven browser checks pass: streaming, history seed/recall, text/image uploads, Stop with backend idle, recovery, spoken reply, browser WAV decoding, chart route and chart data/rendering. Application-owned tool transport and SDK→native→SDK roundtrip also pass. Synthetic files/settings isolate the fixture; login/security111 is explicitly outside this test. Original selected native service restored/ready2.315s. No production config/backend change.

| Shared fixed case | Native12B | LiteRT12B GPU | Less wait in this pair |
|---|---:|---:|---:|
| Arithmetic |0.85s|0.52s|38%|
| Exact-source copy |1.67s|0.81s|51%|
| Long-context lookup |37.00s|29.87s|19%|
| Image OCR |3.68s|1.37s|63%|

These are component request timings from one fresh process per setup under desktop activity, not measured browser-wide speedups or isolated accelerator causality; delivered quantizations differ. Initial simple READY is slower in SDK. Both score strict1/11 and fenced-content10/11 on the common set, with the same exact tool-note escape/punctuation failure. SDK adds three passing content diagnostics for same-function result order and15872input-text tokens/15906conversation tokens. JSON fences remain strict failures; no prompt/fixture tuning or automatic unescaping to manufacture a pass.

Matching process-tree/host sampling changes the memory interpretation: native minimum available5.27GB(start11.17GB), SDK2.76GB(start11.57GB). Native tree peakRSS9.19GB/charged2.56GB versus SDK0.812GB/8.35GB; overlapping accounting and external services prevent treating the small SDKRSS as total RAM savings. Real app sequence minimum available2.58GB; its peaks include provider handoff and are not SDK-only. No new swap or resource guard in M5 trials. CPU work excludes GPU energy; administrator-only power sampling unavailable. Full app runs are synthetic developer acceptance, not independent human voice judgement or long-duration energy/stability qualification.

Initial missing-cache setup failure and transient Stop-flag assertion failure remain in private evidence; corrected stable UI/backend-idle test passes. Tested host bridge canonicalises IDs, emits typed SDK tool responses, assigns missing response IDs and leaves execution to the app. A single bundled engine reuses text/vision capabilities. [Sanitised complete metrics](litert-m5-summary.json). Future adoption needs an acceptable memory budget and resolution of output limitations; parent29energy work remains separate.

## LiteRT Intel support32 — unsupported accelerator route — 2026-12-21

**Retain installed E2B/llama.cpp CPU on Intel.** Read-only hardware qualification: Core i5-9600K/x86_64,32GiB,macOS15.8.3. Pinned LiteRT-LM API0.21.0.dev20261217 publishes only an arm64 macOS wheel; the advertised Intel NPU route requires Windows11/Core Ultra Series2or3, while Apple Core AI requires Apple Silicon/macOS27+. No compatible pinned SDK/accelerator combination here. No package/model trial or desktop/video disruption, and no inferred speed/memory/energy figure. Child32complete with an explicit unsupported outcome, not a pass. A separate native CPU/source-build port remains unqualified and would not inherit NPU speed claims. [Versioned hardware/wheel/source evidence](litert-intel-support.json). Parent29andM5/Small/larger-machine gates remain open.

## Programming feasibility — initial limits and extended thinking trials — 2026-12-21

**Retain installed12B while qualification continues.** Three frozen pure-Python functions/19 hidden assertions, one proposal per function, no test feedback/repair. Installed Gemma16K versus Dory8K/four loops, deterministic temperature0 and current official Dory template for both precisions. Candidate functions execute only in the bounded OS sandbox; no model-selected shell commands. Full BF16 tensor/tokenizer parity does not verify native forward-logit equivalence. Single-process trials under normal desktop activity, not a general coding benchmark.

| Initial setting,2048 output tokens | Merge/history/invoice wall time | Outcome |
|---|---|---|
| **Installed12B, thinking off** |8.9/7.5/16.4s|3/3 pass|
| DoryQ5,last-loop,thinking off |43.6/27.7/62.3s|2pass; invoice checks fail|
| DoryBF16,last-loop,thinking off |51.1/44.3/86.8s|2pass; invoice contract rejected|
| DoryBF16,per-loop,thinking off |57.0/52.1/123.0s|2pass; invoice checks fail|
| DoryBF16,last-loop,thinking on |120/120/300s|Deadlines; correctness unscored|
| Installed12B,thinking on |104.8/101.7/106.7s|All reach token cap; correctness unscored|

The contract-rejected BF16 invoice answer contains duplicate functions and an unavailable module reference; do not label it an executed functional score. Thinking-on Gemma actually emits reasoning, so the token cap includes work before final code. All initial groups pass Stop/recovery/Kokoro cleanup and no256MiB swap-growth guard triggers. Server RSS peaks: installed off8.29GB,Q5off4.34GB,BF16last/off8.53GB,BF16per/off9.48GB; these overlap charged footprint and are not whole-app totals. Swap decreased while the owner closed unrelated applications, not a model-only memory saving.

Owner approves separate600-second-per-task/6144-output-token thinking-on runs for both models, with identical frozen tasks and retained swap guards. Extended results pending: do not discard Dory solely on initial time/token limits. First extended Gemma merge answer passes6checks in169.6s. Both reasoning-on final comparisons and task116 remain open. [Initial metrics](programming-initial-summary.json), [Gemma thinking/token-cap metrics](programming-gemma-thinking-initial-summary.json), [BF16 source/export verification](dory-bf16-provenance.json).

## Dory on Intel32GiB — comparison28 complete — 2026-12-21

**Keep E2B as the default; Dory1loop is an arithmetic candidate.** Native x86_64/CPU fork compiled locally; verified same official Q5 as M5/Small. One fresh process per setting,63primary cases total, desktop/video workload present. Gemma8K versus Dory4K; same nine frozen tasks/temperature0/thinking off/1024output cap. No swap growth or guard stop in seven settings.

| Metric | **Installed E2B** | Dory1/last-loop | Dory2/per-loop | Dory4/last-loop |
|---|---:|---:|---:|---:|
| Arithmetic wall/CPU work |2.53s/13.17s|1.79s/10.43s|2.62s/15.39s|5.95s/34.91s|
| Exact-source wall time |6.37s|8.76s|12.86s|21.39s|
| Long-source wall time |70.85s, truncated/fail|53.91s|83.36s|158.95s|
| Peak server RSS |4.34GiB|4.34GiB|4.72GiB|4.37GiB|
| Peak charged footprint |1.30GiB|0.72GiB|1.01GiB|0.73GiB|
| Strict/content diagnostic |1/9;7/9|8/9;8/9|8/9;8/9|8/9;8/9|

All six Dory settings content8/9; extra loops add no correctness on this fixture. Shared exact tool-note failure remains; Gemma's long-source output copies ledger text and reaches the1024-token cap. Its70.85s is a failed/truncated observation, not a successful speed baseline. One-loop/per-loop arithmetic1.89s, source-copy8.55s, correct long-source62.80s: both one-loop policies are promising on selected tasks, not uniformly faster. Two-loop/last-loop arithmetic8.44s versus2.62s/per-loop demonstrates substantial variation; repeat targeted arithmetic before routing/adoption. RSS/charged overlap and differing context/KV defaults prevent a whole-app memory-saving claim. CPU work sums threads, not watts. Snapshot during1loop measured~471%CPU with~4GiBRSS/~0.42GiB charged; CPU load can explain fan activity without high memory pressure, not a measured thermal/energy result.

Stop→native idle~100–525ms across settings; all recovery/valid ONNX speech/cleanup/32GiB retention checks pass. OriginalE2B text service restored/ready3.628s after restore starts; no surviving candidate/default/voice change. Owner agrees to retain E2B and investigate1loop especially for arithmetic; no automatic classifier/routing added. [Sanitised complete metrics](dory-intel-summary.json). A bounded M5 Gemma evidence review supports a1loop provisional preference and flagged missing architecture metadata in its excerpt; host validates the raw measurements. This is advisory review, not independent testing or measured cloud-token savings.

## Dory on Small8GiB — comparison27 stopped by memory guards — 2026-12-21

**Keep installed E2B; no Dory adoption.** Native ARM/Metal fork compiled locally and official Q5 asset hash verified. Installed E2B8K completed nine primary answers and Stop/recovery/valid MLX speech/release checks, but a late guard recorded259.3MiB host swap growth during that group. Therefore it is not a guard-qualified baseline. Dory1/per-loop4K then exceeded the unchanged256MiB guard during startup (300.7MiB observed growth), before any answer. No valid candidate speed/quality comparison; higher-loop/cache settings were not run after the resource failure.

Sampled model peaks before exit: baselineRSS2.20GiB/charged0.251GiB, partial DoryRSS2.67GiB/charged0.107GiB. These incomplete residency views overlap and cannot establish a full Dory memory footprint or a lower total RAM requirement. Both groups experienced paging under this desktop session; do not attribute all pressure to Dory or generalise incompatibility to every8GiB machine.

Original selected E2B restored and ready3.670s after restoration starts; no surviving candidate/default/voice change. The original raw run incorrectly labelled the baseline complete despite its recorded late guard and attempted the next setting. Fixed runner now aborts on a late recorded guard; summariser counts neither group as qualified. Regression reproduces that exact boundary; original failure data retained. [Sanitised failures/metrics](dory-small-summary.json). Retry requires a clean passing baseline/headroom first, not a relaxed guard or copied M5 settings.

## Dory on M5 — comparison26 complete — 2026-12-21

**Keep installed12B as the default.** Three fresh processes per setting, rotated order: installed Gemma and Dory1/2/4loops with both KV policies,189primary cases total. Same nine fixed tasks, temperature0/thinking off,1024output limit; Dory4K versus installed16K and explicit120-row source fixture. This is a delivered-profile comparison, not isolated architecture or equal-context evidence.

| Metric | **Installed12B** | Dory1/per-loop | Dory2/last-loop | Dory4/last-loop |
|---|---:|---:|---:|---:|
| Arithmetic median |1.58s|1.12s|1.64s|2.76s|
| Arithmetic native CPU work |0.052s|3.595s|5.199s|8.795s|
| Exact-source median |2.39s|3.90s|6.15s|10.43s|
| Peak server RSS |8.39GiB|4.24GiB|4.25GiB|4.26GiB|
| Peak charged footprint |1.69GiB|0.80GiB|0.79GiB|0.81GiB|
| Strict/content diagnostic |3/27;24/27|21/27;21/27|24/27;24/27|24/27;24/27|

Dory1keeps punctuation on the receipt, failing the fixed exactness oracle;2/4loops correct it. All settings retain the exact tool-note failure; Gemma's other strict failures are enclosing JSON fences. No broad programming or general quality advantage established. Four loops give no additional correctness on these cases. Per-loop4peaks5.29GiB RSS/1.83GiB charged, versus4.26/0.81last-loop; last-loop saves cache residency here without changing these answers. No host swap growth/guard stop in any M5 group. RSS/charged overlap and exclude a controlled whole-app total; CPU work excludes GPU energy. Background desktop activity and capped peer transfers were present; no quiet-system or energy claim.

All seven first-trial settings pass Stop/recovery and valid Kokoro overlap/cleanup/24GiB retention. Separate real handoff: installed model stop0.219s, Dory2/off READY passes, selected12B text helper ready3.084s after restoration starts. Exactly one chat runtime resident; no INI/model/voice changes. Fresh-process readiness is not disk-cold loading. [Sanitised complete metrics](dory-m5-summary.json); raw prompts/reasoning/controls remain ignored. Existing401-test suite passed before separate browser-security work; focused Dory/CPU/retention checks and late-guard regressions pass. Broader programming BF16 and physical32GiB+ Apple Silicon remain separate work.

## Dory experiment preparation and M5 readiness — 2026-12-21

Optional isolated llama.cpp fork98a74c97ea09ac72f6ceda1559808fc0a2f447ce compiles ARM64/Metal. native_build --dory-experiment records revision/compiler/architecture/hash; GEMMA_BUILD_DORY=1 opts in during ARM full/core or Intel installation. No production executable/model selection changed. Official Q5 GGUF3673288864bytes SHA96080be49ffd67b916018b7bdef8c484762576fb52780e10ab98ac4978a660e0 verified before loading; public pin in dory-provenance.json, assets/builds/results ignored.

| M5 two-loop per-loop compatibility request | Thinking on, card reference | Thinking off, current app policy |
|---|---:|---:|
| Final response |READY|READY|
| Complete response |79.85s|1.77s|
| Generated tokens |701|3|
| Private reasoning present |yes|no|
| Host swap growth |0|0|

This compares thinking settings, not loop speed or broad model quality. Thinking-on peak serverRSS4.05GiB/charged0.607GiB overlap; first fresh process each, prompt27tokens. Original selected Gemma stops before each test-owned runtime and text helper is restored afterward. Raw private dory-m5-quick-v1.json and dory-m5-quick-off-v1.json preserve both outcomes. Thinking-on final content can be strict-correct while hidden reasoning is allowed by request; thinking-off hidden output must fail acceptance. Synthetic regression enforces this distinction.

Full comparisons remain open: Dory1/2/4loops, per-loop/last-loop, documented4K versus installed Gemma context,120-row source fixture and1024total output budget. Same fixed tasks/temperature0, final strict JSON versus fenced-content diagnostic separate. Stop/current-app thinking-off recovery and Kokoro overlap/retention included; no claim of controlled whole-app energy or general Q5 equivalence to BF16. Small/Intel native builds and trials still pending; one chat model resident on each computer, unchanged256MiB swap guard/600s per-runtime cap.

## Gemma template and transport qualification24 — 2026-12-21

**Keep native Jinja formatting, qualified8K/16K contexts and current sampling; correct message transport.** Installed llama.cpp b13368-7b923e60a exposes temperature1/top_p0.95/top_k64, matching Google guidance. Deterministic helper/probe temperature0 remains intentional. No weight/profile or thinking-default change.

| Boundary | Executed evidence / outcome |
|---|---|
| Parallel same-function tools | Original FIFO association ignored explicit IDs. Even corrected wire IDs alone failed: native template renders names without IDs, so reversed result arrival swapped Cedar7/Pine19. Canonical request-order replies fix both arrival orders; real native prompts identical and both answers correct. Unknown/consumed/mismatched IDs and incomplete result blocks reject before generation. Legacy name-only FIFO remains compatible. |
| History and hidden channels | Native apply-template preserves synthetic reasoning only within the active tool turn; prior thoughts removed after the next user. Unicode/quotes/backslashes survive. Streaming exposes final content only; ordinary assistant dumps omit reasoning. Thinking remains off by default. |
| Multimodal transport | Legacy images now precede text; image order preserved. Typed text-only content no longer loads a projector: real chat returns READY using unchanged text-model PID. Already typed content retains caller order. |
| Image ordering | One M5 vision process, fixed card, two tasks/order, temperature0/cache off. OCR/count content correct4/4 after explicitly stripping fences; strict JSON0/4 because all answers fenced. Text-first/image-first prompt counts219/219 and217/217. OCR3.65/3.15s, count2.83/2.42s, with41/33 and28/22 output tokens; not repeated or isolated speed evidence. |

Vision peak serverRSS7.86GiB/charged1.46GiB, overlapping views rather than total app memory; no host swap growth or guard stop. Original text model stopped before the single vision runtime, then selected text helper restored/health200. No extra Small/Intel QAT tests. Small E2B advisory review correctly highlighted FIFO code but incorrectly claimed dropped results; host reproducer, not advisory output, establishes the bug.

Image-budget qualification is deliberately limited: installed help exposes min/max image-token flags only for dynamic-resolution models, default read from model. Google lists70–1120-token budgets, but those values are not automatically equivalent to this12B encoder-free runtime's patch accounting. Observed full prompts fit existing16K; no explicit image cap or smaller budget adopted, no general high-resolution OCR/multi-image capacity claim. Preserve model defaults pending model-specific budget sweeps.

Raw private evidence: template-props.json, template-render-check.json, template-parallel-calls-initial.json, template-parallel-calls-fixed.json and template-vision-order.json under ignored .native-runtime/gemma-helper. Eight regression tests plus existing suite:396Python tests, one skip, all pass. Existing strict-formatting failures retained; no broad model-quality claim. New shared translator applies to every install; these transport checks do not replace per-machine performance qualification.

## E2B QAT on Intel — comparison23 complete, owner rejects adoption — 2026-12-21

**Keep installed E2B Q4_K_M/CPU/8K/Bella-ONNX.** Three fresh native processes/build, rotated order,33primary cases each; CPU clock1ns/tick calibrated0.12015s versus OS0.12000s. All groups, Stop/recovery/vision switches, ONNX overlap/disposal and32GiB speech retention complete; no host swap growth. Original model service restored before deciding; no candidate adopted.

| Metric | Installed Q4_K_M | Official QAT Q4_0 |
|---|---:|---:|
| Median fresh-process readiness |2.56s|3.06s|
| Peak model RSS across text/vision/controls |5.35GiB|5.48GiB|
| Peak charged footprint |2.278GiB|2.207GiB|
| Arithmetic median wall time |1.25s|2.46s|
| Arithmetic wall range |0.99–3.35s|0.96–3.16s|
| Arithmetic median native CPU work |7.05s|12.84s|
| Exact-source median wall time |3.12s|6.16s|
| Exact-source median native CPU work |17.91s|31.88s|

CPU work sums threads, so can exceed elapsed time. RSS/charged overlap: about137MiB more RSS versus73MiB less charged is a mixed result, not a whole-app RAM saving. Full-suite timing/CPU work varies strongly with run order during an uncontrolled desktop/video workload; ranges overlap. Do not attribute the median slowdown solely to QAT or claim a reliable CPU improvement. Strict3/33 and fenced-content27/33 for both, with shared exact-tool/truncated-context failures retained. No broad quality equivalence established.

Owner explicitly rejected QAT on Intel after these results. The proposed extra warmed-text diagnostic was cancelled before execution; its uncommitted option was removed. No additional QAT testing or adoption under this scope. Benchmark/provenance/results retained for reproducibility; inactive rejected staging assets can be removed from both peers while preserving installed models. Existing approved M5 medium/QAT12B is a separate prior choice and was not changed by this E2B comparison.

## E2B QAT on small8GiB — comparison22 complete, keep installed model — 2026-12-21

**Keep installed E2B Q4_K_M.** Official QAT Q4_0 at pinned675cff4 was measured with the same GPU/8K/default512/Bella setup: three fresh native processes per build, rotating order,11cases each; explicit200-row8K long-context variant. No draft on either. Native CPU counters calibrated against OS process time (0.12016s versus0.12000s); per-answer work includes prompt and generation, excluding GPU energy/startup.

| Metric | Installed Q4_K_M | Official QAT Q4_0 |
|---|---:|---:|
| Median fresh-process text readiness |3.54s|3.54s|
| Peak model RSS across text/vision/controls |3.13GiB|3.31GiB|
| Peak model charged footprint |1.270GiB|1.270GiB|
| Maximum observed host swap growth |0MiB|39.9MiB|
| Arithmetic reply median wall time |792ms|726ms|
| Arithmetic native CPU work |0.240s|0.226s|
| Exact-source reply median wall time |1,971ms|1,815ms|
| Exact-source native CPU work |1.084s|1.075s|
| OCR reply median wall time |2,609ms|2,568ms|
| OCR native CPU work |1.077s|1.084s|

RSS and charged views overlap and are not whole-app physical memory. QAT's~8%wall gain on short text does not mean~8%CPU savings: CPU differences vary by case, sometimes slightly higher. It is not a memory win here. Native Stop/recovery, text/vision switching and one Kokoro-overlap trial per build pass; valid identical-length24kHzmonoPCM16,8GiB releases speech after reply, workers/handles clean. No guard breach or duplicate model. Original selected E2B service restored after trials; production INI unchanged.

Strict formatting gates3/33 for both. Separate fenced-JSON content diagnostic27/33 installed versus24/33 QAT: QAT OCR recognises NORA/13/30 but uppercases requested JSON key names in all three trials. That remains a schema regression; no case-folding acceptance workaround. Both share exact-tool-argument and160-output-token long-context failures; truncated long-context timings are not successful-task speed gains. These fixed cases do not prove broad quality equivalence or justify adoption. Public provenance/summary code is tracked; raw per-machine results remain ignored. Intel comparison23 is separate and running after the owner's advance notice.

## Helper pilot14 complete; direct-read/context baseline — 2026-12-21

Implementation and required machine/shared children15–20 are qualified. Retain direct source reads for small known files: measured reading both synthetic documents (202characters) takes0.86ms; exact fixture evidence matches expected amount/conflict. Previously measured actual MCP lookup1.83s/repeat0.70s returns a41-character answer but1,122/1,107characters of structured result including citations/metadata/timings. Conflict2.11s returns1,001characters; no-evidence5.7ms returns85. Character counts exclude MCP envelope duplication and are not cloud token counts.

This compares filesystem reading/context size with model-assisted retrieval/advice, not equivalent Codex reasoning speed. Correct evidence and bounded/native memory/Stop/voice are verified; no task-level cloud quota, broad coding-quality, energy or token-cost saving established. Using the helper for every tiny lookup would add overhead in this fixture. Larger-corpus retrieval/review usefulness depends on task selection and avoiding repeated cloud reads; preserve direct inspection and host-executed tests as the authority. Private raw comparison stays ignored. E2B QAT on small/Intel is a new requested comparison after this completed rollout.

## Intel physical shared-client acceptance20 — 2026-12-21

Intel x86_64/32GiB passes all13actual SSH/shared-M5 gates in40.42s, including cited answers, distinct overlapping requests, queued/active Stop and disconnect isolation,5s timeout/lock release, reconnect, local ONNX speech disposal and actual host restart/recovery. Queue sample1.23s; surviving reply after Stop3.28s includes inference. Destination identity is QAT12B for shared calls; separate incoming reviews use Intel's own E2B/CPU model. Installed/default choices unchanged, not all work routed to12B.

ONNX runs in the client process: endRSS665.1MiB/charged92.6MiB; speech-overlap sampleRSS666.6MiB/charged352.0MiB. These overlap and omit whole-app/SSH/OS totals. Client swap endpoints724,041,728bytes unchanged; native M5 restart swap endpoints also unchanged.32GiB retains speech after reply, and explicit test cleanup releases the engine; valid24kHzmonoPCM16 returned. Owner subsequently requested advance notice before additional Intel inference while watching video; later final harness rerun used only small/M5. Public summaries omit private destinations, fingerprints, keys and generated connection details. Current-model machine/shared qualification15–20 is complete; E2B QAT hardware comparisons remain a separate new experiment.

## Small physical shared-client acceptance19 — 2026-12-21

Small8GiB as client to selected M5/QAT12B passes all13physical gates in40.90s, then final harness repeat38.11s. Initial client trial loads no local chat weights; native E2B fit is separately qualified in16, and later incoming E2B reviews also pass. Isolated host corpus yields cited13-euro/Tuesday15:30 answers, distinct overlapping answers and~1.30s queue. Surviving reply after another request Stop3.03s includes inference; reconnect after disconnect,5s timeout release and actual host restart all succeed.

Client end RSS38.1MiB/charged59.3MiB; local MLX speech child sampleRSS237.5MiB/charged421.6MiB. Views overlap and do not include whole-app/SSH/OS totals. Client swap endpoints1,673,068,544→1,664,679,936bytes (not a continuous zero-paging claim). Bella produces valid24kHzmonoPCM16,8GiB releases after reply, owned voice worker/handles close. Existing MCP client recovers after old M5 model exits and selected replacement starts; native host restart swap endpoints unchanged. Private generated reports stay ignored. This qualification covers the small computer as a client and contributor without making12B its installed model.

## Physical cooperation/shared-host qualification18 passed — 2026-12-21

**Three installed models cooperate through explicit peer selection.** All six directed SSH authentications and six directed model reviews pass: M5 QAT12B, small8GiB E2B/GPU and Intel32GiB E2B/CPU. Destination model identities and distinct expected answers verified; no fallback to12B for an unavailable peer. Canonical private directories now contain exactly three computers, with obsolete duplicate aliases removed after a private backup. Presence reports all three reachable and separately marks model readiness; a test-owned small host later expires as designed, so an open window is not proof of loaded weights.

Both physical clients also pass13 shared-M5 gates: cited amount/meeting answers, overlap/queue, queued and active Stop isolation, disconnect with surviving answer, reconnect,5s queued timeout/lock release, local Kokoro/WAV cleanup, actual selected-host restart/recovery and the rollout checker. Small first40.90s/final harness38.11s, Intel40.42s. Observed overlap queue1.30/1.23s; surviving answers after Stop3.03/3.28s include their own inference, not pure native cancellation latency. Each host restart waits for old model exit before loading its replacement; selected QAT12B restored and existing client recovers. No model HTTP listener exposed to the LAN.

New helper_ssh harness reuses existing shared fixtures/controls over verified SSH, queries actual host slots/PID, holds timeout-test lock on the destination and points sessions at an isolated synthetic corpus. Requires explicit --restart-host, uses bounded lock readiness, preserves result filenames and private raw artifacts. Corrected final harness rerun on small/M5 passes all13gates;385Python(one skip), MCP schema/diff checks pass. Native/model changes are not inferred from mocks or loopback alone. Setup/trust keys/addresses stay in private home SSH/ignored INI; no private key transferred. Router DNS outage recovered with private Bonjour aliases retaining verified host identity. These bounded synthetic trials do not establish general task quality, energy, cloud quota savings or indefinite fit under arbitrary desktop load.

## Small8GiB local qualification16 passed — 2026-12-21

**Keep installed E2B Q4_K_M, GPU,8K context, batch512/cache0 and Bella/MLX.** No production parameter/model change. After owner closed VS Code, original settings load in2.48s and pass all five synthetic RAG/review gates in7.33s; Stop/recovery/Kokoro controls pass in7.33s, observed native idle1.736s. Valid speech overlaps inference, releases after reply on8GiB, and handles/worker close. Same model PID survives each attached test; swap stays681,639,936bytes throughout both sampled runs. Observed model RSS peaks2.50GiB/2.39GiB (lookup/controls), charged255MiB/278MiB; client peaks~74MiB. Overlapping accounting views, not whole-app physical memory.

Preserve earlier failures: GPU warm-ups exceeded256MiB host swap-growth guard; CPU-only same E2B/8K also exceeded it (before1,409,810,432→after1,790,705,664bytes). A temporary GPU batch128 trial passed accuracy8.31s and controls8.81s; memory/load changed while owner closed VS Code, so these do not isolate batch-size benefits. No CPU/batch128 adoption. Default512 retest then passed under lighter desktop load. Guard unchanged; no unrelated process killed or model/context reduced. Earlier owner local Stop/switch pass15.1s remains separate evidence.

Authenticated cross-machine incoming reviews now also pass against this small model: two other computers receive13, model identity E2B confirmed,1.18/1.39s wall time, observed161ms queue on one overlapping request. Together with its outgoing passes, all six directed model routes are verified across the three installed models. These are bounded synthetic tasks, not broad coding/vision quality or perpetual fit under arbitrary desktop load. Private raw evidence stays ignored; QAT E2B comparison is a separate requested follow-up, not part of these baseline results.

## Intel local qualification17 passed — 2026-12-21

Actual x86_64/32GiB computer, installed small/E2B Q4_K_M, CPU-only,8K context, Kokoro Bella/ONNX. Attached to its existing runtime without switching/reloading models. All five synthetic cited lookup/conflict/abstention/review/budget gates pass in10.50s total. Corrected controls pass in10.16s: observed native idle1.615s after request-specific Stop, correct recovery, valid monoPCM16/24kHz WAV during inference, ONNX disposal, and auto retention between replies on32GiB. Model PID survives; observed swap unchanged in both tests.

| Sampled peak | Lookup | Controls with speech |
|---|---:|---:|
| Model RSS |4.35GiB|4.35GiB|
| Model charged footprint |1.34GiB|1.34GiB|
| Benchmark client RSS |57.9MiB|716.6MiB|

RSS and charged views overlap; these are sampled process counters, not whole-app physical memory or a controlled speed comparison. ONNX lives in the client process; MLX uses a child. Initial controls successfully synthesised but the MLX-only benchmark accessed a missing ONNX child; retained failure, fixed benchmark accounting/cleanup, reran successfully. No production voice/backend/model change. New attached-machine runner preserves an existing runtime, writes blocked/failed results, captures nested causes and enforces a256MiB host swap-growth guard/deadline. Private raw evidence stays in ignored runtime storage on host/client; no SSH destinations, public fingerprints or keys published.

## Explicit cooperation between installed peer models — 2026-12-21

Owner clarified that all three computers should contribute their own selected models. **Choose peers explicitly per helper request**, retaining the saved default connection. available_helpers exposes cached reachability/model readiness and registered IDs; ask_documents/review_excerpt accept peer_id, local by default. Delegation sends only the bounded read-only request to a registered checkout and invokes that peer's local primitive, with no recursive forwarding or fallback. Offline/inactive peers fail visibly. Models, context, speech retention and indexes stay machine-specific; no automatic corpus replication, load balancing or model loading is implemented.

Real synthetic MCP subprocess tests keep two distinct simulated peer model identities and cited responses separate, reject self/unknown peers/arbitrary operations, withhold oversized/bad responses and prove local default/offline handling does not silently reroute. Request-specific Stop/timeout notifications are explicit. Initial real transport Stop test exposed SDK teardown BrokenResourceError masking cancellation; retain diagnostic in ignored temporary log. Fixed by processing cancellation while reader remains alive (bounded ping), closing SDK scopes before rethrowing. Corrected real subprocess Stop exits cleanly and records cancellation. These are transport tests, not small/Intel model qualification.

helper_check supports --local, --list-peers and --peer ID without rewriting the saved preference. Actual active M5 local MCP synthetic review still passes. Owner-supplied small/Intel public host identities matched scanned keys; verified trust was saved locally. Reverse key authentication remains denied: this Mac lacked a default Ed25519 key/loaded agent, so a new local key was generated outside Git; public-half authorisation requested on both peers. No private key read, copied or committed. Physical tests16–20 remain open until authenticated access and their individual gates pass. No speed/memory claim for the new routing layer yet.

## Saved connection facts and first real client review — 2026-12-21

Installer reuses the saved host, checkout and return address; detects its own address when absent. Explicit --choose-host offers local, known peers or a new SSH host and asks only missing remote facts. Six focused regressions and376Python tests(one skip) pass. No connection secrets in generated tracked files.

Owner reports actual small-Mac Codex review_excerpt success against the selected QAT12B host:1.42s, valid Python returning4. Together with prior M5 timing/cancellation/voice gates, this qualifies15. Small local smoke passed15.1s separately. Remaining small/Intel local-model, cited lookup, concurrency and resource qualification is not implied by this review. Cooperation must retain each computer's selected local model; a working small→M5 route is only one part. Reverse probes from this Mac currently stop at unconfigured host trust, before authentication/model checks.

## SSH-agent access in MCP clients — 2026-12-21

Owner confirms Terminal BatchMode SSH and client registration succeed, while helper_check MCP subprocess fails authentication. Installed MCP1.30stdio source inherits only HOME/LOGNAME/PATH/SHELL/TERM/USER on POSIX; SSH_AUTH_SOCK is absent. This explains loss of an unlocked encrypted key's agent in the child. Fix passes only the agent socket environment entry to the SDK; generated Codex/direct MCP entries allow that variable by name, never persist its path/key material. SSH explicitly disables remote agent forwarding and retains strict verification/BatchMode/connection timeout. A shared client needs the host model, not its own local model running.

`configure_helper.py --refresh` updates the generated ignored MCP entry without repeating setup, preserves existing simple forwarded variable names and other Codex entries. Real MCP subprocess regression exercises the checker with a synthetic agent value, confirms an unrelated test secret is excluded and validates the arithmetic response without any model/key operation.370Python(one skip), MCP schema lint and diff pass; actual small→M5 MCP rerun awaits the update. Explicit ignore rules cover SSH folders, standard key/certificate filenames and trust files, including accidental project copies; tracked-key name audit empty. No live destination/fingerprint/key values published.

## Small-Mac installation recovery — 2026-12-21

Owner reports small arm64 Mac local smoke failed after26.711s while loading the correct pinned E2B Q4_K_M model; Intel installation worked (owner report, not independent full hardware/RAG qualification). Native log ends after threadpool initialisation without a fatal message. Supplied smoke JSON identifies the stop: **host swap guard grew beyond256MiB**, so the owned benchmark worker was killed. Before1,997,144,064bytes, sampled peak2,267,414,528 (growth270,270,464bytes/~257.75MiB), after2,301,034,496. Host-wide counters include other apps; this does not isolate model memory. Sampled modelRSS2,040,233,984/charged226,118,776bytes are overlapping partial-startup views, not full-model fit. No incompatible-runtime diagnosis or successful local retest claimed; guard remains unchanged.

Fixed independent client setup: ARM full/core and Intel run optional RAG/SSH prompts before local smoke. On smoke failure, exit remains nonzero and installation explicitly partially validated; preserve client settings and print standalone setup/connection-check commands. No package/model reinstall required for client setup. Native startup exceptions report signal/status, guarded startup failures preserve their guard cause, and failed smoke includes a bounded16KiB/32-line native tail in console/local report. Existing model/profile/context and memory guard unchanged.

Validation:367Python tests(one skip), shell syntax, and executed installer-tail success/failure simulations for both architectures (all4cases) pass. No full installer, model load, or new local performance comparison run for this diagnostic/control-flow fix. Both peers answer SSH but trust/authentication from development host remains unestablished; web port is not LAN-accessible under the loopback design. Private destinations/raw connection logs stay ignored. Small local retry after freeing memory, Intel detailed qualification and authenticated RAG acceptance remain open under16/17/19/20.

**Owner retry passed later2026-12-21:** supplied terminal output reports local Stop/switch smoke passed in15.1s, including model loading, generation/Stop/recovery and text→vision→text mode switching. This resolves the failed local smoke for that run; no successful-run memory counters, full voice/RAG/SSH acceptance or causal speedup comparison supplied. No model/context/guard change was required by the diagnostic fix. Intel install success remains separately owner-reported; authenticated client qualification stays open.

SSH setup follow-up2026-12-21: owner reaches fingerprint/password prompts and registration remains pending; subsequent normal small→M5 SSH login works, while BatchMode key/agent login is denied. Host identity fingerprint matched the intended host locally; no destination/fingerprint published. Existing registration imposed a60s whole-process timeout even for interactive human login. Removed that cap for interactive authentication;10s connection timeout and60s noninteractive cap remain, with host-key verification/BatchMode policy preserved. README distinguishes shell commands, fingerprint/password prompts and key/agent readiness.368Python(one skip) and MCP schemas pass. Real unattended SSH/MCP acceptance still pending; setup failure reason from the original generic message is not independently proven to be timeout.

## Gemma helper implementation and initial M5 integration — 2026-12-20

**Selected pilot: existing llama.cpp/QAT12B + SQLiteFTS, read-only MCP over local/SSH stdio.** No new model/vector runtime. helper_service.py returns advice with exact source excerpts/location/hash; actual rendered prompt is token-counted against installed8K/16K, inputs/output bounded, thinking/tools withheld, stale index/source changes rejected. Per-call cancellation interrupts that call's file-lock wait/HTTP stream. MCP clients attach only; helper_host.py owns/reuses one text runtime and never kills a later app worker on exit. Output remains unverified advice, not executed edits or an independent review.

[Initial real MCP smoke](helper-smoke.json): current M5/QAT12B, synthetic documents, no private files/SSH/cloud calls. Lookup1964ms, repeated685ms, conflicting sources2093ms, missing source3ms; amount13not30, both disputed amounts, no-evidence abstention, review0.8fix and oversize rejection pass. Host ready1691ms; sampled peak modelRSS8.00GiB/charged1.30GiB are overlapping views, not whole-app memory. No new swap; owned host/model exit. One smoke is not a controlled comparison or proof of quota savings: returned excerpts/metadata can outweigh reading tiny files directly. Native timing/token counts retained. Broader15–20acceptance remains open.

Installer prompts cover optional local/shared RAG and SSH; private INI peer registration tolerates absent hosts. No fixed always-on desktop assumption. New right-hand server card probes known peers asynchronously with strict noninteractive SSH/timeouts; distinguishes reachable-but-inactive from Gemma-ready. [Five actual Chrome checks](helper-presence-browser.json) pass literal labels/no HTML injection, inactive/absent peers, connection loss and right-hand placement. [Initial browser harness defect](helper-presence-initial-failure.json) preserved: uninvoked function yielded empty result; fixed invocation plus exact five-result assertion before rerun.362Python(one skip),6existing Node checks and all MCP schemas pass. Real SSH trust/authentication and other machines remain pending; connection details/results stay local and ignored.

### M5 controls and small/Intel rollout preparation

[Actual MCP cancellation and speech control](helper-controls-notified.json): explicit request-specific cancellation notification sent while native slot busy; client return0.36ms, observed native idle2544ms, correct amount recovery. Valid monoPCM16/24kHz Kokoro WAV overlaps model answer; worker/handles and owned host/model exit, no new swap. Helper now consumes native streaming responses while returning one bounded MCP result, requires a finish marker and withholds hidden/tool/truncated output. Generation timeout follows the installed helper budget rather than a fixed30s cap.

Preserved [first control](helper-controls.json) and [streaming-only repeat](helper-controls-stream.json): native stayed busy10.13/9.77s. Inspection of installed MCP SDK1.30 shows cancelling the Python waiting task alone sends no cancellation notification. Those runs are not valid Stop-delivery comparisons and do not establish native cancellation regression or a streaming speedup. Fixed harness emits the protocol notification; explicit<=5s control gate then passes. Real Codex/SSH-client Stop and cross-machine disconnect still need acceptance.363Python(one skip) checks pass, including incomplete/fragmented-stream handling.

`helper_check.py --exercise` prepares16/17rollout: connection/readiness plus synthetic MCP review, bounded120s and results only in ignored local runtime storage. README covers optional installer RAG prompts, Full Disk Access OFF, first SSH trust/login, unattended key/agent setup, return-address registration and reverse-access prerequisites. Current host's return address is saved only in ignored INI; no live connection detail is published. Physical small/Intel/VM installation, local-model memory/speed/voice and SSH authentication remain unrun/pending. Host first trust/key setup is not yet verified, so15also remains open despite local component passes.

### Shared-host component checks — TODO18

Two independent local stdio clients share one selected model; **component checks pass, physical SSH acceptance remains pending**. [First run](helper-shared.json) verifies queued-client Stop isolation, same model PID, active-client Stop leaving the other answer intact, and distinct overlapping amount/meeting answers. One query waits1351ms for the shared lock; the other0.06ms. Survivor after Stop3577ms includes its own answer generation, not just native cancellation.

That run then waits indefinitely for a Python SDK caller after its session was closed. It was explicitly interrupted, partial results saved, owned host/model cleaned up and no new swap; the recorded guard did not fire. This is a harness/client lifecycle defect, not evidence that the model host failed. Fixed caller cancellation plus an outer150s async deadline; resumed only the unfinished stages rather than rerunning earlier successful gates.

[Resumed checks](helper-shared-resume.json) pass disconnect isolation with unchanged model PID, client reconnect, queued timeout5006ms and lock release, valid overlapping Kokoro WAV/cleanup, owned host restart (old model exits before new one), surviving client's reconnect and the actual synthetic rollout checker. No swap growth; final host/model/speech workers exit. These are loopback clients, not small/Intel/VM or SSH passes.363Python(one skip) checks pass before the final address-only peer extension; final suite364(one skip) and six actual Chrome server-card checks pass after it.

Codex now launches helper_launcher.py, which reads private INI connection settings each session; install can migrate its generated table without changing other Codex entries. A newly supplied peer address is saved only in ignored INI with checkout setup pending. A verified SSH-only peer is shown as online/finish setup, never Gemma-ready without a model check. Real host-key/key authentication and remote-client installations remain pending; connection data is absent from tracked records.

## Official QAT12B comparison — 2026-12-20

**Selected after owner approval: official QAT12B with matching Q4 MTP.** Initial comparison recommended retaining Q5 pending broader checks; owner chose QAT's measured speed/RSS tradeoff despite the shared strict-format failures below. Active medium configuration and fresh-install template now select the exact measured assets. Q5 configuration/weights retained for rollback; existing installations keep their own INI choices. Shared ARM/core/Intel installer explicitly prepares/validates the draft in an isolated conversion environment; no startup/chat conversion. Other-machine fresh conversion and local8GB/Intel fit remain pending for the RAG/VM rollout. [Adoption smoke](qat-adoption-smoke.json): current M5 load/Stop/recovery/text→vision→text passes in6.9s, owned workers exit without new swap;352Python tests(one skip) pass. Earlier held-out outcomes below are unchanged.

Three fresh processes per stack in Q5/QAT, QAT/Q5, Q5/QAT order, warm filesystem, current16K context/batch512/cache0/Metal and matching assistants. Official QAT target/projector pinned29d097773436b69ff9feafd636ab4cf873786537; QAT assistant source18934064dd4c5c6cc3621f6381e7d377fc8cb7bd. Hashes/sizes in[official provenance](qat-provenance.json)/[derived and baseline provenance](qat-derived-provenance.json). Assistant converted from official checkpoint toF16 thenQ4_0, target/assistant file-type2 and3840backbone output match; native load, MTP generation, vision switching, Stop/recovery pass. Existing non-QAT assistant was not paired with QAT. This compares complete stacks with different assistants, not quantization in isolation.

| Observation | Previous Q5/current MTP | **Official QAT/matching Q4 MTP** |
| --- | ---: | ---: |
| Target file |8,413,576,000bytes|6,975,879,296bytes|
| Fresh server ready, median |3045ms|2524ms|
| Amount/negation reply, median |2165ms|1805ms|
|11,928-token long-context reply, median |55.69s|41.78s|
| Card OCR reply, median |5498ms|4009ms|
| Peak server RSS across groups |9.81GiB|8.51GiB|
| Peak server charged footprint |1.73GiB|1.71GiB|
| Stop→observed slot idle, one control |203ms|149ms|
| Strict primary cases |3/33|3/33|
| Content diagnostic after exact fence removal |30/33|30/33|

RSS/charged overlap and cannot be added; charged peak barely changes despite lower mapped weight residency. Target file reduction~1.44GB is disk storage, not proven whole-app physical RAM saving. Host swap never grew in completed primary groups; desktop/thermal effects are uncontrolled (later Q5 runs slower). No general speedup, energy or cross-machine fit claim. Native timing/prefill/first-content/tool/usage fields and all answers retained in[raw comparison](qat-comparison.json)/[summary](qat-summary.json).

Strict11-case fixture includes names/amounts/negation, arithmetic, exact source/quotes, history, tool arguments/results, long context and syntheticOCR/shape count. Only READY passes strict formatting; JSON cases include Markdown fences and both stacks omit terminal punctuation in the exact tool note. Removing one enclosing fence is a separately labelled content diagnostic, not relaxed adoption criteria. Same observed content outcomes do not establish broad quality equivalence. No hidden reasoning or truncated answer accepted as a pass. No tools execute;[fixture](model-qualification-cases.json)/[synthetic card](model-qualification-card.png) are fixed before inference. Image order initially matches existing app (text first), to qualify separately in13.

One additional[model/speech overlap smoke](qat-coexist.json) per stack uses the same retained Bella1.2 worker, valid24kHz WAVs, no playback/new swap, owned models/speech reaped and handles closed. This is not full browser/app/16GiB/Intel/8GiB qualification. All test assets ignored; selected profile/INI/voices unchanged.

Preserved[conversion failure](qat-conversion-failure.json): pinned converter1579b0254 requirements/Transformers4.57.6 cannot read official tokenizer configuration. Offline conversion succeeds with5.27.1 only in isolated benchmarkenv; source assets unchanged, exact dependencies/derived hashes recorded. No native runtime rebuild or appenv changes.349Python tests(one skip),4new stream/parser/strict-failure/fixture checks, syntax/raw validation pass. Physical deployment checks remain in machine subtasks; no automatic replacement based on this small suite.


## Decision Maker routing comparison — 2026-12-20

**Retain the existing route/query path; do not adopt this zero-shot EmbeddingGemma2 configuration.** Fixed24-case fixture (6development/12clearheld-out/6challenge) and four descriptions includingABSTAIN, prior normalisation, p>=.80/margin>=.15 were frozen before inference. No held-out tuning or fitted-head training. Candidate gates fail in all3fresh CPU processes:4/12clear correct after abstention,5/12raw winners. All3missing-subject cases abstain after thresholding; Browse-off skips classifier and query router. [Summary](decision-summary.json), [fixed fixture](decision-maker-cases.json).

| Path | Clear held-out correct | Warm median | Memory observation |
| --- | ---: | ---: | --- |
| EmbeddingGemma2 text270M INT4 label only |4/12|33.11/33.52/34.35ms (3processes)|Median sampled peakRSS671.66MiB; idle coexistingRSS564.41MiB/charged431.27MiB|
| **Existing rules/12B query route, benchmark64-token cap** |11/12 in3groups|1004/1054/1028ms|One private unchanged12B server; includes generating standalone query|
| Candidate+conservative existing-query fallback |11/12|1124ms versus same-group baseline1028ms|Also retained KokoroRSS397.81MiB/charged417.95MiB; no new swap on completed repeat|

RSS/charged overlap and must not be added; host availability is separate. Candidate never confidently selectsLOCAL here, so it avoids no query-router calls and adds overhead. Its fast label cannot establish useful app latency. Ambiguous options/embedding semantics may explain poor zero-shot results; do not generalise this rejection to all Decision Maker models or fitted heads.

Isolation: MediaPipe1.5.0 in ignoredPython3.12 environment; app3.15/Intel dependencies unchanged. Portable model revision9be6e8b90982095dc05c2bd162e4b954ee4dbac7/SHA2562d079ee2f6f066b1f368e8d7c819f55214eaef1d0513b312321901f30ab286fb verified. Native sandbox denies all candidate network access, including telemetry; only synthetic prompts. Exact package versions/hash/criteria in summary/raw files. SDK contexts close, sidecars close/reap; process-isolation Stop after request submission14.06ms with no response yet, not cooperative SDK cancellation. Oversized input was accepted: truncation/context guarantees unqualified, not silently counted as correct.

Failures retained: initial guard preflight lackedpsutil in appenv (installed only in isolatedenv); unbounded first baseline request generated an ordinary long answer rather than a route, interrupted owned client/server and saved [evidence](decision-baseline-unbounded-failure.json). Subsequent comparisons explicitly cap64tokens: diagnostic bounded baseline, not unchanged production timing. First coexistence attempt disconnected; partial-result persistence defect lost its guard reason, so cause unconfirmed. [Failure](decision-coexist-first-failure.json)/[prior partial](decision-baseline-capped-partial.json) preserved; corrected harness saves partial/failure/resources in finally, repeat group passed without swap growth. No repeated successful groups. Quoted 'look up' without browsing incorrectly clarifies on baseline; preserve this existing defect for targeted qualification in13.

Validation:345Python tests(one skip), including3permission/query/clarification boundary checks; benchmark syntax and raw counts/hashes pass. Fixture's original prepared status is frozen provenance, not execution status; summary records completed comparison. No production config/model/voice changes, external browsing, private inputs or hardware/energy/general accuracy claim. Physical8GiB/Intel and broader calibration remain unqualified; no adoption proposed.


## Installed16GiB Kokoro retention rule — 2026-12-20

**Selected: INI-driven single exclusive Kokoro pool for web and CLI.** `[tts] keep_warm=auto` retains between replies at saved system RAM>=16GiB, releases below/unknown; `off` restores release-after-reply and `on` is explicit override. All installer types inherit template policy; current ignored INI updated without changing saved hardware/models/voice. First speech loads lazily; no eager startup load. Below threshold, all sentences of one CLI/web reply still share an engine. Browser voice/speed preferences override installed defaults, including initial speed fallback.

Voice/speed/backend/path identity changes replace idle weights. Every request has a lease and its own cancellation event; native response reader is rebound only during exclusive checkout and cleared idle. Old released Stop cannot kill a later borrower. Stop/synthesis/startup failures discard; waiting checkout cancellation never touches the current owner. Native workers terminate/reap; ONNX stop remains non-preemptive, holds ownership until synthesis returns, then discards. Before FLUX, free idle speech and mark any active speech for disposal when it returns. This does not claim active ONNX speech memory is already gone when FLUX starts. Process exit/CLI cleanup releases idle workers.

[Guarded actual production-pool smoke](kokoro-pool-smoke.json), runner[kokoro_pool_smoke.py](kokoro_pool_smoke.py): one24GiB/M5 speech-only run, Bella1.2, valid mono24kHz PCM16 WAVs, no playback. No new swap; two owned workers reaped/handles closed. Old queue cancellation during next lease exercised; in-flight native Stop returns the already-qualified cancelled worker-EOF error, no stale playback.

| Production-pool step | WAV ready / Stop join | Worker RSS after reply | Worker charged footprint |
| --- | ---: | ---: | ---: |
| First short reply (includes cold imports/startup) |7577.64ms|459.09MiB|453.64MiB|
| Same short reply, retained worker |106.55ms|459.77MiB|538.09MiB|
| Stop/discard/join |5.37ms|worker exited|worker exited|
| Fresh recovery (different short wording) |1470.36ms|458.69MiB|453.25MiB|

RSS/charged are overlapping accounting views, never added. This single smoke is functional evidence, not a new matched speed/quality benchmark: first-call cold import cost differs from fresh recovery, and readiness is not audible onset. Earlier three-pair retained/released experiment remains the comparison baseline (~1.41s post-idle short-WAV saving,~470MiB retained RSS). No whole-app/16GiB/Intel/energy/pronunciation-equivalence qualification claimed; owner will retest other computers later.

Validation:13 new threshold/ownership/serialization/non-preemptive/error/CLI/web tests;342 full Python tests(one skip),6 Node checks, installer shell syntax, read-only diagnostics show keep-warm enabled without inference-framework import. Other hardware acceptance remains open. Production synthesis algorithm/voice weights/browser playback unchanged.


## Unified installation configuration — 2026-12-20

**Selected: one ignored `gemma.ini`, shared stdlib reader and atomic installer writer.** Tracked template owns the model catalogue. Every ARM/full/core-only and Intel installer invokes the same configurator before model preparation and the existing Stop/switch smoke afterward. Model paths, CPU/runtime settings and speech/ASR selections come from it; reinstall preserves choices while refreshing hardware facts. Explicit overrides and missing-INI legacy migration remain. No model or voice replacement.

This Mac migrated to medium12B/Bella1.2 with Mac17,4/Apple M5/10cores/24GiB recorded. Initial sandbox sysctl reads were denied (unknown/zero, no false RAM inference); authorised host read populated actual facts. Full328-test baseline passed before local INI; first installed-INI run exposed9 assertions tied to host defaults rather than isolated fixtures. Fixed default-selection test isolation, then329 tests(one skip) and six Node checks pass. Install matrix covers ARM/Intel × small/medium/full/aliases × core/full, roundtrip/reinstall preservation, invalid input and failed atomic publication, plus fresh-process consumer paths/context/batch and cached-memory checks. Installer shell and embedded-Python syntax pass; no full installer executed.

Actual unchanged12B Stop/recovery/text→vision→text smoke **passed in9.2s**, owned servers shut down: [raw result](gemma-config-smoke.json). This verifies configuration interoperability on this24GiB Mac, not performance improvement or physical Intel/8GiB qualification. Configuration-only startup does not import inference frameworks or probe hardware. Kokoro16GiB warm policy is the next separate item; it is not implemented by this configuration package.


Living report: update this document as modules are assessed. **Bold identifies the selected or retained implementation, not a proven language winner.** Keep three statuses separate: **selected/retained** is the implementation decision; **comparison pending** means alternatives have not received a matched assessment; **qualification pending** names deployment or accuracy tests still outstanding. A selected implementation can still need hardware qualification. User-visible performance includes latency, peak/idle memory and memory pressure; a faster microbenchmark alone does not establish a better whole-app result. All module assessments are not yet complete.

Current speech scope: **English only**. Dutch is future reference and requires an explicit future probe; Slovak belongs to another project. Earlier supplemental locale measurements are retained as historical provenance, not active requirements. The English script's mention of other language names remains an English vocabulary test.

## Current Whisper checker decision

**C++ whisper.cpp is now the default base checker**, selected by the owner after matched real-voice and robustness tests. It uses native base weights without importing PyTorch or requiring `base.pt` at runtime. Both full voice installers build it locally by default; ARM includes Homebrew CMake. Python remains an explicit comparison/rollback override, never an automatic fallback. Historical defaults below are superseded by this decision. Apple stays primary; Intel/smaller-Mac and verified English spoken-reference qualification remain open.

A fresh real Flask upload of the saved owner clip returned HTTP 200 and completed the default background check with backend `whisper.cpp` in 1,053.02 ms, without importing `torch` or `whisper`. This is a functional integration check, not a new repeated timing baseline. Existing running apps need restart to load the new default.

## Owner's scripted English recording — screenshot review

2026-12-18: the owner recited the supplied approximately one-minute English passage and supplied a screenshot of both app transcripts. Owner describes a Dutch background and fluent English with an American Midwest accent. This is a comparison with the intended script, not independently verified spoken ground truth: the recording itself was not available for listening or timing in this review. The screenshot identifies Apple and Whisper but does not establish their exact engine, locale or runtime configuration.

| Script / issue | Apple text shown | Whisper text shown | Assessment |
| --- | --- | --- | --- |
| Thirty percent chance of rain | 40% | **30%** | Whisper matches the intended number; this is a material disagreement worth clarification |
| Shopping list | shipping list | ship in the list | Both differ from the script; agreement checking alone cannot establish the intended words |
| Nine fifteen | 915 | **9.15** | Time formatting is clearer in Whisper; do not score digit formatting alone as a recognition error |
| Seventeen euros and fifty cents; thirteen, not thirty | €17.50; 13, not 30 | €17.50; 13, not 30 | Both preserve these intended numeric meanings |

**Apple primary is selected by owner preference, with independent Whisper checking.** Whisper better preserves the consequential weather number in this example; that limits any claim that Apple is more accurate for this speaker. Both have errors. A material numeric difference should steer clarification rather than silently overwrite the primary. The screenshot also confirms the requested `🤬 Whisper heard:` label is now visible.

No WER, timing, memory or native-versus-Python checker conclusion is derived from this screenshot. A saved recording and verification of what was actually spoken are needed for a reproducible accuracy comparison; do not count punctuation, equivalent number formats or spelling conventions as meaning errors.

The original full-length upload/checker temporary copies were removed by the existing cleanup path. A subsequent owner-authorised recording was successfully saved: see the replay results below. The one-shot, unchecked-by-default “Keep next recording for ASR tests” option copies selected clips before ASR into ignored `web/data/asr-tests/`, with private directory/file permissions and a SHA-256 receipt; ordinary and wake recordings remain temporary. Selected files survive recognition failure and stay until explicitly removed. Copying is streamed in 64 KiB blocks rather than retaining another full clip in memory. Saved test recordings now use manual Stop, with the independent two-minute cap, to avoid cutting off paragraph pauses; ordinary dictation retains its 1.5-second quiet cutoff. Restart the backend and refresh the browser to load updated code.

The exact [142-word script](owner-english-reference.txt) is now the reference fixture. `benchmarks.asr_live_sample` accepts `--reference benchmarks/owner-english-reference.txt --script-formats --locale en-US --runs 3` with an existing saved `--audio` and a JSON `--output`. It compares Apple, Python Whisper base and the C++ base bridge sequentially in rotating order. The reference never enters recognition prompts. Reports contain reference/audio hashes, per-run edit counts/WER, timings and component RSS, without full transcripts. Optional script-specific rules equate currency, percentage and time formats; literal scores remain available, including the ambiguity of `915`. Wrong percentages and shopping/shipping substitutions still count. Intended-script WER is provisional until the audio confirms the actual spoken words. Five Python scoring/retention regressions and the updated browser one-shot-selection test pass; no owner-audio measurements have been fabricated.

## Saved owner clip: repeatability and robustness

The saved `owner-1x_lvguh.webm` contains 36.54 seconds of decoded 16 kHz mono audio; a separate 4.02-second saved clip was not used. The owner reports capture stopping halfway through. Both displayed transcripts end after the first three paragraphs (95 intended words), so only that prefix is scored. This is enough for an initial backend test, not broad accent/language qualification. **The owner reports possible stutters: scores below measure distance from the intended script, not verified recognition errors.** No independent listening transcript is available: the session rejected audio input and Video Understanding could not decode either the original or a blank-picture MP4 wrapper. No recognizer output is mislabelled as the agent's own hearing.

| Backend | Median wall, three fresh processes | Process / largest child peak RSS | Script differences, format-normalized | Literal script differences |
| --- | ---: | ---: | ---: | ---: |
| **Apple en-US, primary retained** | **556.34 ms** | **22.72 / 18.44 MiB** | **4 / 95 (4.21%)** | **10 / 95** |
| Python Whisper base, explicit reference override | 2,135.94 ms | 821.69 / 14.78 MiB | 9 / 95 (9.47%) | 13 / 95 |
| **C++ Whisper base bridge, selected checker** | **1,047.06 ms** | **22.44 / 246.38 MiB** | **9 / 95 (9.47%)** | **13 / 95** |

Sequential, rotating backend order, English hint, independent recognition with no script prompt. Each backend produced identical normalized text across its three runs; Python and C++ outputs also matched each other. Apple was faster on this clip; native Whisper roughly halved checker latency and had a much smaller measured process high-water mark than Python. Component RSS excludes Apple OS services and is not additive or total physical footprint. This supports continued native-checker qualification, not an automatic global default change. Apple output shown by the owner turns the ticket amount into mixed euros/dollars; both engines show charge/change confusion. Material amount/currency disagreements remain clarification cases. Numeric-format rules preserve wrong currency, rather than equating dollars with cents.

| Synthetic copy, one trial per backend | **Apple** script differences / 95 | Python base | C++ base |
| --- | ---: | ---: | ---: |
| Mono PCM control | **4** | 9 | 9 |
| Gain 0.25 (about -12 dB) | **4** | 11 | 11 |
| Added seeded noise, target 20 dB whole-clip SNR | **5** | 12 | 12 |

These are deterministic perturbations of the same speaker, not independent samples or real room/background speech. Whisper marked every trial reliable despite script differences; that flag is a heuristic, not verified correctness. Original audio is unchanged; generated variants were temporary and cleaned up. Timings across compressed/control variants are not a controlled speed comparison. No performance settings, selected models or installed assets were changed/downloaded.

Raw [original recording](owner-english-asr.json) and [robustness](owner-english-robustness.json) reports contain hashes/counts, not full transcripts. Reproduce the reference by joining the first three blank-line-separated paragraphs of `owner-english-reference.txt` with two newlines and appending one final newline. Pass that file as `--reference` to `benchmarks.asr_live_sample --runs 3 --locale en-US --script-formats`, with the saved `--audio` and JSON `--output`. `benchmarks.asr_robustness` accepts the same audio/reference/locale/format options and `--output`; default one run per variant, noise seed 42. A faithful spoken reference must be checked before interpreting these edit distances as WER accuracy.

## Full Kokoro passage as secondary ASR control

At the owner's request, Kokoro generated the complete 142-word reference to a file using the existing local FP16 model, Bella, speed 1.2. The 49.425-second mono 24 kHz PCM16 WAV is retained locally under ignored `web/data/asr-tests/kokoro-full-reference.wav`; no playback, microphone or model download occurred. One synthesis took 1,510 ms startup plus 8,114 ms generation/IPC; worker peak RSS was 478 MiB, excluding complete GPU/physical footprint. This removes the owner's spontaneous stutters as an input variable. It does not independently establish perfect TTS pronunciation or real-speaker accent performance. [Synthesis metadata](kokoro-reference-synthesis.json).

| Engine | Median wall, three fresh processes | Format-normalized script differences | Difference review |
| --- | ---: | ---: | --- |
| **Apple en-US primary** | **745.39 ms** | **1 / 142** | Only neighbour → neighbor: spelling, not a recognition mistake |
| **C++ Whisper base checker** | **1,367.29 ms** | **3 / 142** | Same spelling variant; Would → Do and Slovak → slowvoc |

Both engines repeated exactly across their three runs. A separate differing-span check reproduced each report hash. The two substantive substitutions are in the C++ transcript relative to the supplied synthesis text; direct hearing remains unavailable, so TTS pronunciation is not independently adjudicated. Apple helper process peak was about 23 MiB and native checker child about 248 MiB; Apple service memory is excluded. No Python Whisper was loaded in these trials. [Raw results](kokoro-full-asr.json). The comparison harness now defaults to Apple/C++; use `--backends apple python cpp` explicitly for historical three-engine comparisons, including `benchmarks.asr_robustness`.

## Kokoro startup, lifecycle and audio transport

The selected Bella voice still uses **Python orchestration with native MLX/Metal inference and C-backed standard-library codecs (retained; alternative-language orchestration comparison pending)**. Three fresh worker/parent trials, two same-text short utterances each: median readiness 269.36 ms, first synthesis/IPC 1,311.55 ms, second 251.96 ms; parent peak 21.52 MiB and largest worker peak 465.03 MiB. Processes are fresh, OS/compiler caches may be warm after prior synthesis. These are first/warm requests, not a controlled before/after speedup from lifecycle changes. Every worker exited and produced valid mono PCM16 WAV. [Raw boundary results](tts-boundary-results.json); reproduce with `python -m benchmarks.tts_boundary` using cached assets.

Codec-only roundtrips (C-backed JSON/base64, no pipe/SSE/browser/model) took 0.087 / 0.849 / 5.823 ms for 1 / 10 / 60 seconds of PCM, with 0.192 / 1.920 / 11.520 MB peak traced allocation. Bytes matched exactly. No Rust/C++ orchestration implementation was compared; these low codec timings do not establish an IPC bottleneck or a language winner. Keep the existing transport while prioritising model startup and cancellation. Retain release after each reply rather than infer a cross-reply residency policy from within-worker warm requests.

Readiness now uses a bounded, cancellable 45-second/4 KiB handshake; synthesis responses use a 120-second/16 MiB bounded reader. Both handle partial lines without indefinite waits and poll cancellation at most every 100 ms. The response reader preserves ignored-log handling and buffered following frames. Failed/expired/cancelled reads stop and reap the worker, releasing pipes/logs; shutdown has bounded terminate/kill waits. Twelve protocol/lifecycle tests cover real lightweight processes, partial/invalid/oversized frames, cancellation, repeated close, forced shutdown and a stalled synthesis. An additional regression suppresses audio that finishes after Stop. The JSON protocol and selected model/voice remain unchanged. A real post-change worker returned valid WAV twice and exited: [validation](tts-response-validation.json). Whole-app memory and real playback cancellation still require qualification.

## Bounded worker framing and chat cancellation — 2026-12-19

| PCM-sized response | Original text readline | **Selected bounded reader** | Process peak RSS, original → selected | Traced peak, original → selected |
| --- | ---: | ---: | ---: | ---: |
| 1 second | 0.103 ms | **0.099 ms** | 19.98 → **19.73 MiB** | 0.271 → **0.329 MB** |
| 10 seconds | 0.561 ms | **0.529 ms** | 23.42 → **22.47 MiB** | 1.419 → **1.489 MB** |
| 60 seconds | 3.055 ms | **2.804 ms** | 42.19 → **36.47 MiB** | 7.838 → **8.217 MB** |

Three fresh processes per option/size, alternating first backend; five warm batches per process, actual local pipes/writer thread, identical synthetic base64 payloads. RSS includes fixture/interpreter and is measured before tracemalloc. The bounded reader was slightly faster in these medians and had lower measured process peaks, with somewhat higher traced allocation. Small timing differences are not universal speed guarantees. This is a Python framing change around C-backed JSON and OS I/O, not a Rust/C++ comparison or a model/browser/whole-app memory result. [Raw results](worker-ipc-results.json); reproduce with `python -m benchmarks.worker_ipc`.

| Stalled HTTP-body cancellation | Original reader control | **Selected socket-interruption guard** |
| --- | ---: | ---: |
| Median time from cancellation to return | 476.354 ms | **31.008 ms** |
| Process peak RSS including fixture server/client | 30.17 MiB | **30.31 MiB** |

Three fresh processes per mode, alternating order, actual loopback urllib HTTP. The old control waits for the fixture's 500 ms peer timeout; that is not the application's network timeout. All new-guard peers observed disconnect, and no cancellation watcher remained alive. The guard interrupts the body's socket read, preserves earlier streamed tokens and leaves model weights loaded for reuse. It does not establish native inference abort latency or memory savings. [Raw results](chat-transport-results.json); reproduce with `python -m benchmarks.chat_transport`.

The request's cancellation event now reaches native chat transport and both shared-runtime locks. Thread/process lock waiters can exit before starting a model; nested ownership and normal JSON responses remain intact. Nine tests cover socket cancellation, partial JSON, preserved first token, event forwarding, normal/error paths, pre-cancelled launches and both lock types. Header cancellation and model-readiness waits are covered by the follow-up below; actual inference abort, model switching/shutdown and the separate vision fallback remain unqualified. Full Python suite: 271 tests, one skip, no failures; four Node recording/review/voice harnesses pass. No running user app was restarted.

## Earlier British-speaker live-system-audio trial

Source: [owner-provided YouTube video](https://www.youtube.com/watch?v=WkFM5k7GzEY), described by the owner as a British speaker. A consented 20.053-second system-audio clip was captured without microphone audio; owner-reported playback position 18:57 was not seek-aligned. Title, captions and a reference transcript were unavailable. Three fresh processes per backend, rotating order, same clip; [raw results](youtube-british-asr.json).

| Backend | Median process wall | Process peak RSS | Largest child peak RSS |
| --- | ---: | ---: | ---: |
| **Apple SpeechTranscriber en-US, primary retained** | **509.39 ms** | **22.73 MiB** | **18.34 MiB** |
| Python Whisper base, English | 2,028.21 ms | 810.59 MiB | 14.31 MiB |
| C++ Whisper base bridge, English | 736.44 ms | 22.14 MiB | 243.27 MiB |

Apple en-GB transcription failed the exact-module installed-assets check despite en-GB appearing in installed locale lists; en-US was an explicit tested fallback. No asset downloads occurred. Component high-water marks must not be summed; Apple's OS speech services are excluded, so total physical-memory superiority is unproven. Word-sequence agreement was 0.9012 with Python and 0.9080 with C++; agreement is not accuracy. This supports Apple latency and continued checker evaluation, not an accuracy winner or qualification of the owner's voice.

## Module decisions

| Module / boundary | Options; chosen option in bold | Timing evidence | Memory evidence | Status / next check |
| --- | --- | --- | --- | --- |
| Apple primary transcription | **Swift + SpeechAnalyzer**, PyTorch Whisper | Existing Apple upload primary ready 301 ms; different-model comparison | Helper excludes OS model services | Selected by owner preference; English microphone/8 GB/Intel and OS-service physical-memory qualification pending. [Evidence](apple_speech-results.md) |
| Recording model retention | **Release after use**, lingering | Fresh helper 184.94 vs 184.36 ms | Total OS service footprint unverified | No useful latency gain; keep release policy. [Evidence](apple_speech-results.md) |
| Whisper base checker | **C++ confidence bridge default**; Python explicit comparison override; Rust boundary assessed below | Owner clip Python / C++: 2,136 / 1,047 ms | Largest measured process: 822 / 246 MiB | Owner selected C++; repeated outputs matched, integration uses no PyTorch; English real-microphone/Intel/whole-app qualification remains |
| Legacy Whisper small | **C++ small helper default**; explicit Python override | Owner two-request process5.460s native vs7.027s Python; confidence/Flask/CLI replay pass | Native helper655MiB plus23MiB supervisor vs Python1,795MiB process peak | Native confidence integration selected2026-12-20 after owner approval. Loads/releases weights per request; some Python warm short requests faster. Verified spoken-reference/8GB/Intel/whole-app qualification remains. [Evidence](#native-whisper-small-with-confidence--2026-12-20) |
| PCM/WAV encoding | **C + Python wave**, NumPy, Rust | 60-second WAV: 0.422 / 1.007 / 0.432 ms respectively | Isolated peak RSS: C 49.94 / NumPy 61.05 / Rust 49.80 MiB (medians) | C/Rust close; C selected for complete-WAV timing; byte-compatible tests passed |
| Kokoro startup / response / transport | **Python bounded framing + native MLX/Metal + C codecs** | Readiness 269 ms; first / warm request 1,312 / 252 ms; 60-second pipe read 2.80 vs 3.06 ms | Worker peak 465 MiB; pipe-reader process peak 36.47 vs 42.19 MiB on the large fixture | Startup, response and shutdown bounded/cancellable; traced pipe allocation increased slightly; no Rust/C++ orchestration or whole-app claim |
| Speech cleanup / sentence boundaries | **Python + native regex engine retained** | Synthetic 3,850-character batch: 0.155 / 0.056 ms | 26,412 / 10,932 traced bytes | Baselines only; no native port justified by these timings |
| Transcript comparison / wake filtering | **Python retained; comparison pending** | 0.002 ms per comparison / 0.0074 ms per 20 segments | 1,836 / 872 traced bytes | Baselines only; retain uncertainty/no-speech policy |
| Visible Whisper differences | **Bounded JavaScript word alignment** | Full script: one edit 0.038 ms, three edits 0.050 ms; 500 unrelated words 0.814 ms | Instrumented typed buffers 9 / 4,761 / 252,004 bytes respectively; excludes strings/DOM | Only changed words/explicit omissions displayed; full alternatives retained. Node warm microbenchmark, not browser footprint or C/Rust ranking. [Raw](transcription-diff-results.json) |
| Context filtering | **Python retained; comparison pending** | 0.0207 ms for 100 synthetic messages | 1,630 traced bytes | Baseline only; no alternative-language ranking |
| Setup/resource diagnostics | **Python + read-only OS counters** | Three fresh CLI processes: median 45.72 ms including launch | Median process peak 19.81 MiB | No workers/frameworks/models loaded; per-feature file readiness, not running-service or whole-memory qualification. [Raw](diagnostics-results.json) |
| Plain PDF text extraction | **pypdf**, PyMuPDF candidate | 30 simple pages: 14.12 vs 17.25 ms | Isolated peak RSS: 38.64 vs 60.02 MiB | Keep existing attachment/section reader; normalized text matched this fixture |
| Document chunks | **Python retained; comparison pending** | 1.167 ms to chunk 108,000 synthetic characters | 999,106 traced bytes | Baseline only; no native port selected |
| Full document index/search | **Python + os.scandir + SQLite FTS5**, original pathlib traversal | Query with refresh: 33.295 → 16.678 ms | 79.06 → 78.98 MiB process peak; scan traced bytes 695,891 → 488,023 | Same results; hidden/symlink/size/deletion/failure checks passed; no new native orchestration needed |
| Excel range reading | **openpyxl read-only streaming**, eager reader | 2,000 rows: 9.50 vs 14.71 ms | Isolated peak RSS: 42.86 vs 50.86 MiB | Keep existing streaming reader; values matched, inputs unchanged |
| Excel audit | **Streaming Python with bounded per-sheet SUM cache**, original repeated parsing | 2,000 numeric rows, 40 repeated ranges: 207.140 → 18.727 ms | Process peak 43.83 → 44.30 MiB; small bounded cache tradeoff | Identical full reports and unchanged files; Decimal/sheet/audit isolation tests passed |
| Gemma runtime boundary | **External llama-server**, Python bindings | Existing 4K run: server 1.76/1.73 s; binding 1.99/1.50 s with unequal cache reuse | Server lower measured RSS/footprint; unified memory incomplete | Existing server retained; not a controlled speed winner. [Evidence](bindings_vs_server-results.md) |
| Chat HTTP / shared-runtime and readiness waits | **Python + socket interruption and cancellable waits**, blocking waits | Body cancellation 31 ms; headers 25 ms; controls waited for fixture's 500 ms peer timeout | Headers 28.92 vs 30.27 MiB including fixture; not model memory | Disconnect and mock readiness cancellation confirmed; connect bounded to 1 s; native inference/model-switch abort unqualified |
| ARM inference build | **Homebrew llama.cpp**, local native build | Existing short Metal ranges overlap | No matched memory result | No reliable speed advantage from rebuild. [Evidence](arm_native_vs_homebrew-results.md) |
| KV cache representation | **Existing profile-specific F16 or Q8/Q8**, Q8/Q4 candidate | Existing 12B: 13.82 / 13.51 / 11.97 generation tokens/s | No whole-app comparison | Retain profile choices. [Evidence](kv_cache_quantization-results.md) |
| Installation builds | **Destination-Mac compilation**, transferred custom binaries | Build/setup only; not a runtime speed benchmark | No runtime compilation or compiler process for requests | Swift rebuilt/architecture verified locally; C and Rust candidates built locally; Intel execution untested |
| Remaining routes, storage, orchestration, browser and packaging | **Existing implementation retained; assessment pending** | Individual-module coverage pending | Not measured | Do not infer a winner from language; assess each boundary |

## Original base-checker comparison

Historical status at the first trial: the raw native CLI was unqualified and the default stayed Python. The confidence bridge and later owner-selected C++ default above supersede that initial decision; raw CLI output is still not a substitute for the bridge.

## Measured result

macOS 27.2.1, arm64, Python 3.15.3. Three fresh processes per backend per input, alternating backend order, sequential execution. Local hardware model/RAM were unavailable through sandboxed sysctl; this is not an 8 GB Mac qualification. OS caches may already be warm; no cold-cache or retained-model warm claim.

| Input / metric | Python + PyTorch | C/C++ whisper.cpp |
| --- | ---: | ---: |
| Public 11-second speech: median wall | 1,479.21 ms | 379.31 ms |
| Speech: median peak child RSS | 802.02 MiB | 245.42 MiB |
| Speech: normalized output | Same in all three runs | Same as Python in all three |
| Three-second digital silence: median wall | 1,388.23 ms | 331.00 ms |
| Silence: median peak child RSS | 800.91 MiB | 244.22 MiB |
| Silence: nonempty raw output | 0/3 | 3/3 |

The native speech run used about 69% less peak child RSS and completed about 3.9 times faster. This is a configuration/backend result, not a general C-versus-Python result. Python already delegates inference to compiled PyTorch kernels. RSS is a high-water process measurement, not steady memory, total app footprint or physical memory saved.

Multilingual base weights: existing cached `base.pt`, converted using upstream's unchanged converter and installed Whisper assets to default F16 native format. PyTorch executes FP32. Both use two CPU threads, English locale hint, greedy temperature-zero decoding without fallback or an initial prompt. Python disables previous-text conditioning; native uses zero previous-text context. Different numerical kernels and decoding implementations can still differ.

Sources: [pinned whisper.cpp](https://github.com/ggml-org/whisper.cpp/tree/c331e9ca30b539cb5104150cabd654b6d6cd011c), built CPU Release previously; no source changes or downloads. Public audio: its `samples/jfk.wav`. Confidence/filter equivalence, long recordings, real microphones, Dutch/Slovak, Metal and Intel remain untested.

## Code assessment and first refactor

The Python worker now exposes a small testable transcription function while keeping its subprocess interface and confidence policy. Added import/load/decode stage timings; Flask still does not import PyTorch. Median speech stages: imports 712.69 ms, load 265.01 ms, decode including audio loading 366.44 ms. Import/model setup is substantial for each short-lived check. A persistent worker could amortize it but would retain model memory, conflicting with the smaller-Mac goal.

The separate [cProfile diagnostic](checker-base-profile.txt) confirms substantial import work; its overhead makes it unsuitable as the latency baseline. Nested cumulative times must not be summed.

| Area | Decision |
| --- | --- |
| Whisper checker | Best measured native replacement candidate so far. Confidence and silence behaviour must be fixed/qualified first. |
| Python web/jobs/transcript comparison | Keep Python now; these trials provide no evidence that rewriting them improves user-visible performance. |
| Apple speech | Already a compiled Swift/OS boundary; no Python-to-Rust rewrite proposed. |
| Kokoro and chat inference | Already use MLX/ONNX/native servers. Profile their startup, transport and inference before choosing another language. |
| Rust | Initially unavailable; the owner subsequently installed Homebrew Rust 1.100.1. The repeated comparison below includes a Rust application boundary over the same C/C++ inference engine. |

The original native CLI JSON omits required confidence fields and emitted text for digital silence. That CLI remains unsuitable as a trusted checker. The later confidence bridge below now implements the planned adapter, explicit no-speech handling and failure/cleanup checks; it is now the selected default after the later real-recording trials, superseding the earlier opt-in stage.

## Reproduce

Run `.venv-app/bin/python -m benchmarks.checker_comparison --help`. Existing local binary, base weights and converted native weights are required. No installation, model download, microphone or playback occurs. Reports retain hashes/counts, not transcripts. Each measurement uses a fresh supervisor to avoid cumulative child-RSS contamination.

Raw results: [speech](checker-base-speech.json), [silence](checker-base-silence.json). Three-second silence was a mono, 16 kHz, PCM16 WAV containing zeros. Whole-app memory and real multilingual quality remain acceptance gates.

## Homebrew Rust follow-up

Homebrew Rust/Cargo 1.100.1 are now installed. The assessment-only Rust executable replaces itself with the identical pinned whisper.cpp CLI using Unix exec. It introduces no supervising Python process or second model. This evaluates a Rust boundary, **not Rust inference kernels** or a different Whisper implementation. It inherits the native CLI's confidence/silence limitations.

| Option | Median wall time | Median peak child RSS | Decision |
| --- | ---: | ---: | --- |
| Python/PyTorch reference checker | 1,522.30 ms | 801.95 MiB | Retained at this historical stage; later replaced by the selected C++ confidence bridge |
| Direct C/C++ whisper.cpp | 380.74 ms | 245.44 MiB | Faster/lower-memory candidate; confidence adapter still needed |
| Rust exec boundary + same C/C++ engine | 382.87 ms | 245.44 MiB | No demonstrated gain over direct native execution; do not adopt wrapper |

Three fresh-process runs per option, rotating first backend each round, same 11-second public audio and previous controls. All normalized speech outputs matched. The roughly 2 ms difference between native routes is not a robust language ranking. [Raw follow-up](checker-base-with-rust.json). Homebrew also reports CMake 4.5.1 and llama.cpp 1.2.0; this trial uses the previously pinned local whisper.cpp build, not a newly installed inference engine.

Installation policy: project-owned C/C++/Rust/Swift compilation happens on the destination Mac during installation, through `native_build.py` for new helpers; there is no request-time compiler invocation. If Rust wins and is selected for an installed module, add `rust` to the Homebrew package list and provide the Intel build path in the same change. A development-only Rust assessment does not require adding it to every installation.

## PCM/WAV module: Python/NumPy versus C versus Rust

Project-owned C and Rust implement the same float32 clamp, multiply by 32767 and truncate-to-int16 operation. Both are loaded through the same ctypes boundary; Python's wave module writes the WAV container. One million random samples plus clipping/nonfinite boundaries produced identical PCM bytes, and generated WAV bytes matched. Non-float32 and noncontiguous inputs retain the existing NumPy semantics without mutating input. Empty chunks retain empty output. This is native arithmetic, unlike the assessment-only Rust Whisper launcher above.

| Audio length at 24 kHz | Python/NumPy PCM / WAV | **C PCM / WAV** | Rust PCM / WAV |
| --- | ---: | ---: | ---: |
| 1 second | 14.335 / 17.344 µs | **4.581 / 7.443 µs** | 4.444 / 7.582 µs |
| 10 seconds | 134.152 / 148.369 µs | **33.138 / 47.093 µs** | 33.109 / 47.671 µs |
| 60 seconds | 782.004 / 1,007.324 µs | **194.054 / 421.511 µs** | 194.446 / 431.500 µs |

Seven repeated batches, warm libraries, allocation and FFI calls included. C/Rust differences are small and ranges overlap; C won complete-WAV medians in this run, rather than a universal language ranking. A prior pass was mixed. The native-versus-NumPy gap is substantially larger. Fixed backend order can bias small differences. This does not measure model synthesis or audible reply latency.

| Memory for a 60-second WAV | NumPy | **C** | Rust |
| --- | ---: | ---: | ---: |
| Median peak RSS, three fresh isolated processes | 61.05 MiB | **49.94 MiB** | 49.80 MiB |
| Median baseline process peak before encoding | 41.70 MiB | **41.59 MiB** | 41.45 MiB |
| Peak traced allocations, PCM conversion | 11,520,412 bytes | **2,880,504 bytes** | 2,880,456 bytes |
| Peak traced allocations, full WAV | 11,520,420 bytes | **8,640,615 bytes** | 8,640,615 bytes |

Native RSS values vary slightly; this does not establish a C/Rust memory winner. Traced allocations exclude native code mappings and allocator RSS. Isolated process peaks include Python/NumPy and synthetic input; they are not whole-app physical footprint. The strong result is reduced temporary allocation versus NumPy. Both installed libraries are about 17 KB on this build. No retained worker/model was added.

Decision: **C PCM conversion plus Python WAV container**, shared by MLX and ONNX speech paths through `voice/audio_pcm.py`. The helper never compiles at runtime; missing/incompatible native files produce an installation error. Both installers compile C locally, including pre-macOS-26 installs with voice. Rust was assessed with Homebrew 1.100.1 but is not a required installation dependency for this selected module. Apple compiler uses the local SDK and host CPU target. Intel execution still requires qualification; no Intel performance claim is made.

Reproduce: `python -m native_build --pcm-backend c`, optionally `--pcm-backend rust`, then `python -m benchmarks.pcm_comparison`. Cargo uses release, locked, offline builds, with no third-party crate dependencies. [Raw timing, allocation and process-memory samples](pcm-comparison.json). Conversion and WAV byte/ownership/failure tests passed locally; full multilingual synthesis and whole-app memory remain separate tests.

## Text, PDF and Excel follow-up

Run `python -m benchmarks.module_boundaries` for the [raw baselines/comparisons](module-boundaries.json). Each module uses a fresh process with five warm timing batches. Fixtures contain 30 simple single-column PDF pages and 2,000 transaction rows in a workbook. PDF normalized words matched; streaming and eager Excel values matched; input file hashes were unchanged. This does not qualify complex PDF layout, encrypted files, formulas/styles or multilingual text by itself. Retain the existing pypdf attachment/section reader and openpyxl streaming mode for these tasks. Existing PyMuPDF graphics/image/search uses remain unchanged.

Text helpers are baselines, not C/Rust comparisons: 3,850 characters for Markdown/sentence processing, 100 history messages, 20 wake segments and a short conflicting transcript pair. Chunking uses 108,000 synthetic characters. Low measured latency supports retaining current code while prioritising larger costs; it does not prove a port could never improve it. Traced bytes omit native allocations. Fresh-process RSS includes interpreter/imports and allocator retention and must not be summed across module rows as whole-app memory.

## Sweep coverage and remaining work

[Per-file inventory](module-inventory.json), generated by `python -m benchmarks.module_inventory`, currently lists 96 first-party source modules/tooling files. Twenty-nine have at least one measured boundary, not full module qualification. AST inventory does not execute modules or constitute runtime review. Pending rows remain explicit rather than receive invented winners.

| Source group | Files inventoried | Remaining assessment scope |
| --- | ---: | --- |
| Root Python modules/tooling | 28 | HTTP body/header cancellation and runtime/readiness waits assessed; remaining native inference/model-switch abort, attachments beyond simple PDF, chapter jobs/exports and orchestration |
| Voice, including Swift | 20 | Base checker and bounded Kokoro startup/response/codec boundaries measured; remaining playback and real English/smaller-Mac tests |
| Web Python/JavaScript | 36 | Full FTS/audit comparisons and recording regressions done; remaining tool/chat transport, jobs/storage, images and real UI/cancellation |
| Browser agent | 8 | Hosts parsing and DOM compaction measured; remaining browser startup/transport, DOM ad filtering, search and cancellation |
| Project-owned C/C++/Rust assessment code | 4 | C PCM and C++ checker selected/locally built; Rust launcher remains an assessment; Intel execution pending |

Whole-app idle/peak physical memory, pressure/swap, first audible reply and 8 GB/Intel qualification remain open. No live app or model service was restarted for this package. The full Python suite ran 217 tests with one skip and no failures after PCM integration; subsequent installation staging/failure checks also passed. Installer syntax passed; neither full installer was executed. Native artifacts compile locally and stay ignored; failed/wrong-architecture PCM rebuilds preserve the prior binary and clean staging files.

## Native checker confidence bridge follow-up

The host was subsequently verified outside the tool sandbox as **Apple M5, 24 GiB RAM**. The project-owned C++ helper now calls the same pinned whisper.cpp library directly, using two CPU threads, greedy decoding, no previous context, the locale hint and no Apple transcript prompt. It emits segment no-speech probabilities and mean text-token log probabilities; the Python adapter applies conservative checks and repetition filtering. The mean text-token score is not calibrated as equivalent to Python's full decoder score.

| Workload / metric | Python reference | **C++ confidence bridge, now selected** |
| --- | ---: | ---: |
| Public 11-second speech, median wall time | 1,603.77 ms | **474.93 ms** |
| Speech, median largest child peak RSS | 802.81 MiB | **244.91 MiB** |
| Speech output | Same normalized text, reliable 3/3 | **Same normalized text, reliable 3/3** |
| Three-second digital-zero input, median wall | 1,470.10 ms | **74.51 ms** |
| Digital-zero input, median largest child peak RSS | 801.17 MiB | **18.08 MiB** |
| Digital-zero result | Empty, uncertain 3/3 | **Empty, uncertain 3/3** |
| Quiet noise / 440 Hz tone, one trial each | Empty, uncertain | **Nonempty, uncertain** |

Three fresh processes per option for timed speech/zero input, rotating first backend. The bridge includes an adapter interpreter, FFmpeg and the native helper; RSS is the largest child high-water mark, not their concurrent sum or whole-app physical memory. The helper also reports its own peak. The digital-zero improvement includes an explicit zero-signal fast path before model loading; it must not be attributed to language alone or generalized to real room silence. Label-only `[BLANK_AUDIO]`/`[SILENCE]`/`[MUSIC]` output is rejected. Quiet-noise/tone probes show why uncertainty remains necessary; no speech-VAD qualification is claimed.

Raw [speech](checker-confidence-speech.json), [digital silence](checker-confidence-silence.json), [deterministic non-speech probes](checker-confidence-nonspeech.json). Reproduce with `benchmarks.checker_comparison`, including `--probe-nonspeech`. Confidence-schema, timeout, invalid PCM, missing binary, no silent Python fallback and temporary-file ownership tests pass. No request compiles code or downloads models.

Both full voice installers now prepare the pinned CPU library, convert cached base weights and build the selected C++ checker locally by default. ARM includes Homebrew CMake for full voice installation; `--with-native-whisper` remains a compatibility flag. The existing-source build/conversion path was executed successfully here; the fresh-clone branch and Intel execution were not exercised. Omitting `GEMMA_WHISPER_CHECK_BACKEND` selects `cpp`; explicit `python` is a comparison/rollback override. Native inference has no runtime dependency on the Python checkpoint. No missing-native failure silently starts Python. Real multilingual/Intel/smaller-Mac and verified spoken-reference tests remain deferred qualification work.

## Full document search and formula-heavy Excel

| Module / metric | Original implementation | **Chosen implementation** |
| --- | ---: | ---: |
| Library scan, 500 visible + 500 hidden files | pathlib traversal: 29.744 ms | **Python + os.scandir: 13.356 ms** |
| Unchanged index refresh | 32.110 ms | **16.064 ms** |
| Query including index refresh | 33.295 ms | **16.678 ms** |
| Initial index, noisy IO measurement | 184.027 ms | **143.765 ms** |
| Scanner traced allocation peak | 695,891 bytes | **488,023 bytes** |
| Full search process peak RSS | 79.06 MiB | **78.98 MiB** |
| Audit: 2,000 rows, 40 repeated SUM ranges | Reparse each range: 207.140 ms | **Bounded per-sheet totals cache: 18.727 ms** |
| Audit process peak RSS | 43.83 MiB | **44.30 MiB** |
| Audit traced allocation peak | 1,580,286 bytes | **1,614,539 bytes** |

Search now resolves the library root once, prunes hidden/symlink directories before descending, and uses native directory-entry metadata through Python's os.scandir. The private scanner's returned path mapping and SQLite FTS5/search API remain intact. Three fresh processes per backend in alternating order, five warm batches each. Result file sets matched. Security/regression tests cover hidden paths, linked files/directories, unsupported/empty/oversized files, Unicode names, deletion, incremental updates and scan failure preserving an existing index. Native Rust/C orchestration was not implemented for this comparison. Process RSS is effectively unchanged; the clearer memory benefit is scanner allocation, not total system footprint. Initial-index IO is noisy; an earlier single-pass result was rejected as a causal speed estimate.

The audit still performs Decimal arithmetic and reads stored formulas/cached values without recalculating or writing the workbook. It memoizes at most 128 scalar range totals per worksheet and per audit, avoiding repeated XML parsing for identical ranges. It does not retain a cell matrix or add a resident worker. The small memory increase is an explicit tradeoff for roughly 11x lower latency on this repeated-range workload, not a memory reduction or a general guarantee for unique ranges.

The original auditor is reproduced from local revision `7bfdd8a99cafb5c80d32bb4350d4942440f12234`, with a checked source fingerprint. Three fresh processes per backend, five warm batches. Full report digests matched, including the deliberately wrong cached total, and input hashes stayed unchanged. Additional tests cover repeated reads, separate worksheets, Decimal 0.1+0.2, and a later audit seeing changed data. No arithmetic implementation in Rust/C was compared or selected here.

Reproduce: `python -m benchmarks.document_search_comparison` and `python -m benchmarks.workbook_audit_comparison`. Raw [search](document-search-comparison.json) and [audit](workbook-audit-comparison.json). RSS includes interpreter/imports and is sampled before tracemalloc; traced values exclude native allocation. These are isolated synthetic tests, not whole-app physical-footprint or arbitrary customer-workbook qualification.

## Chat headers and model-readiness cancellation — 2026-12-19

| Boundary / metric | Original blocking opener | **Selected Python/OS socket guard** |
| --- | ---: | ---: |
| Cancellation before response headers, median | 477.493 ms | **25.423 ms** |
| Process peak RSS including fixture | 30.27 MiB | **28.92 MiB** |
| Loopback peer observed disconnect | 0/3 | **3/3** |

Three fresh processes per mode, alternating order. The control waits for the fixture's 500 ms peer timeout, not the application's timeout. RSS includes fixture/client/threads, excludes models and is not a whole-app memory saving. No C++/Rust opener was compared. [Raw measurements](chat-header-results.json); reproduce with `python -m benchmarks.chat_transport --phase headers`.

Private plain-HTTP chat and health requests now support cancellation while awaiting headers and bodies. Loopback TCP connect has a one-second timeout, restored to the request timeout after connection; a genuinely stalled TCP connect was not reproduced. HTTP errors retain their status and up to 500 characters of detail through a bounded 2,000-byte read; responses and watcher threads close. The default non-cancellable caller interface remains available.

Model-readiness health probes and half-second polling pauses receive the same cancellation event. Unit tests cover an existing warming server and a newly launched mock server, leaving it available for reuse. Cancelling the readiness wait does not stop native model loading. Model switching/shutdown, actual inference abort, the separate vision fallback and whole-app memory remain unqualified. No live model or user app was started or restarted for this package.

## Browser hosts snapshot parsing — 2026-12-19

| Metric | Original eager Python parser | **Selected streaming Python parser** |
| --- | ---: | ---: |
| Median local snapshot load | 34.873 ms | **31.139 ms** |
| Process peak RSS | 54.38 MiB | **42.67 MiB** |
| Peak traced allocation | 17,640,434 bytes | **11,216,843 bytes** |
| Parsed domains | 80,618 | **80,618, identical digest** |

The parser now reads one physical line at a time and lowercases each alias once, avoiding the full decoded file and line list. Unicode line separators, multiple aliases, case, comments, invalid UTF-8 replacement, localhost exclusion and subdomain matching retain their prior behaviour. Refresh policy and fallback to an existing offline snapshot remain unchanged; no cache or persistent worker is added.

Three fresh processes per option, alternating order, five parses each, on the unchanged local 2,460,385-byte snapshot. SHA-256 and full sorted-domain digests are recorded in [raw results](browser-domain-results.json). RSS includes Python and benchmark imports, measured before a separate tracemalloc run; allocator retention contributes to the peak. These are parser-process measurements, not Chrome/whole-app physical memory. C++/Rust alternatives were not implemented or ranked. The streaming parser is selected; an alternative-language comparison remains unperformed, so no language winner is claimed. Reproduce: `python -m benchmarks.browser_domains` (no network, browser or model). Thirty-eight parser/internet tests pass.

## Browser DOM compaction — 2026-12-19

| Metric, synthetic 10,000-link page | Original map/filter/slice | **Selected bounded JavaScript loop in Chrome** |
| --- | ---: | ---: |
| Median compaction | 11.0 ms | **3.4 ms** |
| Median sampled transient JS heap increase | 1,725,295 bytes | **187,540 bytes** |
| Retained links and text | Reference output | **Identical output digest** |

Stop collecting link objects after eight valid links instead of creating objects for every anchor and then filtering/slicing. Chrome still creates a matching NodeList and handles DOM/layout internally; this is not constant-memory page processing. JavaScript already runs in V8 alongside native browser DOM code. A separate C++/Rust DOM implementation was not built or ranked; the selected change preserves the current browser boundary.

Six isolated Chrome159 launches, alternating mode, one warmup plus five measured runs per fixture/launch. The 20-link case measured 0.1→0.0ms at coarse timer resolution: no meaningful speed ratio claimed. Its sampled heap increase was12,037→10,000 bytes. GC runs before timing; the heap delta is sampled immediately after compaction and before extracting the output. It excludes DOM/native/GPU/process memory and can be affected by automatic GC. No total browser-memory claim is made. Small-page no-op, main/article/body selection, invalid/empty links and aria-label cases passed; all compacted text/link digests matched. No network page, model or microphone was used.

Reproduce: `.venv-stagehand315/bin/python -m benchmarks.browser_compaction`. [Raw samples and checked reference source hash](browser-compaction-results.json). Timing excludes Chrome startup, browser transport and fixture reset/layout flush; those remain separate assessment boundaries.

## Background job-status polling — 2026-12-19

| Workload / metric | Original registry copy | **Selected Python expiry scan** |
| --- | ---: | ---: |
| 500 retained jobs, median poll | 0.030515 ms | **0.009340 ms** |
| 500 jobs, traced temporary peak | 4,128 bytes | **184 bytes** |
| 500 jobs, process peak RSS | 27.36 MiB | **27.50 MiB** |
| 10,000 retained jobs, median poll | 0.784379 ms | **0.185071 ms** |
| 10,000 jobs, traced temporary peak | 592,198 bytes | **184 bytes** |
| 10,000 jobs, process peak RSS | 30.45 MiB | **29.83 MiB** |

Expiry reads the clock once and collects only expired identifiers before deletion. It avoids copying every registry entry; the registry itself remains retained and scans are still linear. No new expiry cache, worker or storage format is introduced. Existing durable MP3/update jobs, running jobs, status copies, and temporary completion/error deadlines are preserved. The 184-byte case contains no expired IDs; allocation grows with the number actually expiring.

Three fresh processes per option/size, alternating order, five batches of100 polls. Synthetic registry with500/10,000 durable jobs plus a future temporary result. RSS includes fixture/Python imports and is measured before a separate traced poll; small RSS differences are not evidence of lower whole-app memory. Thirteen focused expiry/checker tests pass, including multiple/exact deadlines and error completion. No C++/Rust alternative tested; the Python expiry change is selected, with alternative-language comparison unperformed. Reproduce: `python -m benchmarks.job_polling`; [raw results](job-polling-results.json). No real app jobs, exports or model state were touched.

## Bounded plain-text attachment retention — 2026-12-19

| Workload / metric | Original whole-file decode | **Selected Python streaming retention / native UTF-8 decoder** |
| --- | ---: | ---: |
| 13,631,493-byte text, median read | 4.471 ms | **3.505 ms** |
| Large input, process peak RSS | 157.39 MiB | **67.56 MiB** |
| Large input, traced peak | 54,659,176 bytes | **631,772 bytes** |
| 53,253-byte control, median read | 0.055 ms | **0.064 ms** |
| Small control, process peak RSS | 67.56 MiB | **67.52 MiB** |

For bounded text attachments larger than64KiB, retain at most the selected48,000-character prefix while continuing to decode/validate all UTF-8 input in64KiB chunks. Track the full stripped length so leading/trailing whitespace, spaces at the cutoff, Unicode and truncation markers match the old output exactly. Invalid UTF-8 beyond the retained prefix still raises. Small files keep the whole-file path; explicit unlimited/negative-limit behaviour is preserved. No file/model/context/character limit changes.

Three fresh processes per option/fixture, alternating order, five reads each. Both complete outputs match by hash; fixture hashes remain unchanged. RSS includes document-library imports and allocator retention, sampled before separate traced reads; this is not whole-app physical memory. The small control shows no speed benefit and a9µs difference in medians. No C++/Rust implementation was compared. Three regression methods cover48 fixture/limit combinations, late invalid UTF-8 and empty/whitespace input. Full suite283tests, one skip, no failures. Reproduce: `python -m benchmarks.text_attachments`; [raw results](text-attachment-results.json). No user files/model touched. PDF/DOCX extraction and storage/export remain separate boundaries.

## Chapter Markdown assembly and writing — 2026-12-19

| Workload / metric | Original joined chapter string | **Selected section-by-section Python/native file writes** |
| --- | ---: | ---: |
| 1,000 sections, median export | 13.151 ms | **11.796 ms** |
| Large chapter, process peak RSS | 258.98 MiB | **96.39 MiB** |
| Large chapter, traced peak | 102,392,446 bytes | **17,267,429 bytes** |
| 10 sections, median export | 0.513 ms | **0.598 ms** |
| Small chapter, traced peak | 1,160,302 bytes | **342,803 bytes** |

Write the header and existing section strings to the temporary file without building additional whole-chapter strings. Atomic replacement, headings, page ranges, newlines and progress messages are retained. The section list still retains the chapter text; this does not establish a fixed-memory PDF pipeline. The small case is0.085ms slower: selected for reduced temporary memory and improved large-chapter timing, not a universal speed win. No C++/Rust writer was compared; Python calls native buffered file/encoding routines.

Three fresh processes per option/size, alternating order, five exports each, including file replacement. One synthetic chapter with already-extracted17K-character sections; PDF parsing/review/model and user files excluded. Complete Markdown byte hashes match; normal exports leave no temporary file. Exact Unicode/page/newline regression and failed-write preservation pass. RSS includes imports, generated section strings and allocator retention, measured before separate traced exports; it is not whole-app physical memory. Reproduce: `python -m benchmarks.chapter_export`; [raw samples and original-source fingerprint](chapter-export-results.json).

## Validated upload copying — 2026-12-19

| Metric | Original16KiB buffer | 64KiB trial | **Selected256KiB buffer** |
| --- | ---: | ---: | ---: |
| 24MiB disk-stream save, median | 4.4447 ms | 4.7199 ms | **3.3524 ms** |
| Large save, traced peak | 166,611 bytes | 264,915 bytes | **658,131 bytes** |
| Large save, process peak RSS | 75.47 MiB | 75.19 MiB | **75.48 MiB** |
| 32KiB BytesIO save, median | 0.1816 ms | 0.1455 ms | **0.1600 ms** |
| Small save, traced peak | 166,299 bytes | 133,777 bytes | **133,777 bytes** |

Retain Werkzeug/Python validation and copying, increasing the per-copy buffer to256KiB. The large fixture is faster at a measured cost of491,520 more temporary bytes per save; process RSS is effectively unchanged. This is a bounded transient tradeoff, not a memory reduction or universal speed winner. The64KiB option wins the small fixture but loses the large one; no adaptive policy added based on unreliable upload metadata. Existing filename/type/image/size checks and storage API stay intact. No C++/Rust alternative tested.

Three fresh processes per option/size, rotating buffer order, five saves each. Cached synthetic32KiB in-memory and24MiB disk sources; full stored/input hashes match. RSS includes imports/fixture/allocator before separate traced saves, excludes multipart parsing and whole-app memory. Thirteen upload/library/image tests pass, including short reads, source ownership, byte fidelity and empty/oversize cleanup. Reproduce: `python -m benchmarks.upload_storage`; [raw results](upload-storage-results.json). No real app uploads or user files touched.

## Task JSON persistence — 2026-12-19

| Metric, 500 retained tasks | **Retained current JSON-string writer** | Incremental JSON-to-file trial |
| --- | ---: | ---: |
| Median read | **0.4078 ms** | 0.3937 ms (same reader) |
| Median atomic write | **0.5364 ms** | 1.7592 ms |
| Median full task update | **3.9003 ms** | 8.4225 ms |
| Update traced peak allocation | **1,386,555 bytes** | 845,995 bytes |
| Process peak RSS | **31.17 MiB** | 30.77 MiB |

Decision: retain current persistence. Incremental output reduces temporary allocation by540,560bytes but makes this500-task update more than twice as slow. Both writers produce identical Unicode JSON bytes and retain atomic replacement. No new cache, format, database or production code change; the500-task retention cap and lock remain. C++/Rust serializers were not available in the app environment and were not built or ranked. This does not establish a language winner.

Three fresh processes per writer, alternating order, five batches/five actions each; isolated synthetic tasks and a fixed clock for hashes. Cached file I/O, no fsync durability claim. RSS measured before a separate traced update; includes fixture/imports/allocator, not whole-app physical memory. Read-only timing differences are noise, not a reader change. Ten existing task-store tests pass. App tasks, schedules and models untouched. Reproduce: `python -m benchmarks.task_persistence`; [raw results](task-persistence-results.json).

## LiteRT versus installed-model equivalents — 2026-12-19

Owner requested current models first, then E2B and12B/26B LiteRT equivalents, with memory and speed equally important. Installed12B/26B GGUF files fail LiteRT NPU/GPU loading as unsupported format; this is not an inference benchmark. Downloaded separate pinned, SHA-verified LiteRT artifacts and matching E2B GGUF into ignored test storage. All inference ran sequentially on Apple M5,24GiB,macOS27.2.1, with the production medium profile unchanged. [Provenance](litert-provenance.json), [current-file probes](litert-compatibility-results.json), [all summaries/guard outcomes](litert-summary.json).

| Runtime/configuration | Load s | Generation s | Decode tok/s | Document s | Charged process footprint GiB | Process RSS GiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Retained E2B llama.cpp, no MTP** | **1.060** | **2.079** | **61.82** | **0.946** | **0.266** | **3.196** |
| E2B LiteRT ANE, no MTP | 3.406 | 2.532 | 52.35 | 0.939 | 1.014 | 3.634 |
| E2B LiteRT ANE, MTP | 5.132 | 1.956 | 68.53 | 0.522 | 0.944 | 3.633 |
| 12B llama.cpp, no MTP | 2.271 | 10.543 | 12.52 | 8.587 | 2.036 | 9.823 |
| **Retained12B llama.cpp, MTP** | **1.454** | **8.480** | **15.77** | **7.268** | **2.144** | **10.477** |
| 12B LiteRT Metal, no MTP | 5.293 | 6.831 | 18.93 | 5.400 | 6.501 | 0.781 |
| 12B LiteRT Metal, MTP | 1.840 | 3.372 | 39.19 | 4.106 | 6.523 | 0.736 |

Table timings are medians of three warm repetitions per task in one loaded process, after an initial repetition, with no prompt-cache reuse. Five fixed English cases,160-token output budget, thinking off,greedy sampling; E2B8K and larger16K configured context. Longest prompt is1,505 tokens: near-capacity context is not qualified. Generation is about100 words; output lengths differ, so wall time and native token rate are both shown. Initial ANE specialization took142.33s, separate from cached loads. Native startup includes its warmup; LiteRT first-conversation setup can be additional. Final E2B files include setup/end-to-end timing and ran after downloads; preliminary files overlapped download activity and are retained as evidence, not used in the table.

Memory is sampled50ms via macOS proc_pid_rusage; charged footprint and RSS are distinct, overlapping accounting views, not values to add. Mapped clean weights and GPU allocations are accounted differently: tiny LiteRT12B RSS does not mean sub-1GiB inference. ANE/compiler services are excluded from process figures; its compiler service was observed at about2GiB RSS during cold startup. Whole-host available/used/swap counters are recorded separately and include other apps/cache. Energy and isolated whole-app/8GB memory are unmeasured; no total-memory saving is established from this table.

Separate short12B/MTP memory passes completed without new swap. Host available memory started at9.64GiB for native and14.35GiB for LiteRT, reaching minima6.01GiB and2.95GiB respectively. Different starting cache/desktop states prevent exact allocation attribution, but LiteRT left less headroom despite a higher starting value; measured charged footprint was2.09 versus6.52GiB. This supports treating its speed gain as a memory tradeoff, not a memory reduction. Raw host/footprint counters: [native](litert-12b-native-memory.json), [LiteRT](litert-12b-gpu-memory.json). Keep the present runtime selected while testing integration/quality and memory on controlled hardware.

All completed text trials preserve the amount, deletion instruction and reference facts. Both stacks add Markdown fences to JSON-only cases, failing strict JSON formatting; no external tools were executed. LiteRT cancellation/recovery passed in completed trials. Quantizations differ (QAT artifacts versus current GGUF Q4/Q5), so this is a practical stack comparison, not identical-weight kernel isolation or broad quality equivalence. Retain defaults;12B Metal/MTP is a promising integration candidate, E2B ANE/MTP a document/battery candidate requiring memory/energy qualification.

26B16K trials were stopped by the supervisor on >256MiB new host swap: LiteRT default KV, current llama.cpp/MTP, and LiteRT INT8 KV all triggered it before a completed answer. Actual observed increases were about0.50/0.26/0.50GiB at detection. No26B speed/accuracy winner; this is a capacity failure under this desktop load, not a universal24GiB limit. Initial missing-cache, engine-level drafter and unsupported26B-audio configuration errors are preserved. Compare26B on a controlled32GB+ target before adoption. Benchmark code and raw JSON stay reproducible in `benchmarks/litert_*.py`; vendor caches/models remain ignored, no installers or production dependencies changed.

Cleanup2026-12-19: owner requested removal of unused downloads/Python while explicitly retaining code for small/Intel/other laptops. Removed only the extra test models/cache, disposable `.venv-litert`, obsolete `.venv-mlx`/`.venv-stagehand` and original `venv`, about32.0GiB allocated. Active app, FLUX, speech/browser environments and installed production models remain. Python3.12 still powers FLUX;3.15 powers app/speech/browser, so neither base interpreter was removed. All benchmark/prototype/installer/fallback code and recorded evidence are retained. The standard-library summary script now preserves archived guard evidence when its disposable source directory is absent; regenerated results are byte-identical after cleanup.

For another-laptop reruns, recreate an isolated benchmark environment and restore only the needed artifacts using [recorded package versions, repositories, revisions and SHA-256 values](litert-provenance.json). Put test weights in `.native-runtime/litert-test`; keep them outside the app's selected profile. The recorded ANE experiment needs Apple silicon/macOS27+; this is not an Intel ANE compatibility claim. Existing small/Intel installers and CPU fallback code remain the supported starting points there. For the recorded Apple experiment, use Python3.12+ with `litert-lm-nightly==0.21.0.dev20261217`, `ai-edge-litert-sdk-apple-coreai-nightly==2.6.0.dev20261218` and `psutil==7.2.2`; full transitive pins are in provenance. No downloads or installations happen automatically during summary replay.

## Intelligent UI document comparison — 2026-12-19

Built an isolated [Original/Revised/Diff prototype](intelligent_review.html), with a [preview](intelligent-review-preview.png), after the Google experiment. Application-owned controls render bounded versioned text data; no generated JS/HTML execution, dependencies or live-chat changes. Diff highlights one contiguous changed passage at word boundaries; it is not a minimal multiple-span diff. Exact original/revised reconstruction is checked.

| Model / answer format | Warm response s | Output tokens |
| --- | ---: | ---: |
| E2B, full plain comparison | 0.817 | 48 |
| E2B, self-contained card JSON | 1.382 | 84 |
| E2B, summary-only text with app-owned drafts | 0.270 | 14 |
| E2B, compact card JSON with app-owned drafts | 0.770 | 45 |
| 12B/MTP, full plain comparison | 2.898 | 57 |
| 12B/MTP, self-contained card JSON | 4.196 | 96 |
| 12B/MTP, summary-only text with app-owned drafts | 1.741 | 24 |
| 12B/MTP, compact card JSON with app-owned drafts | 2.599 | 49 |

32 real model outputs, same synthetic draft pair, four repetitions per format; table excludes first repetition and reports three warm medians. Current llama.cpp E2B8K and12B/MTP16K;160-token ceiling, thinking off,greedy, no prompt-cache reuse. All16 structured answers pass strict JSON/schema checks. Self-contained outputs copy both drafts exactly; compact variants bind originals/title in the app rather than ask the model to repeat them. Summaries differ in length/detail, so these are practical response measurements, not isolated syntax overhead. Plain text begins appearing at its recorded TTFT; cards need a complete validated block, so do not equate first JSON token with a usable card. [Full E2B](intelligent-review-e2b-model.json), [full12B](intelligent-review-12b-model.json), [compact E2B](intelligent-review-e2b-compact-model.json), [compact12B](intelligent-review-12b-compact-model.json).

Real Chrome checks pass for source fidelity, diff reconstruction/word boundaries, stable button identity/focus, selection during updates, text fallback, partial/stale/oversize/schema rejection, Stop precedence, literal markup, reload selection and actual arrow/end keys. All16 generated specs render correctly. Stored selections are bounded to100, with document text excluded from that storage. Manual screen-reader and complete live-app streaming/history integration remain untested.

At100 short messages, rendering plus layout median1.4ms plain versus3.8ms card; retained JS heap3,380 versus67,600bytes, elements100 versus1,300. One-card timing is near timer resolution. Three blocks per mode, five measured renders after warmup, alternating order in one Chrome instance; forced GC. Heap excludes native DOM/GPU/process memory, not a whole-app/8GB measurement. Inference memory counters cover paired formats within a profile, not separate per-format allocation. [Browser evidence](intelligent-review-browser.json).

Decision: retain ordinary chat rendering. This prototype supports an optional document-review component using application-owned sources and compact model summaries; it offers useful interaction at an explicit token/time/DOM cost. Avoid repeating source text or building a general JSX runtime. Near-term integration should preserve existing text streaming and tool contracts, then measure full-app history/voice/8GB memory before enabling it broadly. Reproduce with `benchmarks.intelligent_review_browser` in the existing Stagehand environment and `benchmarks.intelligent_review_models --profile e2b|12b [--compact]` in the isolated benchmark environment. Production is unchanged.

## Kokoro playback through Swift — 2026-12-19

Decision: **retain Kokoro synthesis and browser WebAudio playback**, confirmed by owner. An extra Swift AVAudioEngine player does not remove Kokoro or Chrome, and did not demonstrate a useful speed/memory tradeoff. Apple voices are parked because the owner prefers Kokoro. No production playback change was made.

| Warm median, same49.425s Bella WAV | **Retained browser** | Swift local file | Swift base64 pipe |
| --- | ---: | ---: | ---: |
| Transfer/preparation/scheduling | **21.6 ms** | 6.2 ms | 34.3 ms |
| Client-observed render progress | **42.2 ms** | 38.6 ms | 66.7 ms |
| Extra Swift charged footprint | **None** | 27.7 MiB | 31.0 MiB |
| Test-tree charged footprint | **374.3 MiB** | 391.6 MiB | 387.6 MiB |
| Test-tree RSS | **1,133.8 MiB** | 1,155.2 MiB | 1,161.6 MiB |

Three fresh helpers, rotating mode order, four iterations per mode; nine warm samples per mode after excluding iteration0. Apple M5/24GiB/macOS27.2.1, Swift6.4.2, saved af_bella speed1.2; synthesis/model costs unchanged and excluded. Test tree includes retained Chrome UI and Python benchmark driver; browser rows exclude the idle Swift helper. RSS can double-count shared pages. OS audio services and complete production-app memory are unmeasured; these snapshots do not establish isolated total-memory deltas. Render clocks differ and are not acoustic latency measurements. Browser playback resamples to its default context rate; Swift consumes24kHz then mixes to the device.

Native file/base64 decoding matches the WAV's float32 oracle exactly. Chrome's24kHz decode uses asymmetric float32 scaling:504,424 samples differ, maximum0.0000171661 (less than one PCM16 step), all match the independently checked conversion rule. Both queues and Stop checks pass, including late browser decode suppression, stale native generations, duplicate/invalid input rejection, old callbacks and engine release. Two brief reduced-volume device excerpts were requested; no listening-quality score is claimed.

An initial helper repeatedly scanned accumulating pipe input, producing555.9ms base64 roundtrips; scanning only when a newline arrives reduced the corrected median to34.3ms. Per-request autorelease pools also bound temporary Objective-C lifetimes. [Initial results](swift-audio-initial-results.json) retain the first completed run; [final results](swift-audio-results.json) contain corrected transport timing. First development output-device setup took about2.5s; subsequent cold engines89–98ms, helper readiness7–184ms. No guaranteed cold-start bound or8GB/Intel qualification. Existing287 Python tests (one skip), five Node voice/recording scripts, native build and installer syntax/help passed before cleanup. Prototype source is archived in Git commit2725b9e; cleanup removed its working files/build hooks/binary/receipt and retained these findings. To reproduce on another laptop, restore the experiment from that commit, build with `python native_build.py --audio-player`, then run `python -m benchmarks.swift_audio` in a compatible Stagehand environment. Existing Intel/small-laptop support and production Apple transcription helper are retained.

## English names, negation and amounts — 2026-12-19

**Retain Apple en-US primary and C++ whisper.cpp base checking.** Six paired synthetic scenarios reverse Nora/Laura Bennett, cancel/keep instructions and13/30-euro plus15/50-percent amounts. Existing Kokoro Bella/speed1.2 generated one3.725–4.650s WAV per case, no playback. Three fresh recognition processes per engine/case, rotating order:36 runs. [Fixture text and selected-token definitions](checker-scenarios.json), [raw results, synthetic transcripts, hashes and provenance](checker-scenarios-results.json).

| Metric | **Apple primary** | **C++ base checker** |
| --- | ---: | ---: |
| Selected name/negation/amount token sequences preserved | **18/18** | **18/18** |
| Exact synthesis text after finite format normalization | **15/18** | **12/18** |
| Median full process/request wall | **205.76 ms** | **427.34 ms** |
| Median parent process peak RSS | **22.74 MiB** | **22.33 MiB** |
| Median largest child peak RSS | **17.77 MiB** | **243.81 MiB** |

Every engine/case transcript repeated identically. Apple matches the names, negation and first amount case; C++ substitutes Pay→Hey in both amount cases, Apple in the30-euro case. These are differences from the synthesis text, not independently adjudicated recognition errors: TTS pronunciation has not been heard/verified. All tested numeric values and their order remain intact. Existing checker returns agree for12 pairs and wording/clarification for6 amount pairs, partly due currency formatting. Both engines can share a wrong verb; agreement alone does not establish correctness. No unflagged shared error in the selected token sequences occurred, which is much narrower than absence of semantic errors.

The scorer equates only the four fixture number words/digits, euro/percent display and don't/do not; literal distances remain. Selected-token checks omit other words and cannot establish general semantic accuracy. Four scoring regressions distinguish swapped names, negation reversal/drop, changed amounts and shared recognizer mistakes. No reference prompts, contextual recognizer hints or production normalization changes.

M5/24GiB/macOS27.2.1, installed native builds and model hashes recorded. OS/compiler caches may be warm; short fixtures are not directly comparable with earlier long-clip timing. Component high-water RSS is not concurrent sum or whole-app physical memory; Apple speech-service/GPU memory and energy excluded. One synthesis worker exited before recognition;466.23MiB child peak,1.42s readiness, first synthesis/file validation6.70s and later178–221ms. Six private local WAVs/manifest retained for replay. Reproduce with `python -m benchmarks.checker_scenarios`; existing fixtures use `--reuse-audio` after archiving the prior result. Human spoken-reference, real microphone,8GB/Intel and whole-app overlap acceptance remain pending. No new model, dependency or runtime/default change.

## Legacy Whisper-small assessment — 2026-12-19

Decision: **retain Python small for the legacy browser fallback and CLI**, with C++ migration deferred, not rejected for performance. Modern Apple-primary/base-checker paths remain unchanged.24 fresh workers, three per backend/input, two requests each; matched four CPU threads, greedy temperature0, auto language, wake vocabulary only, no previous context. Saved owner36.54s, Bella49.425s, seeded3s noise/silence. Native F16 weights versus Python FP32, same cached small family; source/binary/model/input hashes in [raw results](legacy-small-results.json).

| Median cold process including two requests | **Retained Python** | Native whisper.cpp CLI |
| --- | ---: | ---: |
| Owner recording | **6,890.83 ms** | 5,272.94 ms |
| Full Kokoro passage | **8,465.61 ms** | 6,253.77 ms |
| Silence | **3,288.58 ms** | 2,541.16 ms |
| Noise | **7,990.00 ms** | 5,150.67 ms |
| Speech parent / largest child peak RSS | **1,772–1,786 /15 MiB** | 22 /655–660 MiB |
| Owner95-word script distance, each repeat | **3** | 5 |
| Kokoro142-word script distance, each repeat | **1** | 1 |

Native is faster across this complete two-request boundary and uses much less component RSS. This supersedes the earlier incomparable aggregate timing, not a pure-language or warm-request speed claim. Both reuse a loaded model for two calls; native normalization is included once, Python invokes its WAV decoder per request, and native JSON serialization is included. Native individual warm timing is unavailable. Python first/warm request times and native aggregate logs remain in the artifact. High-water component RSS is not concurrent sum, residency or whole-app physical memory; OS caches may be warm.

All within-process repeats match. Raw silence can hallucinate in both engines; Python confidence filtering rejects silence/noise. CLI JSON lacks no_speech_prob/avg_logprob/compression_ratio: applying the current fail-closed wake filter therefore rejects genuine speech too. The existing base confidence bridge intentionally refuses small weights. A small-specific confidence adapter and matched wake/non-speech qualification are required before migration; neither browser nor CLI may silently use unfiltered native output. Owner script differences are provisional because of possible stutters; synthetic pronunciation remains unverified.

Separate [functional integration evidence](legacy-small-integration.json) exercises two real Python-small Flask uploads (cold then warm) and CLI capture replay with the same model; only InputStream/model duplication are substituted, no microphone. Existing wake-filter/route/CLI regressions cover missing confidence, noise and file cleanup. Reproduce with `python -m benchmarks.legacy_small` and `python -m benchmarks.legacy_small_integration`; existing local assets only, archive prior result before rerunning. No production/install/default change. Matched assessment complete; native integration and8GB/Intel/human acceptance stay explicitly deferred.


## DOCX and image extraction — 2026-12-19

**Select size-aware DOCX parsing; retain current MuPDF image rendering.** Existing ElementTree full parsing remains for XML members at most256KiB. Larger document.xml streams through the existing C-backed XML parser, retaining the requested prefix while still validating the complete XML. Paragraph/table/run/Unicode ordering and nested-paragraph duplication match the original preorder; truncation and empty/malformed errors remain. No extra dependency or native build.

| DOCX metric | Original full tree | **Selected small/full, large/stream dispatcher** |
| --- | ---: | ---: |
| Small20-paragraph median | 0.132 ms | **0.162 ms** |
| Large12,000-paragraph median | 59.364 ms | **107.302 ms** |
| Large process peak RSS | 135.94 MiB | **67.83 MiB** |
| Large traced peak | 43,166,084 bytes | **535,653 bytes** |

Large-file selection trades about48ms for68MiB less process peak and much less retained Python allocation; this is a memory-driven choice for constrained Macs, not a latency win. Small files keep the fast original path; tiny timing differences include dispatcher/run noise. Streaming still assembles individual paragraphs and nested pending text, so this is not a universal constant-memory guarantee. Limits use uncompressed XML size, not zipped file size.

Three fresh processes per option/fixture, five timing calls before separate tracemalloc. [Initial full/stream/image results](document-images-results.json) and [six final dispatcher trials](document-images-selected.json). Every final DOCX output hash matches the original. Three regression methods cover exact nested/table/Unicode text, whitespace/zero/negative/unbounded limits, input preservation, empty input, actual large-file dispatch and invalid XML after a retained prefix. Process RSS includes imports/native allocations, excludes fixture generation/whole-app memory; tracemalloc excludes native allocations. Warm filesystem, synthetic fixtures only. Reproduce with `python -m benchmarks.document_images` (now also includes dispatcher).

| Image fixture | **Retained page renderer ms / peak RSS MiB** | Direct Pixmap ms / peak RSS MiB | Pixel/dimension equivalent? |
| --- | ---: | ---: | --- |
| 512×384 opaque | **2.842 /70.48** | 2.132 /69.23 | Yes, PNG encoding differs |
| 3,200×2,100 opaque | **42.886 /122.08** | 41.604 /140.42 | Yes |
| Transparency | **3.231 /71.08** | 2.684 /69.31 | No |
| 144-DPI image | **1.997 /69.31** | 2.101 /69.28 | No |

The shortcut fails transparency/high-DPI fidelity and raises large-image RSS; it is retained only as benchmark code. No image-path production change, model calls, user-file edits, or new downloads. No C++/Rust alternative was built: this compares Python strategies around existing native XML/MuPDF kernels, not languages.8GB/Intel/whole-app qualification remains separate.


## Browser transport, search and filtering — 2026-12-19

**Select bounded static-text retention and correct provider-domain filtering; retain the current Chrome lifecycle/ad filter.** Static fallback still reads at most2MB with25s HTTP timeout and sends the identical18,000-character evidence prefix/source URL/untrusted-evidence prompt. The parser now retains only the prefix while consuming the entire response; HTML skipping/entity/fragment behavior is preserved. This fallback runs only when the separate browser environment is absent, so its saving is not a reduction in normal Chrome memory.

| Static HTML parser, warm median | Original | **Selected bounded retention** |
| --- | ---: | ---: |
| Small20-paragraph parse | 0.0384 ms | **0.0391 ms** |
| Large20,000-paragraph parse | 31.623 ms | **31.267 ms** |
| Large process peak RSS | 28.05 MiB | **25.80 MiB** |
| Large traced peak | 3,031,457 bytes | **63,972 bytes** |

Three fresh processes per option/size, five calls before separate tracemalloc; all output hashes match. [Raw static comparison](public-text-results.json), baseline Git0bdedd2. Cached synthetic HTML below the existing2MB response cap; parser-only, not HTTP/model cost. RSS includes fixture/interpreter/allocator and is not whole-app physical memory. Timing is effectively similar; selected for lower retention. Four regressions verify exact prefix/entities/skip, continued tail parsing, HTTP cap/source/prompt and rejection before model calls.

Actual embedded search selectors failed the new regression before correction: Google used an over-escaped domain regex, admitting self/ad-service domains; Qwant's bare endsWith excluded unrelated notqwant.com hosts. Both now match exact domains or dot-delimited subdomains, including terminal-dot normalization, while preserving HTTPS, ads, Google origin/heading checks and result limits. Node executes the actual selector source on fixed link fixtures. No live Google/Qwant availability or ranking qualification is claimed, and search query/provider policy is unchanged.

| Existing Chrome/Stagehand boundary | Measured local result |
| --- | ---: |
| Launch/create/page startup, three isolated profiles | 1,440 /413 /425 ms |
| Warm trivial evaluate RPC median | 1.390 ms |
| Filter200 anchors, whole RPC/Python/DOM path | 2.722 ms |
| Filter10,000 anchors, same boundary | 25.295 ms |
| Driver/browser tree charged footprint,200 /10,000 | 406.23 /572.90 MiB |
| Driver/browser tree RSS,200 /10,000 | 1,009.27 /1,194.25 MiB |

[Raw Chrome runs and process snapshots](browser-transport-results.json):100,001 synthetic filter domains, one warmup/five measured calls per size/profile; exact blocked/subdomain/ad removal counts and surviving links verified. All owned workers closed. Local about:blank DOM only, no external navigation/model calls/user state. Tree includes benchmark driver and owned Chrome/Stagehand helpers, excludes unrelated browsers/OS services; RSS can double-count shared pages. Charged footprint is a separate accounting view, not added to RSS and not whole-app savings. No8GB/Intel/energy qualification.

Per-request browser startup and Qwant's existing fixed2s wait remain explicit costs; removing them requires state/cancellation/provider-readiness qualification, not an unconditional persistent browser or sleep deletion. Current ad filter does not merit a language port from these timings. C++/Rust alternative transport was not compared; DOM work already executes inside Chrome. Production changes are limited to static text retention and provider-domain correctness; models, voices, browser lifecycle and external service access remain unchanged.


## Native Whisper small with confidence — 2026-12-20

**Select the dedicated C++ small helper for legacy browser transcription and CLI**, with explicit `GEMMA_WHISPER_SMALL_BACKEND=python` rollback. Owner authorised integration after accepting the measured gains; this supersedes the earlier Python-retention decision. Apple-primary, C++ base checking and Kokoro remain selected. Small weights are the same cached checkpoint converted to F16; each native request releases its model/process rather than retaining PyTorch tensors.

The shared pinned C API bridge now compiles a separate guarded small binary (12 audio layers, four CPU threads), retaining the base-only checker guard. It emits no-speech probability and text-token log probability; the adapter computes compression ratio. Existing wake thresholds0.6/-1.0/2.4 and missing-confidence rejection remain. Native average text-token log probability differs from Python's decoder average, so scores are empirically qualified rather than declared equivalent. Reviewed dictation keeps uncertain text; automatic CLI wake mode now explicitly forwards wake options and confidence filtering.

| Median fresh process, dictation then wake request | **Selected C++ small** | Explicit Python small |
| --- | ---: | ---: |
| Saved36.54s owner clip | **5,460.06 ms** | 7,027.31 ms |
| Full49.425s Kokoro control | **6,346.05 ms** | 8,668.87 ms |
| Seven-second wake control | **3,084.98 ms** | 4,081.64 ms |
| Three-second digital silence | **137.62 ms** | 3,268.77 ms |
| Three-second seeded noise | **5,245.76 ms** | 17,318.43 ms |
| Speech component peak RSS | **23MiB supervisor /650–659MiB helper** | 1,766–1,813MiB process |

Thirty fresh processes/60 requests, three per backend/input, rotating order. Python retains its model and default dictation fallback; native reloads each request, greedy CPU without previous context. Four CPU threads each; F16 native versus FP32 Python, different numeric/decoder implementations. Short wake requests are1.52s native versus1.22s already-warm Python: the release policy trades that warm advantage for lower residency. Full cold/two-request native speedups do not prove every request faster. Silence bypasses native weight loading. High-water component RSS is not concurrent sum or whole-app physical memory. M5/24GiB/macOS27.2.1; energy/8GB/Intel remain unqualified. [Raw timing/confidence/model/build/input provenance](native-small-results.json).

Across repeats both implementations preserve speech, reject silence/noise after wake filtering and accept the known wake prefix. Owner script distance is5 in dictation for both, native wake5 versus Python wake3; possible owner stutters prevent interpreting those as verified recognition errors. Full Kokoro distance1 each (spelling). No pronunciation/accent superiority claim. Six additional short English name/negation/amount cases preserve all selected tokens under native wake confidence.

[Real functional integration](native-small-integration.json) passes repeated Flask dictation/wake uploads and CLI recorded-input replay, matching their text signatures. Status distinguishes ready native assets from resident weights. Invalid/empty/NaN PCM and wrong base weights are rejected; base-checker output/reliability remains identical. No Torch/Whisper/MLX inference framework is imported in the native integration process. Actual microphone/room-mode/echo and verified spoken-reference acceptance remain pending; hands-free UI remains hidden.

Both full installers cache/convert models sequentially and compile locally through `native_build --whisper-small`; selected runtime never builds, downloads or silently loads Python. Missing setup gives a reinstall/explicit-override error. Compiler/architecture/source receipts remain in ignored native runtime; existing benchmark code explicitly selects Python when replaying historical baselines. Reproduce with `python -m benchmarks.native_small` after archiving prior results, plus `python -m benchmarks.native_small_integration`, using existing cached fixtures. No new model download or voice/profile change in this trial. Restart Gemma to load the implementation.

## Actual inference Stop and mode switching — 2026-12-20

**Select512 logical/physical prompt batches and no additional RAM prompt snapshots** (`--batch-size 512 --ubatch-size 512 --cache-ram 0`). The live slot KV prefix remains reusable. Model weights,16K context, MTP draft and voices stay selected. Fix two reproduced ownership/cancellation defects: cancelled newly spawned loading reaps its child/PID; cancelled image prompt/handoff passes its event through chat and the shared runtime lock. Waiting cancellation preserves a previously running server.

Measured the installed12B Q5_K_M/MTP target with llama-server1.2.0 build13368 revision7b923e60a on M5/24GiB/macOS27.2.1. Private loopback endpoint/PID/log/lock; original app untouched. Each chosen/configuration comparison uses three trials per streaming, nonstreaming and long-prefill phase, with recovery after each. Actual native busy slot is observed before Stop. Client return, HTTP-observed idle and native log cancel-receipt→slot-release are distinct clocks. Native log timestamps are minutes.seconds.milliseconds.microseconds. These are server scheduling observations, not GPU hardware fence or acoustic/UI measurements.

| Final production settings: median across3 | Client Stop→return | Stop→HTTP-observed idle | Native cancel receipt→slot release |
| --- | ---: | ---: | ---: |
| Streaming generation | **48.23ms** | **203.33ms** | **102.78ms** |
| Nonstreaming generation | **46.37ms** | **314.14ms** | **10.25ms** |
| Long prompt prefill | **53.48ms** | **3,025.65ms** | **466.40ms** |

The remaining roughly3s end-to-end prefill wait matters. The466ms figure starts only when the server receives cancellation; it does not mean computation ceases466ms after the user presses Stop. Native HTTP response polling and asynchronous batch boundaries contribute to delivery/observation delay. Original2048-batch pilot had~3.53s native receipt→release and~6.10s HTTP observation. No vendor patch or complete elimination of cancellation delay is claimed.

No late chunks or cancellation watchers remained; all recovery answers were READY. New-startup cancellation median5.71ms leaves no owned child (baseline did). Queued image handoff returns52.37ms while unrelated chat stays active (baseline waited until chat stopped); actual FLUX is not loaded. Queued vision cancellation54.93ms preserves the chat process. Three real text/MTP→vision→text cycles answer Blue from a synthetic image then READY: vision2.56–2.62s, text recovery2.13–2.17s; previous PIDs exit. Final shutdown193ms exits. These are same-target mode switches, not E2B/26B profile qualification.

| Batch/cache comparison, three trials each | Prompt eval2440tokens median | Prefill native cancel→release | Peak server RSS / charged footprint | Host swap growth |
| --- | ---: | ---: | ---: | --- |
| **512 / cache0** | **7,779.79ms** | **468.20ms** | **9.41 /2.33GiB** | **None observed** |
| 256 / cache0 | 7,606.39ms | 449.07ms | 10.36 /2.24GiB | None observed |

Keep512: physical batch stays at the original512; the~19ms cancellation difference does not justify a universal256 choice. Lower charged footprint and higher RSS disagree; neither is whole-app memory. Original2048/default8192MiB RAM-cache pilot prompt eval was7,915ms, just one sample. Final production median7,987.69ms is in that range: no established general throughput gain. All follow-ups process only22new prompt tokens after2440, answering AGAIN after READY, demonstrating live prefix reuse with RAM snapshots disabled.

Final production peak server RSS10.59GiB, charged footprint2.32GiB; these are overlapping accounting views, not additive. Host swap remained2,593,587,200bytes before/peak/after. This excludes browser, Kokoro, OS services and whole-app physical memory. Energy and8GB/Intel remain unmeasured. Guard samples every50ms and kills only the owned child if host swap grows>256MiB or600s elapsed; asynchronous swap can overshoot. Preserve original2048/default-cache and512/default-cache aborted runs: both grew swap beyond the guard; a2048/cache0 long-prefill run exceeded cancellation-settlement timeout despite stable swap. Do not rank incomplete failures as successful speed trials.

Evidence: [pilot](inference-cancel-pilot.json), [switch baseline](inference-switch-baseline.json), [2048 swap abort](inference-batch-aborted.json), [512 swap abort](inference-batch-512-aborted.json), [2048/cache0 timeout](inference-batch-cache0-2048-timeout.json), [matched batches](inference-batch-results.json), [final production](inference-cancel-results.json). Raw artifacts reference ignored native logs. Runners: `python -m benchmarks.inference_cancel batches` or `verify` (inspect CLI help first; runners refuse existing output). These are longer stress qualifications, not installer checks. Small weights are absent and26B had exceeded this host's capacity; no download or retest. No actual FLUX generation or broader answer-quality claim.

Every ARM installer profile, including `--core-only`, and Intel small/medium/large now runs `runtime_smoke.py` after profile selection. Intel uses the launcher's native CPU binary path and `GEMMA_CPU_ONLY=1`. Banner explicitly says **Expected wait:1–3 minutes; slower computers may take longer**, and explains validation does not train/change weights. It checks observed generation→Stop→READY, vision-mode readiness→text→READY, previous-process exits and final shutdown; no image inference, microphone, FLUX, downloads or compilation. Existing managed app causes an actionable failure rather than a second model load. Failures stop installation and save diagnostics. Results overwrite `.native-runtime/install-smoke.json`; archive them before rerunning if needed.

Actual current-Mac smoke:6.636s, Stop client14.67ms/observed idle211.32ms, no stale chunks/watchers or swap growth, final PID absent. [Saved evidence](install-smoke-results.json). The1–3minute estimate allows slower/cold machines; this one fast run does not qualify8GB/Intel hardware. Regression checks:318 Python tests(one skip), all six Node scripts, installer syntax and diff checks pass. A tripped guard also prevents replacement-model loading. No model learning, app restart or push.

## Kokoro closed-engine ownership — 2026-12-20

**Select the small Python cleanup fix:** unregister bound interpreter-exit hooks when a voice closes or its native worker handles are released; drop the ONNX engine reference before closing its voice archive. Previously the registered bound method retained every closed wrapper, and therefore an attached ONNX session. Repeated ONNX close is now idempotent and a failing archive close does not retain the model/callback. Active engines retain their normal exit hook. No worker reuse, language/backend/model/voice/synthesis change.

Baselineac2eff1 versus corrected code, three fresh processes per version/kind. Ownership control:16 sequential8MiB touched bytearray engines per process through the real ONNX wrapper branch, substituting only engine creation. This is a **synthetic allocation control**, not actual ONNX inference or Intel model memory; ONNX assets are absent here. Actual MLX: three sequential workers per fresh process, two identical Bella/1.2 requests each. Eighteen real workers/36 syntheses per run, repeated once to investigate output variation; no playback, download or running app restart. Fixed final analysis reuses the already-passed six allocation controls rather than repeating them.

| Median measured boundary | Baseline | **Selected cleanup** |
| --- | ---: | ---: |
| Closed wrappers retained,16-cycle control | 16 | **0** |
| Traced control allocations retained | 134,250,584bytes | **14,416bytes** |
| Synthetic control process peak RSS | 181.55MiB | **61.13MiB** |
| Closed MLX wrappers retained,3 workers/process | 3 | **0** |
| Actual MLX parent peak RSS | 53.47MiB | **53.44MiB** |
| Largest actual child peak RSS | 461.41MiB | **461.48MiB** |
| Actual worker load | 287.79ms | **288.27ms** |
| First / second synthesis | 1,176.86 /117.76ms | **1,213.88 /117.39ms** |
| Actual worker close | 89.38ms | **90.48ms** |

This establishes ownership release, not a measured native MLX speed or model-memory gain. Native model children already exited before this fix; they still all exit with pipes/logs closed. ONNX can benefit from releasing retained sessions, but its actual allocator/session memory must be measured on Intel. RSS/high-water/tracemalloc are component views, not whole-app physical memory. All measured groups show no new host swap; owned process groups have256MiB new-swap/600s guards, with possible asynchronous overshoot. M5/24GiB/macOS27.2.1, cached local FP16 model from source revisiona71e4d38b236d968966a2002c4c895dbd12b1c3c; no energy/8GB/Intel qualification.

Audio fidelity limits are explicit. The first exact-hash criterion failed: all36 WAV hashes differed, even unchanged same-worker repetitions. The PCM rerun preserved identical mono/16bit/24kHz/55,800-frame shape but failed its predeclared32-LSB peak/3.3-LSB RMS tolerances **within unchanged synthesis too**. Worst within-worker peak3,774LSB/RMS102.99; cross-version3,432/RMS98.92; same-version fresh-worker4,080/RMS106.16. Both failed checks remain failed; no looser threshold, byte/numerical equivalence or independent pronunciation claim. The actual synthesis/encoding/ONNX-create methods are AST-identical: production edits affect post-use ownership only, so no changed audio implementation is adopted.

[Initial exact-hash failure](kokoro-lifecycle-exact-hash-failed.json), [PCM failure with individual private WAV paths/hashes](kokoro-lifecycle-pcm-failed.json), [ownership-only summary preserving both limits](kokoro-lifecycle-summary.json). Reproduce with `python -m benchmarks.kokoro_lifecycle` after archiving existing results; it deliberately returns failure if strict audio criteria fail. Offline summary: `python -m benchmarks.kokoro_fidelity benchmarks/kokoro-lifecycle-pcm-failed.json` after archiving the prior summary. Allocation control reuse checks system/source identity. Synthetic WAVs stay in ignored `.native-runtime/kokoro-lifecycle/`; no recorded personal speech is used.

Four ownership regressions reproduce the old retention and verify collection/idempotency/archive failure/native termination; a PCM scoring/shape regression verifies the numeric comparison. Full323 Python tests(one skip) pass, including existing readiness/response timeout, Stop, queue and stale-audio checks. Actual ONNX synthesis cancellation remains non-preemptive and its cancelled-queue cleanup requires separate qualification; this change qualifies explicit ONNX close and native termination, not a new Intel Stop guarantee. Keep that and real hearing/whole-app acceptance visible. Restart Gemma to load changed imported modules.

Owner live feedback2026-12-20: the Nora/thirteen/not-thirty transcript, Stop without restart and preservation of a typed draft all pass. Voice sounds intact; when already activated, speech starts as screen typing stops with no noticeable earlier waiting. This is warm-use listening/usability evidence, not a timed latency result or causal attribution to this cleanup. Owner then timed the first reply after restarting the app: approximately13s from Working to reply, then2s more until audible speech. This is a manually timed app-startup case, not controlled model/file-cache cold timing or an instrumented first-token measurement. Same-prompt repeat was approximately10s Working→reply plus2s to speech. Owner finds longer replies more responsive; the stream queues each complete sentence while later text is generated, so overlap can reduce the perceived final-text-to-audio gap. These two manual trials do not establish changed speaking rate or causation. Saved36.54s reference hearing, broader disagreement/clarification and hardware acceptance remain separate.

## Kokoro kept warm between replies — 2026-12-20

Owner authorised a speech-only comparison on the current24GB Mac after asking whether roughly0.5GB could reduce the speech gap. **Retaining one worker is a promising optional policy here; production remains release-after-use.** Current app already reuses the worker across chunks within one reply. This experiment evaluates reuse across simulated reply boundaries, not a different voice, decoder or playback engine.

Three fresh processes per policy in alternating order. Each sends four identical short/long text chunks, samples idle0/1/5/15s, resumes the same short text, then cancels an in-flight long request and recreates a worker for recovery. Cached MLX Bella/1.2; no playback, download, app cache installation, chat-model reload or stop of app-owned processes. The owner's app may be open, but concurrent active chat generation was not controlled/qualified.

| Median across3 matched trials | Release after each simulated reply | **Retain between replies** |
| --- | ---: | ---: |
| First WAV ready, including worker load | 1,426.22ms | **1,454.79ms** |
| Later short/long chunks, WAV ready | 1,731.89ms | **379.29ms** |
| Short WAV after15s idle | 1,557.00ms | **144.40ms** |
| Worker idle RSS | 0 | **469.75MiB** |
| Worker idle charged footprint | 0 | **427.92MiB** |
| Largest child peak RSS, including longer chunks | 498.22MiB | **499.97MiB** |
| Stop through client join/process cleanup | 10.51ms | **13.04ms** |
| Fresh recovery WAV after Stop | 1,473.64ms | **1,488.07ms** |

Warm reuse saves about1.41s on the matched post-idle short request. First use and post-Stop reload still pay startup/synthesis costs. Idle RSS/charged footprint are overlapping accounting views, not additive. Parent high-water~53–54MiB is separate; these are component measurements, not whole-app physical memory. A conservative~0.5GB worker budget is supported on this host. Idle was measured for15s, not hours. No new host swap observed in any group;256MiB new-swap/600s guards target only owned process groups. Twenty-seven owned native workers exited, pipes/logs closed,36 returned WAVs validated as mono PCM16/24kHz; no waveform-equivalence, pronunciation, energy,8GB or Intel claim.

Preserved [initial Stop-assertion failure](kokoro-retention-stop-error-failed.json): terminating the worker can produce EOF before the reader notices the cancellation event. The harness originally required InterruptedError, whereas the existing SpeechQueue suppresses errors once cancelled. Inspection confirmed this contract; the corrected harness records error type/message and requires the event already set, allowing only InterruptedError or the exact expected worker-EOF RuntimeError, then process exit and fresh recovery. Other errors still fail. This changes benchmark criteria to match the existing caller, not production cancellation code. No native-kernel acknowledgement or acoustic Stop latency is measured.

[Final raw data/provenance/idle samples](kokoro-retention-results.json), [runner](kokoro_retention.py), [worker](kokoro_retention_worker.py). Reproduce with `python -m benchmarks.kokoro_retention` after archiving existing results. The existing lifecycle sampler now accepts a worker-module argument; its original default is unchanged. Syntax/raw-data checks and36 focused ownership/protocol/Stop/queue tests pass (`/private/tmp/gemma-kokoro-retention-checks.log`); production's last full323-test/six-Node validation remains applicable because runtime files did not change.

Decision: the measured tradeoff warrants an optional bounded warm lease on this24GB class, pending app integration/active-chat memory qualification. Do not silently enable it on8GB/Intel. An app cache must preserve per-request cancellation ownership, serialize access, discard stopped/failed workers, respect voice/speed identity and release on expiry or heavy-runtime handoff. This experiment installs no cache or default change; Decision Maker remains next in the authorised queue.

Owner follow-up: explicitly set the general rule to keep Kokoro warm on any system with16GB+ RAM, retaining release-after-use below16GB or when memory size is unknown. Other computers will be retested later. This supersedes the earlier optional/Intel-default recommendation; implementation/verification is a separate next item, with16GB/Intel performance and active-chat memory still unqualified.
