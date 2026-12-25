# NVIDIA RULER with a local Qwen reader

**No confirmed win on 260 fresh cases.** With the same 8K reader, v0.5 scored 72.85% against 69.74% for v0.4 and 66.33% for BM25. Full-credit counts were 166, 162 and 153. v0.5 retained more targets than either comparator. Every method failed to earn full credit on any of the 20 variable-tracking cases. The comparison to BM25 changes with the clustering choice and v0.5 took more active time per success.

[Main inputs](../evidence/v05-ruler-main-inputs.json) · [Assignments](../evidence/v05-ruler-main.json) · [Statistics](../evidence/v05-ruler-main-analysis.json) · [Local resources](../evidence/v05-mlx-main.json) · [Reconciled usage](../evidence/v05-wave3-usage.json) · [Price sensitivity](v05/economics.html)

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/v05-ruler-mobile.svg">
  <img src="../evidence/v05-ruler.svg" width="100%" alt="The v0.5 score exceeds BM25 at every length. v0.4 leads v0.5 at 16K and 128K.">
</picture>

## What improved and what failed

The run used four freshly generated cases per task and length. The entire uncompressed input exceeded the 8,192-token local reader window in every case. Native prompt lengths were 16,135 to 376,679. Fifty were longer than even 262,144 tokens, so no raw full input was sent to inference. Results apply to evidence preservation under compression.

- The v0.5 advantage over BM25 was 6.52 percentage points in mean official score. The adjusted paired interval was +1.81 to +18.38 points when resampling the four task categories and −2.69 to +16.54 when resampling the 13 variants. The lower bound for all-target success was zero. The v0.5 advantage of 3.11 points over v0.4 had an adverse interval of −2.38 to +11.07 points.
- Across variants v0.5 scored 70% on multi-query retrieval versus 42.5% for v0.4 and 40% for BM25. On multi-value retrieval BM25 led with 70% versus 63.75% for v0.5. On aggregation the strict suffix scored 50.42%, ahead of both paid selectors. v0.5 retained 48 of 100 individual variable assignments, with no complete chain. A relevance score on individual statements did not preserve their complete dependencies.
- The 10,714 new Jev calls billed 57,472,658 inputs and 460,098 free outputs for $1.206925818. This includes $0.002258067 for 25 invalid score answers with valid usage. Their exact causes are unavailable. They affected 10 v0.5 and 13 v0.4 assignments. All are missing, never retried, and included in the 1,300-row denominator. Exact sharing avoided 1,736 redundant sends.
- At standalone prices v0.5 used $0.711118737 in selection, or $0.004284 per complete answer. BM25 incurred zero external dollars. At fixed outputs the reader-input price needed for parity was $42.267851 per million. Using observed active time instead, v0.5 took 54.95 seconds per full credit including scoring, BM25 51.61 and v0.4 50.46. No nonnegative hourly price for that active time closes the gap against BM25.

One guarded MLX worker produced 1,126 distinct generations and 151 exact input reuses. They consumed 4,545,126 native prompt tokens and 42,041 output tokens. The process took 34,390.56 s including 53.94 s to readiness. Generation time totaled 34,334.18 s with p50 30.60 s and p95 39.68 s. Process CPU including the monitor and its children totaled 5,113.68 s. Peak reader RSS was 15,309,291,520 bytes. Peak MLX allocation was 16,563,012,210 bytes. Of 53,226 memory checks, 187 reached warning and none reached critical. Cumulative new swap-out was 121.05 MiB while total swap in use fell by about 2.06 GiB. Minimum free disk was 16.86 GiB. There were no interrupted generations or reader overflows.

[Protocol](V05-PUBLIC.md) · [Generator and input digests](../evidence/v05-ruler-inputs.json) · [MLX resource record](../evidence/v05-mlx-calibration.json) · [Calibration assignments](../evidence/v05-ruler-cal.json) · [Calibration analysis](../evidence/v05-ruler-cal-analysis.json)

## Reading the results

All variants use the [upstream RULER task definitions](https://github.com/NVIDIA/RULER/blob/db43f92ff634bbce1c33d1fb15858aec4bba509a/scripts/synthetic.yaml) and NVIDIA’s [original match functions](https://github.com/NVIDIA/RULER/blob/db43f92ff634bbce1c33d1fb15858aec4bba509a/scripts/eval/synthetic/constants.py). The length label is the generator budget in multiples of 1,024 local o200k_base tokens, including the generation allowance. Actual sizes are in the manifest. Every arm received the same serialized input budget of 4,096 including schema. The generator's last question and answer prefix became the task. Each arm used the same local MLX reader. This is a matched sample from the official generator with a compression intervention. No leaderboard submission was made.

- **Score** uses case-insensitive substring matches. Extraction gets fractional credit over targets and QA gets credit for any valid reference. **Full credit** requires all requested extraction targets or a successful QA match. A missing result gets zero and remains in N. Wins and losses compare full credits, while differences and intervals compare score. The four broad task categories are the resampling units. The separate calculation on 13 task variants and the item bootstrap are sensitivity checks. With four categories, treat intervals as descriptive.
- **Evidence** counts target literals inside contiguous retained source bytes. Variable tracking requires each full assignment statement. QA accepts the presence of any answer form. For aggregation, the presence of a word cannot establish its frequency. No attempted answer, target position or gold label entered selection. A word present only in the task or surrounding metadata earns no retention credit.
- **Cost** uses actual paid selection tokens and zero external dollars for local generation. The reader input column counts native prompt tokens. Each arm bears its standalone request and inference costs. A cost ratio with a zero denominator is undefined. The price sensitivity treats local input tokens as if they had a price, keeping behavior fixed. Reader seconds include reattributed identical results. Per-item wall estimates combine local preparation and generation with the union of physical scoring intervals. CPU is local computation and excludes provider compute. Peak RSS is a process high-water mark. MLX memory and the Mac’s wired memory are separately measured.

## Local reader and memory

The single reader is [mlx-community/Qwen3.8-27B-4bit](https://huggingface.co/mlx-community/Qwen3.8-27B-4bit/tree/b935172e4bb5dcd0543774a34748fb92422e3027) at revision `b935172e4bb5dcd0543774a34748fb92422e3027`, with MLX 0.33.0 and MLX-LM 0.32.2, greedy temperature zero, thinking disabled, an 8,192-token window and no simultaneous generations. The output allowance follows each generator. The host verified all three weight files, disabled remote model code and ran inference without network or Keychain access.

**The first eager load reached critical memory pressure.** The external monitor stopped it before generation. Swap rose from zero to about 4 GiB. A direct-mapping probe then failed because of unaligned weight offsets. The successful path used the same verified weights with MLX lazy loading, staged materialization, a smaller cache and a 256-token processing block. No unrelated application was closed. The initial stopped load is included in the resource record.

The staged calibration recorded 3,366 memory checks including load and release. It observed no memory warning, critical pressure or additional swap-out. Swap fell by about 1.40 GiB during that run. The monitor sampled pressure, free memory, compressor, wired memory, swap, Docker processes, virtual machines and storage. A fresh critical event, 384 MiB of new swap or insufficient disk stops the reader. Attribution of all system memory to the model would be incorrect.

## Main sweep

<!-- begin ruler-main -->

| Arm | Full credit | Score | Missing | Score calls | Remote reads | Score input | Reader input | Standalone USD | USD / acceptance |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 166/260 | 72.85% | 10 | 6,591 | 0 | 33,862,797 | 1,132,408 | $0.711118737 | $0.004283848 |
| v0.4 Jev | 162/260 | 69.74% | 13 | 5,859 | 0 | 33,635,947 | 1,013,004 | $0.706354887 | $0.004360215 |
| BM25 | 153/260 | 66.33% | 0 | 0 | 0 | 0 | 1,059,232 | $0.000000000 | $0.000000000 |
| Suffix | 31/260 | 14.20% | 0 | 0 | 0 | 0 | 942,034 | $0.000000000 | $0.000000000 |
| Head + tail | 27/260 | 12.04% | 0 | 0 | 0 | 0 | 996,439 | $0.000000000 | $0.000000000 |

| Against | Wins | Losses | Both | Neither | Δ pp | Missing bounds | Cluster CI | Adverse CI | Item CI |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.4 Jev | 13 | 9 | 153 | 85 | +3.11 | -1.89 to +6.96 | -1.98 to +5.30 | -2.38 to +11.07 | -0.34 to +6.64 |
| BM25 | 21 | 8 | 145 | 86 | +6.52 | +6.52 to +10.37 | +1.81 to +18.38 | +1.81 to +18.38 | +1.56 to +11.76 |
| Suffix | 142 | 7 | 24 | 87 | +58.65 | +58.65 to +62.50 | -9.79 to +80.00 | -9.79 to +85.77 | +50.87 to +66.15 |
| Head + tail | 142 | 3 | 24 | 91 | +60.81 | +60.81 to +64.65 | +9.00 to +78.56 | +9.00 to +84.33 | +53.71 to +67.88 |

| Control | Cost ratio | Break-even / M | Fixed difference (nano) | Token difference | MDE | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | — | ≥ $42.267851 | 108,801,166,761 | 2,574,088 | 14.09% | no |
| Head + tail | — | ≥ $0.142399 | 19,200,205,899 | 134,833,858 | 54.79% | no |
| Suffix | — | ≥ $0.181777 | 22,044,680,847 | 121,272,996 | 67.89% | no |

| Arm | Triggers | Delivered | Score inflation | Choice inflation | p50 ms | p95 ms | CPU ms | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 260 | 1,022,686 | 1.154x | — | 35,173.99 | 45,252.56 | 721,419.54 | 14,600.1 |
| v0.4 Jev | 260 | 917,797 | 1.148x | — | 32,872.61 | 39,923.71 | 629,493.42 | 14,600.1 |
| BM25 | 260 | 965,370 | — | — | 30,732.29 | 36,791.15 | 674,202.47 | 14,600.1 |
| Suffix | 260 | 854,076 | — | — | 28,228.56 | 35,985.80 | 637,522.83 | 14,600.1 |
| Head + tail | 260 | 905,790 | — | — | 29,972.12 | 37,749.47 | 708,483.08 | 14,600.1 |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16K | 52 | 76.63% | 80.00% | 71.83% | 26.44% | 18.56% |
| 32K | 52 | 77.40% | 75.99% | 68.17% | 16.86% | 18.27% |
| 64K | 52 | 72.88% | 56.73% | 66.83% | 9.04% | 8.17% |
| 128K | 52 | 65.22% | 69.94% | 63.78% | 8.56% | 10.42% |
| 256K | 52 | 72.12% | 66.06% | 61.06% | 10.10% | 4.81% |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Needle retrieval | 160 | 87.97% | 82.19% | 86.25% | 6.72% | 7.66% |
| Variable tracking | 20 | 8.00% | 8.00% | 4.00% | 0.00% | 2.00% |
| Aggregation | 40 | 37.67% | 38.08% | 24.17% | 50.42% | 24.17% |
| Question answering | 40 | 80.00% | 82.50% | 60.00% | 15.00% | 22.50% |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| niah_single_1 | 20 | 100.00% | 100.00% | 100.00% | 5.00% | 5.00% |
| niah_single_2 | 20 | 95.00% | 90.00% | 100.00% | 15.00% | 20.00% |
| niah_single_3 | 20 | 80.00% | 75.00% | 100.00% | 0.00% | 15.00% |
| niah_multikey_1 | 20 | 95.00% | 95.00% | 100.00% | 5.00% | 5.00% |
| niah_multikey_2 | 20 | 100.00% | 100.00% | 80.00% | 5.00% | 0.00% |
| niah_multikey_3 | 20 | 100.00% | 100.00% | 100.00% | 5.00% | 0.00% |
| niah_multivalue | 20 | 63.75% | 55.00% | 70.00% | 11.25% | 13.75% |
| niah_multiquery | 20 | 70.00% | 42.50% | 40.00% | 7.50% | 2.50% |
| vt | 20 | 8.00% | 8.00% | 4.00% | 0.00% | 2.00% |
| cwe | 20 | 2.00% | 4.50% | 0.00% | 7.50% | 0.00% |
| fwe | 20 | 73.33% | 71.67% | 48.33% | 93.33% | 48.33% |
| qa_1 | 20 | 85.00% | 90.00% | 75.00% | 25.00% | 30.00% |
| qa_2 | 20 | 75.00% | 75.00% | 45.00% | 5.00% | 15.00% |

| Arm | Evidence units | Presence | All units present | Generated tokens | Local reader seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 516/680 | 75.88% | 184 | 7,094 | 8,376.25 |
| v0.4 Jev | 490/680 | 72.06% | 178 | 7,248 | 7,505.37 |
| BM25 | 457/680 | 67.21% | 171 | 8,332 | 7,891.71 |
| Suffix | 227/680 | 33.38% | 43 | 11,055 | 7,256.88 |
| Head + tail | 234/680 | 34.41% | 47 | 13,218 | 7,773.70 |

| Length | Task | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16K | niah_single_1 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 16K | niah_single_2 | 4 | 100.00% | 100.00% | 100.00% | 50.00% | 25.00% |
| 16K | niah_single_3 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 25.00% |
| 16K | niah_multikey_1 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 25.00% |
| 16K | niah_multikey_2 | 4 | 100.00% | 100.00% | 100.00% | 25.00% | 0.00% |
| 16K | niah_multikey_3 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 16K | niah_multivalue | 4 | 93.75% | 93.75% | 87.50% | 31.25% | 25.00% |
| 16K | niah_multiquery | 4 | 62.50% | 31.25% | 31.25% | 12.50% | 6.25% |
| 16K | vt | 4 | 40.00% | 40.00% | 15.00% | 0.00% | 10.00% |
| 16K | cwe | 4 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| 16K | fwe | 4 | 25.00% | 100.00% | 50.00% | 100.00% | 50.00% |
| 16K | qa_1 | 4 | 100.00% | 100.00% | 100.00% | 100.00% | 25.00% |
| 16K | qa_2 | 4 | 75.00% | 75.00% | 50.00% | 25.00% | 50.00% |
| 32K | niah_single_1 | 4 | 100.00% | 100.00% | 100.00% | 25.00% | 25.00% |
| 32K | niah_single_2 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 25.00% |
| 32K | niah_single_3 | 4 | 75.00% | 75.00% | 100.00% | 0.00% | 25.00% |
| 32K | niah_multikey_1 | 4 | 100.00% | 100.00% | 100.00% | 25.00% | 0.00% |
| 32K | niah_multikey_2 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 32K | niah_multikey_3 | 4 | 100.00% | 100.00% | 100.00% | 25.00% | 0.00% |
| 32K | niah_multivalue | 4 | 81.25% | 81.25% | 68.75% | 12.50% | 12.50% |
| 32K | niah_multiquery | 4 | 75.00% | 50.00% | 37.50% | 12.50% | 0.00% |
| 32K | vt | 4 | 0.00% | 0.00% | 5.00% | 0.00% | 0.00% |
| 32K | cwe | 4 | 0.00% | 15.00% | 0.00% | 27.50% | 0.00% |
| 32K | fwe | 4 | 75.00% | 66.67% | 25.00% | 66.67% | 25.00% |
| 32K | qa_1 | 4 | 100.00% | 100.00% | 100.00% | 25.00% | 100.00% |
| 32K | qa_2 | 4 | 100.00% | 100.00% | 50.00% | 0.00% | 25.00% |
| 64K | niah_single_1 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 64K | niah_single_2 | 4 | 100.00% | 75.00% | 100.00% | 0.00% | 0.00% |
| 64K | niah_single_3 | 4 | 75.00% | 50.00% | 100.00% | 0.00% | 25.00% |
| 64K | niah_multikey_1 | 4 | 100.00% | 75.00% | 100.00% | 0.00% | 0.00% |
| 64K | niah_multikey_2 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 64K | niah_multikey_3 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 64K | niah_multivalue | 4 | 37.50% | 25.00% | 56.25% | 6.25% | 6.25% |
| 64K | niah_multiquery | 4 | 75.00% | 12.50% | 37.50% | 6.25% | 0.00% |
| 64K | vt | 4 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| 64K | cwe | 4 | 10.00% | 0.00% | 0.00% | 5.00% | 0.00% |
| 64K | fwe | 4 | 100.00% | 50.00% | 50.00% | 100.00% | 50.00% |
| 64K | qa_1 | 4 | 75.00% | 75.00% | 50.00% | 0.00% | 25.00% |
| 64K | qa_2 | 4 | 75.00% | 75.00% | 75.00% | 0.00% | 0.00% |
| 128K | niah_single_1 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 128K | niah_single_2 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 25.00% |
| 128K | niah_single_3 | 4 | 75.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 128K | niah_multikey_1 | 4 | 75.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 128K | niah_multikey_2 | 4 | 100.00% | 100.00% | 25.00% | 0.00% | 0.00% |
| 128K | niah_multikey_3 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 128K | niah_multivalue | 4 | 37.50% | 25.00% | 68.75% | 0.00% | 12.50% |
| 128K | niah_multiquery | 4 | 68.75% | 62.50% | 68.75% | 6.25% | 6.25% |
| 128K | vt | 4 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| 128K | cwe | 4 | 0.00% | 5.00% | 0.00% | 5.00% | 0.00% |
| 128K | fwe | 4 | 91.67% | 91.67% | 91.67% | 100.00% | 91.67% |
| 128K | qa_1 | 4 | 50.00% | 75.00% | 50.00% | 0.00% | 0.00% |
| 128K | qa_2 | 4 | 50.00% | 50.00% | 25.00% | 0.00% | 0.00% |
| 256K | niah_single_1 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 256K | niah_single_2 | 4 | 75.00% | 75.00% | 100.00% | 25.00% | 25.00% |
| 256K | niah_single_3 | 4 | 75.00% | 50.00% | 100.00% | 0.00% | 0.00% |
| 256K | niah_multikey_1 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 256K | niah_multikey_2 | 4 | 100.00% | 100.00% | 75.00% | 0.00% | 0.00% |
| 256K | niah_multikey_3 | 4 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 256K | niah_multivalue | 4 | 68.75% | 50.00% | 68.75% | 6.25% | 12.50% |
| 256K | niah_multiquery | 4 | 68.75% | 56.25% | 25.00% | 0.00% | 0.00% |
| 256K | vt | 4 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| 256K | cwe | 4 | 0.00% | 2.50% | 0.00% | 0.00% | 0.00% |
| 256K | fwe | 4 | 75.00% | 50.00% | 25.00% | 100.00% | 25.00% |
| 256K | qa_1 | 4 | 100.00% | 100.00% | 75.00% | 0.00% | 0.00% |
| 256K | qa_2 | 4 | 75.00% | 75.00% | 25.00% | 0.00% | 0.00% |

### Availability, evidence and cost at each length

Complete means all target units appeared in the preserved source ranges. Presence counts individual target units. USD includes selection. Reader seconds use each arm's standalone workload, including cached outputs at their original measured duration.

| Length | Arm | N | Full credit | Score | Complete | Presence | Missing | Scorer inputs | USD | Reader s | USD / full credit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16K | v0.5 Jev | 52 | 36 | 76.63% | 44 | 92.65% | 0 | 1,072,877 | $0.022530417 | 1,794.48 | $0.000625845 |
| 16K | v0.4 Jev | 52 | 38 | 80.00% | 43 | 89.71% | 0 | 1,068,519 | $0.022438899 | 1,554.69 | $0.000590497 |
| 16K | BM25 | 52 | 35 | 71.83% | 40 | 82.35% | 0 | 0 | $0.000000000 | 1,555.03 | $0.000000000 |
| 16K | Suffix | 52 | 12 | 26.44% | 17 | 50.74% | 0 | 0 | $0.000000000 | 1,392.86 | $0.000000000 |
| 16K | Head + tail | 52 | 8 | 18.56% | 13 | 50.00% | 0 | 0 | $0.000000000 | 1,551.68 | $0.000000000 |
| 32K | v0.5 Jev | 52 | 35 | 77.40% | 40 | 86.03% | 1 | 2,136,743 | $0.044871603 | 1,682.17 | $0.001282046 |
| 32K | v0.4 Jev | 52 | 34 | 75.99% | 37 | 81.62% | 1 | 2,123,828 | $0.044600388 | 1,518.39 | $0.001311776 |
| 32K | BM25 | 52 | 32 | 68.17% | 36 | 69.85% | 0 | 0 | $0.000000000 | 1,529.29 | $0.000000000 |
| 32K | Suffix | 52 | 6 | 16.86% | 9 | 39.71% | 0 | 0 | $0.000000000 | 1,394.65 | $0.000000000 |
| 32K | Head + tail | 52 | 9 | 18.27% | 12 | 36.76% | 0 | 0 | $0.000000000 | 1,464.78 | $0.000000000 |
| 64K | v0.5 Jev | 52 | 34 | 72.88% | 33 | 72.79% | 3 | 4,356,415 | $0.091484715 | 1,653.46 | $0.002690727 |
| 64K | v0.4 Jev | 52 | 28 | 56.73% | 30 | 69.85% | 6 | 4,326,665 | $0.090859965 | 1,450.37 | $0.003244999 |
| 64K | BM25 | 52 | 31 | 66.83% | 32 | 69.85% | 0 | 0 | $0.000000000 | 1,625.87 | $0.000000000 |
| 64K | Suffix | 52 | 4 | 9.04% | 4 | 37.50% | 0 | 0 | $0.000000000 | 1,511.21 | $0.000000000 |
| 64K | Head + tail | 52 | 4 | 8.17% | 7 | 38.24% | 0 | 0 | $0.000000000 | 1,598.38 | $0.000000000 |
| 128K | v0.5 Jev | 52 | 29 | 65.22% | 33 | 63.97% | 4 | 8,757,436 | $0.183906156 | 1,595.95 | $0.006341592 |
| 128K | v0.4 Jev | 52 | 32 | 69.94% | 35 | 61.76% | 2 | 8,699,683 | $0.182693343 | 1,549.06 | $0.005709167 |
| 128K | BM25 | 52 | 27 | 63.78% | 30 | 55.15% | 0 | 0 | $0.000000000 | 1,597.80 | $0.000000000 |
| 128K | Suffix | 52 | 4 | 8.56% | 5 | 20.59% | 0 | 0 | $0.000000000 | 1,460.62 | $0.000000000 |
| 128K | Head + tail | 52 | 4 | 10.42% | 6 | 21.32% | 0 | 0 | $0.000000000 | 1,584.21 | $0.000000000 |
| 256K | v0.5 Jev | 52 | 32 | 72.12% | 34 | 63.97% | 2 | 17,539,326 | $0.368325846 | 1,650.19 | $0.011510183 |
| 256K | v0.4 Jev | 52 | 30 | 66.06% | 33 | 57.35% | 4 | 17,417,252 | $0.365762292 | 1,432.86 | $0.012192076 |
| 256K | BM25 | 52 | 28 | 61.06% | 33 | 58.82% | 0 | 0 | $0.000000000 | 1,583.71 | $0.000000000 |
| 256K | Suffix | 52 | 5 | 10.10% | 8 | 18.38% | 0 | 0 | $0.000000000 | 1,497.54 | $0.000000000 |
| 256K | Head + tail | 52 | 2 | 4.81% | 9 | 25.74% | 0 | 0 | $0.000000000 | 1,574.65 | $0.000000000 |

### Multi-span cases

Each cell shows two counts on the same assignments. The first counts complete evidence and the second counts fully correct answers. They need not refer to the same cases.

| Task | Length | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| niah_multivalue | 16K | 4 | 3 / 3 | 3 / 3 | 3 / 3 | 0 / 0 | 0 / 0 |
| niah_multivalue | 32K | 4 | 1 / 1 | 1 / 1 | 1 / 1 | 0 / 0 | 0 / 0 |
| niah_multivalue | 64K | 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| niah_multivalue | 128K | 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| niah_multivalue | 256K | 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| niah_multiquery | 16K | 4 | 1 / 1 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| niah_multiquery | 32K | 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| niah_multiquery | 64K | 4 | 1 / 1 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| niah_multiquery | 128K | 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| niah_multiquery | 256K | 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| vt | 16K | 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| vt | 32K | 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| vt | 64K | 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| vt | 128K | 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| vt | 256K | 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

<!-- end ruler-main -->

## Calibration only

**v0.5 lost to BM25 on the calibration sample.** v0.5 scored 62.92% vs 67.15% for BM25 and 65.28% for v0.4. It had 12 full-credit answers versus 13 for each comparator. One v0.5 score response failed validation on the 64K single-needle UUID item. Valid usage was charged, the packet was withheld and the response was never retried. v0.5 retained 53/66 evidence units against 46/66 for BM25. Retention alone did not predict better answers.

The physical totals of 473 Jev calls, 2,520,530 inputs and $0.052931130 were already included in Wave 1. They cover 558 logical requests with 85 shared bodies. No local reader API fee accrued. Of 120 assigned packets, 106 required distinct generations, 13 reused byte-identical prompts and one was withheld. The model consumed 432,768 prompt tokens and generated 3,864 tokens. The 106 generations took 3,433.70 seconds, with median 31.89 s and p95 43.35 s. Peak reported MLX active memory reached 16,563,012,210 bytes.

Before grading, eight label-free timing trials compared processing blocks of 256, 512, 1,024 and 2,048 tokens on the same 4,657-token prompt in forward and reverse order. The responses matched. Median duration was 32.75, 31.64, 32.78 and 32.83 seconds respectively. The best gain was below 5%, so the original setting stayed fixed. Using measured seconds per distinct generation and the exact reuse fraction, the time model reserves 15% overhead and 7.5 hours for later work. It selects four fresh items per task and length, or 260 new items and 1,300 arm assignments including 256K. The estimate is 42,778 s and 10,590 paid scoring calls for $1.185069188. The time constraint binds before the dollar ceiling.

<!-- begin ruler-calibration -->

| Arm | Full credit | Score | Missing | Score calls | Remote reads | Score input | Reader input | Standalone USD | USD / acceptance |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 12/24 | 62.92% | 1 | 294 | 0 | 1,505,847 | 104,618 | $0.031622787 | $0.002635232 |
| v0.4 Jev | 13/24 | 65.28% | 0 | 264 | 0 | 1,496,494 | 96,700 | $0.031426374 | $0.002417413 |
| BM25 | 13/24 | 67.15% | 0 | 0 | 0 | 0 | 97,832 | $0.000000000 | $0.000000000 |
| Suffix | 3/24 | 12.50% | 0 | 0 | 0 | 0 | 90,890 | $0.000000000 | $0.000000000 |
| Head + tail | 2/24 | 11.11% | 0 | 0 | 0 | 0 | 91,701 | $0.000000000 | $0.000000000 |

| Against | Wins | Losses | Both | Neither | Δ pp | Missing bounds | Cluster CI | Adverse CI | Item CI |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.4 Jev | 1 | 2 | 11 | 10 | -2.36 | -2.36 to +1.81 | -26.11 to +16.67 | -26.11 to +16.67 | -19.44 to +13.96 |
| BM25 | 1 | 2 | 11 | 10 | -4.24 | -4.24 to -0.07 | -35.00 to +20.00 | -35.00 to +20.00 | -24.93 to +14.17 |
| Suffix | 11 | 2 | 1 | 10 | +50.42 | +50.42 to +54.58 | -40.71 to +78.26 | -40.71 to +84.78 | +18.12 to +78.12 |
| Head + tail | 11 | 1 | 1 | 11 | +51.81 | +51.81 to +55.97 | -33.57 to +78.26 | -33.57 to +84.78 | +20.90 to +78.12 |

| Control | Cost ratio | Break-even / M | Fixed difference (nano) | Token difference | MDE | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | — | no nonnegative price | 411,096,231 | -186,050 | 28.92% | no |
| Head + tail | — | ≥ $0.070969 | 63,245,574 | 891,176 | 84.15% | no |
| Suffix | — | ≥ $0.122123 | 94,868,361 | 776,826 | 89.24% | no |

| Arm | Triggers | Delivered | Score inflation | Choice inflation | p50 ms | p95 ms | CPU ms | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 24 | 94,118 | 1.153x | — | 35,300.85 | 46,791.42 | 64,118.27 | 13,016.7 |
| v0.4 Jev | 24 | 87,447 | 1.148x | — | 32,939.53 | 42,346.26 | 61,168.10 | 13,016.7 |
| BM25 | 24 | 88,806 | — | — | 32,517.42 | 41,665.86 | 62,220.53 | 13,016.7 |
| Suffix | 24 | 81,548 | — | — | 29,754.45 | 39,708.75 | 59,891.99 | 13,016.7 |
| Head + tail | 24 | 83,016 | — | — | 30,912.56 | 39,554.82 | 65,246.89 | 13,016.7 |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32K | 12 | 71.67% | 68.06% | 67.64% | 16.67% | 13.89% |
| 64K | 12 | 54.17% | 62.50% | 66.67% | 8.33% | 8.33% |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Needle retrieval | 14 | 85.71% | 85.71% | 87.50% | 7.14% | 7.14% |
| Variable tracking | 2 | 0.00% | 0.00% | 10.00% | 0.00% | 0.00% |
| Aggregation | 4 | 2.50% | 41.67% | 41.67% | 50.00% | 41.67% |
| Question answering | 4 | 75.00% | 50.00% | 50.00% | 0.00% | 0.00% |

| Stratum | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| niah_single_1 | 2 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| niah_single_2 | 1 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| niah_single_3 | 1 | 0.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| niah_multikey_1 | 2 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| niah_multikey_2 | 2 | 100.00% | 100.00% | 100.00% | 50.00% | 50.00% |
| niah_multikey_3 | 2 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| niah_multivalue | 2 | 75.00% | 62.50% | 50.00% | 0.00% | 0.00% |
| niah_multiquery | 2 | 75.00% | 37.50% | 62.50% | 0.00% | 0.00% |
| vt | 2 | 0.00% | 0.00% | 10.00% | 0.00% | 0.00% |
| cwe | 2 | 5.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| fwe | 2 | 0.00% | 83.33% | 83.33% | 100.00% | 83.33% |
| qa_1 | 2 | 50.00% | 50.00% | 50.00% | 0.00% | 0.00% |
| qa_2 | 2 | 100.00% | 50.00% | 50.00% | 0.00% | 0.00% |

| Arm | Evidence units | Presence | All units present | Generated tokens | Local reader seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| v0.5 Jev | 53/66 | 80.30% | 16 | 675 | 816.77 |
| v0.4 Jev | 54/66 | 81.82% | 17 | 736 | 762.78 |
| BM25 | 46/66 | 69.70% | 15 | 776 | 774.78 |
| Suffix | 28/66 | 42.42% | 4 | 962 | 726.03 |
| Head + tail | 25/66 | 37.88% | 4 | 1,170 | 754.93 |

| Length | Task | N | v0.5 Jev | v0.4 Jev | BM25 | Suffix | Head + tail |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 32K | niah_single_1 | 1 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 32K | niah_single_2 | 1 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 32K | niah_multikey_1 | 1 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 32K | niah_multikey_2 | 1 | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% |
| 32K | niah_multikey_3 | 1 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 32K | niah_multivalue | 1 | 75.00% | 75.00% | 50.00% | 0.00% | 0.00% |
| 32K | niah_multiquery | 1 | 75.00% | 75.00% | 75.00% | 0.00% | 0.00% |
| 32K | vt | 1 | 0.00% | 0.00% | 20.00% | 0.00% | 0.00% |
| 32K | cwe | 1 | 10.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| 32K | fwe | 1 | 0.00% | 66.67% | 66.67% | 100.00% | 66.67% |
| 32K | qa_1 | 1 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 32K | qa_2 | 1 | 100.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| 64K | niah_single_1 | 1 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 64K | niah_single_3 | 1 | 0.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 64K | niah_multikey_1 | 1 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 64K | niah_multikey_2 | 1 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 64K | niah_multikey_3 | 1 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |
| 64K | niah_multivalue | 1 | 75.00% | 50.00% | 50.00% | 0.00% | 0.00% |
| 64K | niah_multiquery | 1 | 75.00% | 0.00% | 50.00% | 0.00% | 0.00% |
| 64K | vt | 1 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| 64K | cwe | 1 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| 64K | fwe | 1 | 0.00% | 100.00% | 100.00% | 100.00% | 100.00% |
| 64K | qa_1 | 1 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| 64K | qa_2 | 1 | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% |

<!-- end ruler-calibration -->
