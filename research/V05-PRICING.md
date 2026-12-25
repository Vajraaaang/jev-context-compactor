# Jev v0.5 inference costs

## Full context and compaction

On the [15-question Qwen comparison](V05-QWEN.md), Jev v0.5 used 64,537 reader inputs versus 198,268 with full context. Both generated 15 output tokens. The 60 Jev scoring requests accounted for 238,073 billed inputs at $0.021 per million.

| Component | Full context | Jev v0.5 |
| --- | ---: | ---: |
| Qwen at Hugging Face rates | $0.007950970 | $0.002601730 |
| Jev selection | $0 | $0.004999533 |
| Estimated total | $0.007950970 | $0.007601263 |
| Correct | 7 | 9 |
| Estimated USD per correct answer | $0.001135853 | $0.000844585 |

The modeled total fell 4.40%. Dividing each total by its observed correct count gives a 25.64% reduction per correct answer.

## Hosted rates

The [25 December 2026 snapshot](../evidence/v05-qwen-prices.json) covers [Hugging Face](https://router.huggingface.co/v1/models/Qwen/Qwen3.8-27B) and [Prime Intellect](https://api.pinference.ai/api/v1/models). The [offline calculation](v05/hosted.py) minimizes the uncached bill on a single route within each service. For input and output counts *I* and *O* at rates *p* and *q* per million, the reader cost is *(Ip + Oq) / 1,000,000*. Prices use the hosted Qwen3.8-27B base model. Token counts and outcomes come from the [4-bit MLX conversion](https://huggingface.co/mlx-community/Qwen3.8-27B-4bit) running locally.

The workload table counts each distinct generation once across the [main study](../evidence/v05-ruler-main.json), [calibration](../evidence/v05-ruler-cal.json), [Qwen panel](../evidence/v05-qwen-16k.json), [coding observations](../evidence/v05-agent-observations.json) and subsequent [LongBench](../evidence/v06-qwen-16k.json) and [RULER](../evidence/v06-ruler.json) extensions. The deployment tables assign each method its own selection and reading charges, including shared decisions at full price. HF denotes Hugging Face through NEAR AI. Prime denotes Prime Intellect Flex.

<!-- begin hosted-estimates -->

| Route | Offers compared | Input USD / M | Output USD / M | Reader USD |
| --- | ---: | ---: | ---: | ---: |
| Hugging Face · NEAR AI | 15 | $0.04 | $1.35 | $0.300417930 |
| Prime Intellect Flex | 3 | $0.06 | $1.95 | $0.446817270 |

| Observed work | Generations | Input | Output | HF USD | Prime USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| RULER calibration | 106 | 432,768 | 3,864 | $0.022527120 | $0.033500880 |
| RULER main | 1,126 | 4,545,126 | 42,041 | $0.238560390 | $0.354687510 |
| RULER Intact additions | 31 | 132,085 | 904 | $0.006503800 | $0.009687900 |
| LongBench 16K, original three methods | 45 | 322,319 | 45 | $0.012953510 | $0.019426890 |
| LongBench Intact additions | 14 | 57,604 | 14 | $0.002323060 | $0.003483540 |
| SWE calibration, observed turns | 126 | 306,215 | 3,927 | $0.017550050 | $0.026030550 |
| Total | 1,448 | 5,796,117 | 50,795 | $0.300417930 | $0.446817270 |

### LongBench · 15 questions

| Method | Correct | Input | Output | Jev USD | HF total | HF / correct | Prime total | Prime / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 7 | 198,268 | 15 | $0.000000000 | $0.007950970 | $0.001135853 | $0.011925330 | $0.001703619 |
| BM25 | 6 | 59,514 | 15 | $0.000000000 | $0.002400810 | $0.000400135 | $0.003600090 | $0.000600015 |
| Jev v0.5 | 9 | 64,537 | 15 | $0.004999533 | $0.007601263 | $0.000844585 | $0.008901003 | $0.000989000 |

### RULER · 260 cases

| Method | Correct | Input | Output | Jev USD | HF total | HF / correct | Prime total | Prime / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 153 | 1,059,232 | 8,332 | $0.000000000 | $0.053617480 | $0.000350441 | $0.079801320 | $0.000521577 |
| Jev v0.4 | 162 | 1,013,004 | 7,248 | $0.706354887 | $0.756659847 | $0.004670740 | $0.781268727 | $0.004822646 |
| Jev v0.5 | 166 | 1,132,408 | 7,094 | $0.711118737 | $0.765991957 | $0.004614409 | $0.792896517 | $0.004776485 |
| Strict suffix | 31 | 942,034 | 11,055 | $0.000000000 | $0.052605610 | $0.001696955 | $0.078079290 | $0.002518687 |
| Head + tail | 27 | 996,439 | 13,218 | $0.000000000 | $0.057701860 | $0.002137106 | $0.085561440 | $0.003168942 |

<!-- end hosted-estimates -->

## Reproduction

The [calculator](v05/economics.html) uses both listed token rates for hosted Qwen. The local-rate control restores the measured external reader fee of $0. The original Jev Choice comparisons retain the recorded Jev rate. See the [Hugging Face pricing fields](https://huggingface.co/docs/inference-providers/hub-api) and [Prime model catalog documentation](https://docs.primeintellect.ai/inference/overview) for rate definitions.
