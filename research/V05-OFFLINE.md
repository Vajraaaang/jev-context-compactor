# v0.5 offline assessment

**Stage 0A passed on the second run.** On 3,150 assigned decisions, the revised v0.5 reduced pin-rotation misses by **88.77%**, all multi-turn misses by **53.88%** and pressured single-log waste by **100%** relative to v0.4. It had no duplicate simulated sends or refusals. The first run failed the pooled miss test and remains available in full.

**Keep adoption on hold.** The offline workload uses tied synthetic answers. BM25 and dependency-aware BM25 each retained 120 of 141 known probe spans. v0.5 retained 108. These measurements cannot establish public accuracy, autonomous completion or commercial savings.

[Decision protocol](V05-PLAN.md) · [Sanitized evidence](../evidence/v05-ablation.json) · [Owner choices and frozen external rules](V05-APPROVAL.md) · [Architecture](../ARCHITECTURE.md)

## Verdict and attribution

Keep the branch reversible. The v0.4 product fails important multi-turn invariants. A complete rewrite would give up tested protections without evidence of better task performance. The narrower redesign isolates the demonstrated defects. Its economic thesis can still fail. In particular, lexical logs and cheap repeatable tool reads can favor observation masking or BM25, and discounted reader prefixes can cost less than a shorter packet plus scoring. Do not fund the V67 spare-space screen.

| Responsibility | Owner and check | Residual limit |
| --- | --- | --- |
| Original evidence | [Host store](../examples/agent_window.py) holds immutable blocks and generation-tagged source bytes. UTF-8 fetch rejects stale or split offsets. | Host must authenticate identities, restrict access and persist across restarts. |
| Authority | [ObligationLedger](../examples/validation.py) records all changed paths, ticket launch order and suites. [ReviewHost](../examples/review_host.py) gates the single transfer on request, revision and current ledger. | Missing host events cannot be inferred from text. A passing visible suite cannot prove hidden correctness. |
| Relevance | Only Jev assigns relevance. Full and indexed handoffs bypass scoring. Every required answer must validate before ranking. | A seam can hide context. Ordinal scores from different requests may disagree. |
| Delivery | [Tiles](../src/jev_compactor/tiles.py) use stable source boundaries and strict score order. [Projection](../src/jev_compactor/projection.py) and [verification](../src/jev_compactor/selection.py) rebuild actual UTF-8 input and charge tool definitions plus schema. | Counts are local. No provider template, hidden state, server usage or cache receipt has been certified. |
| Recovery | The host supplies opaque labels. Reader-visible recovery is enabled for native windows, checkpoint epochs and non-indexed reviews. Plain JSONL exposes a local manifest unless explicitly enabled. | A pointer permits deterministic lookup. An agent might never request it. |
| Liability | [Dummy-only owner](v05/campaign.py) reserves worst-case cost, keeps unknown charges held and consumes a body before dispatch. [Storage](v05/storage.py) synchronizes event and witness files independently. | No real endpoint, credential or live approval path exists here. Inspection requires a trusted independent head. |

The existing immutable `Block` and `exchanges` reject malformed input and orphaned parallel results. The SHA-256-locked local vocabulary rejects drift. The existing probability and score consistency checks remain in the single Jev validator. Exact source reconstruction, gaps, required-range vetoes and a separate plan replay prevent accidental mutation or clipping. The macOS profile and Python guard remain separate from campaign custody. The [offline tests](../tests/test_v05_regressions.py) exercise the candidate with synthetic answers. No generic scorer is installed.

## Change history and independent checks

| Checkpoint | Commit | Meaning |
| --- | --- | --- |
| Baseline | `d5220a41cba0f3c06c810c2fa280ce21f2843cf0` | Original branch and tree `be73c32ec1ef4743c36f5e40ca368ce5b5549a60`, complete history, no tracked edits |
| Freeze | `b77d661e1ffe2f1ee5fd95038d6fb30d84caca19` | Tests, inputs, worker and decision rules before production changes |
| Cache and packing | `22f868a`, `039faa2` | Receipt reuse, immutable page geometry, all roles, ordered multi-range packing and original replay layout |
| Host | `36039a0`, `1d5f121` | Three native formats, recovery, checkpoints and approvals |
| Equal-cache evidence | `e8be012782326a4152c5d2834fedf963f1fe8b71` | Fresh dummy-session counterfactual under the earlier V67 layouts only |
| Campaign and candidate | `4c94cc9`, `7d59e3b8b8a2dc302d943dfdd154c74af24816a4` | Dummy campaign faults, repeat-send refusal, physical sub-batch stability and revocable handles |

The pre-existing untracked files in `handoff/antigravity/` remain outside the commits. The immutable inventory SHA-256 is `d9a874a3b97920a9348f48075867304ddc4761f983c7cee6ab2402a6521d4fa7`. The historical [journal](execution/journal.py), source mappings, study records, stopped work, fixture freeze and charges are preserved. The [legacy adapter](legacy.py) keeps original one-page behavior in research only. For hash-pinned analysis drivers it verifies the old import against the original digest and reports a distinct current digest. Reproduction still checks the original Git revisions. The optional SDK exercise uses the archived handoff only.

### Regression evidence, separate from the frozen comparison

All 22 first-pass cases failed against unchanged v0.4, including missing new interfaces. The original red output has SHA-256 `f23d447d4ca1432012216c3c21cb3f2c48d06dde3db7ce2ecc8f675bcdb4e908`. The same 22 cases passed after implementation. The bounds below are the actual assertions. A bound is not a point measurement.

| Fixture | Original observed failure | Candidate assertion verified |
| --- | --- | --- |
| 16 records, pin moved from t1 to t2 | Five dummy sends for three bodies | Three sends, zero duplicates, two cache hits in five logical requests. The 40% reduction on this **two-turn** example alone is below 50%. |
| Two growing pins | Seven requests after pinning, four before | All requests for the older log remain a subset of the original bodies |
| 25,500-byte result beside a competing log | 15 views | At most two views |
| 102,000-byte log at 16,000 and 502,000-byte log at 32,000 | The earlier 25,500-byte assertion stopped this baseline test before these subchecks | At least 12,000 local tokens retained on the first. The second plans in 1–64 requests. Bodies at most 24,000 bytes. |
| 26,239-byte prose and large call | `too_large` with no score or `one exchange exceeds the Jev request byte ceiling` | Every optional role fully examined across tiles, marked excerpts under pressure |
| Two 25,100-byte results at 12,000 | Only the second call and result survived | All four IDs, one complete result and one partial, at least 11,000 local units |
| Asymmetric parallel batch and tied clues | Short sibling repeated six times | One transmission of the short text, both clues in verified disjoint ranges |
| Local provider and epoch checks | New provider and store interfaces absent | Responses, Chat and Messages native array equality and exact local count, plus literal prior prefix on append and another reduction above the high watermark |
| 429, 503, disconnect and old pin removal | Settled-receipt interface absent and later batches shifted | Retained validated receipts, explicit refusals, one unresolved cancellation and unchanged later bodies |
| Multi-edit, multi-suite generation | Ledger absent | Pending and failing siblings block, late success stays historical, later edits invalidate ready approval |

Additional adversarial checks found and corrected three problems after the first pass. LRU eviction could reissue a consumed body. A pin inside a wire-overflow batch could shift downstream membership. A winning late observation could lose its exchange when a larger sibling had already finished. The regression suite also exposed an exact-cap early exit that disagreed with independent recounts, an obsolete V64 last-launch assumption, and a native mutation test with a 245-unit cap below its 371-unit recovery floor. They were corrected without rewriting the historical outcomes.

Intermediate full runs recorded `55 failed, 668 passed, 10 errors`, then `18 failed, 705 passed, 10 errors`, then `4 failed, 792 passed`. The setup failures included the V8 source guard detecting an edited analysis import, as intended. The remaining failures covered historical layouts, changed product expectations, incomplete interfaces, README output and inventory drift. The intentionally conflicting old assertions were replaced with checks for distinct decision bindings, score coverage, multi-span feasibility, refusal after eviction and rejection of old answers on changed batches. In a clean runtime-only installation the offline CLI, source verification, rejection paths and all three native projections passed. CI includes strict checking of the three host examples.

### Earlier release checks before collection

At `b7157d8ed186223f91bc380182c360cd5d3afe85` on macOS arm64, CPython 3.13.5 and uv 0.11.3, the integrated run reported **805 passed in 64.87s**. Ruff formatting and lint, strict mypy on the 11 runtime files and all three host examples, table and plot checks and the complete historical provenance replay passed. The eight earliest pinned replays matched byte for byte. Both inventories retained every previously recorded evidence digest. The runtime lock delta is the local project version only.

The clean wheel contained 12 runtime files including the typing marker. They matched source bytes, as did the source distribution. The initial archive assertion mistakenly included a directory entry and was corrected to compare regular files. The runtime-only environment passed the guarded native smoke test, canonical CLI and archived examples. An extra attempt to run `pilot.study` there failed with `ModuleNotFoundError: No module named 'jsonschema'`. It requires the locked development group. With that group installed separately the same wheel reproduced the source output. No dependency was added to production.

- Wheel SHA-256 `846f61f65d768364039120cc6fce5725891abe428d980fa33c0de3a615f3361a`
- Source distribution SHA-256 `925911e02485cec313f5985f02f99fc1bfad361918acded7afdf773aa989c0c0`
- Numeric artifact SHA-256 `6f125aa4c12a4778e4f474bfd7dd1402f0492b0abfa997b67f6d114306d3f8dc`

These results establish software behavior on one environment. The CI matrix and remote providers were not exercised.

## Equal-cache result

The separately versioned cache counterfactual predates Stage 0A collection. It used 512 slots, one process per method, eight original project-owned timelines, four turns each, uniform dummy answers and no model. The original recorded three rounds agree on scope, input, output and traffic. Each fresh turn also matched the original source, packet, scope, request count, input and output lengths. The fresh run retained all return requests. The largest unique set was 320 for native and 248 for fill. Timing covers the new local preparation, scheduling, packing and verification, excluding fixture creation, separate wire checks and token instrumentation. RSS is process high-water, including the fixture. These are descriptive single-host results.

| Quantity | Original layout at 512 | Fill layout at 512 | Fill minus original |
| --- | ---: | ---: | ---: |
| Dummy request attempts | 2,468 | 1,774 | −694 |
| Cache hits | 2,342 | 1,685 | −657 |
| Return misses | 0 | 0 | 0 |
| Questions | 2,560 | 3,875 | +1,315 |
| Scoring wire bytes | 39,082,872 | 39,394,533 | +311,661 |
| Local scoring tokens | 14,137,732 | 14,316,165 | +178,433 |
| Total wall ms | 1,632.52 | 1,805.52 | +173.00 |
| Total CPU ms | 1,617.00 | 1,794.31 | +177.31 |
| Per-turn p95 wall ms | 133.31 | 129.18 | −4.13 |
| Peak RSS bytes | 243,924,992 | 189,399,040 | −54,525,952 |

At the archived 256-entry capacity the original layout incurred 420 return misses and 2,486,342 extra local scoring tokens. Subtracting the fill disadvantage before return gives the entire archived advantage of 2,307,909. The equal-capacity data falsify a general token-efficiency claim. Fill's lower request count, lower observed p95 and lower peak RSS remain relevant trade-offs. No new network pacing or semantic effect was measured. [Numeric verifier](v05/report.py) checks the complete sealed output and rejects missing, changed or misbound rows.

## Six-arm comparison on December 25

The [first collection](../evidence/v05-ablation-initial.json) ran against `7d59e3b`, the same product source as the starting commit `f3ce073`. It passed the 50% rotation and 80% space gates. The [reducer](v05/report.py) also enforces a 50% drop in misses across all multi-turn families. **The first collection failed that extra test** with 9,918 vs 18,708 misses, a 46.99% drop. All 45 native projections passed. Epochs preserved 246 of 276 prefixes versus none for per-turn selection.

Three adjacent large observations could each occupy their own request even when their combined content fit in two. The correction at `a1e57b7` can divide the middle single result once, with no repeated bytes. It checks both escaped requests, stores the complete parent identity and keeps the decision order. A split introduces an additional question and can separate related facts. A full or partial score from a changed batch is never reused. The new tests failed on the old layout. After the fix, 809 tests, both type checks, lint and historical provenance passed before collection.

The second collection changed only the pinned candidate in the runner. It used the same frozen workers, three budgets, identical control inputs and thresholds. Both collections used macOS 26.3.1 arm64, CPython 3.13.5, a cleared environment, the macOS offline profile and the process guard. Each had 36 paired cells and seven service cells in isolated sequential processes. These are repeated measurements on development fixtures, with synthetic uniform scores and no reader. Changes to the planner reflect the first run.

<picture>
  <source media="(max-width: 700px)" srcset="../evidence/v05-mechanics-mobile.svg">
  <img src="../evidence/v05-mechanics.svg" width="100%" alt="The first pooled multi-turn reduction missed the 50% gate. The second run passed.">
</picture>

### Traffic and utilization

Each arm received all 525 decisions. 431 exceeded the cap and 94 fit without scoring. Cache entries were bounded at 256 for v0.4 and 4,096 for v0.5. All counts are local. A refusal contributes no reader packet and counts the whole pressured cap as wasted. The four control arms use no scorer traffic.

<!-- begin v05-traffic -->

| Arm | Misses | Hits | Duplicates | Questions | Wire bytes | Score tokens | Reader tokens | Refusals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.4 | 18,782 | 6,638 | 8,826 | 32,946 | 309,866,072 | 102,221,505 | 7,906,858 | 3 |
| v0.5 | 8,784 | 13,949 | 0 | 13,063 | 156,033,158 | 55,420,717 | 8,525,011 | 0 |
| Masking | 0 | 0 | 0 | 0 | 0 | 0 | 1,337,029 | 0 |
| BM25 | 0 | 0 | 0 | 0 | 0 | 0 | 8,026,752 | 0 |
| Dependency BM25 | 0 | 0 | 0 | 0 | 0 | 0 | 7,957,987 | 0 |
| Suffix | 0 | 0 | 0 | 0 | 0 | 0 | 6,639,402 | 0 |

<!-- end v05-traffic -->

<!-- begin v05-families -->

| Inputs | Pressured | Fit | Old misses | New misses | Reduction | Old score tokens | New score tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rotation | 288 | 0 | 7,695 | 864 | 88.77% | 39,450,516 | 3,573,549 |
| logs | 9 | 6 | 74 | 156 | -110.81% | 450,034 | 828,404 |
| v52 | 20 | 40 | 36 | 36 | 0.00% | 172,826 | 172,826 |
| v56 | 18 | 0 | 2,313 | 1,164 | 49.68% | 12,275,907 | 8,259,558 |
| v65 | 0 | 48 | 0 | 0 | — | 0 | 0 |
| v67 | 96 | 0 | 8,664 | 6,564 | 24.24% | 49,872,222 | 42,586,380 |

<!-- end v05-families -->

The corrected run used 8,628 multi-turn misses vs 18,708 on v0.4. The drop was 7,695 to 864 on rotation. V52 tied, V65 never triggered and V67 improved by only 24.24%. Single-log misses rose from 74 to 156, partly because v0.4 refused all three largest cases. Versus the first v0.5 collection, the correction saved 1,290 requests while adding 1,326 questions, 910,140 wire bytes and **251,985 local scoring tokens**. Fewer calls can cost more. No extra target spans were retained.

The capacity diagnostic on the v0.4 planner counted 16,677 multi-turn misses with 4,096 slots and 9,882 after also matching the original parent and wire body without decision scope. The original layout with 256 slots incurred 18,708. Capacity, reuse identity and geometry all contribute. Comparisons across those interventions are descriptive.

### Large logs and adverse cases

The three entries in each cell give delivered tokens at 8,192 / 16,384 / 32,768. All four whole-exchange controls agreed on these single-observation inputs.

<!-- begin v05-logs -->

| Log bytes | Full tokens | v0.4 | v0.5 | Each control |
| --- | ---: | --- | --- | --- |
| 25,500 | 7,521 | 7,521 / 7,521 / 7,521 | 7,521 / 7,521 / 7,521 | 7,521 / 7,521 / 7,521 |
| 51,000 | 14,807 | 841 / 14,807 / 14,807 | 8,192 / 14,807 / 14,807 | 190 / 14,807 / 14,807 |
| 102,000 | 28,946 | 831 / 831 / 28,946 | 8,192 / 16,384 / 28,946 | 190 / 190 / 28,946 |
| 251,000 | 70,888 | 831 / 831 / 831 | 8,192 / 16,384 / 32,768 | 190 / 190 / 190 |
| 502,000 | 141,538 | refused / refused / refused | 8,192 / 16,384 / 32,768 | 190 / 190 / 190 |

<!-- end v05-logs -->

Across nine pressured inputs, unused space fell from 142,460 to zero. All six successful pairs also reached 100% reduction. Three v0.4 refusals had the exact reason `too many Jev pages for one decision`. The six unpressured logs stayed intact. Counting both endpoint probes on every assignment, v0.5 retained 30/30, v0.4 18/30 and each control 12/30. The v0.4 worker emits 24 probes on successful outputs only. We count the other six as missed. At 65,536, the separate five-log check saw 130,241 vs zero unused units, one vs zero refusals and 18 vs 47 misses.

The V52 and V56 prefixes expose a cost of uniform scores. On V52 both Jev versions kept 78/84 probes, masking 64, suffix 78 and both lexical controls 84. On V56 both lexical controls kept 24/27 while both Jev versions, masking and suffix kept zero. Across the 141 assigned probes including logs and refusals, the totals were v0.4 96, v0.5 108, masking 76, BM25 120, dependency BM25 120 and suffix 90. These are byte checks on correlated inputs. The probes never entered scoring or selection.

### Local latency and memory

Wall and CPU times below are milliseconds. Peak resident bytes include the input fixtures. Timings omit process launch, fixture creation, tokenizer warm-up and post-hoc instrumentation. One sequential pass per cell cannot establish timing significance.

<!-- begin v05-timing -->

| Arm | Wall p50 | Wall p95 | Wall sum | CPU p50 | CPU p95 | CPU sum | Peak RSS bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.4 | 10.68 | 97.07 | 9,644.15 | 10.62 | 97.02 | 9,612.52 | 254,771,200 |
| v0.5 | 30.31 | 116.28 | 19,294.79 | 30.19 | 116.22 | 19,261.10 | 214,056,960 |
| Masking | 1.51 | 75.47 | 4,258.56 | 1.51 | 75.47 | 4,253.38 | 173,768,704 |
| BM25 | 14.72 | 130.31 | 15,880.50 | 14.72 | 130.30 | 15,874.59 | 235,307,008 |
| Dependency BM25 | 14.90 | 128.81 | 16,033.02 | 14.88 | 128.79 | 16,016.04 | 230,064,128 |
| Suffix | 3.15 | 75.90 | 5,407.12 | 3.15 | 75.90 | 5,404.69 | 182,304,768 |

<!-- end v05-timing -->

### Recovery, checkpoints and native projections

Each policy used the same 288 rotation inputs with visible handles. Each of the 12 streams has 23 transitions. Prefix equality excludes the last task line. An epoch rebuilt at the high watermark or on invalidation, targeting 75% of the cap. A non-reset transition had to retain every previous history byte.

<!-- begin v05-prefix -->

| Policy | Rebuilds | Stable | Fraction | Shared / prior bytes | Misses | Reader tokens | Recovered / omitted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| turn | 288 | 0/276 | 0.00% | 1,041,848 / 19,043,561 | 864 | 5,504,931 | 17,472 / 17,472 |
| epoch | 42 | 246/276 | 89.13% | 13,789,226 / 15,221,490 | 632 | 4,432,475 | 18,042 / 18,042 |

<!-- end v05-prefix -->

The 246 stable transitions include every surviving epoch. Each omitted record was recoverable by the host, which checked a prefix of at most four bytes using its handle. Without a visible handle the specified lookup has no input. No agent chose a fetch. Wall p50 fell from 79.89 to 57.15 ms but p95 rose from 96.58 to 108.51 ms.

The old Responses adapter exported 6 of 15, with six `changed budget or excerpt cannot be exported as a complete item` and three `too many Jev pages for one decision` refusals. The corrected adapter verified 15/15 each for Chat, Responses and Messages, including 27 multi-span exports. Native payload and schema recounts use local tokens. Provider templates, actual cache discounts and hidden costs remain unmeasured here.

Run `.venv/bin/python -m research.v05.report` to verify both records and reaggregate the corrected results. The [tables](v05/tables.py) and [figures](plot.py) use the same record. The original adverse controls, stopped runs and earlier cost records remain separate.

## Archived adverse evidence

These observations belong to earlier measurements and retain their original denominators and limitations.

- [V18 and V30](MEASURED.md) found 37/48 literal log targets versus 47/48 for trigrams. Jev won 43/48 to 0/48 on symptoms. Split release decisions were correct 74/128 with eight false permissions. Joint matched signed lookup at about 3.38× its modeled cost.
- [V38–V41](INDEPENDENT.md) found a paraphrase advantage alongside about 2.24× signed join and 1.98× full cost per correct decision. A classroom false permission survived neutral complete evidence. Excluding preprotected snapshots, Jev retained four of six workflows versus six of six for word overlap. Raw-sum packing lost 76 log cases.
- [V52–V59](AGENT-STUDIES.md) used scripted catalog choices. Cost per successful branch was 39.95× BM25 and final Jev smoke retention was 0/4. Full and known path were cheaper per correct decision than grouped Jev in V58. Wrong V59 routes gave 56/64 unsupported decisions including 11 false permissions. V54 stopped before reservation. V55 was ineligible.
- [V64–V67](DECISION.md) included 126/180 structurally complete paths starting on the wrong issue under competing scores. In V65 pinning changed 24 requests to 70, and 42,846 local scoring tokens to 123,780. These are archived original-layout quantities. V66's balanced order check did not rescue the approach.
- [Qualification failures](QUALIFICATION.md), [Q1](BFCL-Q1.md), the static environment correction, the LOCA exclusions and the closed private exercise remain in force. None supplies a public task score.

The [earlier funding brief](V05-APPROVAL.md) records the original conditional rules. Passing the local gates establishes eligibility for a separate evaluation only. The sealed offline evidence contains no external charges or provider outputs.
