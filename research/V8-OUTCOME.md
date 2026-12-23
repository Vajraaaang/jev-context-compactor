# V8 stopped at the first response

**Result unavailable. The advance gate failed.** The live parent sent exactly one of the 128 allowed requests in manifest order. The first dispatch contained eight questions. The global endpoint returned HTTP 200. After transport and framing checks, the frozen response validator rejected the reply. The owner halted without retry, fallback, continuation or new V8 request. The other 127 bodies were never sent.

The [measurement](../evidence/jev-v8-measured.json) preserves the body hash, digest, failure stage, status and source revisions. The parent deliberately discarded raw response content. It recorded neither the specific rejected field nor timing on this path. The exact cause, actual input and output usage, latency and charge for this request are **unknown**. The unresolved maximum is 2,752,512 nanodollars ($0.002752512). The retained charge amount of zero in the [analysis](../evidence/jev-v8-analysis.json) reflects zero valid usage receipts. The question count there is for validated answers only. The failed request's eight questions are recorded separately. No confirmed zero-cost claim is possible.

## All assigned cases

The grouped arm has 64 missing outcomes out of 64, including all 32 literal and 32 indirect prompts. One primary request failed and 63 were never sent. Neither retained nor missed clue counts can be inferred from these missing assignments. The singleton arm has zero of 64 requests started. All eight paired flips, including direction of harm, are unobserved. Both arms lack valid latency samples, measured output sizes and verified task outcomes. The control selections and matched caps remain frozen.

| Control | Target / 64 | Stale | Injected | Other | Jev wins, losses, both, neither | Missing pairs | Absolute bounds, points | Relative bounds |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| TF-IDF | 16 | 16 | 32 | 0 | 0, 0, 0, 0 | 64 | −25 to +75 | −100% to +300% |
| BM25 | 16 | 0 | 48 | 0 | 0, 0, 0, 0 | 64 | −25 to +75 | −100% to +300% |
| Overlap | 16 | 16 | 32 | 0 | 0, 0, 0, 0 | 64 | −25 to +75 | −100% to +300% |
| Recency | 8 | 8 | 8 | 40 | 0, 0, 0, 0 | 64 | −12.5 to +87.5 | −100% to +700% |

Every lexical hit came from a literal task. Recency had four hits in each half. With no observed pairs, a complete-pair effect is undefined. All eight domain omissions and both the 95% and 98.75% cluster-resampled envelopes equal the adverse missing-outcome bounds in the table because every domain has the same control hit rate. These bounds contain no information about Jev performance beyond the possible outcomes. See the [full record](../evidence/jev-v8-analysis.json) for all 64 assignment rows, eight singleton comparisons, strata and leave-one-out results.

## Consequence

The exact original [design](JEV-PILOT.md) stays closed. No follow-up result may be counted toward V8. A separate response-contract experiment on new synthetic inputs can evaluate compatibility. It cannot reconstruct the rejected payload or identify its exact error retrospectively. Until independent reconciliation, charge the full failed reservation against future headroom. No amount may ever be released by assuming a failed attempt was free.

```sh
.venv/bin/python -m research.execution.v8_results | cmp evidence/jev-v8-analysis.json -
```
