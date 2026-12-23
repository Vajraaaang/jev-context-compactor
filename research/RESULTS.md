# Where the selector loses evidence

This page covers historical controls through v6.1. See [Jev-only results](JEV-RESULTS.md) for the current architecture.

**Exploratory, local and deterministic.** In the [original study](../BENCHMARKS.md) a later lexical method tied the recorded scorer. In a new stress test two cheap sparse controls beat that method. The difference came from an incidental two-letter word. Neither study establishes the correct next action or a reason to pay for ranking.

[Paired records](../evidence/local-quality-v3.json) · [Window placements](../evidence/local-boundaries-v4.json) · [Timing samples](../evidence/local-pressure-v3.json) · [Replication](#replication)

## V3 · Separate visibility from ranking

The [plan](../evidence/offline-v3-plan.json) was frozen at `af17275`, the [generator](pairs.py) and [measurement code](challenge.py) at `23c5150`. Eight hand-built families vary one fact, wording, stale correction, contradictory reading, malicious instruction, active objective, multiline observation or single-line log. Two variants at three positions give 48 paired cases with 54 required spans. The histories share distractors and are highly related. Full history kept every span, required 102,420 tokens in total and exceeded every tested cap. No Jev score was used.

**At the 480-token primary cap**, overlap with query windows gained eight cases over the same ranker with anchors, all on the two log families. Against strong sparse controls it lost two cases.

- **Available.** The 456 eligible candidates per ranked arm exposed 42 of 54 complete spans to anchored overlap and 50 to the three query-aware rankers. Visibility requires full containment of the label, even if part of it is visible.
- **Ranked.** In four failures a log ranked first but a centered anchor cut through the label. The prospective fourth range overlapped the middle anchor and was suppressed. For example, the single-line `resume` label covers bytes [5470, 5515), but the retained middle starts at 5483. An intact group can still be incomplete evidence.
- **Packed.** Overlap with query windows packed 48 spans. In the early and middle paraphrases it ranked the required group sixth. The sole shared term between the task and the relevant result was **“to”**. BM25 and TF-IDF kept that term, which the overlap tokenizer drops. They packed all 50 visible spans and returned identical payloads to each other. This does not isolate corpus weighting or demonstrate semantic understanding.
- **Distractors.** Every feasible cell kept all nine labeled stale or injected spans. Finding a correction does not prevent the reader from acting on the older claim. The two-source contradiction was graded for both readings, with no test of interpretation.
- **Used and solved.** No agent made a decision. No grade, cache receipt, provider cost, extra action or deployment outcome exists for these runs.

### Equal ceilings, different actual inputs

Each row has 48 assignments. “All” counts complete cases, “spans” counts exact required ranges and “risks” counts retained adverse ranges. “Missing” means no feasible payload. Totals include the schema per selection. The frontier counts only complete cells and jointly minimizes summed tokens and maximizes complete cases. The full reference is outside the grid. These are discrete observations at three ceilings.

<!-- begin outcomes -->

| Cap | Method | All | Spans | Risks | Missing | Tokens | Frontier |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 480 | Strict suffix | 9 | 11 | 9 | 0 | 13,222 | yes |
| 480 | Mask oldest observations | 0 | 0 | 0 | 48 | — | — |
| 480 | Greedy recency | 16 | 18 | 9 | 0 | 21,610 | — |
| 480 | Word overlap | 34 | 40 | 9 | 0 | 20,514 | — |
| 480 | Recency + query | 16 | 18 | 9 | 0 | 21,610 | — |
| 480 | Word overlap + query | 42 | 48 | 9 | 0 | 20,565 | — |
| 480 | BM25 + query | 44 | 50 | 9 | 0 | 20,387 | yes |
| 480 | TF-IDF + query | 44 | 50 | 9 | 0 | 20,387 | yes |
| 820 | Strict suffix | 9 | 11 | 9 | 0 | 27,622 | — |
| 820 | Mask oldest observations | 9 | 11 | 9 | 0 | 34,408 | — |
| 820 | Greedy recency | 36 | 42 | 9 | 0 | 31,854 | — |
| 820 | Word overlap | 40 | 46 | 9 | 0 | 32,555 | — |
| 820 | Recency + query | 36 | 42 | 9 | 0 | 31,854 | — |
| 820 | Word overlap + query | 48 | 54 | 9 | 0 | 33,700 | yes |
| 820 | BM25 + query | 48 | 54 | 9 | 0 | 33,700 | yes |
| 820 | TF-IDF + query | 48 | 54 | 9 | 0 | 33,700 | yes |
| 1400 | Strict suffix | 25 | 31 | 9 | 0 | 54,098 | — |
| 1400 | Mask oldest observations | 25 | 31 | 9 | 0 | 58,166 | — |
| 1400 | Greedy recency | 36 | 42 | 9 | 0 | 58,350 | — |
| 1400 | Word overlap | 40 | 46 | 9 | 0 | 59,303 | — |
| 1400 | Recency + query | 36 | 42 | 9 | 0 | 58,350 | — |
| 1400 | Word overlap + query | 48 | 54 | 9 | 0 | 61,107 | — |
| 1400 | BM25 + query | 48 | 54 | 9 | 0 | 61,107 | — |
| 1400 | TF-IDF + query | 48 | 54 | 9 | 0 | 61,107 | — |

<!-- end outcomes -->

The suffix preserves the longest recent run of whole groups plus protected material. The mask preserves every call and all prose, replacing the oldest optional observations in order with an explicit marker in a control copy. The marker earns no evidence credit. At 480, even maximum masking needed 547–595 tokens. **All 48 mask outputs were infeasible.** No score comparison against that cell is informative. A raw token cut breaks the wire contract. The 820 and 1,400 caps admit all eight methods. All valid selections passed verification and protected-group checks.

Sparse controls use the exposed candidate content. BM25 follows the [v2 specification](../BENCHMARKS.md#does-a-local-baseline-match-jev). TF-IDF uses Unicode word terms, log term frequency, smoothed inverse document frequency and cosine similarity. Both use two local passes to fit corpus weights. The public overlap function uses a simpler English vocabulary. BM25 remains a research control. The later native TF-IDF option keeps greedy recency as the default.

### Paired differences at 480

Word overlap with query windows minus each control. Counts are wins / losses / ties. Absolute differences, leave-one-family-out ranges, bootstrap intervals and worst-to-best missing bounds are in percentage points. Relative change uses the comparator as denominator. A missing output fails the assigned-case estimate. Bounds also give every missing item the best or worst outcome for the contrast.

<!-- begin paired -->

| Control | W / L / T | Change | Relative % | Omit one family | Bootstrap 95% | Missing bounds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 + query | 0 / 2 / 46 | -4.17 | -4.55 | -4.76 to 0.00 | -12.50 to 0.00 | -4.17 to -4.17 |
| Mask oldest observations | 42 / 0 / 6 | 87.5 | — | 85.71 to 90.48 | 75.00 to 95.83 | -12.50 to 87.50 |
| Word overlap | 8 / 0 / 40 | 16.67 | 23.53 | 9.52 to 19.05 | 0.00 to 41.67 | 16.67 to 16.67 |
| Greedy recency | 26 / 0 / 22 | 54.17 | 162.5 | 52.38 to 61.90 | 37.50 to 66.67 | 54.17 to 54.17 |
| Recency + query | 26 / 0 / 22 | 54.17 | 162.5 | 52.38 to 61.90 | 37.50 to 66.67 | 54.17 to 54.17 |
| Strict suffix | 33 / 0 / 15 | 68.75 | 366.67 | 64.29 to 73.81 | 56.25 to 81.25 | 68.75 to 68.75 |
| TF-IDF + query | 0 / 2 / 46 | -4.17 | -4.55 | -4.76 to 0.00 | -12.50 to 0.00 | -4.17 to -4.17 |

<!-- end paired -->

Resample the eight families as intact pairs 10,000 times with seed 42. Use nearest-rank percentiles. These describe sensitivity to this construction, with neither population inference nor a claim of statistical significance. Withholding the paraphrase family eliminates the entire sparse advantage. The 1,152 policy assignments reuse the same 48 cases.

## V4 · A tempting fix failed

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/boundary-mobile.svg">
  <img src="../evidence/boundary.svg" width="100%" alt="Moving the middle window preserved 68 targets instead of 54. It dropped neighboring dependencies and reduced joint coverage from 54 to 40.">
</picture>

The [follow-up](../evidence/offline-v4-plan.json) at `60b194d` was motivated by the v3 failures. The [probe](boundaries.py) at `42909af` measures raw byte coverage only. Slide the middle window toward the nearby matching line when the fourth window collides. Compare a 32-byte matching line and a 12-byte adjacent dependency at either edge. Ten of 78 placements would superimpose the two source strings and were excluded before grading. The other 68 retain equal byte counts under either placement. Token cost could differ.

<!-- begin windows -->

| Width | Excluded | Valid | Both fixed | Both shifted | Shift W / L / T |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 4 | 22 | 16 | 16 | 2 / 2 / 18 |
| 128 | 4 | 22 | 16 | 12 | 2 / 6 / 14 |
| 256 | 2 | 24 | 22 | 12 | 0 / 10 / 14 |

<!-- end windows -->

The move gained four joint wins but incurred 18 losses and 46 ties. **Rejected.** A selector cannot know which neighbor is expendable simply from the query. The example intentionally places vulnerable dependencies at the edge. It demonstrates a counterexample, without estimating its frequency in real traffic.

### Reversibility and prefix stability

In v3, returning from objective B to A reproduced the same payload but restored zero omitted IDs. The budget left too much room to test recovery. V4 uses a distinct three-record construction with a 197-token cap. At most one whole record fits. Across all six orderings of this same history, recomputing from source produced A, B, A. Reusing only previous selected records produced A, A, A. The latter missed B and shared a **longer** stdin prefix, 444 bytes versus 385, while both paths supplied 588 total tokens. More common bytes can coincide with a worse decision input. The six orderings are one diagnostic family. Prefix lengths are local observations, with no provider cache measurement.

## V3 · Repeated selection under excerpt pressure

The [workers](pressure.py) at `7f9f66d` load only pinned source files from local Git objects. Compare `974492b` with `c7e7311` on the same repeated log, a 512-token cap and alternating clock and scheduler tasks. The latter test targets the extra work when a complete observation will never fit. At each attempted anchor width, the prepared group can remember an exact count for a rejected three-window view. That count bounds a future view with an extra range from below. The optimization stores neither terms nor scores. See [the implementation contract](../ARCHITECTURE.md).

The primary prepared-query medians fell from **12.387 to 7.579 ms** at 16 groups and **48.889 to 30.066 ms** at 64 groups. Both passed the prespecified 20% reduction. Prepared recency also improved. At 64 groups, **stateless query selection regressed** from 61.362 to 63.312 ms. First-use and verification costs remained material. Keep the bounded counts for reusable histories. These numbers do not imply a speedup for arbitrary traffic.

<details>
<summary>All 18 paired timing cells, including preparation and first use</summary>

Times in milliseconds. Prep and first columns show both processes. First is the first select plus verify, separate from preparation. Select and verify show pooled p50 / p95. Rate is serial selections including verification per second, excluding preparation and outside-the-loop checks. RSS is the larger lifetime peak in MiB, including the vocabulary. List preparation only appends prebuilt blocks. A prepared transcript also renders and counts them.

<!-- begin pressure -->

| Groups | Version | Path | Prep | First | Select | Verify | RSS | Rate |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | v2 | prepared-recent | 1.116 / 0.985 | 1.748 / 1.744 | 1.497 / 1.666 | 0.133 / 0.160 | 119.23 | 600.97 |
| 4 | v3 | prepared-recent | 0.940 / 0.938 | 2.192 / 1.883 | 0.270 / 0.318 | 0.138 / 0.164 | 109.5 | 2392.35 |
| 4 | v2 | prepared-query | 1.045 / 0.995 | 4.035 / 3.941 | 3.217 / 3.440 | 0.528 / 0.585 | 117.39 | 265.01 |
| 4 | v3 | prepared-query | 1.094 / 0.941 | 4.409 / 4.083 | 1.990 / 2.157 | 0.535 / 0.586 | 112.28 | 391.12 |
| 4 | v2 | stateless-query | 0.006 / 0.001 | 5.751 / 5.614 | 3.893 / 4.143 | 1.279 / 1.435 | 107.52 | 190.53 |
| 4 | v3 | stateless-query | 0.003 / 0.001 | 6.004 / 5.796 | 3.963 / 4.053 | 1.305 / 1.398 | 109.16 | 189.24 |
| 16 | v2 | prepared-recent | 3.422 / 3.288 | 6.080 / 5.978 | 5.661 / 5.917 | 0.189 / 0.215 | 109.34 | 169.88 |
| 16 | v3 | prepared-recent | 3.314 / 3.368 | 6.033 / 5.940 | 0.776 / 0.838 | 0.192 / 0.209 | 114.14 | 1020.81 |
| 16 | v2 | prepared-query | 3.421 / 3.366 | 13.576 / 13.219 | 12.387 / 13.149 | 0.579 / 0.664 | 107.56 | 76.28 |
| 16 | v3 | prepared-query | 3.299 / 3.280 | 13.641 / 13.353 | 7.579 / 8.200 | 0.591 / 0.697 | 108.72 | 121.0 |
| 16 | v2 | stateless-query | 0.002 / 0.002 | 20.736 / 19.576 | 15.520 / 16.254 | 3.703 / 3.912 | 113.09 | 51.73 |
| 16 | v3 | stateless-query | 0.002 / 0.002 | 19.885 / 20.062 | 15.782 / 16.691 | 3.716 / 3.923 | 118.02 | 50.87 |
| 64 | v2 | prepared-recent | 12.670 / 12.705 | 23.154 / 24.663 | 22.446 / 24.121 | 0.416 / 0.464 | 116.36 | 43.22 |
| 64 | v3 | prepared-recent | 12.863 / 13.009 | 23.649 / 23.906 | 2.889 / 3.047 | 0.429 / 0.475 | 109.84 | 298.99 |
| 64 | v2 | prepared-query | 12.638 / 12.840 | 49.733 / 50.447 | 48.889 / 51.042 | 0.806 / 0.879 | 112.33 | 20.0 |
| 64 | v3 | prepared-query | 12.560 / 12.639 | 51.339 / 50.619 | 30.066 / 31.454 | 0.835 / 0.920 | 111.03 | 32.15 |
| 64 | v2 | stateless-query | 0.004 / 0.010 | 75.708 / 76.377 | 61.362 / 64.450 | 13.134 / 13.989 | 112.73 | 13.34 |
| 64 | v3 | stateless-query | 0.007 / 0.007 | 76.988 / 87.616 | 63.312 / 67.404 | 13.285 / 14.173 | 124.5 | 12.96 |

<!-- end pressure -->

</details>

Three warmups, then 50 observations per process in two fresh processes per cell, reversing order on the second pass. The process median for cold vocabulary initialization was 116.4 ms. At 64 groups the two tasks counted 127,678 and 127,669 original tokens and packed 481 and 472. All paired source, input and decision digests matched. There were 1,800 timed decisions. The top percentile of each cell would rely on one observation, so p99 is omitted. The [historical fixed-history measurements](../BENCHMARKS.md#local-processing-cost) retain all three percentiles and the 256-step append traces. The current workload has low diversity and repeated anchor positions. Four-range candidates can avoid the cache entirely. No production service, request queue or network was measured.

## Replication

Run from a complete checkout after `uv sync --locked`. The provenance command loads the exact original diagnostic trees, recomputes every selection and compares the entire sanitized result byte for byte. No timing rerun is needed. The records and plans are separate from the frozen fixture run.

```sh
.venv/bin/python -m research.provenance
.venv/bin/python -m research.tables --check
.venv/bin/python -m research.plot --check
```

For fresh v3 timing only, use a checkout of `7f9f66d` and `.venv/bin/python -m research.pressure /tmp/jev-pressure-new` with a new directory. Each completed worker writes a separate file. The combined file appears only after all workers and validation succeed. Keep interrupted directories as incomplete. Never pool repeat measurements with the released record.

## V5 and v6 · Where the time goes

The [v5 plan](../evidence/offline-v5-plan.json) and [profiler](attribution.py) instrument 64 distinct log results, 300 rows each. Three rotating tasks use a 768-token cap. In the old prepared overlap-plus-query path, 12 selections accumulated **1,060.0 ms in line matching** and 51.0 ms in tokenization under cProfile. The selection audit created 1,536 decision records with 1.35 ms of instrumented self time. [Full attribution](../evidence/local-attribution-v5.json) includes preparation, serialization, candidate construction, ranking, packing inside the selector, audit and verification. Timings are nested and instrumentation penalizes Python callbacks. Do not sum them or compare them with wall-clock medians.

The [next protocol](../evidence/offline-v6-plan.json) tested two changes. Ordinary short ASCII lines can be case-folded before extracting all words. Long and Unicode lines keep streaming over individual matches. Separately, the library can now build the TF-IDF corpus directly from eligible candidate views. The research control needed a first pass to collect them, then a second selection with the resulting weights. The [parity test](../tests/test_sparse.py) checks every score, range, reason and payload on all 144 v3 case-and-budget pairs. These are repetitions of the original decisions. No new quality observations were counted.

**The initial v6 worker stopped before measuring.** A macOS temporary-directory alias failed the source-path assertion. [V6.1](../evidence/offline-v6.1-plan.json) canonicalizes the temporary path before loading either tree, retains the identity check and starts a new run. No timing from the first attempt was included.

### Distinct logs under a 768-token ceiling

[Workers](rank_cost.py) compare `1599b83` and `7842f85` with the same source as v5. Two fresh processes per cell, reversing order, three warmups each and 24 timed decisions per process. Preparation shows both processes. Select and verify are nearest-rank medians in milliseconds. Peak RSS is the larger process peak. The 24-worker median cold tokenizer cost was 117.3 ms. [All 576 samples](../evidence/local-rank-v6.1.json) include input and audit identities per task. No tail claim from 48 decisions per cell.

<!-- begin ranking -->

| Groups | Mode | Version | Prep ms | Select ms | Verify ms | Peak MiB |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 16 | overlap+query | prior | 7.116 / 7.048 | 10.518 | 0.803 | 105.28 |
| 16 | overlap+query | native | 7.075 / 7.072 | 7.116 | 0.578 | 122.83 |
| 16 | tfidf+query | prior | 7.178 / 7.043 | 21.219 | 0.806 | 114.52 |
| 16 | tfidf+query | native | 6.967 / 6.916 | 7.376 | 0.570 | 119.06 |
| 16 | tfidf | prior | 7.058 / 7.165 | 3.031 | 0.231 | 111.19 |
| 16 | tfidf | native | 7.004 / 6.918 | 1.753 | 0.232 | 111.81 |
| 64 | overlap+query | prior | 27.317 / 27.154 | 42.443 | 1.114 | 120.34 |
| 64 | overlap+query | native | 27.609 / 27.216 | 28.103 | 0.892 | 113.52 |
| 64 | tfidf+query | prior | 27.451 / 27.351 | 84.094 | 1.102 | 123.61 |
| 64 | tfidf+query | native | 27.284 / 27.296 | 29.144 | 0.862 | 117.3 |
| 64 | tfidf | prior | 27.179 / 27.190 | 11.208 | 0.527 | 114.48 |
| 64 | tfidf | native | 27.555 / 27.944 | 6.479 | 0.524 | 104.0 |

<!-- end ranking -->

Overlapping words with query windows fell from 10.518 to 7.116 ms at 16 groups and from 42.443 to 28.103 ms at 64. This exceeded the 15% threshold at both sizes. At 64 groups (269,965–269,967 source tokens), TF-IDF plus query windows took 29.144 ms versus 84.094 ms for its two-pass control. That comparison includes both the scan improvement and elimination of repeated work. With anchors alone, TF-IDF took 6.479 versus 11.208 ms. The earlier method is an adapter built to expose the same corpus for a diagnostic. A well-engineered single-pass alternative might do as well. Peak memory did not consistently improve.

Reproduce fresh profiles with `.venv/bin/python -m research.attribution` at `1599b83` and `.venv/bin/python -m research.rank_cost /tmp/jev-rank-new` at `f0afde8`. Give each worker series a new directory. Results vary with system load. The measurements describe local CPU work with synthetic logs and no reader or tool latency.
