# Keep the engine and verify the handoff

**Local decision, 24 December 2026.** Retain the existing Jev-only package. Use the host’s execution record to protect the current change and test. Keep graph packing and request filling in research. Defer a paid deployment. A controlled request reduction survived a fresh offline screen. Evidence of better decisions from that request change is still missing.

[Acceptance contract](ACCEPTANCE.md) · [Integration](CONTINUATION.md) · [Commercial limits](ADOPTION.md#after-the-offline-comparison) · [Reproduction](#reproduce-the-review)

## Which failure belongs where?

The [V63 retrospective](../evidence/jev-v63-plan.json) used existing measurements exactly once. The [record](../evidence/jev-v63-analysis.json) identifies three independent constraints.

- **Exposure.** Twelve long observations generated 464 of 500 patch views. A single 8-question batch could not cover more than eight views. The legal ordered minimum across the four decisions was 64 bodies, already achieved. Of 446,970 wire bytes, 110,624 were the first copies of source text, 14,464 repeated calls, 14,464 page overlap, 92,000 instructions, 46,000 criteria and 89,716 record framing. Escaping, the task and protocol made up the rest. Local o200k counted 113,328 serialized scoring tokens. The provider counted 142,839 inputs, with no per-field attribution. A minimum number of calls is knowable for the original layout. A minimum provider bill under a changed prompt is unknown.
- **Packing.** The smoke observation reached the scorer in every verification. It ranked sixth or eighth among views, sixth or seventh after the best page per exchange was retained. In Cedar the partial edit cost 130 tokens and only 69 remained for the 94-token test. In Ash a failure excerpt consumed the space. All capped methods missed the pair, even though the whole current edit and test needed only 564–566 of 670 tokens. Range vetoes correctly stopped delivery. They cannot tell the host what to make mandatory.
- **Scheduling.** The last V56 switch took 41.578 s. The 256 intervals between 257 starts imposed 40.960 s. The remaining 0.618 s includes the initial plan, the first start, excess gaps, drain and final packing. Those intervals overlap transport work. Individual callback medians of 149 ms and wire medians of 117 ms cannot isolate provider compute, capacity or service latency. No unpaced throughput was measured.

On all 32 V57 states, each of four ways to select and pack a trusted route from original joint scores reconstructed exactly the grouped reader request. That explains how 31 supported answers could arise without changing presentation. The 31.31% reduction in measured scoring input for grouping remains real. There are no new independent trials in V63.

## Current, targeted or new implementation

[V64 contract](../evidence/jev-v64-contract.json) · [Environment](../evidence/jev-v64-plan.json) · [Samples](../evidence/jev-v64-record.json) · [Reduction](../evidence/jev-v64-analysis.json)

<!-- begin architecture64 -->

| Implementation | Small p95 ms | Cold total ms | Max MiB | Local score inputs | Switch requests |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current | 6.95 | 518.65 | 164.03 | 698,012 | 257 |
| Targeted | 7.51 | 516.42 | 167.61 | 698,012 | 257 |
| Clean rewrite | 6.45 | 588.67 | 165.56 | 698,012 | 257 |
| Targeted + compact | 8.09 | 671.65 | 170.25 | 655,758 | 257 |
| Rewrite + compact | 7.34 | 740.79 | 165.03 | 655,758 | 257 |

<!-- end architecture64 -->

Each process ran 48 small decisions and two objectives on a new 1,321,599-token terminal state. Five fresh processes per arm in rotating order. The small p95 is the median of the five process p95s. Cold includes tokenizer setup, fixture generation, preparation, planning, scheduling, dummy response handling, packing and source verification. Scorer token measurement and the additional coverage audit were timed outside that interval. RSS covers the process. Local score inputs in the table cover small-trace cache misses only. The switch column covers the last wide decision only. Matching small traces use no link graph, so the difference between current and targeted there is a noise check.

The independent [rewrite](correction/rewrite.py) replaced exchange parsing, paging, preparation, selection, rendering of history rows and source reconstruction. Both arms used the public block types, envelope, schema, tokenizer, validated Jev reply format and same bounded host scheduler. The rewrite is a synchronous minimal implementation in the comparison. It lacks full CLI, custom-measure and migration support. Its local p95 improved 14.1% over targeted, short of 20%, and its cold total rose 14.0%. It lost the cold comparison in every paired round. There is no justification to take on the migration.

The compact arm shortened score instructions, encoded records as positional arrays and split large whole observations for scoring while retaining the complete reader unit. Every proposed view remained visible across questions. All fragments had to resolve. The two compact arms saved 6.05% in small local scoring inputs, required the same 257 cold requests and increased cold total by 30.1% and 25.8% respectively. Both failed. A wire-byte reduction alone would have been misleading.

### Verification

The [host link](../examples/validation.py) takes the current revision, suite, authoritative launch sequence and the complete exchanges. It disregards text claims, binds the exact source and carries a negative report just as it carries a positive one. Late finishes cannot override a later launch. A conflict, absent validation, superseded run, pending latest run or insufficient space prevents a handoff. The caller owns truth, completeness and atomic permission checks. A forged trusted event log is outside the selector’s ability to detect.

In 12 seeded projects × 10 states the linked current runtime, targeted and rewrite configurations each delivered 24 positive and 36 negative audits and withheld 60. The unlinked uniform-tie control withheld all 120. The 60 useful recoveries came from the host. A constant 50-point change across repeated project templates gives a degenerate resampling interval. It cannot quantify deployment uncertainty.

### Starting record versus graph

The three unchanged request paths reproduced every V40 selection, with the same 6/8 complete workflow states. Historical V45 joint scores for the starting record identified 14/14 entries. Issue BM25 and TF-IDF each found 9/14. For either comparison the paired difference was five wins, zero losses, with a descriptive whole-family 95% interval of 14.3 to 64.3 percentage points. Jev saw all reports in the joint state. Only the lexical controls searched descriptions alone. We cannot infer the quality of a cheaper issue-only Jev prompt. The targeted and independent routes reproduced all 14 grouped packets, and the original selector already preserved every complete path there.

In 12 new families with three possible starting points, each was forced first in turn, without regard to the true target. Complete structural packing retained 180/180 valid paths against 0/180 for individual ranking when unrelated evidence scored ahead of dependencies. Coherent scores gave 180/180 to both. The targeted arm blocked all 36 malformed winning paths in each intervention. Under competing scores, **126 of the 180 complete routes belonged to the wrong starting issue**. The extreme difference follows directly from the score intervention. It demonstrates a mechanism and offers no estimate of model accuracy. Graphs came from trusted host declarations. Deriving authority from untrusted log text would invalidate the design.

The initial ordering never placed the target last. [V66](../evidence/jev-v66-analysis.json) balanced all six permutations of the three report positions on each of the same twelve disjoint histories. The newest-root rule recovered 24/72. BM25, TF-IDF, character trigrams and rank fusion each found 12/72. BM25 versus newest had eight wins and twenty losses, with an interval of −33.3 to +8.3 points. Simple recency kept the correct root 16 times, never with its entire route. The six permutations are repeated observations. No new Jev result exists for these cases.

## A narrower handoff

[V65 contract](../evidence/jev-v65-contract.json) · [Environment](../evidence/jev-v65-plan.json) · [Samples](../evidence/jev-v65-record.json) · [Reduction](../evidence/jev-v65-analysis.json)

<!-- begin audit65 -->

| Audit policy | Complete / 16 | Reader tokens | Planned calls | Local score inputs |
| --- | ---: | ---: | ---: | ---: |
| Mandatory floor | 16 | 7,806 | 0 | 0 |
| Unpinned ties | 16 | 10,376 | 24 | 42,846 |
| Pinned ties | 16 | 10,290 | 70 | 123,780 |
| Uncapped full | 16 | 28,474 | 0 | 0 |
| Greedy recency | 16 | 10,376 | 0 | 0 |
| Strict suffix | 16 | 8,680 | 0 | 0 |
| Observation mask | 0 | 5,202 | 0 | 0 |
| BM25 | 0 | 10,456 | 0 | 0 |
| TF-IDF | 0 | 10,456 | 0 | 0 |
| Trigrams | 6 | 9,966 | 0 | 0 |
| Pinned BM25 | 16 | 10,410 | 0 | 0 |

<!-- end audit65 -->

A scripted client requested directory listings, parallel file reads, edits, tests and renewed access to a policy. The eight trajectories ran for 72 turns, including 56 over the 1,050-token repair cap before selection. The separate audit objective kept the two required exchanges and protected control at exactly 484–494 tokens. On returning to repair the policy was present after a fresh read on all eight trajectories. Those reads are part of the cost. Keeping the nominal cap after pinning caused **more** page expansion in these histories, increasing planned calls from 24 to 70. Requesting the exact floor left no remaining selection decision. Suffix, greedy recency and tied scores also kept every pair here. The edit and test were adjacent.

The repair turns themselves still planned 64 requests, 109,872 local scoring inputs and 69,562 reader tokens using synthetic ties. All eight final modules passed three visible checks. The separate grading process rejected all four deliberately defective variants and accepted the other four. No method receives credit for solving a project. This is a tool and grader exercise. The same scripted trajectory supplied every comparison. The later host example also rejects one observation assigned to multiple revisions. This hardening postdates the archived runs.

## Filling unused request space

[V66 design](../evidence/jev-v66-contract.json) · [V66 samples](../evidence/jev-v66-record.json) · [V67 design](../evidence/jev-v67-contract.json) · [V67 environment](../evidence/jev-v67-plan.json) · [V67 samples](../evidence/jev-v67-record.json) · [V67 reduction](../evidence/jev-v67-analysis.json)

Even halves reduced planned requests from 2,892 to 2,412 across six equal-width bands, short of the 20% gate. Three bands saved nothing. Local scoring tokens rose 2.12%. When each unit has the same length, the last piece can waste the same space in every request.

[V67](correction/fill.py) groups at most eight consecutive whole exchanges before considering a new group of eight. Within each group it measures exact escaped cost and fits part of the next observation into unused space. Segments keep their entire call, UTF-8 offsets and at least 128 overlapping bytes. The score is the maximum over an exchange’s judgments. Every fragment must resolve and only the original complete exchange can reach the reader. The host verifies whole source coverage independently. Caches bind to the format, exact body, source positions, mandatory state, task and cap. This prototype accepts only individually affordable single-result exchanges, with no graph, additional pins or range arguments. It refuses unsupported inputs. Generalized use would need to preserve all production paths and vetoes.

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/cache-return-mobile.svg">
  <img src="../evidence/cache-return.svg" width="100%" alt="Across eight offline timelines, planned requests fell from 2,888 to 1,774. The return to A accounted for every net local token saving.">
</picture>

<!-- begin fill67 -->

| Layout | Switch calls | All calls | All questions | Wire bytes | Local score inputs | Total ms | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Current | 1,234 | 2,888 | 2,998 | 45,884,472 | 16,624,074 | 1,677.18 | 187.66 |
| Even halves | 1,066 | 2,369 | 5,106 | 44,019,011 | 15,981,491 | 2,597.78 | 195.73 |
| Spare space | 887 | 1,774 | 3,875 | 39,394,533 | 14,316,165 | 1,955.50 | 156.89 |

<!-- end fill67 -->

These are planned cache misses for one traversal of eight mixed histories, each with 144 observations, an append to 160, an objective switch and a return. There were 72 fresh processes across methods, three rotating rounds per history. Timing sums the median wall time per history through verified delivery. Peak memory is the largest high-water value. No transport ran. Every tied reader packet matched. Local processing rose 16.59% and peak RSS fell 16.39%. Switch volume fell 28.12%, total misses fell 38.57% and local scoring tokens fell 13.88%. Leaving one history out gave switch reductions of 27.3–29.0%. The byte-only lower bound was 742 switch requests before JSON, calls, instructions or overlap. At 160 ms between starts the average switch floor would be 17.58 s versus 24.52 s. These scheduling constraints cannot determine actual service time.

This passes only the offline volume and resource screen. The new layout asks **more questions** and changes the context of each judgment. Scorer input for a cold switch actually increased 1.26%. A 256-entry cache preserved both objectives in the new layout. A larger native cache, fewer returns, or a changed protected revision could remove the benefit. Neither semantic behavior nor actual billing has been measured on the proposed bytes.

## What remains in production?

| Responsibility | Decision and failure prevented |
| --- | --- |
| Source snapshots, atomic exchange parser and one renderer | Retain. They prevent partial tools, hidden source edits and changes between scoring and delivery. |
| Tokenizer, byte provenance and range veto | Retain. Independent reconstruction and a final recount prevent clipped, missing or altered evidence. No authority is inferred. |
| Jev session, exact identity and bounded admission | Retain. They constrain duplicate work, partial batches, uncontrolled backlog and unsafe reuse. Workload-wide durability and authorization remain external. |
| Validation link | Use the host example when the host has a trustworthy complete log. No second selection engine ships. |
| Structural packing and the spare-space encoder | Research only. Require an independent benefit on unknown starting records and actual reader decisions before integration. |
| Clean rewrite, fixed cuts and balanced halves | Reject under these gates. Keep the evidence. Removing the research directory from an installation requires no migration because the wheel never includes it. |

No runtime source changed in this phase. A future replacement would require versioned opt-in, the same complete CLI and Python contract, offline differential replays, a separate authorization for novel bodies and a demonstrated real benefit on paired tasks. Rotate sessions on migration. Roll back with the old wheel and original source snapshots, never by sending an old body again. Delete redundant production paths at cutover. Stop the paid product effort if an adequately powered independent comparison cannot beat the strongest feasible alternative on quality-adjusted value or cost per accepted outcome.

## Reproduce the review

Use a full checkout and the locked environment. The [proof](correction/proof.py) pins each first record, validates archived sources and recomputes only numeric summaries for V64–V67. V63 is closed. The checks do not repeat its analysis or rerun the later measurements. Local elapsed time and environment fingerprints belong to the sealed implementations.

```sh
.venv/bin/python -m research.provenance
revision="$(git rev-parse HEAD)"
export PYTHONPATH="$PWD/tests/guard"
.venv/bin/python -m research.correction.report
for study in 65 66 67; do
  .venv/bin/python -m research.correction.followup verify "$study"
done
.venv/bin/python -m research.review "$revision" /tmp/jev-review-"$revision".html
```

The review exporter requires a new output path. A rebuild without a separate QA file omits local install attestations. Release artifacts are local and include no credential, supervisor or account ledger.
