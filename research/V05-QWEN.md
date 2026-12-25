# Full-context cost and accuracy on the same reader

This follow-up asks whether reducing the input saves time and money **per correct answer** while preserving accuracy. The original [Jev Choice evaluation](V05-LONGBENCH.md) cannot answer that question about Qwen. Its uncapped reference overflowed on every item. These panels use the local [MLX 4-bit Qwen3.8-27B weights](https://huggingface.co/mlx-community/Qwen3.8-27B-4bit/tree/b935172e4bb5dcd0543774a34748fb92422e3027). No hosted reader or rental is part of the measurement.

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
