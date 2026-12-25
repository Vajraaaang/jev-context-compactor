# Full-context cost and accuracy on the same reader

This follow-up asks whether reducing the input saves time and money **per correct answer** while preserving accuracy. The original [Jev Choice evaluation](V05-LONGBENCH.md) cannot answer that question about Qwen. Its uncapped reference overflowed on every item. These panels use the local [MLX 4-bit Qwen3.8-27B weights](https://huggingface.co/mlx-community/Qwen3.8-27B-4bit/tree/b935172e4bb5dcd0543774a34748fb92422e3027). No hosted reader or rental is part of the measurement.

**A promising but inconclusive 16K result.** On the 15 questions that fit, v0.5 with Qwen answered **9 correctly**, full Qwen **7** and BM25 with Qwen **6**. Relative to full context, v0.5 used 67.45% fewer native input tokens, 62.82% less metered time and 71.08% less metered time per success. The improvement in correct answers came entirely from the ten multi-document items. Resampling whole domains gave a 0 to +20 percentage point accuracy interval, and item resampling gave −20 to +46.67. This panel cannot establish preserved accuracy or justify adoption.

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/v05-qwen-16k-mobile.svg">
  <img src="../evidence/v05-qwen-16k.svg" width="100%" alt="Of fifteen questions, full Qwen got seven right, BM25 six and Jev nine. Metered seconds per success were about 218, 86 and 63.">
</picture>

| Domain | N | Full | BM25 | v0.5 |
| --- | ---: | ---: | ---: | ---: |
| Single-document QA | 4 | 2 | 3 | 2 |
| Multi-document QA | 10 | 5 | 3 | 7 |
| In-context learning | 1 | 0 | 0 | 0 |

BM25 used fewer tokens and finished sooner overall than v0.5. At these observed counts, its lower number of correct answers made it slower per success. The comparison was sensitive to which items were sampled. Five questions defeated all three methods, four were correct with all three, and only two were unique successes for Jev. No coding question fit this panel.

The incremental API charge for the follow-up was **$0** because the chosen packets were already available. A fresh v0.5 deployment would owe $0.004999533 for 60 scoring calls (238,073 billed inputs, 1.11927 times local request units). Neither alternative incurs an external fee on this Mac. Holding outcomes fixed, v0.5 pays for itself relative to full context above $0.026261 per million reader inputs or $0.012920 per metered host-hour. Against BM25 those thresholds rise to $0.202132 and $0.087386. For example, the hourly crossing against full is obtained by equating `(0.004999533 + 566.786h/3600) / 9` with `(1524.320h/3600) / 7`. The [interactive calculator](v05/economics.html) exposes the underlying comparisons.

## Eligibility before looking at local answers

The primary study still contains all 503 assignments. For this separate question, an original must fit in full with the same instruction, schema, options, reply prefix and one output token. Population screening used exact native token counts for 230 complete prompts, including all near the cutoffs. The other 273 very long sources already had at least 52,486 native tokens in the first 270,000 prompt characters. These prefix counts serve only to exclude overflow. They are never treated as full prompt sizes or used to calculate savings.

| Native input plus output | Eligible | Full input tokens | BM25 input tokens | v0.5 input tokens | Prior Jev selection USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Through 8,192 | 0 | — | — | — | — |
| Above 8,192 through 16,384 | 15 | 198,268 | 59,514 | 64,537 | 0.004999533 |
| Above 16,384 through 32,768 | 88 | 2,119,438 | 343,150 | 382,353 | 0.053390820 |

Counts in this table describe the **planned inputs**. The minimum full prompt was 11,033 native tokens. The smaller eligible panel contains four single-document, ten multi-document and one in-context question. The larger panel adds 55, 21 and six respectively, four dialogue items, one code question and one structured item. Each panel is reported separately. Neither describes long repository ingestion in general.

The owner requested a savings-and-accuracy check after seeing primary results. The 16K roster was sealed before local inference. The additional 32K roster was sealed before local grading, while the first panel was running. Both use release order and per-item shuffling from seed 50591 plus ordinal. The larger window is conditional on available time and Mac memory after the frozen main sweep and agent calibration. Its roster excludes all 15 smaller cases. The three input templates are distinct on all 103 questions, with no identical model prompt across the 309 assignments. The [binding checker and numerical reducer](v05/fit.py) pin the original count file and both rosters.

## What is identical

The full arm renders every neutral observation in the original order without paying for selection. The other arms reuse the verified BM25 and v0.5 packets from the 4,096-unit experiment byte for byte. Those units include the original schema. The local model has its own tokenizer, so its prompt lengths differ. All arms end with the same original question, options and schema. Thinking is off. With one generation at a time, the sampler selects the highest log probability among the four single-token letters following the same fixed answer prefix. The pinned LongBench parser grades that letter. There is no free-form response, evidence lookup, repeated decision, or fallback reader in this comparison.

There is no prefix cache shared across questions or arms. Existing Jev selections incur no new API charge here. To represent a fresh task, standalone v0.5 costs include the full historical billed selection tokens for these exact inputs. The previous Jev Choice answers are excluded. No arm is charged for reading the same item twice. Reuse of a verified packet in another context is separate from caching model computation.

## Reading cost per correct answer

For accepted count A, standalone selection dollars S, actual native input tokens X and occupied seconds T, the token-price sensitivity is `(S + pX/1,000,000) / A`. The time-price sensitivity is `(S + hT/3,600) / A`. Use one sensitivity at a time. Neither assigns a price to the Mac. Output is held to one token per call. The thresholds assume that changing prices leaves predictions, timings and all other inputs unchanged.

- **Reader** counts the measured interval from the durable start marker to receipt of one local decision, using a loaded model. It includes the native generation call. The same local input is recounted before each decision.
- **Ready** adds the recorded planning and packing time plus the score request span from first start to last settlement. A charged selector is counted even if the reader is wrong. The span includes scheduling gaps. The union of request intervals measures active service separately. The full reference uses its recorded uncapped plan check. Common dataset extraction, template construction outside the worker and one-time preparation of the roster have no isolated timer.
- **Metered** adds the observed monitoring time outside decision intervals, divided equally among the three equally sized arms. This includes model startup, unsuccessful loads, token recounts, host scheduling and shutdown. They cannot be assigned to an individual prediction. Each arm's estimate combines a share of the single local run with recorded selection work.
- **Continuous allocation** also includes time between monitoring sessions, including periods when no model was loaded. This is an intentionally conservative sensitivity for a resource kept allocated during interruptions. The actual rented-compute charge is zero.

The 10,000 paired resamples use the same seed as the primary analysis. Domain-cluster and item intervals adjust for three comparisons. The domains are few and unbalanced. The largest uncertainty concerns extrapolation outside the eligible set. A previous projection of 60–75% GPU savings used an external 8K batched throughput assumption. It is excluded from all measured savings and accuracy results.

## Load failures and recovery

The 36 GiB Mac initially paused after one saved decision. Three further loads stopped on swap growth. A fourth stopped at the first pressure warning without new swap-out. The 384 MiB guard is a sampled stop condition. Growth between samples and during release exceeded it, reaching about 764 MiB on one load. No attempt reached critical pressure during this 16K panel. The earlier RULER calibration had a separate critical load and is reported in its own record.

The operator checked small tensor samples against the original shards and measured memory placement on a 1,000 MiB subset without running inference. For the successful continuation, MLX staged the original weights gradually on Metal, touching each group with a read-only reduction. The model, counts, weights, templates, options, order and decoding were unchanged. The host VM had gone idle before that load. This run completed the remaining 44 decisions with normal pressure and zero additional swap-out. No other application was closed. There were 45 distinct starts and 45 matching outputs. The run counts include every monitored load. CPU figures cover selection and generation, with setup CPU and energy unavailable.

<!-- begin qwen-panels -->

## 16K window · 15 questions

[Numeric observations](../evidence/v05-qwen-16k.json) · [Paired analysis](../evidence/v05-qwen-16k-analysis.json)

| Arm | Correct | Accuracy | Native inputs | Outputs | Scorer calls | Billed inputs | Standalone USD | USD / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 7/15 | 46.67% | 198,268 | 15 | 0 | 0 | $0.000000000 | $0.000000000 |
| BM25 | 6/15 | 40.00% | 59,514 | 15 | 0 | 0 | $0.000000000 | $0.000000000 |
| v0.5 Jev | 9/15 | 60.00% | 64,537 | 15 | 60 | 238,073 | $0.004999533 | $0.000555504 |

| First vs second | Wins | Losses | Both | Neither | Δ pp | Domain CI | Item CI | Inputs saved | Break-even / M |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev vs Full | 3 | 1 | 6 | 5 | +13.33 | +0.00 to +20.00 | -20.00 to +46.67 | +67.45% | ≥ $0.026261 |
| BM25 vs Full | 1 | 2 | 5 | 7 | -6.67 | -20.00 to +25.00 | -33.33 to +20.00 | +69.98% | ≥ $0.000000 |
| v0.5 Jev vs BM25 | 4 | 1 | 5 | 5 | +20.00 | -25.00 to +40.00 | -13.33 to +53.33 | -8.44% | ≥ $0.202132 |

Each interval is in percentage points. Savings use the second arm as denominator. Price boundaries indicate where the first arm costs no more per correct answer. Rates apply to either reader inputs or time, never both.

| Arm | Reader s | Pack s | Scoring active s | Scoring span s | CPU s | Ready p50 s | Ready p95 s | RSS GiB | MLX GiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 1,421.67 | 0.003 | 0.000 | 0.000 | 145.21 | 93.48 | 122.88 | 14.55 | 16.29 |
| BM25 | 412.44 | 0.071 | 0.000 | 0.000 | 26.89 | 27.34 | 32.59 | 14.55 | 15.21 |
| v0.5 Jev | 452.74 | 0.289 | 10.790 | 11.110 | 27.91 | 30.68 | 34.47 | 14.55 | 15.21 |

| First vs second | Basis | First s | Second s | Time saved | Time saved / correct | Break-even / h |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev vs Full | Reader | 452.74 | 1,421.67 | 68.15% | 75.23% | ≥ $0.013089 |
| v0.5 Jev vs Full | Ready | 464.14 | 1,421.67 | 67.35% | 74.61% | ≥ $0.013198 |
| v0.5 Jev vs Full | Metered | 566.79 | 1,524.32 | 62.82% | 71.08% | ≥ $0.012920 |
| v0.5 Jev vs Full | Continuous allocation | 1,210.59 | 2,168.12 | 44.16% | 56.57% | ≥ $0.011413 |
| BM25 vs Full | Reader | 412.44 | 1,421.67 | 70.99% | 66.15% | ≥ $0.000000 |
| BM25 vs Full | Ready | 412.52 | 1,421.67 | 70.98% | 66.15% | ≥ $0.000000 |
| BM25 vs Full | Metered | 515.17 | 1,524.32 | 66.20% | 60.57% | ≥ $0.000000 |
| BM25 vs Full | Continuous allocation | 1,158.97 | 2,168.12 | 46.55% | 37.64% | ≥ $0.000000 |
| v0.5 Jev vs BM25 | Reader | 452.74 | 412.44 | -9.77% | 26.82% | ≥ $0.108470 |
| v0.5 Jev vs BM25 | Ready | 464.14 | 412.52 | -12.51% | 24.99% | ≥ $0.116390 |
| v0.5 Jev vs BM25 | Metered | 566.79 | 515.17 | -10.02% | 26.65% | ≥ $0.087386 |
| v0.5 Jev vs BM25 | Continuous allocation | 1,210.59 | 1,158.97 | -4.45% | 30.36% | ≥ $0.034096 |

| Metered time | Unit | Time saved CI (%) | Time saved / correct CI (%) | Undefined draws |
| --- | ---: | ---: | ---: | ---: |
| v0.5 Jev vs Full | domain | +60.70 to +66.86 | +66.19 to +72.75 | 348 |
| v0.5 Jev vs Full | item | +59.68 to +65.71 | +46.94 to +87.65 | 1 |
| BM25 vs Full | domain | +64.24 to +69.82 | +40.40 to +79.67 | 348 |
| BM25 vs Full | item | +63.33 to +68.70 | -1.84 to +81.33 | 5 |
| v0.5 Jev vs BM25 | domain | -10.37 to -9.81 | -65.55 to +52.91 | 348 |
| v0.5 Jev vs BM25 | item | -15.99 to -4.75 | -46.30 to +77.52 | 4 |

Timing intervals keep the shared overhead per assignment fixed. A draw with zero correct answers in either arm has no per-success ratio. That interval is conditional on the remaining draws. Time savings exclude the dollar cost of selection.

The reader produced 45 decisions. The model calls took 2,286.82 s. Measured decision intervals totaled 2,286.85 s. The monitors covered 2,594.80 s. This includes 102.07 s for loads that reached readiness and 205.88 s for other overhead including any failed starts. An additional 1,931.41 s elapsed outside active sessions.

| Run | Checks | Seconds | Peak pressure | Warning checks | Critical checks | Peak wired GiB | Docker MiB | VM MiB | Peak swap growth MiB | New swap-out MiB | Min disk GiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 106 | 70.45 | 2 | 13 | 0 | 20.62 | 537.1 | 6659.0 | 297.44 | 297.44 | 24.10 |
| 2 | 72 | 39.38 | 2 | 7 | 0 | 3.13 | 560.4 | 11938.8 | 763.94 | 763.94 | 19.73 |
| 3 | 97 | 52.77 | 2 | 15 | 0 | 3.35 | 504.0 | 3647.8 | 551.81 | 567.81 | 19.72 |
| 4 | 156 | 56.81 | 2 | 11 | 0 | 3.47 | 493.8 | 2172.2 | 717.19 | 717.19 | 18.71 |
| 5 | 184 | 55.83 | 2 | 1 | 0 | 15.73 | 496.8 | 2176.8 | 0.00 | 0.00 | 18.71 |
| 6 | 3,694 | 2,319.56 | 1 | 0 | 0 | 19.44 | 597.1 | 5261.9 | 0.00 | 0.00 | 18.61 |

<!-- end qwen-panels -->
