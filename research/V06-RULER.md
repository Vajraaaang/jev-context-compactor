# Intact on blinded RULER inputs

**Retain the traceability, reject the claim of an accuracy improvement.** On the same 130 questions, Intact got 79 full credits versus 78 for v0.5, 79 for v0.4 and 72 for BM25. Its official fractional score fell from 71.05% with v0.5 to 70.08%. Intact retained 250 of 340 target units, seven fewer than v0.5. Against v0.5 it won three full answers, lost two, and reduced native reader inputs by 48,020. The net gain of one answer disappeared in the fully prospective 32K–256K subset.

[Pre-registration](V06-PLAN.md) · [Complete original run](V05-RULER.md) · [New assignments](../evidence/v06-ruler.json) · [Paired statistics](../evidence/v06-ruler-analysis.json) · [Verifier](v06/ruler.py)

## How to interpret the comparison

Each of the 13 variants contributed the last two of four cases at each of five lengths. The 16K reader had already begun processing the original methods at the time of registration. No main answers or grades were inspected. The 104 higher-band cases had not begun local inference. Each arm used the same source, question, maximum generation length, pinned MLX model, temperature zero, 8K window and 4K serialized packet budget. No uncompressed reference fit. The original calibration and the other 130 cases of the main sweep are separate.

The analysis counts fractional match and full credit separately. Five missing Intact scores are the same unavailable observations as on v0.5. They stay in the denominator. Accuracy deltas and intervals are in percentage points, based on 10,000 paired draws from four categories with Bonferroni adjustment for five contrasts. The small number of categories limits confidence. Even the adjusted interval against BM25 changes from a lower bound of +0.24 points overall to −0.97 in the higher bands. Against v0.5 the lower bound with adverse missing outcomes is −10.20 points overall.

## Time and money

All 3,295 Intact scoring calls were exact receipt hits. The standalone selector cost was $0.355426869 including invalid work. There was no additional physical Jev charge. Of the 125 eligible reader prompts, 94 exactly matched a previously completed model input. Only 31 needed fresh inference, with 132,085 input and 904 output tokens. The extension took 1,019.18 s, including 53.65 s to readiness. Its 1,679 monitoring samples showed normal pressure and no new swap-out. At least 16.82 GiB remained free.

The tables attribute an exact reuse its original reader cost. Active seconds include preprocessing in the selector, generation and the union of score intervals. At 53.34 seconds per success, Intact was faster than v0.5 at 58.43 but slower than the existing v0.4 at 52.24. Assuming a complete score cache and fresh readers, the figures become 48.68, 53.70 and 48.04 respectively. A true reuse of the reader answer also avoids that inference.

Against BM25, break-even requires $5.286475 per million native inputs or $7.737648 per active host-hour, holding predictions and throughput fixed. An equal allocation of the extension's overhead and half of the main run's overhead adds 13.69 seconds per arm, giving $7.675848 per host-hour. These are two alternative sensitivities. No hourly fee was paid. At the measured external rates BM25 had zero dollar cost, and Intact could not win. There is no nonnegative active-hour price at which Intact beats v0.4 on these full credits.

<!-- begin intact-ruler -->

| Method | N | Correct | Score | Missing | Selection inputs | Reader inputs | USD | USD / correct | Active s / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Intact | 130 | 79 | 70.08% | 5 | 16,925,089 | 517,505 | $0.355426869 | $0.004499074 | 53.34 |
| v0.5 Jev | 130 | 78 | 71.05% | 5 | 16,925,089 | 565,525 | $0.355426869 | $0.004556755 | 58.43 |
| v0.4 Jev | 130 | 79 | 69.18% | 6 | 16,811,728 | 511,619 | $0.353046288 | $0.004468940 | 52.24 |
| BM25 | 130 | 72 | 62.21% | 0 | 0 | 532,926 | $0.000000000 | $0.000000000 | 55.44 |
| Suffix | 130 | 18 | 16.78% | 0 | 0 | 470,535 | $0.000000000 | $0.000000000 | 201.52 |
| Head + tail | 130 | 15 | 13.51% | 0 | 0 | 497,147 | $0.000000000 | $0.000000000 | 258.39 |

| Intact vs | Wins | Losses | Both | Neither | Δ pp | Bounds | Cluster CI | Adverse CI | Item CI | Break-even / M |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 3 | 2 | 76 | 49 | -0.97 | -4.82 to +2.87 | -4.20 to +9.57 | -10.20 to +9.57 | -5.26 to +3.77 | all prices |
| v0.4 Jev | 4 | 4 | 75 | 47 | +0.90 | -3.72 to +4.74 | -4.29 to +5.00 | -6.15 to +7.37 | -4.03 to +5.94 | no nonnegative price |
| BM25 | 13 | 6 | 66 | 45 | +7.87 | +7.87 to +11.72 | +0.24 to +24.54 | +0.24 to +24.54 | -0.45 to +16.50 | ≥ $5.286475 |
| Suffix | 64 | 3 | 15 | 48 | +53.29 | +53.29 to +57.14 | -4.29 to +72.79 | -4.29 to +78.56 | +41.53 to +64.71 | ≥ $0.229660 |
| Head + tail | 67 | 3 | 12 | 48 | +56.56 | +56.56 to +60.41 | +11.67 to +72.88 | +11.67 to +78.76 | +45.44 to +67.45 | ≥ $0.169186 |

| Method | p50 ms | p95 ms | CPU s | RSS MiB | Selector inflation | Reader inflation | Selection outputs | Reader outputs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Intact | 33,474.82 | 41,822.17 | 351.86 | 14,916.6 | 1.1538 | — | 135,526 | 3,783 |
| v0.5 Jev | 35,147.37 | 45,290.22 | 360.86 | 14,600.1 | 1.1538 | — | 135,526 | 3,623 |
| v0.4 Jev | 32,967.76 | 39,257.33 | 317.48 | 14,600.1 | 1.1478 | — | 134,062 | 3,641 |
| BM25 | 30,905.14 | 37,089.23 | 343.98 | 14,600.1 | — | — | 0 | 4,368 |
| Suffix | 28,221.06 | 36,011.09 | 319.25 | 14,600.1 | — | — | 0 | 5,530 |
| Head + tail | 29,992.77 | 37,248.44 | 354.39 | 14,600.1 | — | — | 0 | 6,719 |

| Length | N | Intact | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16K | 26 | 77.12% | 73.27% | 77.12% | 69.23% | 31.73% | 22.69% |
| 32K | 26 | 79.17% | 81.73% | 81.79% | 67.12% | 23.14% | 20.19% |
| 64K | 26 | 62.31% | 69.81% | 53.85% | 63.46% | 8.46% | 11.54% |
| 128K | 26 | 60.26% | 61.22% | 68.72% | 55.45% | 9.04% | 8.33% |
| 256K | 26 | 71.54% | 69.23% | 64.42% | 55.77% | 11.54% | 4.81% |

### Higher bands with no prior reader decisions

| Method | N | Correct | Score | Missing | Selection inputs | Reader inputs | USD | USD / correct | Active s / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Intact | 104 | 61 | 68.32% | 5 | 16,391,387 | 413,126 | $0.344219127 | $0.005642937 | 56.12 |
| v0.5 Jev | 104 | 62 | 70.50% | 5 | 16,391,387 | 448,473 | $0.344219127 | $0.005551921 | 58.76 |
| v0.4 Jev | 104 | 61 | 67.20% | 6 | 16,280,790 | 408,573 | $0.341896590 | $0.005604862 | 54.64 |
| BM25 | 104 | 55 | 60.45% | 0 | 0 | 429,995 | $0.000000000 | $0.000000000 | 58.32 |
| Suffix | 104 | 11 | 13.04% | 0 | 0 | 377,790 | $0.000000000 | $0.000000000 | 266.06 |
| Head + tail | 104 | 10 | 11.22% | 0 | 0 | 397,520 | $0.000000000 | $0.000000000 | 310.53 |

| Intact vs | Wins | Losses | Both | Neither | Δ pp | Bounds | Cluster CI | Adverse CI | Item CI | Break-even / M |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 1 | 2 | 60 | 41 | -2.18 | -6.99 to +2.63 | -3.75 to +1.25 | -11.25 to +3.75 | -5.98 to +2.02 | ≥ $0.197482 |
| v0.4 Jev | 4 | 4 | 57 | 39 | +1.12 | -4.65 to +5.93 | -5.36 to +6.25 | -7.69 to +9.21 | -5.24 to +7.61 | no nonnegative price |
| BM25 | 12 | 6 | 49 | 37 | +7.87 | +7.87 to +12.68 | -0.97 to +29.11 | -0.97 to +29.11 | -2.12 to +18.40 | ≥ $5.397184 |
| Suffix | 53 | 3 | 8 | 40 | +55.27 | +55.27 to +60.08 | -6.79 to +75.12 | -6.79 to +82.33 | +41.70 to +68.00 | ≥ $0.204662 |
| Head + tail | 54 | 3 | 7 | 40 | +57.10 | +57.10 to +61.91 | +9.08 to +73.68 | +9.08 to +80.89 | +44.28 to +69.41 | ≥ $0.171105 |

<!-- end intact-ruler -->
