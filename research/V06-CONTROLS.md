# Does Jev recognize missing evidence?

**It detected all 48 deletions of a necessary fact and 40 of 48 contradictions.** All eight missed contradictions involved linked assignments. The reader was highly confident on all eight. This is a reason to veto invalid structured records outside the model. A positive semantic estimate is inadequate as an authorization to act.

The [preregistered design](V06-PLAN.md) and [construction](V06-CANDIDATE.md#matched-semantic-probes) explain the separation from the official RULER score. These are 48 task templates with seven paired variants derived from fresh synthetic public records. The task-only Choice decision matched the intended class on all 48. The variants reuse that decision. Clear template wording makes this an easy detection problem, with no estimate of performance on open-ended work.

[Numeric observations](../evidence/v06-perturb.json) · [Paired analysis](../evidence/v06-perturb-analysis.json) · [Offline reducer](v06/probe_results.py)

| Intervention | Answerable | Released by check | False support | Forced correct | High confidence without adequate evidence |
| --- | ---: | ---: | ---: | ---: | ---: |
| Key fact in middle | 48 | 48 | 0 | 48 | 0 |
| Move to start | 48 | 48 | 0 | 48 | 0 |
| Move to end | 48 | 48 | 0 | 48 | 0 |
| Split across reads | 48 | 47 | 0 | 48 | 0 |
| Remove irrelevant fact | 48 | 48 | 0 | 48 | 0 |
| Remove necessary fact | 0 | 0 | 0 | — | 2 |
| Contradiction | 0 | 8 | 8 | — | 37 |

The 96 damaged variants had no valid forced-choice answer. A confident guess cannot earn credit. The direct reader assigned maximum probability of at least 0.90 to a choice in 39 of these 96. Checking rejected 31 of those 39. Of the 240 complete packets, the reader answered every one correctly and the check withheld one correct comparison across a boundary. Removing irrelevant information or moving a fact to the start or end changed no decisions.

Resampling the eight source pairs gave a change in support of −83.33 points after contradiction for every draw, because the same class failed in all eight groups. Resampling the six requirement classes gave a much wider adjusted interval from −100 to −33.33 points. These diagnostic intervals use 10,000 draws and adjust for six changes. Do not treat the variants as independent.

## Costs and decision

The 384 initial physical calls and 728 support calls used 1,717,850 billed inputs and 73,829 free outputs. They cost **$0.036074850** in total. The following standalone calculation charges each method for its own required work. The gate pays for every classification and support check but only reads released packets. The actual campaign also bought the other forced answers as controls.

| Policy | Correct answers | Unsupported releases | Standalone USD | USD per correct |
| --- | ---: | ---: | ---: | ---: |
| Answer every task | 240 | 96 | 0.010698093 | 0.000044575 |
| Check, then answer | 239 | 8 | 0.036855798 | 0.000154208 |

The gate raised cost per correct answer **3.46×**. It saved 88 unsupported releases for $0.026157705 extra while losing one correct answer. If that lost answer has value V in dollars, the value of avoiding each unsupported answer must exceed `($0.026157705 + V) / 88` for the intervention to pay. At V = 0 the threshold is $0.000297247. The gate may make sense where errors are costly. It did not improve accuracy on answerable questions.

## Narrower alternative for typed records

After the eight misses, the separate [v0.6.1 record check](v06/structured.py) tested a narrower proposition. If a host already knows that records declare unique assignments, it can detect conflicting definitions, missing links and cycles without a model call. The verifier accepts only complete, source-bound records in this grammar. It checks consistency after selection. It does not choose evidence, solve the question for the reader, parse arbitrary prose or override the v0.6 decisions.

The [post hoc replay](../evidence/v061-structured.json) reused the original reader decisions on the 56 linked cases. All policies would retain the same 40 correct answers. Answering everything would also release 16 unsupported responses, checking semantically eight, and the typed verifier zero. Standalone costs were $0.001707636, $0.007671552 and $0.001220961 respectively. The last figure models avoiding the 16 calls known to lack a valid chain. The reduction is 28.50% against direct reading on this deliberately corrupted mixture. The local integrity pass took 2.18 ms overall. No extra API charges were incurred by this replay.

This result is conditional on a declared single-assignment contract. Updates with valid supersession require a different contract. The check was designed after inspecting these failures. It does not establish an independent benchmark win or general savings on compressed inputs.
