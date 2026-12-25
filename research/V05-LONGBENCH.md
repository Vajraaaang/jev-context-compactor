# LongBench v2 with a Jev Choice reader

**No confirmed product win at 4,096 tokens.** v0.5 answered 281 of 503 correctly, 35 more than BM25 but just three more than v0.4. It cost **50.28 times** as much per correct answer as BM25 at actual Jev rates. The old version was also slightly cheaper per correct answer. Across the entire cohort v0.5 uses more scorer and reader tokens per success than v0.4. No nonnegative reader price closes that gap. Selection accounted for $2.658687864 of the $2.708839560 standalone v0.5 cost.

[Interactive price calculator](v05/economics.html) · [Evaluation design](V05-PUBLIC.md) · [Primary assignments](../evidence/v05-lb4096.json) · [Paired reductions](../evidence/v05-lb4096-analysis.json) · [Official parser](https://github.com/THUDM/LongBench/blob/2e00731f8d0bff23dc4325161044d0ed8af94c1e/pred.py)

## What changed

- **Code repository understanding.** v0.5 got 28/50, BM25 27/50 and v0.4 26/50. That is one additional answer over the lexical control at 139.91 times its cost per correct answer. No code was executed in these questions.
- **Length.** At medium length, v0.5 got 114/215 vs 84/215 for BM25. At long length BM25 led 61/108 to 58/108. The improvement did not grow consistently with length.
- **Generalization.** With each domain omitted in turn, the difference from BM25 ranged from +4.98 to +8.99 percentage points. Resampling six whole domains gave a Bonferroni-adjusted interval of +1.44 to +16.44 points. Six clusters give limited precision. Against v0.4 the unadjusted interval included zero.
- **Feasibility.** v0.5 refused nine items with `too many Jev requests` and three with `Jev plan exceeds the aggregate request byte budget`. v0.4 refused eight and five respectively. Eighteen draft reader inputs exceeded 22,500 bytes and were repacked under the common wire bound with unchanged score questions. None overflowed at dispatch. The uncapped reference fit none of the 503 items and has no observed accuracy.
- **Accounting.** The primary comparison used 37,617 physical calls, 216,961,556 billed input tokens and 1,701,780 free output tokens for **$4.556192676**. This includes the 30 calibration items once. It excludes the canary and RULER. Of 45,145 logical calls, 7,520 distinct bodies served multiple assignments. Sharing prevented 7,528 extra sends. There was no unmetered or rejected primary response.

### Why the comparison to v0.4 changes with the denominator

On the 490 questions both versions answered, v0.5 produced 280 correct answers for $2.635871994. v0.4 produced 278 for $2.646758709. Serving the one additional question that v0.4 refused took 3,469,978 billed scoring tokens and 4,668 reader tokens. The answer was correct and cost $0.072967566. This single expensive success reversed the small cost advantage on shared feasible questions. The headline correctly includes that extra work and both versions’ refusals.

## How to read the tables

The official answer parser receives a deterministic rendering of the selected letter. The upstream result.py script also reproduced all primary overall, difficulty and length rows at its one-decimal precision from the judge flags. This is a forced-choice evaluation of custom compressed inputs. No standard leaderboard submission was made. Every assigned question stays in the denominator. Unavailable answers receive zero credit. Scores show exact counts and rounded percentages. Wins, losses, both and neither refer to complete correct answers, with v0.5 first. Intervals are in percentage points, using 10,000 paired resamples. The control intervals adjust for three comparisons. The engineering contrast against v0.4 is separate. Missing bounds assign unknown results against v0.5 and then in its favor. Adverse intervals apply that rule in each resample.

Each arm is costed as a standalone deployment, including the full value of shared receipts. Those columns cannot be added to reconstruct the bill. Reader inflation and scorer inflation use the local token count of the exact serialized request. The timing columns use measured planning and packing time plus the union of attributed network attempt intervals. They exclude idle time between stages, host input construction and waiting for another arm. CPU is measured in local planning and packing. Peak RSS is shared process high-water and cannot be attributed independently to one arm.

Break-even assumes fixed selections, acceptance counts and token volumes, with free outputs. Against BM25 the equality is
`(2.658687864 + 2.388176p) / 281 = 2.246127p / 246`.
It requires **$14.976674 per million reader input tokens**, about 713 times the observed $0.021 rate. The equality implies $0.136746 per correct answer on either side. A different reader could change every term. At measured prices the incremental standalone cost of 35 extra answers relative to BM25 was $2.661670893, or about $0.07605 per net additional correct answer. That comparison assumes every error has equal value. The reported fixed and token differences are the cross-products in the [protocol](V05-PUBLIC.md). MDE is the approximate detectable difference at 80% power from the observed cluster-robust standard error. It is descriptive.

<!-- begin public-longbench -->

## Primary · 4,096 tokens

| Arm | Full credit | Score | Missing | Score calls | Remote reads | Score input | Reader input | Standalone USD | USD / acceptance |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 281/503 | 55.86% | 12 | 22,581 | 491 | 126,604,184 | 2,388,176 | $2.708839560 | $0.009639998 |
| v0.4 Jev | 278/503 | 55.27% | 13 | 20,074 | 490 | 123,832,193 | 2,203,936 | $2.646758709 | $0.009520715 |
| BM25 | 246/503 | 48.91% | 0 | 0 | 503 | 0 | 2,246,127 | $0.047168667 | $0.000191743 |
| Suffix | 206/503 | 40.95% | 0 | 0 | 503 | 0 | 2,053,542 | $0.043124382 | $0.000209342 |
| Head + tail | 216/503 | 42.94% | 0 | 0 | 503 | 0 | 2,258,545 | $0.047429445 | $0.000219581 |

The uncapped reference fit 0/503. Outside the 30 calibration items v0.5 received 263/473, v0.4 260/473 and BM25 228/473.

The strongest eligible baseline was BM25. v0.5 had 12 missing outcomes. v0.4 had 13.

| Against | Wins | Losses | Both | Neither | Δ pp | Missing bounds | Cluster CI | Adverse CI | Item CI |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.4 Jev | 31 | 28 | 250 | 194 | +0.60 | -1.99 to +2.98 | -1.89 to +3.41 | -7.98 to +10.84 | -2.39 to +3.58 |
| BM25 | 82 | 47 | 199 | 175 | +6.96 | +6.96 to +9.34 | +1.44 to +16.44 | +1.44 to +20.40 | +1.59 to +12.33 |
| Suffix | 124 | 49 | 157 | 173 | +14.91 | +14.91 to +17.30 | +6.97 to +26.14 | +6.97 to +28.69 | +8.75 to +21.07 |
| Head + tail | 118 | 53 | 163 | 169 | +12.92 | +12.92 to +15.31 | +9.20 to +18.25 | +9.20 to +21.45 | +6.76 to +18.89 |

| Control | Cost ratio | Break-even / M | Fixed difference (nano) | Token difference | MDE | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 50.276x | ≥ $14.976674 | 654,037,214,544 | 43,670,391 | 9.63% | no |
| Head + tail | 43.902x | ≥ $4.833769 | 574,276,578,624 | 118,805,129 | 5.53% | no |
| Suffix | 46.049x | ≥ $6.437270 | 547,689,699,984 | 85,081,046 | 12.29% | no |

| Arm | Triggers | Delivered | Score inflation | Choice inflation | p50 ms | p95 ms | CPU ms | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 503 | 2,008,428 | 1.075x | 1.065x | 3,385.07 | 23,411.66 | 43,701.32 | 1,205.4 |
| v0.4 Jev | 503 | 1,838,923 | 1.071x | 1.075x | 3,029.44 | 19,719.96 | 21,203.32 | 1,205.4 |
| BM25 | 503 | 1,877,382 | — | 1.077x | 259.30 | 584.14 | 17,334.62 | 1,205.4 |
| Suffix | 503 | 1,664,729 | — | 1.096x | 237.50 | 451.80 | 2,873.02 | 1,205.4 |
| Head + tail | 503 | 1,846,868 | — | 1.092x | 241.48 | 487.19 | 3,590.03 | 1,205.4 |

### What the two versions could answer

These groups describe observed availability after selection. The main comparison above still counts every question.

| Availability | N | v0.5 correct | v0.5 USD | v0.5 / correct | v0.4 correct | v0.4 USD | v0.4 / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Both answered | 490 | 280 | $2.635871994 | $0.009413829 | 278 | $2.646758709 | $0.009520715 |
| Only v0.5 | 1 | 1 | $0.072967566 | $0.072967566 | 0 | $0.000000000 | — |
| Only v0.4 | 0 | 0 | $0.000000000 | — | 0 | $0.000000000 | — |
| Neither | 12 | 0 | $0.000000000 | — | 0 | $0.000000000 | — |

### Accuracy by group

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single-Document QA | 175 | 100 (57.14%) | 97 (55.43%) | 91 (52.00%) | 74 (42.29%) | 79 (45.14%) |
| Multi-Document QA | 125 | 57 (45.60%) | 61 (48.80%) | 56 (44.80%) | 52 (41.60%) | 43 (34.40%) |
| Long In-context Learning | 81 | 53 (65.43%) | 53 (65.43%) | 39 (48.15%) | 33 (40.74%) | 37 (45.68%) |
| Long-dialogue History Understanding | 39 | 24 (61.54%) | 25 (64.10%) | 15 (38.46%) | 13 (33.33%) | 18 (46.15%) |
| Code Repository Understanding | 50 | 28 (56.00%) | 26 (52.00%) | 27 (54.00%) | 24 (48.00%) | 26 (52.00%) |
| Long Structured Data Understanding | 33 | 19 (57.58%) | 16 (48.48%) | 18 (54.55%) | 10 (30.30%) | 13 (39.39%) |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| short | 180 | 109 (60.56%) | 110 (61.11%) | 101 (56.11%) | 77 (42.78%) | 89 (49.44%) |
| medium | 215 | 114 (53.02%) | 112 (52.09%) | 84 (39.07%) | 78 (36.28%) | 79 (36.74%) |
| long | 108 | 58 (53.70%) | 56 (51.85%) | 61 (56.48%) | 51 (47.22%) | 48 (44.44%) |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| easy | 192 | 120 (62.50%) | 118 (61.46%) | 103 (53.65%) | 91 (47.40%) | 94 (48.96%) |
| hard | 311 | 161 (51.77%) | 160 (51.45%) | 143 (45.98%) | 115 (36.98%) | 122 (39.23%) |

### Where price could matter

These exploratory comparisons choose the most accurate simple control within each group and use standalone costs. Each threshold holds behavior fixed. A dash in the last column means v0.5 added no net correct answers. No subgroup changes the primary decision.

| Group | Comparator | Net correct | Cost ratio | Break-even / M | USD / extra correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| All vs previous | v0.4 Jev | +3 | 1.013x | no nonnegative price | $0.020693617 |
| Single-Document QA | BM25 | +9 | 31.658x | ≥ $64.277048 | $0.061268401 |
| Multi-Document QA | BM25 | +1 | 36.296x | no nonnegative price | $0.428526399 |
| Long In-context Learning | BM25 | +14 | 59.809x | ≥ $6.078202 | $0.043572781 |
| Long-dialogue History Understanding | Head + tail | +6 | 17.822x | ≥ $1.828879 | $0.013693838 |
| Code Repository Understanding | BM25 | +1 | 139.905x | ≥ $17.418146 | $0.669377121 |
| Long Structured Data Understanding | BM25 | +1 | 94.209x | no nonnegative price | $0.319992351 |
| short | BM25 | +8 | 11.042x | no nonnegative price | $0.022663625 |
| medium | BM25 | +30 | 30.055x | ≥ $2.981203 | $0.027030630 |
| long | BM25 | -3 | 173.523x | no nonnegative price | — |

| Answers by position | A | B | C | D | Top probability tied | Uniform |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 110 | 147 | 107 | 139 | 5 | 0 |
| Head + tail | 125 | 140 | 118 | 120 | 10 | 0 |
| Suffix | 113 | 152 | 108 | 130 | 4 | 0 |
| v0.4 Jev | 106 | 135 | 115 | 134 | 3 | 0 |
| v0.5 Jev | 105 | 135 | 123 | 128 | 1 | 0 |

<!-- end public-longbench -->
