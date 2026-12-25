# Jev Context Compactor v0.5

Jev v0.5 selects evidence from agent transcripts under a fixed token budget. The planner groups tool calls with their results, scores stable source intervals with Jev 1.16.0 and packs disjoint ranges in chronological order. An independent verifier reconstructs the retained UTF-8 bytes and recounts the serialized input, tool definitions and response schema.

## Long-context accuracy

At a 4,096-token budget, the Jev Choice reader answered **281 of 503** [LongBench v2](research/V05-LONGBENCH.md) questions correctly with v0.5, compared with 246 using whole-exchange BM25. The accuracy gain was 6.96 percentage points (adjusted 95% CI +1.44 to +16.44, 10,000 paired domain bootstrap samples).

<!-- begin report-accuracy -->

| Benchmark | Metric | BM25 | Jev v0.5 | Difference |
| --- | --- | ---: | ---: | ---: |
| LongBench v2 (n = 503) | Accuracy | 48.91% | 55.86% | +6.96 pp |
| NVIDIA RULER (n = 260) | Mean official score | 66.33% | 72.85% | +6.52 pp |

<!-- end report-accuracy -->

On [NVIDIA RULER](research/V05-RULER.md), v0.5 outscored BM25 at all five input lengths. At 256K, the mean score increased from 61.06% to **72.12%**. The same 8K Qwen reader evaluated four cases per length for each of 13 task variants.

<picture>
  <source media="(max-width: 700px)" srcset="evidence/v05-ruler-mobile.svg">
  <img src="evidence/v05-ruler.svg" width="100%" alt="RULER scores for five selection methods at 16K, 32K, 64K, 128K and 256K. Jev v0.5 scored above BM25 at every length.">
</picture>

## Qwen3.8-27B inference

On the [15 LongBench questions that fit a 16K window](research/V05-QWEN.md), v0.5 reduced native input tokens by **67.45%** and measured time per correct answer by **71.08%** relative to full context. Both conditions used the same 4-bit MLX model, temperature zero and a one-token answer.

<!-- begin report-fit -->

| Context | Correct | Input tokens | Seconds / correct | Est. total USD | Est. USD / correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full context | 7/15 | 198,268 | 217.76 | $0.007951 | $0.001136 |
| Jev v0.5 | 9/15 | 64,537 | 62.98 | $0.007601 | $0.000845 |

<!-- end report-fit -->

At [Hugging Face’s NEAR AI rates](research/V05-PRICING.md) of $0.04 per million input tokens and $1.35 per million output tokens, v0.5 reduced estimated cost per correct answer by **25.64%** relative to full context. The estimate includes all 60 Jev scoring requests.

## Cache reuse

When mandatory records rotated, [simulated cache misses](research/V05-OFFLINE.md) fell from 7,695 in v0.4 to 864 in v0.5 (**88.77%**). Checkpoint reuse preserved the complete prior history prefix across 246 of 276 transitions. All 45 native projection checks passed across Chat, Responses and Messages.

[Implementation](ARCHITECTURE.md) · [Reproduction](GUIDE.md#reproduce) · [Evaluation protocol](research/V05-PUBLIC.md) · [Cost analysis](research/V05-PRICING.md)
