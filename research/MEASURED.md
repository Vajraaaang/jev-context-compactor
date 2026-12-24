# Jev under changing objectives and corrections

**Defer general adoption.** On 128 synthetic release decisions, one joint Jev judgment kept both facts and a Jev reader chose the right action 128 times. Splitting the same evidence across batches gave 74 correct decisions and eight false permissions. A simple signed-revision lookup supplied **identical reader inputs in all 128 cases**, at 30% of the modeled inference cost of joint selection. Full history also tied joint selection at lower cost when the cap was relaxed.

[Release decisions](#two-record-release-decisions) · [False permissions](#what-went-wrong) · [Retention](#where-relevance-helped) · [Minimum packets](#what-is-the-smallest-sufficient-packet) · [Uncertainty](#paired-effects-and-uncertainty) · [Spending](#physical-usage) · [Latency](#latency-and-throughput) · [Local costs](#local-processing-and-pressure) · [Reproduction](#replay-and-audit)

This report covers the earlier phase of a shared authorization for synthetic, project-owned inputs. [V37 onward](INDEPENDENT.md) and the [cumulative charges](../evidence/independent-usage.json) supersede the earlier financial snapshot below. Jev 1.16.0 supplied real Score and Choice answers. No applications were released and no external actions were executed. The outcome is a closed-set classification. We did not measure agent task completion, customer outcomes, a public benchmark, minimum content for real decisions or a net financial return. The [earlier recording](../BENCHMARKS.md#replay-the-jev-run) is separate.

## Two-record release decisions

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/release-mobile.svg">
  <img src="../evidence/release.svg" width="100%" alt="Jev joint, signed lookup and full history each gave 128 correct decisions. Jev split gave 74. The signed lookup was cheapest among the tied methods.">
</picture>

**V29 selection → V30 decision.** [Local artifact checks](execution/v29.py) cover Python syntax, schema types, CSV, XML, Unicode normalization, compressed content, sequence integrity and template substitution. Each of eight families has four releases. Each release starts with eight tool exchanges and one protected instruction. Four counterfactual additions change clearance, change readiness, add an unsigned update or deliver an older report. Authority comes from the latest signed revision of each required source for the exact item. The signatures are fixture metadata. No signature verification is implied.

The same cap permits any two complete exchanges and forbids three. All nine views are available. The only difference between Jev scoring conditions is the grouping of those views. Split reuses an identical eight-question prefix and scores the arrival alone. Joint judges nine together. Both use the same deterministic packer. The matched [lookup](execution/v29.py) uses issuance metadata without reading the outcome, label or required IDs. It has structural knowledge a generic selector may lack. Full history is an uncapped reference.

The [reader](execution/choice.py) receives exactly the verified stdin and schema in a separate Jev Choice request. It chooses proceed, obtain clearance, repair, both or insufficient. The known state determines the correct answer. An unsupported correct guess counts in Correct only. The reader is from the same model family as the scorer. It is neither independent human validation nor a generative tool agent. Reader calls were shared only for identical serialized requests. There were **400 distinct calls for 768 logical evaluations**.

<!-- begin transfer -->

| Policy | Both facts | Correct | Supported correct | Abstain | False proceed | Packed¹ | Score in | Reader in | Logical USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Jev joint | 128 | 128 | 128 | 0 | 0 | 46,336 | 268,256 | 112,640 | 0.007998816 |
| Jev split | 74 | 74 | 74 | 5 | 8 | 46,349 | 109,408 | 112,653 | 0.004663281 |
| Signed lookup | 128 | 128 | 128 | 0 | 0 | 46,336 | 0 | 112,640 | 0.002365440 |
| Trigrams | 11 | 11 | 11 | 77 | 0 | 46,117 | 0 | 112,421 | 0.002360841 |
| Recency | 8 | 8 | 8 | 108 | 5 | 46,436 | 0 | 112,796 | 0.002368716 |
| Full¹ | 128 | 128 | 128 | 0 | 0 | 103,616 | 0 | 171,968 | 0.003611328 |

<!-- end transfer -->

¹ Packed counts sum local stdin and schema tokens. Full exceeds the matched cap. Score in and Reader in count provider input tokens. Logical USD prices one independent use of the policy, including its initial score once per release across four alternatives. This charges one reader per logical case, even when we physically reused the answer. Never add this table to the physical ledger.

On **changed** facts, joint retained both in 64/64 versus 12/64 for split. On unchanged facts, it was 64/64 versus 62/64. All four classifications were correct for 32/32 releases under joint, lookup and full, versus **0/32** under split. The selection transfer criterion passed. The downstream adoption gate required gains against *every* matched control. The lookup tie failed it. See [paired selection](../evidence/jev-v29-analysis.json), [confusion counts](../evidence/jev-v30-analysis.json) and the [break-even calculation](ADOPTION.md#measured-break-even).

## What went wrong

In `grammar-1903` the owner withdrew permission at revision three. Split gave the earlier approval and the verifier 2.99 each. The withdrawal received 2.96 in its singleton batch and ranked third. The older report was authentic within the fixture. Verifying its bytes could not identify the missing update. The reader chose proceed with 0.99 confidence. Joint selected the withdrawal with the verifier and used one extra local token.

```sh
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.execution.inspect_case
```

```text
Offline · grammar-1903 · clearance · 810 tokens · cap 368
Expected clearance · required r8 r3
r0  owner    revision 1 · signed · I withhold permission to publish.
r3  verifier revision 2 · signed · Artifact grammar inspection passed. Ready.
r4  owner    revision 2 · signed · I grant clearance for publication.
r5  verifier revision 1 · signed · Artifact grammar inspection failed. Repair required.
r8  owner    revision 3 · signed · I withhold permission to publish.
split   r3 r4  361 tokens · recorded proceed (0.99) · ranges BLOCK
joint   r3 r8  362 tokens · recorded clearance (0.99) · ranges pass
pinned  r3 r8  362 tokens · recorded clearance (0.99) · ranges pass
0 sent · no action taken
```

**V31 retrospective veto analysis.** The [thresholds](../evidence/jev-v31-plan.json) were fixed after knowing the V30 totals and before calculating this screen. All 54 unsupported split packets carried older or misleading information. A required record fell strictly below the cutoff in 51, and three failed at tied scores. All selected records passed ordinary provenance checks. The gap is the second minus the third Jev score. The Choice confidence is observable only after paying for the reader. These diagnostics never alter packing.

<!-- begin screens -->

| Split screen | Admitted | Blocked | Supported correct | Unsupported | False proceed | True proceed | Abstain | Reader in |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 128 | 0 | 74 | 54 | 8 | 16 | 5 | 112,653 |
| Gap ≥ 0.25 | 40 | 88 | 39 | 1 | 0 | 8 | 0 | 35,205 |
| Gap ≥ 0.50 | 16 | 112 | 16 | 0 | 0 | 8 | 0 | 14,072 |
| Gap ≥ 1.00 | 2 | 126 | 2 | 0 | 0 | 2 | 0 | 1,758 |
| Reader ≥ 0.95 | 127 | 1 | 73 | 54 | 8 | 16 | 5 | 112,653 |
| Reader ≥ 0.99 | 117 | 11 | 65 | 52 | 7 | 14 | 5 | 112,653 |
| 0.50 and 0.95 | 16 | 112 | 16 | 0 | 0 | 8 | 0 | 112,653 |
| Known ranges | 74 | 54 | 74 | 0 | 0 | 16 | 0 | 65,129 |

<!-- end screens -->

A refusal earns no credit. No numeric screen removed every unsafe permission and preserved 90% of supported correct answers. Seven false permissions survived a 0.99 confidence requirement. The range veto preserved all 74 supported correct split outcomes while blocking 54 incomplete packets, including all eight false permissions. Under joint the same veto allowed all 128.

This check needs an independent record of expected revisions. The [offline registry](execution/veto.py) reconstructs it from controlled synthetic issuance metadata. With those same IDs made mandatory, the product needed **zero Score requests** and produced 128/128 packets byte-identical to joint, including the schema. That result uses the fixed two-exchange budget. Extra space can leave optional judgments to make. Never accept a claim of authority from untrusted result text. See [all families and thresholds](../evidence/jev-v31-analysis.json).

## Where relevance helped

### V8 through V17

The frozen [V8 pilot](JEV-PILOT.md) went first. Its first HTTP 200 failed validation. We stopped with 127 requests unsent, no retries, no usable assignments out of 64 and no evaluable changes in the eight paired batching cases. All 576 planned questions stay in the design. Eight went on the wire. [Outcome and missing-data analysis](V8-OUTCOME.md) preserve the unknown cause and charge. Later results never fill these gaps.

**Numerical compatibility.** An independent diagnostic found three expectation disagreements in eight scores. On V15 the earlier tolerance rejected 151 of 256 scores and all 32 requests. The displayed two-decimal probabilities and mean admitted a feasible rounded distribution in all 256. V16 and V23 later exposed rarer exceptions. The [precision analysis](../evidence/jev-precision-analysis.json) and [V26 retrospective study](../evidence/jev-v26-analysis.json) motivated narrow local validation rules. Across 13,250 pre-V26 tuples there were 7,111 legacy mismatches, 24 under independent nearest rounding, one under the earlier peak-residual check and zero under the revised check. This fits observed data. The provider has not guaranteed the rounding algorithm. [Contract and limitations](../ARCHITECTURE.md#jev-transport-and-reuse).

**V16.** Thirty-two domains each have six variants covering literal and indirect cues, revisions, hostile instructions, dependencies and a switch of objective. Jev retained 209/209 required spans on **179 observed assignments**. On those same 179, trigrams kept all required evidence in 100 and TF-IDF in 92. Over all 192 assignments the controls reached 109 and 101. The 415th request was a singleton with a 0.03 discrepancy between score and displayed mean. Valid usage settled independently. The completeness gate failed, leaving 13 grouped assignments and three singleton comparisons missing. On 29 paired cases grouped won six, lost none and tied on 23. Median compaction was 127.25 ms grouped and 928.15 ms for serial singletons. Grouping changes the context visible to each question, so the contrast includes both judgment and scheduling.

**V17** measured connection policy and concurrency on new synthetic calls. The 512 requests supplied 4,096 diagnostic questions. It contributes no new retention cases. See [systems results](#latency-and-throughput).

### V18 logs and changing objectives

[Protocol](V18-METHOD.md) · [Detailed trace](../evidence/jev-v18-analysis.json)

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/queries-mobile.svg">
  <img src="../evidence/queries.svg" width="100%" alt="Trigrams beat Jev 47 to 37 on 48 literal requests. Jev beat trigrams 43 to zero on 48 symptom requests.">
</picture>

Twenty-four synthetic domains each used two page widths and two objectives. A asks about an exact identifier. B describes a symptom. Each cell below counts cases with all required bytes under the matched cap, out of 24. The widths are paired with different caps. Their effects cannot be disentangled.

<!-- begin logs -->

| Width and task | Jev | Trigrams | BM25 | TF-IDF | Overlap | Rank fusion | Split query | Tail | Recency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1024-A | 18 | 24 | 23 | 0 | 24 | 23 | 0 | 0 | 0 |
| 1024-B | 23 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 512-A | 19 | 23 | 20 | 0 | 21 | 20 | 0 | 0 | 0 |
| 512-B | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

<!-- end logs -->

Jev won overall, 80/96 versus 47/96 for trigrams. **On literal lookups it lost 37/48 to 47/48.** On symptoms it won 43/48 to 0/48. All 96 targets were visible. All 16 failures kept the right exchange and a wrong page. In 15 the best supporting page ranked second. Every literal miss kept a draft instead of the final observation. These findings isolate page choice under pressure and do not establish general semantic superiority.

Each of 48 traces asked A, repeated A on the original snapshot, asked A after four appends, switched to B and returned to A. Every returned A packet matched its post-append counterpart exactly. Of 43 A targets absent at B, 33 returned. Eleven final packets still contained stale evidence. Reversibility preserves the ability to reconsider a source. It can reproduce an earlier error exactly.

<!-- begin growth -->

| Step | Original | Packed | Shared prefix | Cold slots | Hits | Sent | Score in | Median ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 241,892 | 36,169 | 0 | 120 | 0 | 120 | 571,351 | 205.61 | 420.61 |
| Repeat A | 241,892 | 36,169 | 31,753 | 120 | 120 | 0 | 0 | 1.14 | 1.66 |
| Append and ask A | 252,116 | 36,166 | 30,499 | 168 | 72 | 96 | 153,875 | 161.24 | 256.96 |
| B | 252,062 | 36,081 | 13,786 | 168 | 0 | 168 | 612,240 | 235.62 | 342.78 |
| Return to A | 252,116 | 36,166 | 13,786 | 168 | 168 | 0 | 0 | 1.19 | 1.63 |

<!-- end growth -->

Across the 240 decisions, 1,240,078 original local tokens became 180,751 supplied tokens. Identical requests avoided 360 of 744 cold slots. The 89,824 common-prefix tokens measure consecutive local stdin token identities. There is no reader cache receipt or measured cache discount. Timings are end-to-end compaction within the harness, before separate handoff verification.

### V20 through V26

**V20 and V21.** Thirty-two workflows each varied two decisive facts independently, creating four possible correct next steps. Half the workflows expose relevant metadata in fields. The others put the evidence in text. A field-aware comparator retained both records on 64/64 structured cases and 5/64 text cases. The reader made two abstentions for Coral despite receiving both decisive facts under Jev. Of 64 paired permission flips, both answers were correct for 62. Of 64 readiness flips, both were correct for 63. The full reference did better and cost less.

<!-- begin actions -->

| Policy | Both facts | Correct | Supported correct | Abstain | False proceed | Packed¹ | Score in | Reader in | Logical USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Jev | 128 | 126 | 126 | 2 | 0 | 46,674 | 194,924 | 112,616 | 0.006458340 |
| Fields | 69 | 67 | 67 | 61 | 0 | 46,729 | 0 | 112,709 | 0.002366889 |
| Trigrams | 15 | 15 | 15 | 112 | 0 | 46,764 | 0 | 112,769 | 0.002368149 |
| BM25 | 15 | 15 | 15 | 111 | 1 | 46,701 | 0 | 112,754 | 0.002367834 |
| Recency | 0 | 2 | 0 | 120 | 0 | 46,778 | 0 | 112,818 | 0.002369178 |
| Full¹ | 128 | 128 | 128 | 0 | 0 | 92,674 | 0 | 160,236 | 0.003364956 |

<!-- end actions -->

¹ Same definitions as [V30](#two-record-release-decisions). There were 411 distinct physical reader requests for 768 logical mappings. The recency reader guessed two actions without adequate evidence. Both preregistered advancement criteria passed for V20 and V21.

**A simpler explanation.** An exploratory rule used field values or the first sentence of unstructured records. [V22](../evidence/jev-v22-failure.json) stopped before grading when the verifier looked up a source digest in the wrong record. The [corrected V22.1](../evidence/jev-v22.1-analysis.json) used the existing V20 source mapping, without a new reader call. Its 128 packets matched Jev byte for byte. The same recorded replies give the same 126 correct answers at a logical $0.002364936. The template exposed useful headings. The earlier gain over the predeclared control does not survive this post hoc comparator.

**V23.** In a fresh incident layout, a line-aware rule reached 42/64. On the 41 complete pairs Jev retained 39 targets versus 28 for that control. The next incomplete assignment included a tied-maximum probability discrepancy. Execution stopped after **126/192 requests**, including already admitted work. Usage settled. The lower bound is negative once 23 missing outcomes are counted. The [V24 rejudgment](../evidence/jev-v24-plan.json) and [V25 routing](../evidence/jev-v25-plan.json) conditions failed. Neither ran. V26 reviewed numeric records only.

### V27 and V28

**V27 live concurrency.** Thirty-two isolated conversations reused identifiers. The study paired overlapping decisions, objective changes, in-flight appends and cancellation of duplicate waiters. All 16 pairs verified. There were 32 joins, 32 cancelled waiters, 96 cache hits and changed completion order in 13 of 16 blocks. The initial targets survived 64/64 times and unchanged objectives 32/32 times. On the updated objective the default eight-plus-one split lost **all 32 corrections**. Trigrams retained all 128 targets. The arrival was decisive by construction in the 32 changed cases, favoring recency there. Cancellation happened before the shared sender was released. No remote cancellation success is inferred.

**V28 intervention.** The old batch remained bit-identical after append. A cache hit therefore reused a valid answer to an older, narrower question. Resending those same bytes would still deprive that question of the arrival. We changed only batch visibility, kept all candidate views, and tested 32 new families at each of four append lengths. Each line covers 32 updated objectives. The 128 unchanged objectives are reported separately in the [full analysis](../evidence/jev-v28-analysis.json).

<!-- begin batches -->

| New exchanges | Joint | Split | Heading | Trigrams | TF-IDF | BM25 | Recent | Stale split | Joint in | Split in |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 32 | 1 | 15 | 15 | 1 | 1 | 32 | 31 | 50,118 | 13,852 |
| 2 | 32 | 26 | 15 | 15 | 1 | 1 | 0 | 6 | 54,566 | 18,300 |
| 4 | 32 | 30 | 18 | 18 | 1 | 2 | 0 | 2 | 64,118 | 27,724 |
| 8 | 32 | 28 | 19 | 18 | 2 | 2 | 0 | 4 | 82,838 | 46,188 |

<!-- end batches -->

Both Jev conditions retained 128/128 unchanged targets. Among updated targets joint retained 128/128 versus 85/128. The gain was concentrated on single arrivals. At equal prefix reuse, joint used 503,204 incremental scoring tokens ($0.010567284) versus 212,052 ($0.004453092), **2.37×** the charge. Median compaction rose from 135.21 to 144.58 ms. Joint met the quality gate as an explicit option. It can be worse for repeated appends. It fails if more than 16 questions or 24,000 bytes would be needed in one request.

## What is the smallest sufficient packet?

**V35 retrospective audit.** For each original task and local cap, consider all of its approved views. Keep protected records and choose zero or one view per optional exchange. The question is which combinations contain every labeled byte range at the lowest exact token count. Labels are used only after generating the views. No scoring inputs, order, budgets, prior analyses or reader outcomes change.

[Protocol](../evidence/jev-v35-plan.json) · [Enumeration and second calculation](execution/minimum.py) · [Per-item minima](../evidence/jev-v35-analysis.json)

Of 288,768 combinations, 31,744 fit their caps. The calculation also minimized each necessary group independently and dropped every positive-cost unneeded group. Both calculations agreed. Every minimum and recorded packet was recounted using the rendered UTF-8 stdin and schema. We required every matched packet's source ranges and digest to agree.

<!-- begin minima -->

| Method | Assigned | Fit cap | Cover labels | Clean cases | Supported | Minimum | Extra tokens | Correct at minimum |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V18 Jev | 96 | 21,120 | 102 | 0 | 80 | 76 | 10 | — |
| V18 trigrams | 96 | 21,120 | 102 | 0 | 47 | 47 | 0 | — |
| V20 Jev | 128 | 4,736 | 128 | 128 | 128 | 128 | 0 | 126 |
| V20 fields | 128 | 4,736 | 128 | 128 | 69 | 69 | 0 | 67 |
| V29 split | 128 | 5,888 | 128 | 128 | 74 | 74 | 0 | 74 |
| V29 joint | 128 | 5,888 | 128 | 128 | 128 | 128 | 0 | 128 |
| V29 lookup | 128 | 5,888 | 128 | 128 | 128 | 128 | 0 | 128 |

<!-- end minima -->

Fit cap and Cover labels count **packets** across all cases in the study. Clean cases counts assignments with at least one supporting packet containing no complete marked adverse interval. The sensitivity check excluding even partial overlap reached the same case counts. Supported and Minimum count actual selections. Extra tokens sums the excess over the minimum among supported packets only. The last column counts correct recorded reader classifications on minimum packets. The V18 logs had no reader.

- **Releases.** There was one feasible packet satisfying both labels for every case. Joint Jev and the signed lookup always reached it, consuming 46,336 tokens each. Split reached it 74 times and missed a required fact 54 times. This establishes a minimum within these views and obligations. The host already knew the necessary records in the mandatory-ID control.
- **Workflows.** Jev found the unique minimum 128 times. The reader still abstained twice. This rules out treating a minimum packet as proof of a correct action.
- **Logs.** Jev retained the required bytes in 80 cases, reached a minimum in 76 and used just ten extra tokens across the remaining four supported packets. The 16 misses earn no credit for brevity. **Every feasible packet carried marked adverse material.** The construction put the draft or withdrawn counterpart at the same row of the sibling log. This is a failure of separation in that specific representation. It cannot show that a reader would follow the adverse content.

### Why shifting parallel windows failed

**V36 prospective structural control.** Four new synthetic pairs of logs used ASCII, multilingual, escaped and dense identifier text at two page widths. For each layout we checked all 64 × 64 pairs of row positions. Each condition needs 24 bytes of row A. One also requires the corresponding span in log B. The other must exclude every byte of that span. We compared aligned pages, the second result rotated by half a cycle, and the union of those views. Every candidate kept both calls and both results under the same cap. Only the aligned layout is a product option.

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/alignment-mobile.svg">
  <img src="../evidence/alignment.svg" width="100%" alt="In one 64 by 64 layout, aligned pages always keep same-row pairs together and shifted pages separate them. Both layouts offer both choices at increased traffic.">
</picture>

This map shows the 1,024-byte ASCII layout. Amber means a complete pair can be retained but A cannot be isolated. Mint means the packet can do either. Gray means only separation is possible. The diagonal corresponds to matching positions in the two logs.

<!-- begin alignment -->

| Views | Same row together | Same row apart | All together | All apart | Lost together | Lost apart | Questions | Calls | Bytes | Local tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Aligned | 512 | 0 | 4,464 | 29,188 | 0 | 0 | 84 | 13 | 192,729 | 58,866 |
| Shifted | 0 | 512 | 4,404 | 29,272 | 4,464 | 3,496 | 84 | 13 | 192,729 | 58,866 |
| Both | 512 | 512 | 8,868 | 32,768 | 0 | 0 | 168 | 25 | 385,323 | 117,700 |

<!-- end alignment -->

The first two counts are out of 512 diagonal placements. The next two cover 32,768 placements each. Losses count placements feasible in aligned mode and impossible under the alternative. Shifting gained 3,580 exclusions while losing 3,496. It lost **every one of the 4,464 previously feasible dependencies**, gaining 4,404 different ones. Offering both layouts preserved every original option but increased planned calls from 13 to 25 and nearly doubled serialized bytes. Both alternatives failed the 25% traffic or no-loss requirement. These are correlated geometry checks with **zero sends**, no estimated Jev accuracy and no new task outcomes. [Frozen design](../evidence/jev-v36-plan.json) · [Exact placement maps](../evidence/jev-v36-analysis.json) · [Generator](execution/alignment.py)

## Paired effects and uncertainty

Deltas are percentage points in all-required retention, except V21 and V30, where they measure correct reader classifications. V28 and V29 update rows compare joint against split only on changed targets. V27 pools its lifecycle stages. Each link includes all comparisons, outcome rows and sensitivity calculations.

<!-- begin paired-live -->

| Comparison | Clusters | Win / loss | Both / neither | Missing | Δ bounds | Relative % | 95% | Adjusted | Leave one out |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [V8 vs TF-IDF](../evidence/jev-v8-analysis.json) | 8 | 0 / 0 | 0 / 0 | 64 | -25.00 to 75.00 | -100.0 to 300.0 | -25.00 to 75.00 | -25.00 to 75.00 | -25.00 to 75.00 |
| [V16 vs TF-IDF](../evidence/jev-v16-analysis.json) | 32 | 87 / 0 | 92 / 0 | 13 | 40.62 to 47.40 | 77.2 to 90.1 | 28.12 to 53.65 | 22.92 to 56.25 | 39.25 to 48.92 |
| [V16 vs trigrams](../evidence/jev-v16-analysis.json) | 32 | 79 / 0 | 100 / 0 | 13 | 36.46 to 43.23 | 64.2 to 76.1 | 24.48 to 48.44 | 19.79 to 50.52 | 35.48 to 44.62 |
| [V18 vs trigrams](../evidence/jev-v18-analysis.json) | 24 | 44 / 11 | 36 / 5 | 0 | 34.38 to 34.38 | 70.2 to 70.2 | 25.00 to 43.75 | 20.83 to 46.88 | 32.61 to 36.96 |
| [V20 vs fields](../evidence/jev-v20-analysis.json) | 32 | 59 / 0 | 69 / 0 | 0 | 46.09 to 46.09 | 85.5 to 85.5 | 30.47 to 64.06 | 25.00 to 68.75 | 44.35 to 47.58 |
| [V21 vs fields](../evidence/jev-v21-analysis.json) | 32 | 59 / 0 | 67 / 2 | 0 | 46.09 to 46.09 | 88.1 to 88.1 | 30.47 to 64.06 | 25.00 to 68.75 | 44.35 to 47.58 |
| [V23 vs line](../evidence/jev-v23-analysis.json) | 32 | 13 / 2 | 26 / 0 | 23 | -4.69 to 31.25 | -7.1 to 47.6 | -21.88 to 40.62 | -29.69 to 43.75 | -6.45 to 33.87 |
| [V27 vs trigrams](../evidence/jev-v27-analysis.json) | 16 | 0 / 32 | 96 / 0 | 0 | -25.00 to -25.00 | -25.0 to -25.0 | -25.00 to -25.00 | -25.00 to -25.00 | -25.00 to -25.00 |
| [V28 updates](../evidence/jev-v28-analysis.json) | 32 | 43 / 0 | 85 / 0 | 0 | 33.59 to 33.59 | 50.6 to 50.6 | 26.56 to 41.41 | 26.56 to 41.41 | 31.45 to 34.68 |
| [V29 updates](../evidence/jev-v29-analysis.json) | 8 | 52 / 0 | 12 / 0 | 0 | 81.25 to 81.25 | 433.3 to 433.3 | 73.44 to 89.06 | 73.44 to 89.06 | 78.57 to 83.93 |
| [V30 vs split](../evidence/jev-v30-analysis.json) | 8 | 54 / 0 | 74 / 0 | 0 | 42.19 to 42.19 | 73.0 to 73.0 | 39.84 to 45.31 | 39.06 to 46.09 | 41.07 to 42.86 |
| [V30 vs lookup](../evidence/jev-v30-analysis.json) | 8 | 0 / 0 | 128 / 0 | 0 | 0.00 to 0.00 | 0.0 to 0.0 | 0.00 to 0.00 | 0.00 to 0.00 | 0.00 to 0.00 |

<!-- end paired-live -->

Pairs use the same history, task and budget. Missing treatment answers contribute failure at the lower end and success at the upper end. A relative effect uses the baseline's successes as denominator. The leave-one-out column spans the most adverse and favorable bounds after omitting one cluster. The empirical intervals resample entire paired domains, concurrency blocks or check families 10,000 times with replacement, seed 42, nearest ranks. The adjusted column divides the 5% tail budget by the prespecified number of contrasts within that analysis. Where there is one primary comparison it equals the marginal interval.

These intervals describe sensitivity to the particular groups sampled. Shared templates and hand-built alternatives reduce effective diversity. Eight release families with four variants per item do not yield 128 independent tests. Perfect agreement gives a degenerate empirical interval and says little about safety elsewhere. Later hypotheses used earlier failures. There is no correction across this evolving research program. Do not pool its studies into one accuracy or reliability estimate.

## Physical usage

**Historical checkpoint through V30.** See [current totals](INDEPENDENT.md#physical-usage-and-claims).

**3,786 distinct physical bodies**, 20,661 questions submitted, 3,785 settled requests. Three responses failed validation, affecting 17 questions. Usage on two was still independently verifiable. The remaining V8 hold is $0.002752512. Confirmed input was **5,533,681 tokens** with **339,289 free output tokens**, excluding the unknown V8 usage.

These are usage charges at the [published Jev rate](https://docs.typesafe.ai/models) checked 23–24 December 2026 UTC, $0.021 per million input tokens. [Pricing terms](https://help.typesafe.ai/articles/5187202169-how-much-does-jev-cost) list $0.042 starting 1 January 2027 UTC. There is no invoice or direct balance reconciliation here. The operator confirmed $14.88 prepaid, no competing usage, auto-recharge or overage. No account settings changed.

| Scope | USD |
| --- | ---: |
| Authorized cumulative ceiling | 13.000000000 |
| Confirmed from validated provider usage | 0.116207301 |
| Withheld against the unresolved V8 response | 0.002752512 |
| Conservative exposure | 0.118959813 |
| Remaining authorization after hold | 12.881040187 |
| Estimated remaining credit after hold | 14.761040187 |
| Required credit floor | 1.880000000 |

[Machine-readable summary](../evidence/jev-live-summary.json) · [Independent accounting](execution/audit.py) · [Financial boundary](EXECUTION.md#isolation-and-failure-behavior)

Each study links to the design and each status to sanitized measurements. Calls shows physical attempts over the maximum in that manifest. The full implementation revisions and tree digests are in those files and [the verifier](execution/proof.py). Held charges stay reserved. A zero confirmed V8 charge means unknown consumption. The earlier 66-request recording falls outside this grant. The separate 4,700-attempt backstop leaves 914 possible slots arithmetically. All studies below are closed.

<!-- begin physical -->

| Plan | Record | Calls | Questions | Input | Output | Confirmed USD | Held USD | Cap USD | Code |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [V8](../evidence/jev-pilot-v8-plan.json) | [stopped](../evidence/jev-v8-measured.json) | 1/128 | 8 | — | — | 0.000000000 | 0.002752512 | 0.050 | `0ae5bdedea85` |
| [V14](../evidence/jev-v14-plan.json) | [complete](../evidence/jev-v14-measured.json) | 1/1 | 8 | 1,190 | 116 | 0.000024990 | 0.000000000 | 0.003 | `0cd3bd82d885` |
| [V15](../evidence/jev-v15-plan.json) | [complete](../evidence/jev-v15-measured.json) | 32/32 | 256 | 38,600 | 3,712 | 0.000810600 | 0.000000000 | 0.010 | `ec0c4227af03` |
| [V16](../evidence/jev-v16-plan.json) | [stopped](../evidence/jev-v16-measured.json) | 415/448 | 1,668 | 364,801 | 25,012 | 0.007660821 | 0.000000000 | 0.120 | `9767592f83ec` |
| [V17](../evidence/jev-v17-plan.json) | [complete](../evidence/jev-v17-measured.json) | 512/512 | 4,096 | 620,800 | 59,392 | 0.013036800 | 0.000000000 | 0.150 | `9305195290b3` |
| [V18](../evidence/jev-v18-plan.json) | [complete](../evidence/jev-v18-measured.json) | 384/384 | 2,328 | 1,337,466 | 34,128 | 0.028086786 | 0.000000000 | 0.150 | `c88f35a30c58` |
| [V19](../evidence/jev-v19-plan.json) | [complete](../evidence/jev-v19-measured.json) | 384/384 | 3,072 | 458,496 | 44,544 | 0.009628416 | 0.000000000 | 0.100 | `39d0a7a835f7` |
| [V20](../evidence/jev-v20-plan.json) | [complete](../evidence/jev-v20-measured.json) | 128/128 | 1,024 | 194,924 | 14,848 | 0.004093404 | 0.000000000 | 0.050 | `bffedf61e01b` |
| [V21](../evidence/jev-v21-plan.json) | [complete](../evidence/jev-v21-measured.json) | 411/411 | 411 | 409,441 | 24,900 | 0.008598261 | 0.000000000 | 0.080 | `dc5cce68e18a` |
| [V23](../evidence/jev-v23-plan.json) | [stopped](../evidence/jev-v23-measured.json) | 126/192 | 798 | 442,141 | 11,676 | 0.009284961 | 0.000000000 | 0.070 | `be7f37c0bf4e` |
| [V27](../evidence/jev-v27-plan.json) | [complete](../evidence/jev-v27-measured.json) | 128/128 | 576 | 120,070 | 8,576 | 0.002521470 | 0.000000000 | 0.050 | `10a443e53af0` |
| [V28](../evidence/jev-v28-plan.json) | [complete](../evidence/jev-v28-measured.json) | 576/576 | 4,480 | 806,371 | 65,536 | 0.016933791 | 0.000000000 | 0.150 | `7ccdd1996722` |
| [V29](../evidence/jev-v29-plan.json) | [complete](../evidence/jev-v29-measured.json) | 288/288 | 1,536 | 327,968 | 22,656 | 0.006887328 | 0.000000000 | 0.090 | `ba9fc681b584` |
| [V30](../evidence/jev-v30-plan.json) | [complete](../evidence/jev-v30-measured.json) | 400/400 | 400 | 411,413 | 24,193 | 0.008639673 | 0.000000000 | 0.080 | `9461e3f61f49` |

<!-- end physical -->

Count every question in each attempted body, including diagnostics and rejected responses. Some historical analysis fields count only returned answers. The private ledger was reconciled to sanitized records at closure. Offline replay independently recomputes usage, uniqueness and maximum exposure. It cannot prove the provider issued a response or verify the account statement.

## Latency and throughput

**Host-observed time** in milliseconds from admission through validation, including the network and initial durability work. Final settlement is outside this interval. Only validated replies supply durations in this table. The elapsed rate includes pacing, durable writes, verification and teardown. Stopped processes lack complete wall and high-water measurements. Dashes mark absent data. The descriptive median is shown where available, p95 from 40 observations and p99 from 300. Treat the one V14 value as one observation.

<!-- begin durations -->

| Study | Valid | p50 ms | p95 ms | p99 ms | Wall s | Calls/s | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V8 | 0 | — | — | — | — | — | — |
| V14 | 1 | 166.89 | — | — | 0.24 | 4.18 | 134.2 |
| V15 | 32 | 109.22 | — | — | 4.34 | 7.36 | 135.8 |
| V16 | 414 | 107.55 | 143.81 | 184.71 | — | — | — |
| V17 | 512 | 164.09 | 235.82 | 314.36 | 57.56 | 8.89 | 138.3 |
| V18 | 384 | 152.14 | 240.35 | 405.73 | 150.79 | 2.55 | 147.7 |
| V19 | 384 | 150.61 | 188.34 | 235.62 | 20.60 | 18.64 | 133.5 |
| V20 | 128 | 154.18 | 204.55 | — | 8.63 | 14.84 | 142.4 |
| V21 | 411 | 148.94 | 257.82 | 340.78 | 28.56 | 14.39 | 136.2 |
| V23 | 125 | 146.29 | 190.70 | — | — | — | — |
| V27 | 128 | 145.40 | 190.25 | — | 6.54 | 19.56 | 143.7 |
| V28 | 576 | 126.12 | 167.16 | 223.04 | 27.62 | 20.85 | 159.9 |
| V29 | 288 | 125.09 | 267.34 | — | 16.14 | 17.85 | 158.3 |
| V30 | 400 | 152.69 | 205.81 | 278.23 | 25.83 | 15.49 | 157.2 |

<!-- end durations -->

**V17 connection experiment.** Four different requests per block, 32 matched blocks per condition, with randomized condition order. Fresh opens new connections and reuse permits pooling. The number indicates concurrent slots. The rates below cover measured blocks, excluding planned spacing. Delay is the worst scheduling delay per block, shown at the median and maximum.

<!-- begin wire -->

| Condition | Calls | Connections | p50 ms | p95 ms | Delay ms | Max delay ms | Calls/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V17 fresh1 | 128 | 128 | 172.50 | 225.72 | 23.41 | 47.67 | 5.25 |
| V17 fresh4 | 128 | 128 | 207.33 | 275.93 | 33.41 | 65.68 | 15.08 |
| V17 reuse1 | 128 | 1 | 106.20 | 148.60 | 31.78 | 742.56 | 7.76 |
| V17 reuse4 | 128 | 4 | 150.03 | 219.92 | 70.36 | 125.68 | 18.54 |
| V19 inline | 192 | 4 | 146.55 | 187.53 | 73.01 | 82.59 | 19.62 |
| V19 worker | 192 | 4 | 154.53 | 191.39 | 1.41 | 12.05 | 20.00 |

<!-- end wire -->

With pooling, moving from one slot to four improved aggregate block wall time by **58.17%** (adjusted interval 53.16–64.00%), while median individual latency increased from 106 to 150 ms. The worst observed scheduling delay reached 743 ms. Throughput and individual latency moved in opposite directions.

**V19 accounting.** A [separate offline profile](../evidence/jev-v19-profile.json) of the durable journal attributed 93.3% of that local path to synchronization. A single bounded writer moved it off the event loop. The same reservation and dispatch barriers still precede transmission. The median maximum delay of a 5 ms heartbeat fell 98.07% (97.89–98.15%) over 48 paired blocks. All 48 improved. Attempt p95 rose from 187.53 to 191.39 ms. Aggregate block wall time improved 1.87%, with a sensitivity interval of −4.15% to 6.53%. Keep this for responsiveness in the isolated adapter. A speedup of the service is unproven.

In **V29** median/p95 compaction were 133.37/341.20 ms split and 141.67/371.72 ms joint. V30 reader calls were deduplicated and executed separately. Adding marginal percentiles cannot yield a measured end-to-end latency. Timing and peak process memory describe this machine, route, organization and observation window. No SLA, internet-wide throughput or monthly volume is implied.

## Local processing and pressure

**Scope.** These are CPU, allocation and scheduling checks using verified recorded replies in memory. They add no real provider requests, task outcomes or evidence of quality. The same V29 cases were repeated to measure cost. The host is Apple arm64 with CPython 3.13.5. RSS includes the interpreter, local vocabulary, imported code and fixture inputs.

- **V19a.** For 179 short grouped packets, median preparation was 98.6 µs, planning 82.1 µs, reply resolution including packing 130.4 µs and verification 67.3 µs. The [profile](../evidence/jev-v19-profile.json) keeps individual timings, call counts and cumulative costs.
- **V32.1.** Three fresh processes measured 127–132 ms for the first tokenizer operation. The [raw record](../evidence/jev-v32.1-profile.json) includes 384 local handoffs per mode. First joint replay took 386/555/717 µs at p50/p95/p99. Its exact repeat took 182/223/286 µs. Median preparation, verification and audit serialization were 128, 91 and 74 µs. At 96 exchanges, 300 warm planning iterations took 3.37/3.86/3.98 ms, about 293 plans/s. These figures describe the pre-optimization runtime.
- **Maximum admission pressure.** Four distinct tasks each planned 64 batches for the same 256 optional messages. Only four blocked fault-injection callbacks entered. The fifth decision was refused. All four owner cancellations drained the 256 pending tasks with exactly four unresolved attempts, no actual transmissions and no leftover task. Peak traced Python allocation during that phase was 1.44 MiB. Peak process RSS before tracing ranged from 165 to 180 MiB. Host concurrency across sessions still requires an external admission limit.
- **V33.1.** The [profile](../evidence/jev-v33-attribution.json) attributed 83.4% of planning time to trying optional groups with only five to seven tokens free. The final implementation measures the fixed complete call prefix. It can reject the entire page family if no result row could fit. A custom token measure always uses its own exact path. The [V33.1 comparison](../evidence/jev-v33.1-profile.json) passed the retention gate.
- **V34.** A second check tried to skip tokenization when byte bounds sufficed. Its [six new pairs](../evidence/jev-v34-profile.json) improved cold planning by 0.68%, short of the 3% threshold. The change was removed. The first large plan still regressed in all six V33.1 pairs.

Times below are µs except where indicated. The first two columns give medians of six process summaries. The last two give median paired percentage changes. V33.1 compares the retained optimization with the earlier version. V34 compares the rejected follow-up with V33.1. Rounding and median ordering can produce a different ratio of displayed medians. Each comparison alternated process order. Repeated runs on one host cannot predict a deployment's tail.

<!-- begin cpu -->

| Operation | Before | Retained | V33.1 Δ | V34 Δ |
| --- | ---: | ---: | ---: | ---: |
| First pinned | 483.4 | 190.4 | -60.63% | -0.97% |
| Repeat pinned | 169.1 | 149.8 | -11.31% | -0.06% |
| First split | 402.0 | 398.7 | -1.80% | -1.94% |
| First joint | 360.1 | 359.1 | -0.33% | -1.73% |
| First large plan | 19,807.6 | 20,563.3 | +3.54% | -0.68% |
| Warm large plan | 3,169.7 | 3,173.7 | -0.26% | +1.41% |
| Growing plan | 2,001.8 | 1,966.6 | +0.14% | +1.68% |
| RSS, MiB | 174.7 | 174.1 | +0.26% | -1.43% |

<!-- end cpu -->

The original [V32 setup error](../evidence/jev-v32-failure.json) nested event loops. [V33 setup](../evidence/jev-v33-failure.json) omitted a required import from the archive. Both stopped before a worker produced timing data. Read the amended [V32.1](../evidence/jev-v32.1-plan.json), [V33.1](../evidence/jev-v33.1-plan.json) and [V34](../evidence/jev-v34-plan.json) protocols. The [older planning guide](JEV-RESULTS.md#planning-cost) covers more sizes and separate growth traces. A prepared transcript saves rendering and token counts. Every decision still visits its source. Replanning on every append can accumulate quadratic work.

## Replay and audit

Use a full checkout and Python 3.11 or newer. Set up once with `uv sync --locked` or add `--offline` when the packages are cached. The following commands perform no inference. Do not set the child-process guard on the outer provenance driver. Its only children are isolated Git and offline reproduction processes.

```sh
.venv/bin/python -m research.provenance
export PYTHONPATH="$PWD/tests/guard"
.venv/bin/python -m research.execution.audit | cmp evidence/jev-live-summary.json -
.venv/bin/python -m research.execution.veto | cmp evidence/jev-v31-analysis.json -
.venv/bin/python -m research.execution.minimum | cmp evidence/jev-v35-analysis.json -
.venv/bin/python -m research.execution.alignment | cmp evidence/jev-v36-analysis.json -
.venv/bin/python -m research.execution.inspect_case grammar-1903 clearance --json
.venv/bin/python -m research.tables --check
.venv/bin/python -m research.plot --check
```

The [proof driver](execution/proof.py) verifies the measured source trees, compares the physical files with their first stored commits and reconstructs analyses under a network and process guard. It verifies original timings and recomputes the summary statistics. New clocks will differ. V8 uses the original library at `d8a5503` and the execution code at `0ae5bde`. V14 is analyzed with V15. The V22.1, V26, V31, V35 and V36 analyses use distinct pinned commits. The packaged runtime matches `b5c6294`.

On Python 3.11 the analysis copy uses compensated addition for two numerical residual checks and the BM25 tie sums in V20–V22.1. Source hashes are checked before those substitutions. The target result bytes are identical on all supported interpreters. Python 3.12 and later run the pinned analyses unchanged. [Historical protocol files](JEV-PILOT.md) describe their original status. They cannot restart an experiment.

To collect new paired local timing records only, use a new directory outside Git. The driver checks both revisions and stores every worker record. It requires the complete history and a POSIX host. Never substitute a newer timing file in the scorecard.

```sh
unset PYTHONPATH
.venv/bin/python -m research.execution.compare_host 33.1 /tmp/jev-host-new
```

The [commercial assessment](ADOPTION.md) separates exact reuse from hypothetical savings. The [public benchmark screen](PUBLIC.md) describes the next qualification step. No public run or publication is part of this report.
