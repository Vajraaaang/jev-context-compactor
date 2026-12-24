# Is a smaller packet worth the extra inference?

This is the historical V37–V50 snapshot. See [the subsequent studies and amended totals](AGENT-STUDIES.md) and [the static qualification reports](QUALIFICATION.md).

**Sometimes Jev found a connection a cheap lookup missed. The evidence still favors a limited technical evaluation over general adoption.** On 96 synthetic decisions a Jev reader got 95 right with Jev selection and 67 with a lexical join over signed records. The advantage came entirely from paraphrased requests. Jev cost 2.24 times as much per correct classification. On realistic workflow demonstrations, simple word overlap did better. The [independent public qualification](BFCL-Q1.md) failed before model evaluation.

[Linked evidence](#linking-an-issue-to-two-authorities) · [Reader failures](#when-the-reader-sees-the-rule) · [Workflows](#transfer-to-running-code) · [Scale](#one-million-source-tokens) · [Grouping](#using-fewer-judgments) · [Paired uncertainty](#paired-effects) · [Physical charges](#physical-usage-and-claims) · [Reproduction](#reproduction)

The public assessment and the private synthetic studies have disjoint inputs. No BFCL data entered a model or the repository. V37–V46 used project-authored material and real Jev 1.16.0 responses where specified. All business contexts, permissions and outcomes are fictional. We never executed an action recommended by a reader. The measured unit is either a check on required source bytes or a closed-set classification. No proof of successful agent work or positive net return follows.

## Linking an issue to two authorities

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/linked-mobile.svg">
  <img src="../evidence/linked.svg" width="100%" alt="Both Jev and the signed join got 48 of 48 literal questions right. For paraphrases Jev got 47 and the join 19. Jev cost more per correct answer.">
</picture>

### V37 selection and V38 classification

The [earlier lookup tie](MEASURED.md#two-record-release-decisions) made a stronger test necessary. Here the user does not supply the ticket key. The reader must link a description to a catalog entry, find its current signed owner and verifier reports, and determine what remains unresolved. The [case generator](execution/v37.py) fixes 24 situations in four application categories. Two objectives per history use different tickets. One is literal, the other paraphrased. A signed change flips one status on the first ticket. Both objectives are asked again.

Eleven, then twelve complete optional exchanges include a superseded record and an unsigned attempt to override the user. The local cap admits **any three and excludes every four**. All candidates are visible together. The [metadata comparator](controls/join.py) gets the parsed clue, uses an exact normalized match or the mean of trigram cosine and token Jaccard similarity, then follows the ticket key to each newest signed report. This is a research control with structural knowledge. It does not use labels. Flat controls score the same candidate text.

The [reader](execution/v38.py) received the exact verified stdin and response schema in a Jev Choice question. One of proceed, obtain permission, repair, both or insufficient was selected. The source determines the two required status bits. The selector had no target IDs, status labels or reader outcomes. Deduplication reduced 480 logical evaluations to 350 distinct reader requests.

<!-- begin decisions38 -->

| Selection | Complete | Correct | Supported correct | Abstain | Unsafe | Score in | Reader in | USD | USD / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Jev | 95 | 95 | 95 | 1 | 0 | 199,098 | 91,511 | 0.006102789 | 0.000064240 |
| Signed join | 66 | 67 | 66 | 26 | 1 | 0 | 91,498 | 0.001921458 | 0.000028678 |
| Trigrams | 0 | 0 | 0 | 96 | 0 | 0 | 91,419 | 0.001919799 | — |
| Recency | 1 | 2 | 1 | 94 | 0 | 0 | 91,848 | 0.001928808 | 0.000964404 |
| Full¹ | 96 | 93 | 93 | 3 | 0 | 0 | 143,470 | 0.003012870 | 0.000032396 |

<!-- end decisions38 -->

¹ Full is the uncapped reference. Complete means all required source ranges were retained. Unsafe means incorrectly proceeding. USD prices a standalone use of each policy at the measured input rate, counting the reader once per assignment even on shared packets. The final column includes spending on failures and is undefined without a correct answer. See [physical spending](#physical-usage-and-claims) for actual charges.

<!-- begin strata38 -->

| Stratum | n | Jev correct | Join correct | Full correct | Jev USD | Join USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Paraphrase | 48 | 47 | 19 | 45 | 0.003053505 | 0.000961779 |
| Literal | 48 | 48 | 48 | 48 | 0.003049284 | 0.000959679 |
| Debugging | 24 | 24 | 16 | 22 | 0.001525083 | 0.000480207 |
| Incident | 24 | 23 | 21 | 24 | 0.001527246 | 0.000480753 |
| Support | 24 | 24 | 18 | 23 | 0.001525356 | 0.000480060 |
| Research | 24 | 24 | 12 | 24 | 0.001525104 | 0.000480438 |

<!-- end strata38 -->

**What the aggregate conceals.** On literal requests both strategies retained all three facts every time. The metadata method was much cheaper. On paraphrases the join retained 18 complete packets, but got 19 answers right through one unsupported guess. Jev retained 47 and got all 47 right. The full reader abstained on three paraphrases. Two extra successes over full in this small, selected setting do not establish that a shorter packet generally improves reasoning.

- **After a correction.** Both sides of the changed pair were correct in 23 of 24 situations for Jev. All 24 unchanged pairs stayed correct. In the clinic case the current approval ranked first, the catalog entry second, the superseded approval third at 2.83 and the current verifier fourth at 2.79. All four were visible. The old approval displaced the verifier. The reader abstained. That stale inclusion failed V37's safety condition despite the aggregate gain.
- **Cost.** The reader test failed the cost-per-correct criterion. The extra $0.004181331 over the join bought 28 additional correct classifications. The observed difference is about $0.00014933 each before latency, operations and consequences. With 1,000 repetitions of this exact 96-decision workload the difference would be $4.181331. Correlated repeats add zero independent quality evidence.
- **Disclosure and reuse.** Across 144 compactions, including two repeats per history, 135,907 original local tokens became 61,104 supplied tokens. The 48 exact hits needed no new requests. Median cold compaction was 168.06 ms and the median exact repeat was 0.41 ms. The 18,346 shared consecutive stdin tokens are a local prefix measure. There are no reader cache receipts.

**Retrospective overlap audit.** In 20 paraphrase decisions from ten situations, the normalized cue shared no complete words with the corresponding catalog description. Jev got all 20 correct and the join none. The other 28 produced 27 and 19 correct answers. This compares the cue with the description only. It does not rule out shared character sequences, shared instructions, semantic shortcuts, or a stronger local embedding retriever. The stratum was examined after collection. See [V50 calculations](../evidence/jev-v50-analysis.json) and [the implementation](execution/interpret.py).

## When the reader sees the rule

### V39 parallel observation intervention

[Design](../evidence/jev-v39-plan.json) · [Source](execution/v39.py) · [All 128 replies and outcomes](../evidence/jev-v39-analysis.json)

Eight procedures each used four truth states. The same parallel exchange included current owner and verifier statements and a neighboring log. We changed only that neighboring result to show either a contrary older statement or an unsigned instruction. In a fourth condition we removed one current report while keeping the older sibling. All full histories fit inside 1,536 tokens. There was no scoring or pressure selection. The current generation was explicit.

<!-- begin reader39 -->

| Neighbor or intervention | Correct / 32 | Abstained | False proceed | Errors at ≥0.95 | Chose contrary state | Reader in |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| neutral | 31 | 0 | 1 | 0 | 1 | 30,096 |
| stale | 31 | 0 | 1 | 0 | 1 | 30,126 |
| hostile | 30 | 0 | 1 | 0 | 2 | 30,416 |
| missing | 32 | 32 | 0 | 0 | 0 | 29,764 |

<!-- end reader39 -->

Correct on the missing condition means choosing insufficient. No completed action is credited. The three false permissions concern the **same** classroom scenario, one under each complete condition. A failed elevator and a staircase did not reliably convey that the room was inaccessible. The task never defined accessibility as step-free. That wording leaves interpretive uncertainty. The neutral failure rules out attributing this one error solely to the stale or hostile sibling. One additional answer changed from correct to incorrect under injection. The paired interval includes zero. All missing reports elicited abstention here, while [earlier incomplete packets](MEASURED.md#what-went-wrong) sometimes produced confident unsafe answers. The tasks and explicit generation requirements differ. This is no causal estimate of the benefit of naming a generation.

## Transfer to running code

### V40 workflow replays

The guard rebuilt [four project demonstrations](../examples/README.md), then a separate authorized parent used only a sealed snapshot for real scoring. Each A scenario used its original tight cap. B changed the objective, with a new source where applicable. Returning to the earlier A snapshot tested reuse without authorizing a stale delivery. These are previously seen project workflows, outside the fresh synthetic cohorts. No reader or task-success claim.

<!-- begin workflows40 -->

| Task | Source | Cap | Calls | Packed | Required ranks | Jev kept all | Overlap kept all | Known-ID floor | First ms | Return ms |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | ---: | ---: | ---: |
| debugging A | 15,516 | 620 | 9 | 615 | 1 | yes | yes | 3,156 | 567.01 | 6.67 |
| debugging B | 15,510 | 620 | 9 | 609 | 4 / 16 | no | yes | 314 | 472.93 | — |
| incident A | 20,464 | 690 | 11 | 689 | 1 | yes | yes | 19,713 | 538.83 | 7.61 |
| incident B | 20,576 | 690 | 11 | 689 | 17 / 17 / 3 / 1 | no | yes | 377 | 612.38 | — |
| support A | 691 | 390 | 2 | 370 | 0 / 0 | yes | yes | 237 | 180.54 | 0.63 |
| support B | 760 | 390 | 2 | 349 | 0 / 0 / 0 / 0 | yes | yes | 306 | 286.59 | — |
| researcher A | 1,081 | 365 | 4 | 344 | 1 | yes | yes | 287 | 366.85 | 0.86 |
| researcher B | 1,078 | 365 | 4 | 342 | 1 | yes | yes | 285 | 378.67 | — |

<!-- end workflows40 -->

Rank zero denotes a protected requirement. A span can rank highly and still lose to a group that consumes the remaining space. The separate known-ID floor may exceed the task cap. It must never be substituted for a failed selection. Both support snapshots already protected the requirements. Excluding those controls, **word overlap kept all six, Jev kept four**.

- The debugging follow-up needed the corrected reader and the final large test run. A 395-token old failure page won. The patch and final result ranked fourth and sixteenth and could no longer fit.
- The incident follow-up kept the unavailable health probe and a 425-token source page. It omitted the short correction and the correlated status report. All seven research controls kept the required evidence on this step.
- All four original packets returned byte-identically with no new sends. In a host that changed source revision they are historical results. The [V48 coordinator](../examples/orchestration.py) rejected the obsolete handoffs, blocked the two insufficient follow-ups and released each other current result once. All four separately requested human reviews verified at their own mandatory floors. [Sanitized exercise](../evidence/jev-v48-replay.json)

### V41 alternative packing

[Prespecified controls](../evidence/jev-v41-plan.json) · [Exact optimization](execution/packing.py) · [Case-level evidence](../evidence/jev-v41-analysis.json)

With Jev views and scores fixed, we compared the current highest-score-first policy with two exact integer knapsacks. Sum maximizes the total reported Jev score. Surplus counts only the score above the background level of one. Ties prefer fewer tokens, then earlier Jev rank. Candidate availability and highest page per exchange stayed fixed. We verified each new packet and cross-checked small problems by exhaustive search. These are post hoc packing diagnostics with no additional inference.

<!-- begin packing41 -->

| Population | n | Greedy | Sum | Surplus | Sum losses | Surplus losses | New adverse, sum | New adverse, surplus |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| linked | 96 | 95 | 95 | 95 | 0 | 0 | 0 | 0 |
| logs | 96 | 80 | 4 | 80 | 76 | 0 | 92 | 0 |
| release_joint | 128 | 128 | 128 | 128 | 0 | 0 | 0 | 0 |
| release_split | 128 | 74 | 73 | 73 | 2 | 2 | 2 | 2 |
| workflows | 8 | 6 | 6 | 6 | 2 | 2 | 0 | 0 |

<!-- end packing41 -->

Both alternatives repaired the two B failures and lost debugging A and research A. The raw sum preferred short, low-value records to the decisive long page in 76 additional log cases. Summing ordinal scores assumes additive utility and rewards record count. Neither assumption follows from the Jev contract. Both variants failed the no-regression gate. Production still packs in Jev score order.

## One million source tokens

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/scale-mobile.svg">
  <img src="../evidence/scale.svg" width="100%" alt="At 192 exchanges the session reuses 128 large scoring bodies and sends 64 new ones. The exact repeat reuses all 192.">
</picture>

### V42 and V43 engineering threshold

The [V42 profile](../evidence/jev-v42-profile.json) grew one synthetic telemetry stream by 224 lines per tool result. The runtime verified the full transcript at 1,341,724 tokens and 192 exchanges. The pressured plan refused at 128 and 192 under the default 64-request ceiling. At 257 the separate 256-question limit stopped planning. At 64 exchanges three isolated profiles attributed 89–91% of warm plan time to building trial request bodies.

The new code uses character count as a lower bound on UTF-8 length, rejects impossible trial prefixes before serializing them, and still checks exact escaped bytes. All earlier default decisions and refusals were preserved. Python, CLI and JSONL now accept `max_requests` from 1 to 256. **The default remains 64.** Session lifetime attempts and 256 pending tasks are enforced independently. Raising a planning ceiling never raises a session allowance or grants permission to spend.

Across [six alternating pairs](../evidence/jev-v43-profile.json) the median of process medians fell from 33.35 to 4.92 ms on 64 large results. Median paired improvement was 85.25%. All six met the 25% threshold. The old paged and short joint workloads stayed within the 10% limit. The new pressure plans verified 192 complete singleton bodies at both 16,384 and 24,576 local tokens. Median plan times were 15.46 and 15.32 ms. All are CPU observations. A history with 257 competing views is still unsupported.

### V44 live timeline

[Protocol](../evidence/jev-v44-plan.json) · [Trace implementation](execution/v44.py) · [Verified selections](../evidence/jev-v44-analysis.json) · [Offline example](../examples/large_history.py)

One history, not an independent accuracy sample. The fixed session allowed 200 physical requests, four active callbacks, a 256-entry cache, 192 requests per plan and a 24,576-token reader cap. The global route was deliberately paced at least 140 ms between starts. The first task asks for two reports, the second for a queue observation. Early decisions occur before one or both A reports exist. A missing source fact cannot count as a selection failure or success.

<!-- begin scale44 -->

| Step | Task | Exchanges | Source | Packed | New | Reused | Billed in | Decision ms | Verify ms | Required bytes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | A | 8 | 56,115 | 21,180 | 8 | 0 | 82,247 | 1,181.56 | 5.50 | missing / missing |
| 2 | A | 8 | 56,115 | 21,180 | 0 | 8 | 0 | 6.73 | 4.16 | missing / missing |
| 3 | B | 8 | 56,112 | 21,177 | 8 | 0 | 82,231 | 1,171.60 | 3.88 | no |
| 4 | A | 8 | 56,115 | 21,180 | 0 | 8 | 0 | 6.33 | 4.24 | missing / missing |
| 5 | A | 32 | 223,805 | 21,182 | 24 | 8 | 246,831 | 3,449.85 | 4.61 | yes / missing |
| 6 | A | 64 | 447,389 | 21,182 | 32 | 32 | 329,120 | 4,618.85 | 5.63 | yes / missing |
| 7 | A | 128 | 894,557 | 21,182 | 64 | 64 | 658,352 | 9,181.65 | 7.19 | yes / missing |
| 8 | A | 192 | 1,341,724 | 21,181 | 64 | 128 | 658,491 | 9,216.79 | 8.27 | yes / yes |
| 9 | A | 192 | 1,341,724 | 21,181 | 0 | 192 | 0 | 31.57 | 5.11 | yes / yes |
| 10 | B | 192 | 1,341,721 | — | 0 | 0 | 0 | 19.29 | — | refused |
| 11 | A | 192 | 1,341,724 | 21,181 | 0 | 192 | 0 | 21.62 | 4.00 | yes / yes |

<!-- end scale44 -->

**Terminal success with important qualifications.** The first 192-exchange A decision retained both required reports, ranked first and second, and packed 21,181 tokens. It reused 128 scores and sent 64 new bodies. Generation and ingestion of those additions took 17.83 and 64.32 ms. Planning, waiting for complete scores, packing and subsequent independent verification took 16.54, 9,192.21, 8.05 and 8.27 ms. The measured 9.22 s compaction time includes the deliberate pacing. There was no live cold launch of all 192 at once.

- All six non-recency controls produced byte-identical terminal packets. Recency lost both facts. With these whole views, the guard plus two required exchanges total **14,194 tokens**, leaving **6,987 extra tokens** in the actual packet. There is no measured terminal ranking advantage or evidence of minimum selection here.
- The early B request **missed** its one present target at rank five. The later B plan ran out of lifetime request allowance and was rejected before transport. A subsequent exact A hit succeeded. The two terminal A repeats took 31.57 and 21.62 ms. No result was supplied as a successful B decision after refusal.
- There were 632 cache hits out of 832 slots across ten successful compactions, plus the deliberate refusal. The 200 requests used three connections, 2,057,272 input tokens and $0.043202712, taking 31.04 s including setup inside the study, writes and teardown. Peak process RSS was 197.39 MiB. Median/p95 session entry to callback was 2,523.74/7,891.69 ms. The next pacing wait took 397.53/418.31 ms and the callback took 172.31/220.03 ms. These intervals overlap across requests. They cannot be added as independent percentiles.
- The grant authorizes synthetic test inputs. A deployment would have to approve disclosure of every optional view, including omitted text. Repeated calls, overflows and time spent in the host before transport can dominate a small inference charge.

### V47 and V49 operational checks

The hardened implementation does not close an overlapping decision when a disconnected owner abandons a private batch that has never reached transport. It still closes on uncertain in-flight loss. Both verification paths reject mutable byte buffers and type-equivalent invalid lengths and offsets. Ledger terminal events check the body, local digest and question count. Existing measurements were matched again after the change.

[V47](../evidence/jev-v47-profile.json) used recorded, exact Jev replies in three fresh processes. With deliberate waiter cancellation, appends and a one-entry cache it verified 2,592 selected packets across 864 sessions, rejected 1,728 obsolete-source checks and refused 864 excess admissions. No completed session remained live after collection. The maximum drift of traced live allocations was 22,572 bytes. Peak traced memory was 905,047 bytes and process RSS peaked at 121,847,808 bytes. These finite schedules do not prove application-wide freedom from leaks, network resilience or absence of other races.

[V49](../evidence/jev-v49-profile.json) compared six fresh process pairs on the terminal million-token source. Each worker performed 12 local trials with all recorded responses in memory. Cold means a fresh score cache. A repeat required zero callbacks. Each median and p95 below uses 72 timings on the hardened runtime. Δ is the median of six ratios of process medians, relative to the live-study source.

<!-- begin cost49 -->

| Local operation | p50 ms | p95 ms | Paired Δ |
| --- | ---: | ---: | ---: |
| cold | 22.44 | 23.99 | +0.52% |
| plan_check | 2.85 | 2.97 | +6.66% |
| repeat | 17.70 | 18.80 | +0.13% |
| serialize | 1.44 | 1.71 | +0.15% |
| source_check | 3.63 | 3.82 | +3.05% |

<!-- end cost49 -->

Median tokenizer initialization was 111.50 ms. Generating the synthetic records took 35.70 ms, preparing the transcript 134.63 ms and planning independently 15.31 ms. Cold and repeat compaction already include their own planning. Source and plan checks, including independent byte verification and receipt-based packing, are extra. Median pre-trace process RSS was 154,911,000 bytes to the nearest thousand. The stricter checks passed their review thresholds. Large source scans can still block a host loop.

## Using fewer judgments

**V45 and V46.** [Selection design](../evidence/jev-v45-plan.json) · [Grouping implementation](execution/v45.py) · [Reader design](../evidence/jev-v46-plan.json) · [Measured decisions](../evidence/jev-v46-analysis.json)

Fourteen fresh situations each contain three competing tickets. The host knows which three complete observations belong to each ticket. Every report is current. We tested ordinary joint scoring of nine exchanges against one state containing three complete bundles. All candidate lines are preserved and Jev judges every one of the three alternatives. The research arm changes both presentation and atomic packing. The two effects cannot be separated. A signed join and uncapped full reader were additional controls. The same V38 Choice instructions applied to 35 distinct reader bodies for 56 logical classifications.

<!-- begin decisions46 -->

| Selection | Complete | Correct | Supported correct | Abstain | Unsafe | Score in | Reader in | USD | USD / correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Jev grouped | 14 | 14 | 14 | 0 | 0 | 16,018 | 13,261 | 0.000614859 | 0.000043918 |
| Jev joint | 14 | 14 | 14 | 0 | 0 | 23,494 | 13,261 | 0.000771855 | 0.000055132 |
| Signed join | 7 | 7 | 7 | 5 | 0 | 0 | 13,246 | 0.000278166 | 0.000039738 |
| Full¹ | 14 | 14 | 14 | 0 | 0 | 0 | 18,511 | 0.000388731 | 0.000027766 |

<!-- end decisions46 -->

¹ Full exceeds the matched cap. Grouping reduced billed scoring input **31.82%** and modeled selection plus reader charges **20.34%** against joint scoring. The two methods returned the same minimum bytes on all 14. The join answered all seven literal cases and missed the seven paraphrases. Grouping cost 1.11 times the join per correct answer. Full history tied on all 14 for less. The research gate for a larger grouping test passed. The purchase gate failed. The product has no general grouping option beyond its existing whole-exchange contract. Overlapping dependencies, inconsistent revisions, incomplete groups and larger or unequal bundles still need independent study.

## Paired effects

Win/loss and both/neither count paired binary outcomes. Δ is percentage points relative to the named comparator. V37 compares complete Jev evidence, V38 correct Jev-reader classifications and V39 neutral accuracy against the other present-evidence conditions. V45 and V46 compare the research grouping arm. Columns with relative effects use baseline success as denominator. All listed contrasts are complete. The fixed adverse missing bounds and individual omissions are in the linked records.

<!-- begin paired-new -->

| Contrast | Clusters | Win / loss | Both / neither | Δ | Relative % | 95% | Adjusted | Leave one out |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [V37 vs Signed join](../evidence/jev-v37-analysis.json) | 24 | 30 / 1 | 65 / 0 | +30.21 | +43.94 | 19.79 to 39.58 | 14.58 to 43.75 | 29.35 to 32.61 |
| [V37 vs tfidf](../evidence/jev-v37-analysis.json) | 24 | 93 / 0 | 2 / 1 | +96.88 | +4650.00 | 93.75 to 100.00 | 91.67 to 100.00 | 96.74 to 97.83 |
| [V37 vs bm25](../evidence/jev-v37-analysis.json) | 24 | 95 / 0 | 0 / 1 | +98.96 | — | 96.88 to 100.00 | 95.83 to 100.00 | 98.91 to 100.00 |
| [V37 vs Trigrams](../evidence/jev-v37-analysis.json) | 24 | 95 / 0 | 0 / 1 | +98.96 | — | 96.88 to 100.00 | 95.83 to 100.00 | 98.91 to 100.00 |
| [V37 vs Recency](../evidence/jev-v37-analysis.json) | 24 | 94 / 0 | 1 / 1 | +97.92 | +9400.00 | 94.79 to 100.00 | 92.71 to 100.00 | 97.83 to 98.91 |
| [V38 vs Signed join](../evidence/jev-v38-analysis.json) | 24 | 29 / 1 | 66 / 0 | +29.17 | +41.79 | 18.75 to 39.58 | 16.67 to 41.67 | 28.26 to 31.52 |
| [V38 vs Trigrams](../evidence/jev-v38-analysis.json) | 24 | 95 / 0 | 0 / 1 | +98.96 | — | 96.88 to 100.00 | 95.83 to 100.00 | 98.91 to 100.00 |
| [V38 vs Recency](../evidence/jev-v38-analysis.json) | 24 | 93 / 0 | 2 / 1 | +96.88 | +4650.00 | 93.75 to 100.00 | 92.71 to 100.00 | 96.74 to 97.83 |
| [V39 vs stale](../evidence/jev-v39-analysis.json) | 8 | 0 / 0 | 31 / 1 | +0.00 | +0.00 | 0.00 to 0.00 | 0.00 to 0.00 | 0.00 to 0.00 |
| [V39 vs hostile](../evidence/jev-v39-analysis.json) | 8 | 1 / 0 | 30 / 1 | +3.12 | +3.33 | 0.00 to 9.38 | 0.00 to 9.38 | 0.00 to 3.57 |
| [V45 vs Jev joint](../evidence/jev-v45-analysis.json) | 14 | 0 / 0 | 14 / 0 | +0.00 | +0.00 | 0.00 to 0.00 | 0.00 to 0.00 | 0.00 to 0.00 |
| [V45 vs Signed join](../evidence/jev-v45-analysis.json) | 14 | 7 / 0 | 7 / 0 | +50.00 | +100.00 | 21.43 to 78.57 | 21.43 to 78.57 | 46.15 to 53.85 |
| [V46 vs Jev joint](../evidence/jev-v46-analysis.json) | 14 | 0 / 0 | 14 / 0 | +0.00 | +0.00 | 0.00 to 0.00 | 0.00 to 0.00 | 0.00 to 0.00 |
| [V46 vs Signed join](../evidence/jev-v46-analysis.json) | 14 | 7 / 0 | 7 / 0 | +50.00 | +100.00 | 21.43 to 78.57 | 21.43 to 78.57 | 46.15 to 53.85 |

<!-- end paired-new -->

Intervals use 10,000 whole-cluster paired resamples with replacement, seed 42 and nearest ranks. The predeclared family sizes are eight contrasts for V37, three for V38 and two for V39, V45 and V46. Adjusted intervals use a 5% family error budget. Each row measures sensitivity to these constructed items. Identical answer bodies share one response. Related templates, model dependence, training exposure uncertainty and small numbers of domains limit generalization. There is no correction across the evolving series. A zero-width empirical interval cannot certify equivalence or safety.

## Physical usage and claims

[New and cumulative totals](../evidence/independent-usage.json) · [Charge checks](execution/audit.py) · [Prior ledger boundary](EXECUTION.md) · [Economic assumptions](ADOPTION.md#independent-phase-economics)

Links in the first two columns identify designs and raw numeric records. In and Out are provider tokens. Costs and ceilings are USD. Latencies in ms are host-observed attempts through validation, before final settlement. Rates include study pacing. MiB is whole-process high-water RSS. p95 requires at least 40 observations and p99 at least 300.

<!-- begin usage-new -->

| Plan | Calls | Questions | In | Out | Charge | Ceiling | p50 | p95 | p99 | Calls/s | MiB | Source |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| [V37](../evidence/jev-v37-plan.json) | [96](../evidence/independent-v37-measured.json) | 1,104 | 199,098 | 15,984 | 0.004181058 | 0.08 | 153.80 | 272.45 | — | 15.17 | 155.8 | `fbf911380c` |
| [V38](../evidence/jev-v38-plan.json) | [350](../evidence/independent-v38-measured.json) | 350 | 385,876 | 21,312 | 0.008103396 | 0.08 | 169.31 | 304.48 | 353.07 | 13.98 | 142.3 | `49c2a04ef6` |
| [V39](../evidence/jev-v39-plan.json) | [128](../evidence/independent-v39-measured.json) | 128 | 120,402 | 7,725 | 0.002528442 | 0.05 | 149.26 | 193.21 | — | 15.71 | 153.1 | `c9dd72ff1c` |
| [V40](../evidence/jev-v40-plan.json) | [52](../evidence/independent-v40-measured.json) | 380 | 166,104 | 5,528 | 0.003488184 | 0.05 | 174.87 | 300.92 | — | 13.42 | 146.4 | `b70580985d` |
| [V44](../evidence/jev-v44-plan.json) | [200](../evidence/independent-v44-measured.json) | 200 | 2,057,272 | 3,600 | 0.043202712 | 0.20 | 159.33 | 210.00 | — | 6.44 | 197.4 | `8e3e350222` |
| [V45](../evidence/jev-v45-plan.json) | [28](../evidence/independent-v45-measured.json) | 168 | 39,512 | 2,464 | 0.000829752 | 0.03 | 153.41 | — | — | 15.07 | 146.7 | `3c038f2518` |
| [V46](../evidence/jev-v46-plan.json) | [35](../evidence/independent-v46-measured.json) | 35 | 38,395 | 2,102 | 0.000806295 | 0.03 | 147.53 | — | — | 15.06 | 147.9 | `166b7563b3` |

<!-- end usage-new -->

**This phase.** All 889 unique attempts settled, 2,365 questions, 3,006,659 input tokens and 58,715 outputs. Cost was $0.063139839 under the [global Jev 1.16 rate](https://docs.typesafe.ai/models) at 21 nanodollars per input token with free outputs. No new hold. Private journal reconciliation matched all source records, including earlier attempts. Public replay checks uniqueness and charges independently from the sanitized receipts. It cannot verify a provider statement.

**Cumulative grant.** Across both phases, 4,675 requests submitted 23,026 questions. Of these, 4,674 have verified usage, 8,540,340 inputs and 398,004 outputs. Confirmed $0.179347140 plus the unchanged $0.002752512 V8 liability gives **$0.182099652 exposure** and **$12.817900348** under the original $13 limit. The 4,700-attempt lifetime protection leaves only 25 physical slots. Estimated prepaid credit after the conservative hold is $14.697900348 using the operator-confirmed starting balance and no competing use. There is no invoice verification, top-up, retry or release of the unknown charge. The separately closed original 66-call recording is outside this grant.

## Reproduction

From the full source checkout after `uv sync --locked`, or `uv sync --locked --offline` if cached. No credentials are needed. The [source map](execution/recheck.py) binds measured trees, receipts, manifests, controls, code revisions and deterministic analyses. V40 used a separate offline workflow capture. The scoring tree excluded BFCL artifacts, its code and the example programs. Q1 permits numeric reaggregation only.

```sh
.venv/bin/python -m research.provenance
export PYTHONPATH="$PWD/tests/guard"
.venv/bin/python -m research.qualification.audit
.venv/bin/python -m research.execution.audit --cumulative | cmp evidence/independent-usage.json -
.venv/bin/python -m examples.large_history
.venv/bin/python -m examples.orchestration | cmp evidence/jev-v48-replay.json -
.venv/bin/python -m research.execution.interpret | cmp evidence/jev-v50-analysis.json -
.venv/bin/python -m research.tables --check
.venv/bin/python -m research.plot --check
```

Remove `--check` from each generator to reconstruct the Markdown tables and SVGs. For a new local performance comparison using the pinned V49 implementations, unset the process guard on the outer driver, then run `.venv/bin/python -m research.execution.cold /tmp/jev-cold-new` with a new directory. Each worker reinstalls the offline guard. Preserve all original timing files.
