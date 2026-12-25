# NVIDIA RULER with a local Qwen reader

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
