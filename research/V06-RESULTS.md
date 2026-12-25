# Does the new packet improve the result?

**Reject the experimental packer as a default replacement. Keep exact source verification.** The original v0.5 remained ahead of the new methods on 503 LongBench questions. The semantic gate frequently withheld correct answers, sometimes called incorrect answers supported, and cost more per correct answer. The [blinded long-input test](V06-RULER.md) also failed to show a clear advantage over v0.5. This page keeps the [pre-registration](V06-PLAN.md), [development ablation](../evidence/v06-longbench-analysis.json), [numerical records](../evidence/v06-longbench.json), [source trace](V06-CANDIDATE.md), [controlled perturbations](V06-CONTROLS.md) and [physical charges](../evidence/v06-development-usage.json) separate.

## LongBench v2 development ablation

Intact scored 272/503 against 281 for v0.5, 278 for v0.4 and 246 for BM25. It won 20 and lost 29 against v0.5. Its standalone bill was only $0.003835524 below v0.5 despite losing nine answers. Against BM25 the new method cost **51.87× per success**. Its margin of 5.17 percentage points had an adjusted domain interval of −1.07 to +17.07 points. The point estimate alone cannot justify the fee.

- **Preservation of successes.** Intact repaired 11 of the 47 BM25-only wins but retained just 62 of the 82 Jev-only wins. Fine repaired 17 and retained 53. The joint choice retained 63 and repaired ten. The predeclared cost screen selected Intact from the new methods. Neither clipping prevention nor finer units preserved all the evidence needed for a net improvement.
- **Joint.** Of 490 available packets, 386 permitted an additional comparison and two joint decisions were unavailable. Joint lost three answers overall versus Intact. It cost more. On the 50 code questions Intact and Joint each got 27 correct, tying BM25, against 28 for v0.5 and 15 for Fine.
- **Check.** The classifier chose comparison on 182 tasks, direct evidence on 151, links on 58, exhaustive evidence on 46, timing on 28 and exceptions on 25. Two exact verification envelopes exceeded their limit without any oversized send. The gate released 240 answers, of which 100 were wrong. Of the 272 correct answers without the gate, 132 were lost to withholding or unavailable checks. A wrong answer after positive support may reflect a reader error, an inadequate packet, or both. It is not itself proof of a false semantic judgment.
- **Recover.** Among 196 menu offers, Jev declined 135 and fetched 61. An extra two menus were infeasible. In 36 of the 61 fetched cases the prior forced answer was already correct. Five answers improved and eight deteriorated. Only 11 revised packets passed the fresh check. Six more correct answers were released than with Check alone. With mandatory support, the total was 146/503. Counting every forced answer as if support were irrelevant still gives only 269.
- **Combined.** Joint selection followed by checking and recovery fetched 59 times, 39 on packets already answering correctly. Five improved and seven deteriorated. It released 149 correct answers. If every forced answer had been returned it would have obtained 267, still below Intact. Coverage checking should remain an optional risk signal.

### Item 466

The [byte-level diagram and displacement table](V06-CANDIDATE.md#first-regression-longbench-ordinal-466) explain what each method retained. In the joint comparison the first-ranked read 12 was the anchor. Jev chose read 22 over read 2, so the packet stayed unchanged. The checker correctly identified a linked question but marked the premise, outcome and connection supported, each citing two observations. Neither complete copy of the inspected clue was present. No lookup was triggered. Fine did deliver the second explanation. Its answer was also wrong.

| Method | Correct | Total standalone USD | Observation |
| --- | ---: | ---: | --- |
| v0.5 | No | 0.002769039 | Middle omitted |
| v0.4 | Yes | 0.002738757 | Prior implementation |
| BM25 | Yes | 0.000088053 | Complete event retained |
| Intact | No | 0.002764125 | Confident error |
| Fine | No | 0.003627897 | Supporting explanation present |
| Joint | No | 0.002881914 | Same inclusion as Intact |
| Check or Recover | No | 0.003067848 | No gap identified |
| Combined | No | 0.003185637 | No gap identified |

### Reading the tables

There were **3,497 new physical calls for $0.313232136** in these four 4K batches. Each standalone deployment pays the full cost of the required score, diagnosis and recovery decisions. A diagnostic forced answer withheld by the gate is counted in physical work but excluded from its deployable reader bill. Charging even those answers increases Check to $2.812338606, Recover to $2.849562849 and Combined to $2.890484478. Warm means the exact score cache is present, with all subsequent judgments and reading still charged. The independent [2K result](V06-CANDIDATE.md#smaller-delivery-window-with-the-same-scoring-layout) is separate.

The original official parser grades the chosen letter on every available answer. Missing outcomes, including abstentions, earn zero. Per-method active time includes planning, packing, verification and the union of paid service intervals. The numeric data separate source adaptation, host CPU and post-hoc grading. Inter-stage pauses are not charged as rented infrastructure. The latency fields are milliseconds. RSS is a process high-water mark. A high-confidence choice had maximum returned probability at least 0.90. The main intervals resample paired domains or items 10,000 times with adjustment for ten contrasts. The incremental comparisons adjust for eight. Deltas and intervals are percentage points. Price thresholds in dollars per million hold accuracy and volumes fixed.

<!-- begin intact-development -->

| Method | N | Correct | Score | Missing | Selection inputs | Reader inputs | USD | USD / correct | Active s / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Intact | 503 | 272 | 54.08% | 13 | 126,604,184 | 2,205,532 | $2.705004036 | $0.009944868 | 11.02 |
| Fine | 503 | 268 | 53.28% | 31 | 122,266,956 | 2,276,729 | $2.615417385 | $0.009759020 | 19.04 |
| Joint | 503 | 269 | 53.48% | 15 | 128,682,307 | 2,189,898 | $2.748316305 | $0.010216789 | 12.08 |
| Check | 503 | 140 | 27.83% | 263 | 131,715,354 | 1,079,741 | $2.788696995 | $0.019919264 | 22.37 |
| Recover | 503 | 146 | 29.03% | 252 | 133,497,737 | 1,128,204 | $2.827144761 | $0.019364005 | 22.38 |
| Combined | 503 | 149 | 29.62% | 247 | 135,465,054 | 1,148,076 | $2.868875730 | $0.019254200 | 23.73 |
| v0.5 Jev | 503 | 281 | 55.86% | 12 | 126,604,184 | 2,388,176 | $2.708839560 | $0.009639998 | 10.43 |
| v0.4 Jev | 503 | 278 | 55.27% | 13 | 123,832,193 | 2,203,936 | $2.646758709 | $0.009520715 | 9.42 |
| BM25 | 503 | 246 | 48.91% | 0 | 0 | 2,246,127 | $0.047168667 | $0.000191743 | 0.60 |
| Suffix | 503 | 206 | 40.95% | 0 | 0 | 2,053,542 | $0.043124382 | $0.000209342 | 0.60 |
| Head + tail | 503 | 216 | 42.94% | 0 | 0 | 2,258,545 | $0.047429445 | $0.000219581 | 0.60 |

| Intact vs | Wins | Losses | Both | Neither | Δ pp | Bounds | Cluster CI | Adverse CI | Item CI | Break-even / M |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fine | 51 | 47 | 221 | 184 | +0.80 | -5.37 to +3.38 | -5.15 to +14.37 | -15.84 to +26.75 | -4.57 to +6.36 | ≥ $0.501619 |
| Joint | 13 | 10 | 259 | 221 | +0.60 | -2.39 to +3.18 | -0.50 to +2.10 | -12.55 to +13.12 | -1.99 to +3.38 | all prices |
| Check | 132 | 0 | 140 | 231 | +26.24 | -26.04 to +28.83 | +17.87 to +38.14 | -37.30 to +39.10 | +20.87 to +31.81 | ≤ $25.200107 |
| Recover | 126 | 0 | 146 | 231 | +25.05 | -25.05 to +27.63 | +17.87 to +36.36 | -37.30 to +38.49 | +19.68 to +30.42 | ≤ $24.733489 |
| Combined | 127 | 4 | 145 | 227 | +24.45 | -24.65 to +27.04 | +17.87 to +35.23 | -36.90 to +36.82 | +19.09 to +30.22 | ≤ $23.100149 |
| v0.5 Jev | 20 | 29 | 252 | 202 | -1.79 | -4.17 to +0.80 | -5.60 to +1.67 | -16.08 to +10.99 | -5.77 to +1.99 | ≥ $0.802169 |
| v0.4 Jev | 10 | 16 | 262 | 215 | -1.19 | -3.78 to +1.39 | -2.20 to +0.84 | -13.12 to +13.44 | -4.17 to +1.59 | no nonnegative price |
| BM25 | 71 | 45 | 201 | 186 | +5.17 | +5.17 to +7.75 | -1.07 to +17.07 | -1.07 to +20.47 | -0.60 to +11.13 | ≥ $9.563951 |
| Suffix | 118 | 52 | 154 | 179 | +13.12 | +13.12 to +15.71 | +7.03 to +24.68 | +7.03 to +26.78 | +6.16 to +20.08 | ≥ $5.254937 |
| Head + tail | 103 | 47 | 169 | 184 | +11.13 | +11.13 to +13.72 | +5.80 to +17.01 | +5.80 to +20.38 | +4.57 to +17.69 | ≥ $4.163557 |

| Method | p50 ms | p95 ms | CPU s | RSS MiB | Selector inflation | Reader inflation | Selection outputs | Reader outputs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Intact | 3,480.05 | 22,693.41 | 152.13 | 882.6 | 1.0753 | 1.0729 | 938,976 | 22,540 |
| Fine | 6,607.42 | 37,139.59 | 197.83 | 667.0 | 1.1550 | 1.0697 | 2,050,060 | 21,712 |
| Joint | 3,839.23 | 23,723.64 | 356.79 | 985.0 | 1.0751 | 1.0725 | 952,878 | 22,448 |
| Check | 3,653.31 | 22,822.31 | 152.89 | 985.0 | 1.0774 | 1.0832 | 1,075,735 | 11,040 |
| Recover | 3,913.20 | 23,618.78 | 240.93 | 1,024.4 | 1.0775 | 1.0825 | 1,101,177 | 11,546 |
| Combined | 4,257.40 | 26,234.62 | 466.35 | 1,024.4 | 1.0772 | 1.0848 | 1,112,721 | 11,776 |
| v0.5 Jev | 3,385.07 | 23,411.66 | 43.70 | 1,205.4 | 1.0753 | 1.0645 | 938,976 | 22,586 |
| v0.4 Jev | 3,029.44 | 19,719.96 | 21.20 | 1,205.4 | 1.0710 | 1.0746 | 970,010 | 22,540 |
| BM25 | 259.30 | 584.14 | 17.33 | 1,205.4 | — | 1.0766 | 0 | 23,138 |
| Suffix | 237.50 | 451.80 | 2.87 | 1,205.4 | — | 1.0963 | 0 | 23,138 |
| Head + tail | 241.48 | 487.19 | 3.59 | 1,205.4 | — | 1.0918 | 0 | 23,138 |

| Method | High-confidence wrong | High confidence | Error given high | Wrong and high / N | Extra judgments | Warm USD / correct | Warm s / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Intact | 41 | 149 | 27.52% | 8.15% | 0 | $0.000170280 | 0.85 |
| Fine | 34 | 151 | 22.52% | 6.76% | 0 | $0.000178400 | 0.87 |
| Joint | 40 | 153 | 26.14% | 7.95% | 386 | $0.000333191 | 1.80 |
| Check | 30 | 109 | 27.52% | 5.96% | 1,509 | $0.000928637 | 2.62 |
| Recover | 31 | 113 | 27.43% | 6.16% | 1,853 | $0.001153814 | 3.44 |
| Combined | 31 | 118 | 26.27% | 6.16% | 2,220 | $0.001410657 | 5.18 |
| v0.5 Jev | 39 | 148 | 26.35% | 7.75% | 0 | $0.000178476 | 0.59 |
| v0.4 Jev | 34 | 149 | 22.82% | 6.76% | 0 | $0.000166484 | 0.51 |
| BM25 | 34 | 117 | 29.06% | 6.76% | 0 | $0.000191743 | 0.60 |
| Suffix | 29 | 53 | 54.72% | 5.77% | 0 | $0.000209342 | 0.60 |
| Head + tail | 30 | 63 | 47.62% | 5.96% | 0 | $0.000219581 | 0.60 |

### Incremental value

| Change | Compared with | Wins | Losses | Cluster CI | Adverse CI | Change in USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Check | Intact | 0 | 132 | -38.14 to -18.20 | -39.10 to +37.14 | $0.083692959 |
| Combined | Joint | 0 | 120 | -34.85 to -18.12 | -36.48 to +37.14 | $0.120559425 |
| Combined | Recover | 9 | 6 | -0.48 to +2.26 | -68.60 to +68.99 | $0.041730969 |
| Fine | Intact | 47 | 51 | -14.37 to +5.15 | -26.75 to +15.36 | $-0.089586651 |
| Intact | v0.5 Jev | 20 | 29 | -5.32 to +1.59 | -15.61 to +10.83 | $-0.003835524 |
| Joint | Intact | 10 | 13 | -2.06 to +0.48 | -13.12 to +12.55 | $0.043312269 |
| Recover | Check | 6 | 0 | +0.00 to +3.93 | -69.38 to +70.93 | $0.038447766 |
| Recover | Intact | 0 | 126 | -36.36 to -18.20 | -38.10 to +37.14 | $0.122140725 |

| Method | Checked | Claimed support | Then wrong | Lookup offered | Retrieved | Prior correct | Forced correct | Released correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Check | 488 | 240 | 100 | 0 | 0 | 0 | 272 | 140 |
| Recover | 488 | 251 | 105 | 196 | 61 | 36 | 269 | 146 |
| Combined | 487 | 256 | 107 | 189 | 59 | 39 | 267 | 149 |

### Preservation of prior wins

| Primary slice | N | Intact | Fine | Joint | Check | Recover | Combined |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 only | 82 | 62 | 53 | 63 | 32 | 33 | 33 |
| BM25 only | 47 | 11 | 17 | 10 | 2 | 2 | 3 |
| Other pairs | 374 | 199 | 198 | 196 | 106 | 111 | 113 |

<!-- end intact-development -->

## Full-context reference

The [three-arm study](V05-QWEN.md) and this follow-up use identical full inputs, instructions and one-token constrained decoding. All the original arms and assignments remain unchanged. The added treatment ran later. Time and packer costs include exact verification on the new host, so CPU and runtime differences can include implementation and ordering effects. All cold selector charges are from the original paid requests. No fee was incurred to run Qwen. The [calculator](v05/economics.html) models token and hourly prices separately.

At 16K the [four-way comparison](../evidence/v06-qwen-16k-analysis.json) has 15 questions and no code. Intact tied v0.5 with nine correct, improving two answers and losing two. It used 4.41% fewer native inputs and about 5.01% less metered time per success. The full reader got seven and BM25 six. Against full, the domain interval for accuracy starts at zero and the item interval reaches −20 points. There is no independent win here. Fourteen additional model decisions took 397.22 seconds, with one exact BM25 reuse. Readiness took 52.72 seconds. All 798 monitor observations were normal with no new swap-out. The [record](../evidence/v06-qwen-16k.json) includes all measurements.

Each arm gets an equal share of observed startup, failed loads and other monitored overhead across the two runs. That allocation differs from the three-arm table. Reader counts generation intervals alone. Ready adds fresh planning and the observed score request span. Metered adds the overhead share. Continuous allocation also includes gaps within the study sessions. Unrelated work between the two studies is excluded. Warm removes the network cost and time of the original scores. Timing intervals are percentages with undefined per-success ratios counted separately. Qwen supplied only a letter, so it has no observable answer probability for the high-confidence metric.

<!-- begin matched-local -->

### 16K · 15 questions

| Method | N | Correct | Score | Missing | Selection inputs | Reader inputs | USD | USD / correct | Active s / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 15 | 7 | 46.67% | 0 | 0 | 198,268 | $0.000000000 | $0.000000000 | 203.10 |
| BM25 | 15 | 6 | 40.00% | 0 | 0 | 59,514 | $0.000000000 | $0.000000000 | 68.75 |
| v0.5 Jev | 15 | 9 | 60.00% | 0 | 238,073 | 64,537 | $0.004999533 | $0.000555504 | 51.57 |
| Intact | 15 | 9 | 60.00% | 0 | 238,073 | 61,690 | $0.004999533 | $0.000555504 | 48.48 |

| Intact vs | Wins | Losses | Both | Neither | Δ pp | Bounds | Cluster CI | Adverse CI | Item CI | Break-even / M |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 3 | 1 | 6 | 5 | +13.33 | +13.33 to +13.33 | +0.00 to +25.00 | +0.00 to +25.00 | -20.00 to +46.67 | ≥ $0.025874 |
| BM25 | 3 | 0 | 6 | 6 | +20.00 | +20.00 to +20.00 | +0.00 to +30.00 | +0.00 to +30.00 | +0.00 to +46.67 | ≥ $0.181267 |
| v0.5 Jev | 2 | 2 | 7 | 4 | +0.00 | +0.00 to +0.00 | -10.00 to +25.00 | -10.00 to +25.00 | -33.33 to +33.33 | ≥ $0.000000 |

| Method | p50 ms | p95 ms | CPU s | RSS MiB | Selector inflation | Reader inflation | Selection outputs | Reader outputs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 93,482.64 | 122,876.92 | 145.21 | 14,901.9 | — | — | 0 | 15 |
| BM25 | 27,339.50 | 32,585.69 | 26.89 | 14,901.9 | — | — | 0 | 15 |
| v0.5 Jev | 30,684.26 | 34,472.94 | 27.91 | 14,901.9 | 1.1193 | — | 2,536 | 15 |
| Intact | 28,966.99 | 32,994.60 | 35.48 | 14,910.9 | 1.1193 | — | 2,536 | 15 |

| Intact vs | Basis | Inputs saved | Time saved | Time saved / correct | Break-even / h |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full | reader | 68.89% | 70.11% | 76.75% | ≥ $0.012829 |
| Full | ready | 68.89% | 69.31% | 76.13% | ≥ $0.012934 |
| Full | metered | 68.89% | 65.17% | 72.91% | ≥ $0.012699 |
| Full | continuous | 68.89% | 49.40% | 60.64% | ≥ $0.011573 |
| Full | warm | 68.89% | 65.91% | 73.48% | ≥ $0.000000 |
| BM25 | reader | -3.66% | -3.04% | 31.31% | ≥ $0.092919 |
| BM25 | ready | -3.66% | -5.78% | 29.48% | ≥ $0.098659 |
| BM25 | metered | -3.66% | -4.74% | 30.17% | ≥ $0.079094 |
| BM25 | continuous | -3.66% | -2.42% | 31.72% | ≥ $0.038377 |
| BM25 | warm | -3.66% | -2.53% | 31.65% | ≥ $0.000000 |
| v0.5 Jev | reader | 4.41% | 6.13% | 6.13% | ≥ $0.000000 |
| v0.5 Jev | ready | 4.41% | 5.99% | 5.99% | ≥ $0.000000 |
| v0.5 Jev | metered | 4.41% | 5.01% | 5.01% | ≥ $0.000000 |
| v0.5 Jev | continuous | 4.41% | 2.68% | 2.68% | ≥ $0.000000 |
| v0.5 Jev | warm | 4.41% | 5.12% | 5.12% | ≥ $0.000000 |

| Intact vs | Resampling | Metered time saved CI (%) | Per success CI (%) | Undefined draws |
| --- | ---: | ---: | ---: | ---: |
| Full | domain | +62.90 to +69.24 | +69.08 to +79.49 | 348 |
| Full | item | +62.36 to +67.47 | +49.18 to +88.33 | 1 |
| BM25 | domain | -9.34 to -2.07 | -4.35 to +47.29 | 348 |
| BM25 | item | -11.50 to +1.21 | -7.02 to +73.59 | 4 |
| v0.5 Jev | domain | +0.66 to +7.72 | -12.35 to +38.48 | 348 |
| v0.5 Jev | item | -0.03 to +10.16 | -89.36 to +49.32 | 0 |

<!-- end matched-local -->
