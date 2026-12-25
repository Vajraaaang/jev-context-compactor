# v0.6.0-exp1 · what the reader actually receives

This reversible [research module](v06/intact.py) leaves the v0.5 package unchanged. The [frozen protocol](V06-PLAN.md) records the primary candidate, comparison arms, cohorts and acceptance criteria. The candidate uses Jev alone for relevance. It has no credentials, transport, file access for evidence, or automatic retry path.

## Default path

1. Freeze an immutable transcript, instructions, task, tools and delivery limits. Bypass selection on a fitting original. Plan all remaining Jev questions before spending. Neither a required byte range nor a reference answer is an input to ranking.
2. Rate immutable source views once. Use the complete request body and the ordered source parents as the reuse identity. Use the Jev score, confidence and original tie order. Preserve placement across delivery budgets. Reject incomplete, duplicated or invalid responses.
3. Consider a unit as a whole. Preserve chronological order and the entire tool exchange. Every scored result byte must come from a selected unit. Joining adjacent ranges changes no bytes. Calls are structural context. Pinned and unresolved records are mandatory. An oversized unit is marked as excluded even if the next one fits.
4. Before delivery, reconstruct the requests, validate each receipt, replay inclusion, independently decode all retained source ranges and rebuild the complete serialized input. Recount both JSONL and schema, including tool declarations. A missing host obligation vetoes delivery. The optional Jev Choice envelope has a separate 22,500-byte limit.

The host retains a per-unit trace with source parent, question bytes digest, request body digest, ordered binding, batch, slot, rank, exact per-record intervals and inclusion reason. Each source record also has its own digest and a complete list of selected units. A partial record has explicit gaps. No block receives a whole-passage score for a shortened excerpt. Only the two verified wire payloads go to the reader.

### Running the offline host

From a locked development checkout, import `research.v06`. An existing host supplies exact, trusted `JevReply` objects. The following example fits without scoring and runs offline.

```python
from jev_compactor import Block
from research.v06 import plan

history = (Block("event", "The dry run succeeded.", pinned=True),)
request = plan(history, "What was verified?", 4096)
assert request.requests == ()
decision = request.resolve()
stdin, schema = request.deliver(decision, required_ranges=[("event", 0, 11)])
assert decision.packet.status == "full"
```

For a pressured history inspect `request.requests` and supply their matching replies to `resolve`. `layout="intact"` is the default. `layout="fine"` uses the smaller independent score layout. `choice_wire=True` adds the Jev reader envelope constraint. `no_fit` and `wire_limit` are unavailable outcomes. Inspect the audit before deciding whether to allocate more resources. The experiment is limited to JSONL. Existing native product renderers are unchanged.

### Optional semantic path

- [Closed-set questions](v06/checks.py) classify the visible task and assess each applicable requirement on the actual reader packet. Only listed sources can be cited. Ties yield unknown. Incomplete coverage of a declared exhaustive task vetoes the estimate. Multiple constraints can be missed by the single classification. Source references prove location, never semantic truth.
- [Joint selection](v06/interventions.py) tests the strongest feasible anchor with the existing companion and up to two complete alternatives. The host executes only a valid bound Choice. A comparison that does not fit has no joint effect. A missing, invalid or tied response to an issued question cannot silently become an acceptance.
- [Checked delivery](v06/host.py) refuses incomplete or unknown coverage. One authorized lookup can expose an exact range of up to 1,536 bytes to resolve a specific gap. Jev evaluates the proposed bytes with the current packet. Oversized offers shrink the menu. The read is bound to a source, allowlist, generation and range. The resulting exchange and tool declaration are charged against the original budget. Whole optional units can be displaced. A fresh coverage decision is required on the revised bytes. A second lookup through the same gate fails.
- The optional `exact_totals` function checks integer vectors and their declared row counts over a host-specified complete collection of records. It cannot verify that the host knew about every relevant source. None of these optional functions is a dependency of Intact.

## Trace audit

The [independent range audit](v06/geometry.py) reads only sealed inputs and numeric receipts. [The numeric record](../evidence/v06-geometry.json) separates previously charged work from the new packing experiment. Reconstructing these packets cost no additional API fees. Standalone costs below include all attributable scores, including those that failed to yield a usable packet.

| Layout and target | N | Delivered | Plan or fixed prompt limit | No complete unit fits | Top unit skipped | Verified result ranges | Standalone scoring USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Intact at 4K | 503 | 490 | 12 | 1 | 2 | 1,311 | 2.658687864 |
| Fine at 4K | 503 | 472 | 31 | 0 | 0 | 3,605 | 2.567606076 |
| Intact at 2K | 503 | 482 | 13 | 8 | 125 | 569 | 2.641554258 |

**No original 4K planning refusal was solved.** Intact also lost item 297. Its minimum was 3,718 units before optional evidence, and none of the 226 rated units fit. Fine inherited 30 planning refusals and one fixed-prompt failure from the smaller scoring layout. Its lower total spending partly reflects work that could not run. No request or aggregate byte ceiling was increased.

At 2K, stable 4K scoring delivered 18 questions that v0.5 had refused but lost eight previously available questions. It kept 464 feasible and left 13 unavailable in both versions. The 18 newly available cases cost $0.678027273 in standalone scores. The eight lost cases still consumed $0.198271815. All 22,469 scoring requests for the stable 2K view could be reused after 4K scoring. Reuse improved but the top unit no longer fit in 125 cases, including the eight failures. A stable layout alone does not guarantee a good smaller packet.

### Smaller delivery window with the same scoring layout

**Reject this default at 2K.** Intact answered 231 of 503 correctly. v0.5 answered 248 and v0.4 answered 260. Of the 18 newly available items Intact got 12 right. Among the eight newly unavailable items the original had six correct. On the 464 shared feasible items, Intact fell from 242 to 219. The net loss is 17 answers. The candidate won 51 and lost 68 in direct comparison with v0.5. The adjusted domain interval was −15.12 to +5.10 percentage points. Keep all missing decisions in the denominator.

| Method | Correct | Unavailable | Errors at high confidence / high-confidence answers | Cold USD / correct | Warm score cache USD / correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Intact | 231 | 21 | 53 / 134 | 0.011535 | 0.00009945 |
| v0.5 | 248 | 31 | 41 / 146 | 0.010459 | 0.00010545 |
| v0.4 | 260 | 16 | 53 / 153 | 0.010662 | 0.00009451 |
| BM25 | 214 | 1 | 43 / 94 | 0.000110 | 0.00010969 |

The warm sensitivity prices only the downstream reads, assuming every required score has a usable receipt. For Intact the sealed 4K cache covered the 2K requests. v0.5 would need its own 2K cache to realize the figure shown. Cold Intact cost 105.16× BM25 per correct and required a reader price of at least $23.446589 per million for parity at fixed behavior. It also took more active time per correct, so there was no nonnegative host-hour crossing against BM25. The active-time crossing versus v0.5 was $0.533997 per hour, at lower accuracy.

Actual incremental work comprised 162 requests, 384,348 billed inputs and 7,452 free outputs for $0.008071308. Another 320 reader decisions matched earlier exact packets. The [assignments](../evidence/v06-stable.json) and [paired numerical audit](../evidence/v06-stable-analysis.json) include all controls and all individual adverse bounds. The following [controlled interventions](V06-CONTROLS.md) evaluate a different question about adding a sufficiency check.

### First regression, LongBench ordinal 466

All ranges use zero-based read IDs and half-open UTF-8 byte intervals. The [prior audit](V05-LOSSES.md) separated the key event in read 2, its condition in read 12 and an independent explanation in read 51. The selector did not receive these coordinates.

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/v06-coverage-mobile.svg">
  <img src="../evidence/v06-coverage.svg" width="100%" alt="All three packets kept the rule. All lost the event in read 2. Only Fine retained the independent explanation in read 51.">
</picture>

| Layout | Event | Rule | Independent explanation | Reader units | Choice bytes | Score calls | Billed score inputs |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| Existing 4K | Lost in middle | Kept | Missing | 4,096 | 18,360 | 27 | 127,198 |
| Intact 4K | Skipped | Kept | Missing | 3,865 | 17,312 | 27 | 127,198 |
| Fine 4K | Missing | Kept | Kept | 3,938 | 17,818 | 72 | 168,222 |
| Intact 2K | Skipped | Kept | Missing | 1,761 | 8,331 | 27 | 127,198 |

Intact lost both surviving ends of read 2 and added read 71 [0, 1904). It fixed the attribution error but did not recover the clue. Fine delivered read 51 [4094, 5984) including the complete explanatory range [5570, 5730). It kept [0, 2046) of read 12 and [4094, 6121) of read 22. It displaced the two ends of read 2, the rest of 12 and the beginning of 22. It added whole scored ranges from reads 13, 41, 50 and 63. The separate answer evaluation determines whether this helped the reader.

## Reproducibility

From the project root with the locked development dependencies installed, run the offline tests and the [numerical audit](v06/audit.py).

```sh
.venv/bin/python -m pytest -q tests/test_v06.py tests/test_v06_results.py
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.v06.audit
```

The tests use synthetic offline replies. No fixture score is evidence of semantic understanding. The audit checks file identities, denominators, recorded cost, paired intervals, outcomes and the decision rules. Each printed count triple is correct, assigned, missing. A false numerical gate is a measured failure to clear the product standard. An audit failure exits with an error. The development checkpoint covers the first 115,858 calls. Historical source verification remains in `research.provenance`.

Full private reconstruction in [replay.py](v06/replay.py) requires the pinned public sources and already settled receipts. It has no method for recreating an absent observation. The candidate protocols, reducers and numeric comparisons are separate from the archive.

### Matched semantic probes

The [control generator](v06/perturb.py) derives 48 questions from eight fresh input pairs generated with the pinned RULER code at 4K. The public configurations are `niah_multikey_2` and `vt`, with seeds 116601 and 116602. Only the input records supply values. Neither the generator's graded output nor an answer key enters the selector. Each source pair supplies a direct fact, a four-link variable dependency, a comparison, an effective update, an exception, and a four-record sum. These are custom interventions. Their accuracy does not count toward any official RULER result.

Seven versions of the same evidence place the key statement in the middle, at the beginning, at the end, or across two reads. The three remaining versions remove the necessary statement, remove an irrelevant one, or substitute an incompatible value for a distractor while preserving the original statement. The two reads concatenate to exactly the same original bytes in the middle and boundary conditions. The task, options and generation allowance are constant across each set. All versions fit in full. No relevance call is needed. The experiment measures whether checking helps the reader decide when a correct answer is possible.

The [reducer](v06/probe_results.py) counts false support on missing and contradictory evidence separately. An unknown or failed decision receives no credit as detection. It also counts withheld correct answers, errors despite claimed support, unnecessary withholding on complete cases and incorrect answers at maximum returned probability of at least 0.90. Resampling the eight source pairs and the six requirement classes separately guards against treating 336 variants as independent questions.
