# LongBench v2 with a Jev Choice reader

**No confirmed product win at 4,096 tokens.** v0.5 answered 281 of 503 correctly, 35 more than BM25 but just three more than v0.4. It cost **50.28 times** as much per correct answer as BM25 at actual Jev rates. The old version was also slightly cheaper per correct answer. Across the entire cohort v0.5 uses more scorer and reader tokens per success than v0.4. No nonnegative reader price closes that gap. Selection accounted for $2.658687864 of the $2.708839560 standalone v0.5 cost.

[Interactive price calculator](v05/economics.html) · [Evaluation design](V05-PUBLIC.md) · [Primary assignments](../evidence/v05-lb4096.json) · [Paired reductions](../evidence/v05-lb4096-analysis.json) · [Official parser](https://github.com/THUDM/LongBench/blob/2e00731f8d0bff23dc4325161044d0ed8af94c1e/pred.py)

[Review of all 47 BM25-only wins](V05-LOSSES.md)

**The smaller budget and one fetch did not close the gap.** At 2,048 tokens v0.5 lost 12 answers to v0.4 overall. On the 89 code and dialogue questions, a bounded lookup recovered two net correct answers for v0.5. It still finished 13 answers behind its original 4,096-token packet.

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/v05-longbench-mobile.svg">
  <img src="../evidence/v05-longbench.svg" width="100%" alt="Across 503 questions, tightening the budget lowered accuracy for all five arms. Both Jev selectors became more expensive per correct answer.">
</picture>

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

## What tightening the budget cost

At 2,048 tokens the order was v0.4 (260), v0.5 (248), BM25 (214), head + tail (195) and suffix (184). Relative to its own 4,096-token version, v0.5 gained 30 correct answers, lost 63, kept 218 correct and missed 192 in both conditions. The net change was −6.56 percentage points. With whole-domain resampling the interval was −15.21 to −2.67 points, adjusted for three within-method comparisons. Even the favorable missing-outcome bound on the point estimate was negative at −0.40 points.

One task exceeded the smaller cap for every arm before selection. v0.5 hit another 20 request limits and 10 question limits. v0.4 hit eight page limits, five aggregate byte limits and two request limits. Four drafts required wire repacking. No oversized reader request was sent. In code, v0.5 fell to 18/50 versus 27 for each of BM25 and v0.4 and 30 for head + tail. The overall lead over BM25 cost **95.35 times as much per correct answer**, with a break-even of **$51.189082 per million** at fixed behavior. The adjusted domain interval for the lead included zero.

The smaller v0.5 packet cut reader inputs to 1,245,256 tokens but still consumed 122,266,956 billed selection tokens. About 99% of the standalone dollar cost remained in selection. At the observed price, v0.5 spent less in total and more per success than at 4,096. Comparing those two sizes alone, the smaller one only reaches cost parity per success at $0.256416 per million reader input tokens.

### Separating fresh charges from reused work

Across all LongBench views, 99,899 unique physical attempts consumed 438,048,216 paid inputs and 5,164,059 free outputs for **$9.199012536**. The [usage record](../evidence/v05-wave2-usage.json) also includes the calibration canary and RULER, which are excluded here. The [paired tier analysis](../evidence/v05-tiers.json) explains why summing costs for the separate views double-counts some requests.

| View | New calls | New inputs | New USD | Previously settled calls | Previously settled USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4,096 | 37,617 | 216,961,556 | 4.556192676 | 0 | 0 |
| 2,048 | 61,822 | 219,905,564 | 4.618016844 | 7,066 | 0.800711541 |
| One fetch | 460 | 1,181,096 | 0.024803016 | 12,447 | 1.049688780 |

### Could a single lookup rescue short packets?

The 89 matched questions include all 50 repository and 39 dialogue items. The model chose from up to eight uniformly distributed missing ranges or declined to fetch. A selected range contributed at most 1,536 verified source bytes. The final packet could grow to 4,096 tokens. Twenty v0.5 plans failed before that choice, twice as many as at 4,096. Most eligible v0.5 packets stayed unchanged. Three of the 14 lookups fixed a wrong answer, one spoiled a correct answer, and ten left correctness unchanged. All net gains came from dialogue. Code stayed at 18/50. The adjusted item interval for the net gain includes zero and the two domains give little independent information.

The final v0.5 result of 39/89 cost $0.010554870 per correct answer versus $0.014611450 for 52/89 with the original larger packet. Against the strongest simple control, head + tail at 42/89, it cost **48.75 times as much** per correct answer. For this panel, neither a more useful search policy nor better reasoning from the same evidence has been established.

The table counts changes from 2K to the final answer. Its last column charges even the superseded direct answer whenever a fetch occurred. The standalone scorecard below models an action followed by one answer. Physical accounting includes every actual call exactly once. The [2K](../evidence/v05-lb2048-analysis.json) and [recovery](../evidence/v05-lookup-analysis.json) summaries use the same official grading script as the primary panel. Intervals for tier changes use 10,000 paired draws and Bonferroni adjustment for three comparisons within each arm.

<!-- begin public-longbench -->

| Arm | 4K | 2K | Fetched | Fixed | Spoiled | Final | Δ vs 2K, item CI (pp) | Both reads USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 52 | 37 | 14 | 3 | 1 | 39 | -2.25 to +7.87 | $0.412414716 |
| v0.4 Jev | 51 | 49 | 21 | 2 | 2 | 49 | -5.62 to +5.62 | $0.645580446 |
| BM25 | 42 | 42 | 26 | 0 | 1 | 41 | -4.49 to +0.00 | $0.009878022 |
| Suffix | 37 | 38 | 50 | 3 | 4 | 37 | -8.99 to +5.62 | $0.009089493 |
| Head + tail | 44 | 42 | 44 | 2 | 2 | 42 | -5.62 to +5.62 | $0.011051628 |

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

## Pressure · 2,048 tokens

| Arm | Full credit | Score | Missing | Score calls | Remote reads | Score input | Reader input | Standalone USD | USD / acceptance |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 248/503 | 49.30% | 31 | 46,189 | 472 | 122,266,956 | 1,245,256 | $2.593756452 | $0.010458695 |
| v0.4 Jev | 260/503 | 51.69% | 16 | 20,531 | 487 | 130,829,717 | 1,170,072 | $2.771995569 | $0.010661521 |
| BM25 | 214/503 | 42.54% | 1 | 0 | 502 | 0 | 1,117,818 | $0.023474178 | $0.000109692 |
| Suffix | 184/503 | 36.58% | 1 | 0 | 502 | 0 | 862,759 | $0.018117939 | $0.000098467 |
| Head + tail | 195/503 | 38.77% | 1 | 0 | 502 | 0 | 1,118,923 | $0.023497383 | $0.000120499 |

The uncapped reference fit 0/503. Outside the 30 calibration items v0.5 received 233/473, v0.4 241/473 and BM25 200/473.

The strongest eligible baseline was BM25. v0.5 had 31 missing outcomes. v0.4 had 16.

| Against | Wins | Losses | Both | Neither | Δ pp | Missing bounds | Cluster CI | Adverse CI | Item CI |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.4 Jev | 47 | 59 | 201 | 196 | -2.39 | -5.57 to +3.78 | -11.40 to +2.47 | -22.03 to +9.24 | -6.36 to +1.59 |
| BM25 | 96 | 62 | 152 | 193 | +6.76 | +6.56 to +12.92 | -4.11 to +12.42 | -4.11 to +21.02 | +0.80 to +12.72 |
| Suffix | 128 | 64 | 120 | 191 | +12.72 | +12.52 to +18.89 | +2.70 to +21.57 | +2.55 to +31.10 | +6.36 to +19.28 |
| Head + tail | 113 | 60 | 135 | 195 | +10.54 | +10.34 to +16.70 | -5.10 to +20.26 | -5.10 to +26.37 | +4.37 to +16.50 |

| Control | Cost ratio | Break-even / M | Fixed difference (nano) | Token difference | MDE | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 95.346x | ≥ $51.189082 | 549,467,700,264 | 10,734,080 | 9.81% | no |
| Head + tail | 86.795x | ≥ $14.442235 | 500,683,184,820 | 34,667,984 | 13.85% | no |
| Suffix | 106.215x | no nonnegative price | 472,439,517,984 | -15,162,872 | 10.95% | no |

| Arm | Triggers | Delivered | Score inflation | Choice inflation | p50 ms | p95 ms | CPU ms | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 503 | 966,450 | 1.155x | 1.127x | 6,461.22 | 36,316.10 | 26,835.24 | 1,372.5 |
| v0.4 Jev | 503 | 893,478 | 1.080x | 1.141x | 2,959.57 | 19,046.53 | 34,923.44 | 1,372.5 |
| BM25 | 503 | 847,166 | — | 1.156x | 152.03 | 287.44 | 15,812.92 | 1,372.5 |
| Suffix | 503 | 602,913 | — | 1.216x | 136.42 | 181.10 | 2,072.60 | 1,372.5 |
| Head + tail | 503 | 833,807 | — | 1.168x | 137.47 | 195.06 | 3,195.38 | 1,372.5 |

### What the two versions could answer

These groups describe observed availability after selection. The main comparison above still counts every question.

| Availability | N | v0.5 correct | v0.5 USD | v0.5 / correct | v0.4 correct | v0.4 USD | v0.4 / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Both answered | 472 | 248 | $2.593756452 | $0.010458695 | 248 | $2.229652110 | $0.008990533 |
| Only v0.5 | 0 | 0 | $0.000000000 | — | 0 | $0.000000000 | — |
| Only v0.4 | 15 | 0 | $0.000000000 | — | 12 | $0.542343459 | $0.045195288 |
| Neither | 16 | 0 | $0.000000000 | — | 0 | $0.000000000 | — |

### Accuracy by group

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single-Document QA | 175 | 93 (53.14%) | 84 (48.00%) | 78 (44.57%) | 72 (41.14%) | 74 (42.29%) |
| Multi-Document QA | 125 | 56 (44.80%) | 56 (44.80%) | 47 (37.60%) | 41 (32.80%) | 41 (32.80%) |
| Long In-context Learning | 81 | 46 (56.79%) | 51 (62.96%) | 36 (44.44%) | 27 (33.33%) | 30 (37.04%) |
| Long-dialogue History Understanding | 39 | 19 (48.72%) | 22 (56.41%) | 15 (38.46%) | 15 (38.46%) | 12 (30.77%) |
| Code Repository Understanding | 50 | 18 (36.00%) | 27 (54.00%) | 27 (54.00%) | 23 (46.00%) | 30 (60.00%) |
| Long Structured Data Understanding | 33 | 16 (48.48%) | 20 (60.61%) | 11 (33.33%) | 6 (18.18%) | 8 (24.24%) |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| short | 180 | 103 (57.22%) | 96 (53.33%) | 85 (47.22%) | 64 (35.56%) | 79 (43.89%) |
| medium | 215 | 102 (47.44%) | 113 (52.56%) | 82 (38.14%) | 72 (33.49%) | 66 (30.70%) |
| long | 108 | 43 (39.81%) | 51 (47.22%) | 47 (43.52%) | 48 (44.44%) | 50 (46.30%) |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| easy | 192 | 110 (57.29%) | 113 (58.85%) | 91 (47.40%) | 82 (42.71%) | 84 (43.75%) |
| hard | 311 | 138 (44.37%) | 147 (47.27%) | 123 (39.55%) | 102 (32.80%) | 111 (35.69%) |

### Where price could matter

These exploratory comparisons choose the most accurate simple control within each group and use standalone costs. Each threshold holds behavior fixed. A dash in the last column means v0.5 added no net correct answers. No subgroup changes the primary decision.

| Group | Comparator | Net correct | Cost ratio | Break-even / M | USD / extra correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| All vs previous | v0.4 Jev | -12 | 0.981x | ≤ $0.410364 | — |
| Single-Document QA | BM25 | +15 | 68.963x | ≥ $30.949269 | $0.045361085 |
| Multi-Document QA | BM25 | +9 | 79.203x | ≥ $37.800650 | $0.062269695 |
| Long In-context Learning | BM25 | +10 | 145.568x | ≥ $48.518301 | $0.066205268 |
| Long-dialogue History Understanding | Suffix | +4 | 63.910x | no nonnegative price | $0.027385586 |
| Code Repository Understanding | Head + tail | -12 | 200.497x | no nonnegative price | — |
| Long Structured Data Understanding | BM25 | +5 | 119.893x | ≥ $11.635200 | $0.052815609 |
| short | BM25 | +18 | 24.564x | ≥ $84.921888 | $0.013190429 |
| medium | BM25 | +20 | 84.900x | ≥ $30.643238 | $0.053045369 |
| long | Head + tail | -7 | 288.073x | ≥ $231.412448 | — |

| Answers by position | A | B | C | D | Top probability tied | Uniform |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 125 | 140 | 104 | 133 | 14 | 0 |
| Head + tail | 133 | 132 | 121 | 116 | 14 | 0 |
| Suffix | 123 | 143 | 101 | 135 | 6 | 0 |
| v0.4 Jev | 119 | 129 | 111 | 128 | 3 | 0 |
| v0.5 Jev | 103 | 126 | 111 | 132 | 2 | 0 |

## One optional fetch · code and dialogue

| Arm | Full credit | Score | Missing | Score calls | Remote reads | Score input | Reader input | Standalone USD | USD / acceptance |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 39/89 | 43.82% | 20 | 7,290 | 138 | 19,216,391 | 385,511 | $0.411639942 | $0.010554870 |
| v0.4 Jev | 49/89 | 55.06% | 13 | 4,953 | 152 | 30,290,886 | 400,015 | $0.644508921 | $0.013153243 |
| BM25 | 41/89 | 46.07% | 0 | 0 | 178 | 0 | 421,049 | $0.008842029 | $0.000215659 |
| Suffix | 37/89 | 41.57% | 0 | 0 | 178 | 0 | 351,622 | $0.007384062 | $0.000199569 |
| Head + tail | 42/89 | 47.19% | 0 | 0 | 178 | 0 | 433,017 | $0.009093357 | $0.000216509 |

| Arm | Fetch requests | Bytes retrieved | Reader calls |
| --- | ---: | ---: | ---: |
| v0.5 Jev | 14 | 20,873 | 138 |
| v0.4 Jev | 21 | 32,256 | 152 |
| BM25 | 26 | 39,246 | 178 |
| Suffix | 50 | 76,800 | 178 |
| Head + tail | 44 | 67,566 | 178 |

The strongest eligible baseline was Head + tail. v0.5 had 20 missing outcomes. v0.4 had 13.

| Against | Wins | Losses | Both | Neither | Δ pp | Missing bounds | Cluster CI | Adverse CI | Item CI |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.4 Jev | 5 | 15 | 34 | 35 | -11.24 | -25.84 to +11.24 | -16.00 to -5.13 | -42.00 to +24.00 | -21.35 to -2.25 |
| BM25 | 16 | 18 | 23 | 32 | -2.25 | -2.25 to +20.22 | -18.00 to +17.95 | -18.00 to +22.00 | -17.98 to +13.48 |
| Suffix | 17 | 15 | 22 | 35 | +2.25 | +2.25 to +24.72 | -12.00 to +20.51 | -12.00 to +28.00 | -13.48 to +16.85 |
| Head + tail | 17 | 20 | 22 | 30 | -3.37 | -3.37 to +19.10 | -22.00 to +20.51 | -22.00 to +20.51 | -19.10 to +12.36 |

| Control | Cost ratio | Break-even / M | Fixed difference (nano) | Token difference | MDE | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 48.942x | ≥ $26.904697 | 16,545,312,651 | 614,960 | 57.27% | no |
| Head + tail | 48.750x | ≥ $24.344775 | 16,948,856,862 | 696,201 | 67.73% | no |
| Suffix | 52.888x | no nonnegative price | 14,931,135,807 | -550,649 | 51.80% | no |

| Arm | Triggers | Delivered | Score inflation | Choice inflation | p50 ms | p95 ms | CPU ms | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 89 | 150,200 | 1.135x | 1.079x | 3,990.88 | 36,458.42 | 5,165.59 | 1,372.5 |
| v0.4 Jev | 89 | 156,752 | 1.050x | 1.083x | 3,518.69 | 33,856.84 | 11,037.15 | 1,372.5 |
| BM25 | 89 | 161,836 | — | 1.115x | 323.95 | 650.87 | 5,961.42 | 1,372.5 |
| Suffix | 89 | 134,524 | — | 1.154x | 289.96 | 385.57 | 821.01 | 1,372.5 |
| Head + tail | 89 | 169,367 | — | 1.120x | 299.11 | 450.63 | 1,165.25 | 1,372.5 |

### What the two versions could answer

These groups describe observed availability after selection. The main comparison above still counts every question.

| Availability | N | v0.5 correct | v0.5 USD | v0.5 / correct | v0.4 correct | v0.4 USD | v0.4 / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Both answered | 69 | 39 | $0.411639942 | $0.010554870 | 43 | $0.361695957 | $0.008411534 |
| Only v0.5 | 0 | 0 | $0.000000000 | — | 0 | $0.000000000 | — |
| Only v0.4 | 7 | 0 | $0.000000000 | — | 6 | $0.282812964 | $0.047135494 |
| Neither | 13 | 0 | $0.000000000 | — | 0 | $0.000000000 | — |

### Accuracy by group

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Long-dialogue History Understanding | 39 | 21 (53.85%) | 23 (58.97%) | 14 (35.90%) | 13 (33.33%) | 13 (33.33%) |
| Code Repository Understanding | 50 | 18 (36.00%) | 26 (52.00%) | 27 (54.00%) | 24 (48.00%) | 29 (58.00%) |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| short | 32 | 17 (53.12%) | 18 (56.25%) | 13 (40.62%) | 14 (43.75%) | 16 (50.00%) |
| medium | 28 | 17 (60.71%) | 17 (60.71%) | 12 (42.86%) | 9 (32.14%) | 10 (35.71%) |
| long | 29 | 5 (17.24%) | 14 (48.28%) | 16 (55.17%) | 14 (48.28%) | 16 (55.17%) |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| easy | 38 | 21 (55.26%) | 21 (55.26%) | 21 (55.26%) | 16 (42.11%) | 18 (47.37%) |
| hard | 51 | 18 (35.29%) | 28 (54.90%) | 20 (39.22%) | 21 (41.18%) | 24 (47.06%) |

### Where price could matter

These exploratory comparisons choose the most accurate simple control within each group and use standalone costs. Each threshold holds behavior fixed. A dash in the last column means v0.5 added no net correct answers. No subgroup changes the primary decision.

| Group | Comparator | Net correct | Cost ratio | Break-even / M | USD / extra correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| All vs previous | v0.4 Jev | -10 | 0.802x | ≤ $1.530518 | — |
| Long-dialogue History Understanding | BM25 | +7 | 22.253x | ≥ $5.150814 | $0.015720129 |
| Code Repository Understanding | Head + tail | -11 | 88.947x | no nonnegative price | — |
| short | Head + tail | +1 | 20.433x | no nonnegative price | $0.057489894 |
| medium | BM25 | +5 | 37.936x | ≥ $3.745725 | $0.030258837 |
| long | BM25 | -11 | 201.048x | no nonnegative price | — |

| Answers by position | A | B | C | D | Top probability tied | Uniform |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 25 | 23 | 16 | 25 | 4 | 0 |
| Head + tail | 28 | 26 | 12 | 23 | 3 | 0 |
| Suffix | 27 | 26 | 14 | 22 | 2 | 0 |
| v0.4 Jev | 18 | 26 | 16 | 16 | 1 | 1 |
| v0.5 Jev | 16 | 19 | 17 | 17 | 1 | 0 |

<!-- end public-longbench -->
