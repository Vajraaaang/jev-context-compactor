# v0.5 offline assessment

**Offline milestone incomplete.** The engineering candidate is available for review. Automatic approval review stopped the six-arm experiment before the worker started. Both primary mechanical gates are **unmeasured**. Withhold adoption, funding and publication.

**Product verified on existing benchmarks — outstanding.** No independent autonomous coding, terminal, public benchmark or leaderboard result was produced. No new model requests, real account access, public acquisitions, container pulls or charges occurred. Shorter inputs alone earn no task credit.

[Decision protocol](V05-PLAN.md) · [Sanitized evidence](../evidence/v05-ablation.json) · [Owner choices and frozen external rules](V05-APPROVAL.md) · [Architecture](../ARCHITECTURE.md)

## Verdict and attribution

Keep the branch reversible. The unchanged product fails important multi-turn invariants. A complete rewrite would give up tested protections without evidence of better task performance. The narrower redesign isolates the demonstrated defects. Its economic thesis can still fail. In particular, lexical logs and cheap repeatable tool reads can favor observation masking or BM25, and discounted reader prefixes can cost less than a shorter packet plus scoring. Do not fund the V67 spare-space screen.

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

The seven pre-existing untracked files in `handoff/antigravity/` remain outside the commits. The immutable inventory SHA-256 is `d9a874a3b97920a9348f48075867304ddc4761f983c7cee6ab2402a6521d4fa7`. The historical [journal](execution/journal.py), source mappings, study records, stopped work, fixture freeze and charges are preserved. The [legacy adapter](legacy.py) keeps original one-page behavior in research only. For hash-pinned analysis drivers it verifies the old import against the original digest and reports a distinct current digest. Reproduction still checks the original Git revisions. The optional SDK exercise uses the archived handoff only.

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

### Release checks

At `b7157d8ed186223f91bc380182c360cd5d3afe85` on macOS arm64, CPython 3.13.5 and uv 0.11.3, the integrated run reported **805 passed in 64.87s**. Ruff formatting and lint, strict mypy on the 11 runtime files and all three host examples, table and plot checks and the complete historical provenance replay passed. The eight earliest pinned replays matched byte for byte. Both inventories retained every previously recorded evidence digest. The runtime lock delta is the local project version only.

The clean wheel contained 12 runtime files including the typing marker. They matched source bytes, as did the source distribution. The initial archive assertion mistakenly included a directory entry and was corrected to compare regular files. The runtime-only environment passed the guarded native smoke test, canonical CLI and archived examples. An extra attempt to run `pilot.study` there failed with `ModuleNotFoundError: No module named 'jsonschema'`. It requires the locked development group. With that group installed separately the same wheel reproduced the source output. No dependency was added to production.

- Wheel SHA-256 `846f61f65d768364039120cc6fce5725891abe428d980fa33c0de3a615f3361a`
- Source distribution SHA-256 `925911e02485cec313f5985f02f99fc1bfad361918acded7afdf773aa989c0c0`
- Numeric artifact SHA-256 `6f125aa4c12a4778e4f474bfd7dd1402f0492b0abfa997b67f6d114306d3f8dc`

These results establish software behavior on one environment. The CI matrix and remote providers were not exercised.

## Equal-cache result

The only fresh timed comparison here is the separately versioned cache counterfactual. It used 512 slots, one process per method, eight original project-owned timelines, four turns each, uniform dummy answers and no model. The original recorded three rounds agree on scope, input, output and traffic. Each fresh turn also matched the original source, packet, scope, request count, input and output lengths. The fresh run retained all return requests. The largest unique set was 320 for native and 248 for fill. Timing covers the new local preparation, scheduling, packing and verification, excluding fixture creation, separate wire checks and token instrumentation. RSS is process high-water, including the fixture. These are descriptive single-host results.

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

## Unavailable results and stop decision

The fixed [six-arm worker](v05/paired.py) covers v0.4, v0.5, masking, whole BM25, dependency-aware BM25 and strict suffix. The design contains 175 decisions per cap, 525 per method and 3,150 total, including no-pressure inputs, with common obligations and a 64K sensitivity outside the primary comparison. Input reconstruction and archive checks completed before implementation. No worker cells from the blocked run were collected.

| Required gate | Status |
| --- | --- |
| At least 50% fewer misses on rotation, with all multi-turn families also reported | **Unmeasured** |
| At least 80% lower summed waste on pressured logs, including refusal sensitivity | **Unmeasured** |
| Zero duplicates or integrity violations across all assigned cells | **Unmeasured** |
| Recovery and epoch prefix advantage over per-turn compaction | **Unmeasured** |
| Matched per-size utilization, export rates, CPU, wall and RSS by arm | **Unmeasured** |

Automatic approval review classified the new paired execution as requiring separate permission and stated “the trusted project instructions require separate authorization for execution, and no such authorization is present.” The first launch stopped before process creation. No indirect execution was attempted. [Service diagnostics](v05/services.py) and [snapshot runner](v05/collect.py) are prepared and unexecuted. The numeric artifact uses null for unavailable cells. The two-turn regression cannot stand in for these gates. No positive or negative product effect can be inferred.

## Archived adverse evidence

These observations belong to earlier measurements and retain their original denominators and limitations.

- [V18 and V30](MEASURED.md) found 37/48 literal log targets versus 47/48 for trigrams. Jev won 43/48 to 0/48 on symptoms. Split release decisions were correct 74/128 with eight false permissions. Joint matched signed lookup at about 3.38× its modeled cost.
- [V38–V41](INDEPENDENT.md) found a paraphrase advantage alongside about 2.24× signed join and 1.98× full cost per correct decision. A classroom false permission survived neutral complete evidence. Excluding preprotected snapshots, Jev retained four of six workflows versus six of six for word overlap. Raw-sum packing lost 76 log cases.
- [V52–V59](AGENT-STUDIES.md) used scripted catalog choices. Cost per successful branch was 39.95× BM25 and final Jev smoke retention was 0/4. Full and known path were cheaper per correct decision than grouped Jev in V58. Wrong V59 routes gave 56/64 unsupported decisions including 11 false permissions. V54 stopped before reservation. V55 was ineligible.
- [V64–V67](DECISION.md) included 126/180 structurally complete paths starting on the wrong issue under competing scores. In V65 pinning changed 24 requests to 70, and 42,846 local scoring tokens to 123,780. These are archived original-layout quantities. V66's balanced order check did not rescue the approach.
- [Qualification failures](QUALIFICATION.md), [Q1](BFCL-Q1.md), the static environment correction, the LOCA exclusions and the closed private exercise remain in force. None supplies a public task score.

The [funding and evaluation brief](V05-APPROVAL.md) keeps paid work gated. If the mechanical thresholds fail, stop this paid candidate and consider a standalone verifiable handoff and obligation library. Even a mechanical pass would only justify the separately approved eligibility audit.
