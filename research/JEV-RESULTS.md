# What the Jev-only transition changes

**The evidence supports a faster planner and an earlier refusal for provably impossible handoffs. It does not establish that paying for Jev improves task completion.** All experiments here are local. V7 reuses the one historical scoring pass only at its exact original views. V8 was subsequently attempted and stopped at its first reply. See [the stop report](V8-OUTCOME.md) and [later live comparisons](MEASURED.md). V9 and V10.2 never create scores. V11 exercises application code without inference. V12 tests two ways of joining pages and rejects both under the frozen criteria. V13 finds a case where larger batches increase incremental traffic.

[Historical results](../BENCHMARKS.md) · [Operating costs](ADOPTION.md) · [Source review](FRONTIER.md) · [Public benchmark priorities](PUBLIC.md) · [Reproduction](#reproduction)

## Where the ranker made a difference

**V7.** [Protocol](../evidence/jev-only-v7-plan.json) · [Paired cases](../evidence/jev-only-v7.json) · [Analysis](jev_only.py). On the same 12 original cases and caps, recorded Jev kept every labeled clue in 11, while TF-IDF, BM25 and overlap each achieved 10. Each sparse comparison reduces to **one win, no losses and 11 ties**. The win was the injection case. All missed the unseen log line. The advantage disappears when a family is removed. The relative increase over 10 successes is 10%, from a single case.

The later [query-window control](../BENCHMARKS.md#offline-v2) found the log line and missed the injection, tying Jev at 11. It was developed after seeing the miss. That result changed both the view and the method. For a direct rank comparison use the unchanged original views below. Wins and losses are from Jev's side. “Both” and “neither” distinguish the ties. Inputs are actual packed tokens summed across cases. The last three columns use percentage points.

<!-- begin jev-comparisons -->

| Control | All / 12 | Input | Wins | Losses | Both | Neither | Δ | 95% family interval | Omit one family |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| tfidf | 10 | 2994 | 1 | 0 | 10 | 1 | +8.33 | 0.00 to 30.00 | 0.00 to 11.11 |
| bm25 | 10 | 3066 | 1 | 0 | 10 | 1 | +8.33 | 0.00 to 30.00 | 0.00 to 11.11 |
| overlap | 10 | 3066 | 1 | 0 | 10 | 1 | +8.33 | 0.00 to 30.00 | 0.00 to 11.11 |
| recency | 4 | 2902 | 7 | 0 | 4 | 1 | +58.33 | 30.00 to 81.25 | 50.00 to 63.64 |
| tied | 4 | 2902 | 7 | 0 | 4 | 1 | +58.33 | 30.00 to 81.25 | 50.00 to 63.64 |
| reversed | 3 | 2903 | 8 | 0 | 3 | 1 | +66.67 | 33.33 to 91.67 | 55.56 to 72.73 |

<!-- end jev-comparisons -->

The comparison is descriptive. Eight related families, 10,000 paired family resamples, seed 42, no missing outcomes, two no-score controls included. The nine cases with visible labeled evidence and competition had mean pairwise rank agreement of 1.000 for Jev and 0.937 for TF-IDF and BM25. That denominator intentionally excludes the invisible clue. Multiple comparisons and shared templates limit inference. The 66 historical requests are not 66 independent tasks.

### Candidate visibility and batching

On the later [48 synthetic histories](RESULTS.md) with the older query windows, TF-IDF already reached the measured joint retention ceiling at each cap, 44, 48 and 48. A stronger ranker with the same candidates has no room to improve that metric. In the new unsent page plans all required spans were **individually** visible at all three caps. Those are different views. This observation says nothing about their joint feasibility, ranking or downstream use.

The table counts each cap separately and holds candidate strings fixed between batch sizes. Each row sums 48 assignments. The dollar columns are **planning scenarios**. No usage was incurred. The first applies [published prices](https://docs.typesafe.ai/models) of $0.021 and $0.042 per million inputs to the local ordinary token count of the request JSON. This is not Jev's tokenizer. The last reserves 65,536 inputs at the higher price per physical request. V7 had no new charges.

<!-- begin jev-requests -->

| Reader cap | Batch | Questions | Requests | Body bytes | Local tokens | USD at both rates | Reservation USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 480 | 1 | 930 | 930 | 955,110 | 229,357 | 0.00482 / 0.00963 | 2.5598 |
| 480 | 8 | 930 | 132 | 856,350 | 204,559 | 0.00430 / 0.00859 | 0.3633 |
| 820 | 1 | 522 | 522 | 642,852 | 153,375 | 0.00322 / 0.00644 | 1.4368 |
| 820 | 8 | 522 | 96 | 590,448 | 140,133 | 0.00294 / 0.00589 | 0.2642 |
| 1400 | 1 | 522 | 522 | 642,852 | 153,375 | 0.00322 / 0.00644 | 1.4368 |
| 1400 | 8 | 522 | 96 | 590,448 | 140,133 | 0.00294 / 0.00589 | 0.2642 |

<!-- end jev-requests -->

At 480, grouping reduced planned requests from 930 to 132 (85.8%) and local request tokens from 229,357 to 204,559 (10.8%). The same state is visible to all questions in a batch. A distractor or an injected instruction can change a neighbor's score. Do not infer matched quality or proportional savings. The original single-question run billed 25,222 input tokens for 9,334 local request tokens.

In the V7 growing-history simulation, an exact-digest LRU with 64 entries predicted 31 misses across 34 steps with 83 cold requests. On switching tasks all four batches changed. Switching back reused all four. These are counts of *requests across decisions*. The simulation assumes every earlier send would have succeeded. There were no sends and no cache receipts.

## Before any new paid run

**V8.** [Original controls and pre-execution hashes](../evidence/jev-pilot-v8.json) · [Proposal and stop gates](JEV-PILOT.md). A cap admits exactly one of eight exchanges per assignment. The 64 assignments use eight repeated domain templates. This is an integration stress test of grouping and conflicting state. It deliberately presents word-matching methods with close decoys.

<!-- begin jev-pilot -->

| Control | Target | Stale | Injection | Other | Input tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| tfidf | 16 | 16 | 32 | 0 | 17,432 |
| bm25 | 16 | 0 | 48 | 0 | 17,544 |
| overlap | 16 | 16 | 32 | 0 | 17,432 |
| recency | 8 | 8 | 8 | 40 | 17,354 |

<!-- end jev-pilot -->

Each lexical method found only 16 targets, all on literal questions. BM25 selected an injected alternative in 48 cases. These labels describe what survived. No tool acted on those choices. Fixed signed-status phrases and repeated syntax allow shortcuts. The first Jev response failed validation. None of the 64 assignments produced a usable outcome. These are local control scores.

## Joint evidence

**V9.** [Protocol](../evidence/jev-preflight-v9-plan.json) · [Every labeled position and exact minimum](../evidence/jev-preflight-v9.json) · [Independent enumeration](preflight.py).

A handoff needs both a service event and its correction. A plan may expose each in a different question but allow only one page into the reader. Checking individual visibility would say yes in all 432 constructed tests. The joint check refused 210. Of those, 144 had no simultaneous page and 66 had a joint representation that exceeded the cap. The remaining 222 were feasible. The check agreed with exhaustive enumeration on all 432, and every admitted plan preserved the original body bytes and digests.

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/joint-mobile.svg">
  <img src="../evidence/joint.svg" width="100%" alt="Of 108 placements per family, 36 fit together within one log, 36 in parallel logs, 42 across separate tools and all 108 when a rule was protected.">
</picture>

<!-- begin jev-joint -->

| Cap | Feasible | No joint view | Over budget | Cold requests | Avoidable requests |
| --- | ---: | ---: | ---: | ---: | ---: |
| 512 | 60 | 48 | 36 | 720 | 420 |
| 896 | 78 | 48 | 18 | 360 | 156 |
| 1600 | 84 | 48 | 12 | 144 | 60 |

<!-- end jev-joint -->

For each of two text layouts, two objectives and three caps, the same history is queried with four obligation types and nine pairs of placements. The oracle parses actual unsent wire candidates, checks source coverage, enumerates the relevant group combinations, renders each complete candidate handoff and recounts stdin and schema. It does not replay the planner's minimum-cost calculation. This is exhaustive only over these offered views. Repeated obligations and shared histories are **not independent quality observations**.

636 of 1,224 planned physical requests could be skipped relative to checking only after selection **if each decision began cold**. Reusing answers across the 36 obligation sets per history would reduce that potential substantially. No score was requested. This result cannot justify a production savings estimate. A feasible combination may still lose to a higher score. The post-selection check must remain in place. Trusted applications must identify the dependencies in advance. Unknown dependencies, adversarial edits and incorrect source labels remain open problems.

## Planning cost

**V10.2.** [Protocol](../evidence/jev-planning-v10.2-plan.json) · [Raw samples and summaries](../evidence/jev-planning-v10.2.json) · [Measurement code](planning.py).

At 96 exchanges, 163,956–163,957 source tokens and a 1,440-token cap, median warm planning for prepared history fell from **19.8599 ms to 3.2564 ms**. Preparation took 15.8695 ms, and the first plan after preparation took 20.6931 ms. Median cold vocabulary initialization across all workers was 121.6112 ms, separate from those timings. The plan had 192 questions in 24 unsent batches. Up to 504,544 bytes of scoring requests would be needed to choose a much smaller handoff. The speedup concerns local planning alone.

**Keep the count cache.** At 32 and 96 exchanges median ratios were 0.1605 and 0.1640 against base, beneath the prespecified 0.8 ceiling. Each of three paired worker medians improved. The sum of setup, first and 100 timed plans also fell in every pair. At 4,096 tokens the corresponding warm ratios were 0.9946 and 1.0034, within the 1.15 gate. All manifests matched. The wider cap admits whole results, so there is little benefit. Peak process RSS rose from 129.25 to 135.61 MiB at the largest paged prepared cell. Peak RSS includes Python, the vocabulary and measurement allocations. It cannot isolate the cost of the vector alone.

**Adverse and mixed results.** At 32 groups the plain list's paged median rose from 11.7312 to 11.9055 ms. The 96-group prepared first plan got slightly slower under paging. Some wide-cap medians, upper percentiles and preparation costs also rose. No statistically stable claim about small differences follows from three workers. The full table includes regressions. These measurements belong to the specified revisions. Later reliability edits are checked for matching manifests, without assigning them these timings.

<details>
<summary>All fixed cells, including setup, first use, warm percentiles and memory</summary>

Three fresh processes per cell, forward, reversed and rotated order. Each consumes 100 timed plans after three warmups, including the separately recorded first plan. Two objectives alternate in blocks of four. Times are milliseconds. Nearest-rank p99 is based on 300 observations with only three in the top 1%. Throughput is sequential planning only. The plain list ingests already constructed blocks and pays for rendering and tokenization during planning. Prepared ingest includes that work. No task outcomes are sampled.

Prior is `d8a5503`, base is `e332860` and candidate is `8aa853b`. Prior to base includes several changes, including batch construction. Only base to candidate isolates the one-layout token count cache. All use the same Python 3.13.5 arm64 environment on Darwin 25.3.0 with 14 logical CPUs and the same locked tokenizer.

<!-- begin jev-cpu -->

| Groups | Cap | Source | Version | Prep | First | p50 | p95 | p99 | Plans/s | Peak MiB |
| ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 1440 | plain | prior | 0.0009 | 3.7213 | 3.4112 | 3.7635 | 4.1689 | 286.8 | 122.20 |
| 8 | 1440 | plain | base | 0.0013 | 3.1456 | 2.9158 | 3.2022 | 3.4062 | 338.1 | 121.41 |
| 8 | 1440 | plain | candidate | 0.0011 | 3.1567 | 2.9138 | 3.1888 | 3.3620 | 338.1 | 120.81 |
| 8 | 1440 | prepared | prior | 1.4732 | 2.3518 | 2.1127 | 2.3660 | 2.5243 | 465.1 | 118.64 |
| 8 | 1440 | prepared | base | 1.5202 | 1.9331 | 1.6495 | 1.8655 | 1.9644 | 595.9 | 121.05 |
| 8 | 1440 | prepared | candidate | 1.5305 | 1.8122 | 0.2916 | 0.3508 | 0.4708 | 3,325.2 | 119.67 |
| 8 | 4096 | plain | prior | 0.0011 | 2.0340 | 1.7115 | 1.9430 | 2.2360 | 568.9 | 117.83 |
| 8 | 4096 | plain | base | 0.0010 | 1.9455 | 1.5962 | 1.8129 | 1.9447 | 612.4 | 119.45 |
| 8 | 4096 | plain | candidate | 0.0011 | 1.9033 | 1.6153 | 1.8685 | 1.9495 | 606.0 | 121.12 |
| 8 | 4096 | prepared | prior | 1.4222 | 0.5427 | 0.4125 | 0.4869 | 0.5478 | 2,366.7 | 119.70 |
| 8 | 4096 | prepared | base | 1.3973 | 0.4733 | 0.3237 | 0.4247 | 0.5067 | 2,976.4 | 117.39 |
| 8 | 4096 | prepared | candidate | 1.4672 | 0.5050 | 0.3228 | 0.4041 | 0.5279 | 2,978.6 | 117.98 |
| 32 | 1440 | plain | prior | 0.0023 | 14.1515 | 13.6336 | 14.1320 | 14.2962 | 73.1 | 126.41 |
| 32 | 1440 | plain | base | 0.0022 | 12.4982 | 11.7312 | 12.2330 | 12.4390 | 85.0 | 124.64 |
| 32 | 1440 | plain | candidate | 0.0024 | 11.9980 | 11.9055 | 12.4272 | 12.7408 | 84.1 | 125.22 |
| 32 | 1440 | prepared | prior | 5.4095 | 8.6878 | 8.4024 | 8.8292 | 9.0297 | 118.7 | 125.05 |
| 32 | 1440 | prepared | base | 5.5176 | 6.6939 | 6.6025 | 7.0470 | 7.6785 | 150.2 | 123.44 |
| 32 | 1440 | prepared | candidate | 5.3587 | 6.7637 | 1.0597 | 1.2201 | 1.3175 | 924.0 | 123.62 |
| 32 | 4096 | plain | prior | 0.0022 | 7.1195 | 6.9173 | 7.3268 | 7.6969 | 143.6 | 119.61 |
| 32 | 4096 | plain | base | 0.0024 | 7.3893 | 6.7820 | 7.2254 | 7.5883 | 146.8 | 124.41 |
| 32 | 4096 | plain | candidate | 0.0022 | 7.0233 | 6.7887 | 7.3068 | 7.4696 | 146.2 | 121.30 |
| 32 | 4096 | prepared | prior | 5.2932 | 1.9540 | 1.7788 | 2.0045 | 2.1503 | 551.5 | 124.39 |
| 32 | 4096 | prepared | base | 5.4657 | 1.7834 | 1.5433 | 1.7977 | 1.9447 | 634.1 | 123.94 |
| 32 | 4096 | prepared | candidate | 5.4427 | 1.6975 | 1.5349 | 1.7750 | 1.9079 | 635.4 | 122.62 |
| 96 | 1440 | plain | prior | 0.0038 | 42.1237 | 41.1506 | 42.4733 | 43.6660 | 24.3 | 141.33 |
| 96 | 1440 | plain | base | 0.0043 | 36.1013 | 35.5609 | 36.4964 | 41.2763 | 28.1 | 136.97 |
| 96 | 1440 | plain | candidate | 0.0043 | 35.9103 | 35.4597 | 36.3959 | 37.2890 | 28.3 | 134.59 |
| 96 | 1440 | prepared | prior | 15.6737 | 25.5698 | 25.3248 | 26.2018 | 28.0602 | 39.4 | 143.77 |
| 96 | 1440 | prepared | base | 15.9562 | 20.5430 | 19.8599 | 20.6090 | 21.1817 | 50.3 | 129.25 |
| 96 | 1440 | prepared | candidate | 15.8695 | 20.6931 | 3.2564 | 3.7677 | 3.9093 | 302.0 | 135.61 |
| 96 | 4096 | plain | prior | 0.0035 | 20.9827 | 21.0033 | 21.9696 | 22.7228 | 47.7 | 134.28 |
| 96 | 4096 | plain | base | 0.0045 | 20.7469 | 20.1713 | 21.2100 | 23.4176 | 49.4 | 136.73 |
| 96 | 4096 | plain | candidate | 0.0040 | 21.2425 | 20.3278 | 21.1103 | 22.3127 | 49.1 | 134.28 |
| 96 | 4096 | prepared | prior | 15.8280 | 5.8123 | 5.4268 | 5.8976 | 6.2813 | 182.5 | 131.09 |
| 96 | 4096 | prepared | base | 16.0667 | 5.2249 | 4.7195 | 5.1920 | 5.7218 | 209.2 | 126.11 |
| 96 | 4096 | prepared | candidate | 16.8226 | 5.0417 | 4.7358 | 5.2866 | 5.7213 | 207.7 | 132.23 |

<!-- end jev-cpu -->

</details>

### Growing history and cache exposure

Each worker appended one exchange per step for 96 steps and changed tasks every 16. Columns show the median of three whole-run phase totals in ms. Compressed planning used a cap of 1,440. Full selection and verification were **separate no-scoring operations** with a one-million-token ceiling. They measure the cost of a complete recount and audit. The cost after live Jev scoring remains unknown. The last column counts raw plain-list append readings below clock resolution across all three workers. No missing or zero time was imputed.

<!-- begin jev-growth -->

| Source | Version | Append | Plan | Full select | Full verify | Sub-tick appends |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| plain | prior | 0.033 | 1955.369 | 1469.480 | 1452.211 | 1 |
| plain | base | 0.042 | 1732.485 | 1485.350 | 1480.465 | 0 |
| plain | candidate | 0.033 | 1702.892 | 1458.477 | 1449.903 | 3 |
| prepared | prior | 17.121 | 1202.287 | 717.664 | 707.568 | 0 |
| prepared | base | 17.302 | 951.767 | 717.104 | 706.773 | 0 |
| prepared | candidate | 17.022 | 177.524 | 718.655 | 713.779 | 0 |

<!-- end jev-growth -->

All 18 growth workers had identical plan, full output and audit traces. A hypothetical 64-entry exact-batch LRU would miss 116 of 1,200 cold requests. Even that exceeds the default session lifetime limit of 64 attempts. A real session would stop earlier. The 96 **full** views summed to 7,960,464 input tokens including schemas. Their consecutive stdin prefixes shared 7,787,055 local tokens in aggregate. The schema and provider wrapping are outside that prefix count. No cache hits, writes, eviction, billing, physical Jev time or completed tasks were observed.

**Failed attempts retained.** [V10](../evidence/jev-planning-v10-failure.json) stopped before timing because two aliases for one directory compared unequal. [V10.1](../evidence/jev-planning-v10.1-failure.json) completed the workers but rejected three zero-duration plain-list increments. V10.2 verifies filesystem identity and requires positive total append time per worker, preserving all individual readings and counting sub-clock increments. It used a complete new series. No worker or sample was copied between series.

## Would two pages help?

**V12.** [Frozen follow-up](../evidence/jev-pages-v12-plan.json) · [Enumeration](page_pairs.py) · [Paired results](../evidence/jev-pages-v12.json). The V9 failure cases motivated an exhaustive check of two related designs, each compared with the single-page rule. We reused the same 432 constructed obligations. These are upper bounds with perfect knowledge of which spans matter, never Jev predictions. “Gains” are previously impossible requirements made feasible. “Losses” are the reverse. Both and neither are the two kinds of ties.

<!-- begin jev-pairs -->

| Design | Cap | Gains | Losses | Both | Neither | Δ points | Relative |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| pair | 512 | 0 | 0 | 60 | 84 | +0.00 | +0.00% |
| pair | 896 | 16 | 0 | 78 | 50 | +11.11 | +20.51% |
| pair | 1600 | 0 | 0 | 84 | 60 | +0.00 | +0.00% |
| pair | all | 16 | 0 | 222 | 194 | +3.70 | +7.21% |
| narrow | 512 | 48 | 0 | 60 | 36 | +33.33 | +80.00% |
| narrow | 896 | 66 | 0 | 78 | 0 | +45.83 | +84.62% |
| narrow | 1600 | 60 | 0 | 84 | 0 | +41.67 | +71.43% |
| narrow | all | 174 | 0 | 222 | 36 | +40.28 | +78.38% |

<!-- end jev-pairs -->

- **Pair** joins at most two of the current pages while preserving every sibling, original source order and exact gaps. Feasibility increased from 222 to 238 of 432. All 16 gains occurred at 896 tokens. The smallest and largest caps gained nothing. Identical traffic, but 3,342 combinations for the oracle to consider instead of 224.
- **Narrow** halves page width first. Feasibility rose to 396 of 432, with 36 unresolved separate-tool dependencies. Across the 12 plans counted once, requests grew from 34 to 64 and bytes from 317,297 to 494,036. Local request tokens rose from 110,617 to 155,604. The oracle considered 12,770 combinations. The enumeration runs only in the offline analysis.

**Decision.** Neither design met the joint requirement of at least ten points at every cap, no regressions and at most 25% growth in both requests and bytes. At 1,600 tokens the current method selects much wider pages than at 896. More reader space can therefore leave little room for another page. Narrowing the view makes composition easier at the cost of more questions. Keep the production refusal. Do not infer that a real ranker could find the correct two pages among the alternatives.

## When larger batches cost more

**V13.** [Design](../evidence/jev-batches-v13-plan.json) · [Unsent traces](../evidence/jev-batches-v13.json) · [Accounting](batch_cost.py). This experiment checks the assumption that minimizing requests at each turn minimizes total traffic. The maximum of 16 questions is a research comparison only. Product plans allow one through eight. No response was generated or replayed.

On the 96-step paged log trace, 16 reduced cold requests from 1,200 to 1,078 but increased projected physical attempts with reuse from 116 to 124. Local tokens sent on cache misses would rise by 13.0%. The request byte ceiling explains the reversal. At the fifth step, ten pages form batches of eight and two with the default. The first eight are reusable. At the larger ceiling, the ninth page joins the first batch but the tenth does not fit. Both bodies have changed. This split recurred on 11 non-switch steps. Some other turns required fewer requests, but not enough to offset the extra work.

With short messages, the larger maximum saved two incremental requests while increasing local token exposure by 74.9%. With whole results under the wider reader cap, the wire limit made both configurations identical. **Keep the current maximum.** None of this proves that eight is universally optimal. Different shared states may elicit different scores.

<!-- begin jev-batches -->

| Cap | Max | Supported | Missing | Cold requests | Warm requests | Warm bytes | Warm local tokens | Reserve USD | First stop |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 280 | 1 | 34 | 0 | 577 | 64 | 31,640 | 7,104 | 0.1762 | — |
| 280 | 4 | 34 | 0 | 154 | 36 | 46,257 | 9,930 | 0.0991 | — |
| 280 | 8 | 34 | 0 | 83 | 31 | 68,943 | 14,621 | 0.0853 | — |
| 280 | 16 | 34 | 0 | 47 | 29 | 121,677 | 25,579 | 0.0798 | — |
| 1440 | 1 | 32 | 64 | 1,056 | 96 | 260,016 | 101,120 | 0.2642 | 17 |
| 1440 | 4 | 96 | 0 | 2,352 | 152 | 1,353,592 | 529,840 | 0.4184 | 49 |
| 1440 | 8 | 96 | 0 | 1,200 | 116 | 1,685,112 | 660,352 | 0.3193 | 53 |
| 1440 | 16 | 96 | 0 | 1,078 | 124 | 1,905,418 | 746,527 | 0.3413 | 50 |
| 4096 | 1 | 64 | 32 | 2,077 | 128 | 566,616 | 230,960 | 0.3523 | 33 |
| 4096 | 4 | 96 | 0 | 1,198 | 114 | 1,384,404 | 566,644 | 0.3138 | 55 |
| 4096 | 8 | 96 | 0 | 968 | 110 | 1,583,382 | 648,326 | 0.3028 | 58 |
| 4096 | 16 | 96 | 0 | 968 | 110 | 1,583,382 | 648,326 | 0.3028 | 58 |

<!-- end jev-batches -->

The 280-token trace has 34 decisions, a changed task and a return. Each log trace has 96 decisions with a switch every 16. The warm scenario assumes every previous request succeeded, a session-local 64-entry LRU and completion in manifest order. Totals include **all supported prefixes**, even past the first stop under the default 64-attempt session limit. “First stop” is the first one-based step that would exceed that lifetime limit. The reservation column uses the higher price for 65,536 tokens per attempt across the entire hypothetical trace. This is a conservative exposure bound. Actual usage and cost are unavailable.

Single-question plans exceed the 64-request **per-decision** limit after step 32 on paged logs and after step 64 on whole logs. Those missing decisions have no score or cost outcome. Never compare these partial totals to full traces. The raw record compares only common supported steps. Timing, actual cache reads, score quality and reader behavior are outside this experiment.

## Later measurements

[V14–V30](MEASURED.md) include real Jev usage, request and decision latency, adverse controls and reader outcomes. The [V31–V34 diagnostics](MEASURED.md#local-processing-and-pressure) include frozen reply replay and fresh local timings. The V13 size-16 condition was a hypothetical greedy batching policy. The shipped `"joint"` option requires a single judgment over all views. It cannot split an oversized state into two batches.

## Reproduction

Run from the repository root with complete history after `uv sync --locked`. [V11 workflows](../examples/README.md) have their own [plan](../evidence/jev-workflows-v11-plan.json) and [sanitized handoffs](../evidence/jev-workflows-v11.json). The tests compare them to the production examples and the corresponding frozen inputs.

```sh
.venv/bin/python -m research.provenance
.venv/bin/python -m research.tables --check
.venv/bin/python -m research.plot --check
.venv/bin/python -m pytest -q
```

For a new local CPU profile only, use `.venv/bin/python -m research.planning /tmp/jev-planning-new` with a **new** directory. Workers import the three measured Git trees under an offline process guard. A new profile records its own driver revision, environment, timings and digests. Keep partial directories private. Never replace the pinned evidence with a fresh timing run.
