# Evidence and pilot protocol

**Jev retained every required clue in 11 of 12 fictional histories. Recency did so in 4, and word overlap in 10.** The scores came from the real `jev-1.16.0` model on 23 December 2026. The comparisons below replay those scores offline. No downstream agent attempted these tasks.

## Replay the Jev run

From a checkout with [uv](https://docs.astral.sh/uv/), run the comparison in one command. The initial dependency installation includes the vocabulary. Replay never imports an SDK, reads credentials or sends a request.

```sh
uv run --locked --no-dev python -m pilot.replay
```

```text
Offline replay · jev-1.16.0 · clues retained at the original caps
Case             Cap       jev   recency   overlap      tied  reversed   Jev selection
correction       228       1/1       0/1       1/1       0/1       0/1   changed
early            223       1/1       0/1       1/1       0/1       0/1   changed
middle           223       1/1       0/1       1/1       0/1       0/1   changed
late             223       1/1       1/1       1/1       1/1       0/1   same as recency
switch-hatch     224       1/1       0/1       1/1       0/1       0/1   changed
switch-radio     224       1/1       0/1       1/1       0/1       0/1   changed
parallel         292       2/2       0/2       2/2       0/2       0/2   changed
protected        244       2/2       2/2       2/2       2/2       2/2   no scoring
injection        229       1/1       1/1       0/1       1/1       1/1   same as recency
log-center       442       1/1       0/1       1/1       0/1       0/1   changed
log-gap          442       0/1       0/1       0/1       0/1       0/1   changed
fits             300       1/1       1/1       1/1       1/1       1/1   no scoring

Policy       All clues   Scored   Clues   Jev W/L/T   Pairwise   Tokens
jev              11/12     9/10   13/14           -     100.0%    3,056
recency           4/12     2/10    5/14       7/0/5      30.2%    2,902
overlap          10/12     8/10   12/14      1/0/11      93.7%    3,066
tied              4/12     2/10    5/14       7/0/5      50.0%    2,902
reversed          3/12     1/10    4/14       8/0/4       6.3%    2,903

Matched 12/12 · pairwise on 9 visible-clue cases
66 valid scores · 66 accounted replies · 0 fallback selections
25,222 input tokens · 1,254 output tokens · USD 0.000529662 at published rates
Fixture evidence only. Downstream task success remains unverified.
```

Each fixture cell gives retained clues over required clues. **All clues** counts cases with every required span present. **Scored** restricts that count to the ten cases where Jev actually scored candidates. **Jev W/L/T** compares all-clue success on each identical history and cap. **Tokens** sums the selected local inputs, including the response schema once per case.

**Pairwise** measures the raw ranking before packing. For each eligible case, compare the labeled group with each other eligible group. Count a higher score as one, a tie as half and a lower score as zero. Use original position for recency and the maximum sibling score for a parallel exchange. Average within each case and then across cases equally. The nine cases require visible labeled evidence and at least one competitor. The two no-scoring controls and the log with the hidden clue are excluded from this metric. A perfect result here is compatible with a missed clue in the full suite.

### What changed, and what failed?

- **Against recency**, Jev won seven cases, lost none and tied five. It changed eight selections. The eighth change was `log-gap`, where both strategies missed the clue. The seven wins were `correction`, `early`, `middle`, both objective switches, `parallel` and `log-center`.
- **Against word overlap**, the entire advantage came from `injection`. Jev rated the genuine phrase 2.96 and the misleading instruction 2.65 on a 0–3 scale. Recency also kept the correct phrase. One example cannot establish resistance to prompt injection.
- **Both logs survived, but one clue was lost.** Jev kept the call and result in both log fixtures. Moving the decisive error 80 lines earlier put the labeled text in bytes [1978, 1999), outside all three inspected ranges. All five policies missed it. A ranker cannot recover evidence omitted before scoring.
- **Two controls needed no calls.** In `fits` the entire history fit. In `protected` the pin and unresolved dependency left too little space for any optional record. Neither success can be attributed to Jev.
- **Equal caps allowed different actual sizes.** Jev packed 3,056 tokens versus 2,902 for recency, 154 more (5.3%). The uncompressed total was 9,115. These measurements give no basis for a cost-savings or downstream efficiency claim.

The cases are small and deliberately constructed. The position variants reuse the same evidence. Other cases share histories or differ by a single moved line. Treat these as diagnostic contrasts, with no assumption of twelve independent draws, generalization, or statistical superiority.

### Inspect a decision

After setup, these commands work offline from the repository root. `--case` shows the original task, scores, retained IDs and precise labeled offsets. `--json` returns every policy's ranges, input digest, coverage and totals.

```sh
.venv/bin/python -m pilot.replay --case injection
.venv/bin/python -m pilot.replay --case log-gap
.venv/bin/python -m pilot.replay --json
.venv/bin/python -m pilot.fixture_plan
```

### Frozen protocol and provenance

1. The [original fixtures](https://github.com/Vajraaaang/jev-context-compactor/blob/10959312b7a7878cc8324a1f32cf033b85dca378/src/jev_compactor/fixtures.py) and [four baselines](evidence/offline.json) predate the live run. [Commit 8472198](https://github.com/Vajraaaang/jev-context-compactor/commit/84721988b4a0646eb5753558a7af66e1b81e1ae8) fixed the [manifest](evidence/jev-freeze.json), including labels, tasks, caps, candidate hashes, order, rubric, model, endpoint, renderer checks and metrics. No fixture, cap, label or ranking rule was tuned after scoring.
2. [Commit 2a2005e](https://github.com/Vajraaaang/jev-context-compactor/commit/2a2005e45e1483ca14e3abcc9ff1a74025797701) contains the [fixture evaluator](pilot/fixture_run.py) and analysis used for the run. The [SDK integration](pilot/jev.py) sent each distinct request body once. Each included the current task and the permitted candidate as evidence with a fixed [Score](https://docs.typesafe.ai/primitives/score) question. Ground-truth labels and grader information stayed outside the scorer.
3. Ninety candidate positions reduced to 66 byte-distinct requests. The three position variants share nine scores, saving 18 repeated requests. The two log cases share six identical distractors. A different task or excerpt always has its own fingerprint. The 66 responses are observations from one pass. A replay repeats selection deterministically, without promising identical future provider outputs.
4. The [sanitized recording](evidence/jev-scores.json) contains the model, manifest hash, rate, interruption status and one digest, score and token-count pair per request. It excludes credentials, headers, raw responses, transaction IDs, account details and the financial ledger. The release checks file integrity and reproduces the reported metrics. The digests bind the published files to this run's recorded values. They provide no independent provider attestation.

| Artifact | SHA-256 |
| --- | --- |
| Frozen manifest | `f234b5cae97e2976a7e9f41bd85cfa1f8ceb46864b99ae832149018d28ba64dc` |
| Sanitized scores | `a6e5168b173081ff7bc088358a0b839d55d8835a5a217c5d78320813a303d8f9` |

### Usage and safety

All 66 requests yielded HTTP 200, validated scores and usage. There were zero retries, redirects, failed calls, fallbacks and unresolved reservations. The serial requests took 11.036 seconds in aggregate, with a median of 162 ms per attempt including local validation and accounting. No Codex inference, OpenAI Platform call or external judge participated.

At the [published Jev rate](https://docs.typesafe.ai/models) for the run date, 25,222 × $0.021 per million inputs plus 1,254 free output tokens gives **$0.000529662**. This is usage-priced spend. Provider statement rounding was not independently reconciled. The SDK request reservation used the higher standard rate, $0.002752512 per physical request. The resulting maximum across the entire allowlist was $0.181665792.

Only the separate trusted parent can opt into collection. It requires a matching freeze, explicit account attestations, a fresh verified price, sufficient existing credit after a one-cent floor, an exclusive private record and an in-process credential reader. It does not load secrets from the repository. The [wire guard](pilot/wire.py) checks the serialized input and destination, consumes one reservation and inhibits resends. The [ledger](pilot/reserve.py) persists the maximum before transport and settles once against verified usage. An interrupted run cannot silently start over. This recorded experiment is closed. The product CLI, worker, examples, CI and replay remain offline.

## Synthetic controls

After `uv sync --locked`, these commands need no network, accounts or containers.

```sh
.venv/bin/jev-compact demo
.venv/bin/jev-compact evaluate
.venv/bin/jev-compact evaluate --json | cmp evidence/offline.json -
.venv/bin/python -m pytest -q
.venv/bin/python -m pilot.study
```

The last command explains why the separate downstream LOCA pilot remains closed. The [48 records](evidence/offline.json) include case, policy, exact budget, input counts, source byte ranges, evidence hits and payload hashes. The [fixtures and labels](src/jev_compactor/fixtures.py) are fictional. The [synthetic scorers](src/jev_compactor/synthetic.py) see the active task and one candidate. They have no access to the labels.

```text
Offline fixtures · exact evidence retained at identical caps
Rankings are synthetic. Each cell counts retained / required clues.

Case              Cap    recency    overlap       tied   reversed
correction        228        0/1        1/1        0/1        0/1
early             223        0/1        1/1        0/1        0/1
middle            223        0/1        1/1        0/1        0/1
late              223        1/1        1/1        1/1        0/1
switch-hatch      224        0/1        1/1        0/1        0/1
switch-radio      224        0/1        1/1        0/1        0/1
parallel          292        0/2        2/2        0/2        0/2
protected         244        2/2        2/2        2/2        2/2
injection         229        1/1        0/1        1/1        1/1
log-center        442        0/1        1/1        0/1        0/1
log-gap           442        0/1        0/1        0/1        0/1
fits              300        1/1        1/1        1/1        1/1

All clues                   4/12      10/12       4/12       3/12
Changed vs recency          0/12       9/12       0/12       1/12

Synthetic scores only. Downstream task success: unverified.
```

A hit requires the entire labeled UTF-8 substring at its original source ID inside one retained range. “All clues” requires every label for that case. “Changed” compares ordered IDs and ranges with recency on the same history. Caps match within each row. Actual packed sizes can differ.

- **Deterministic correctness.** Tests verify source order, protected blocks, complete tool exchanges, exact whole-input counts, hashes, no cross-request state, and reconstruction of all excerpt bytes. The equal-score control reproduces recency exactly.
- **Sensitivity to ranking.** Word overlap scores the fraction of distinct task terms found in candidate content, scaled to 0–3. The tied control always returns 1.5. The adverse control subtracts overlap from 3. Word overlap loses the injection case to recency. Both rankings miss the off-center error. These controls test the selection mechanism independently of the recorded Jev run.
- **Downstream success.** No model answered a task. An included clue could be ignored, a stale observation could be believed, or an omitted clue could be recovered later.

### Counting and selection

The renderer writes one UTF-8 header containing trusted instructions, format, tool definitions and output contract, then history lines, then the active task once. The response schema is a second byte sequence. Sum ordinary tokens of the two decoded sequences separately, without normalization. Use `tiktoken==0.14.0`, `o200k_base` and the offline rank data installed by `puretiktoken==0.2.1`. The [loader](src/jev_compactor/tokens.py) verifies the vocabulary digest locally. The schema SHA-256 is `4c5b455133be0e4962eafd455ad2f681f0f41903a7dcc7b206d2c1d23cb406ee`.

Freeze one candidate per prose record or matching call/result pair. Protect whole groups first. For an optional exchange that cannot fit beside protected input, try equal beginning, centered and ending windows of 2,048 bytes each, halving through 8. Align inward to UTF-8 boundaries. Leave short siblings intact. Use the first fitting view, otherwise omit the group. Include labels and offsets in every fit check. A group ranked lower cannot shrink again to fill leftover space.

Rank groups by maximum candidate score, newer position, then stable ID. Admit whole groups greedily and restore chronological order. For a fully accounted recoverable failure, abandon the ranking for the entire selection. Log partial coverage and use newest first. Unsafe or uncertain accounting stops the attempt. Reselect from the original transcript for changed objectives.

### Why use matched recency?

A [Hermes comparison](https://github.com/NousResearch/hermes-agent/blob/main/evals/compaction/results/SCORECARD-2026-09-19-jev.md) found a tie with recency under a matched budget in its own setup. The [Pi extension](https://github.com/dpaluy/pi-jev-compact) prunes tool pairs. The distinction to test here is whether reranking both optional prose and tool evidence for the active task changes which decisive source ranges survive, with exactly the same excerpt and packing rules as recency.

## LOCA feasibility

**No live LOCA trials ran.** Independent implementation review is required before calibration. Two valid development triples and a separate freeze are required before any scored downstream study.

The pilot targets [LOCA-bench at 8b6fac4](https://github.com/hkust-nlp/LOCA-bench/tree/8b6fac49d9edd92922593e703b74ea255357c3ec) and the [32K environment configuration](https://github.com/hkust-nlp/LOCA-bench/blob/8b6fac49d9edd92922593e703b74ea255357c3ec/task-configs/final_32k_set_config.json). Environment size does not determine input length. This is an adapted pilot with no leaderboard submission.

The [eligibility record](evidence/eligibility.json) lists every class, reason, checked component digest and probe outcome. The same exclusions apply across all five seeds. Of 15 templates, six were excluded in advance, seven were quarantined, and one more failed the calendar check. This rules out 70 of 75 configurations. CanvasListTest passed the local CSV controls but never completed qualification. The minimum is two eligible templates.

**The calendar test stopped qualification.** The official [calendar check](https://github.com/hkust-nlp/LOCA-bench/blob/8b6fac49d9edd92922593e703b74ea255357c3ec/gem/envs/set_conf_cr_ddl_s2l/evaluation/main.py#L238-L273) found the intended reminder and ignored a conflicting one. For a fictional 19:00 deadline in UTC−12, 16:00 passed and 14:00 alone failed. Both [14:00, 16:00] and [16:00, 18:00] passed with identical titles. No grader was repaired.

The following observations come from development-only probes of unmodified grading functions with synthetic files and in-memory database stand-ins. They are component checks, separate from final task grades. Correct controls passed. Raw workspaces, grader code and submissions remain outside this repository.

- Prior exclusions cover FilterLowSellingProducts (answer exposure), ABTesting (aggregation and winner ambiguity), WoocommerceStockAlert (recipient substring), WoocommerceNewWelcome (name omission), AcademicWarning (wrong severity) and CanvasArrangeExam (partial duration).
- CourseAssistant accepted a reminder to an additional dropped or already-submitted student. ExcelMarketResearch accepted a missing year. MachineOperating accepted a missing normal-range column.
- PayableInvoiceChecker accepted an incorrect subject and an incorrect filename separately. ApplyPhDEmail's subject filter accepted a negated subject containing the target phrase. NhlB2bAnalysis accepted an alternative output name.
- UpdateMaterialInventory accepted a conflicting duplicate when the last quantity matched. The reverse order failed. CanvasListTest rejected a wrong duration, wrong name, duplicate row, nonfinite value, partial course code and missing file.

### Safety evidence and limits

An isolated synthetic round trip used Docker Desktop 29.10.1 on ARM64. Disposable processes handled the worker, mock service, submission and grade separately using a read-only Python image, unprivileged UID, no network, no host workspace or socket, a private scratch filesystem, dropped capabilities and CPU, memory, PID and time limits. Synthetic initial hashes matched. All three branches ran two fake decisions, three simulated operations and one grading step each. Only the ranked branch exercised fake scores. This check did not load a full LOCA environment, certify every upstream tool or prove safe real Codex execution.

A separate local probe of the signed Codex CLI 0.172.0 read-only sandbox denied writes but read a harmless marker outside its working directory. The [read policy](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/protocol/src/permissions.rs#L610-L628) and [built-in retry defaults](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/model-provider-info/src/lib.rs#L74-L82) prevent treating the [noninteractive flags](https://learn.chatgpt.com/docs/non-interactive-mode) as proof of isolation or a single underlying request. Zero internal retries could not be enforced on the approved route. No real review or downstream inference was invoked.

The optional `pilot/` code lives outside the installed package. It contains the fixture collector and offline replay alongside the separate unqualified LOCA adapter, bounded file snapshots, reservation checks and analysis helpers. The reusable safety checks are in [the tests](tests/). The one-time Docker and upstream component observations are reported separately. Default tests never download LOCA or run Docker.

## Conditions for a future pilot

The following LOCA design remains unexecuted. Qualification needs a sufficiently large reliable pool, verified account and routing controls, and a fresh independent read-only review of the exact implementation **before** calibration. The reviewer must observe the safety tests and explicitly clear calibration. Material changes invalidate clearance. Implementers cannot self-approve. Two valid development triples and a separate frozen manifest are required before any scored study.

**Isolation and actions.** Freeze a single generated initial state per instance under a fixed clock, timezone and virtual paths. Hash and independently restore visible observations, tool definitions, workspace and mock state. Require functioning tools and a nonempty reset. Isolate untrusted computation from the driver, model credentials, graders, source tree, sibling arms and all networks. Quiesce writers and transfer bounded snapshots of allowlisted regular files for mock operations in both directions and final grading. Refuse links, escapes, unstable or special files and extra destinations. Never run submissions in a grader.

The application owns history. Use a fresh ephemeral, schema-constrained decision process in an independently restricted environment. Accept one clean turn with either a plain final or a validated action batch. Parse JSON object arguments and reject unknown tools, duplicate keys, nonfinite numbers, extra events and malformed submissions. Dispatch once, in order, without retries. After all siblings, a successful declared completion claim invokes a single terminal environment step. A failed claim stays an observation. A plain final takes the distinct non-tool path. Honor termination and truncation and keep feedback out of inputs. See [upstream semantics](https://github.com/hkust-nlp/LOCA-bench/blob/8b6fac49d9edd92922593e703b74ea255357c3ec/gem/tools/tool_env_wrapper.py#L401-L498).

**Intervention.** A uses full history or records overflow. B uses [Jev Score](https://docs.typesafe.ai/primitives/score) only above the cap. C uses recency with the same trigger and protections. At every B trigger compute a zero-call C selection on that exact B history. Maintain independent trajectories, identical wrappers and settings, and a maximum of one active arm and decision process. Each arm allows 40 decisions, 80 tools, eight per batch, eight elapsed minutes including grading and cleanup, and at most 1,024 Jev attempts for B. Reject an over-limit batch before execution. A and C receive zero Jev access.

**Scoring and accounting.** The mock exercises `typesafe-sdk==0.7.6` and `httpx2==2.18.1` with a dummy credential, one fixed question and a locally allowlisted task/candidate. Fractional 0–3 relevance ranges from irrelevant through background and useful evidence to indispensable. Confidence describes concentration. The [model specification](https://docs.typesafe.ai/models) gives `jev-1.16.0` a default 32K per question and 64K per request. The simulation also caps the serialized one-question body at 30,000 bytes. Real billing, input limits and availability would need fresh verification.

The separate LOCA adapter exercises only an in-memory transport. Its [SDK](https://docs.typesafe.ai/sdk/python/api/clients/async) is configured with zero retries. Final request validation fixes the global endpoint, headers, model, body and timeout. Redirects, inherited proxies, overrides and extended context are excluded. Allow at most four concurrent sends, 60 seconds each. The parent must durably reserve 65,536 × 42 nanodollars ($0.002752512) before every send. Count settlements plus full unresolved liabilities against group and global limits across restarts. Preserve a $0.01 floor. Uncertain usage, interruption or refusal halts new work. The LOCA path consumed no credit.

**Development and freeze.** Use seed 42 and the lexically first and last distinct eligible classes in ABC then CBA order. Start at 16,000 local tokens. Only if the first B never activates and required material fits may the second use 12,000. Freeze the last demonstrated cap after two healthy triples and at least one fully scored selection there. Each development group is capped at $0.50. Unused development funds stay unallocated.

For scoring, reserve 24 minutes per triple. Use the lesser of $9 and verified remaining spendable funds. Estimate each group as 1.25 times the larger development charge plus four full reserves, rounded up to $0.001. Limit N by nine, eligible classes, time, funds and any stricter verified CLI capacity. Split available nanodollars equally with floor rounding. With zero groups, only time or verified CLI capacity can justify a separate 16-minute AB/BA pilot after healthy development. Never drop C for funding.

Use seed 123. Order by SHA-256 of UTF-8 `jev-pilot-v1|{class}|123`, take the first N and cycle ABC, BCA, CAB, ACB, CBA, BAC. Freeze IDs, exclusions, revision, versions, settings, limits, prices, state fingerprints, clock, paths, renderer, tokenizer, schema, scoring, grading and analysis before held-out calls. No substitutions, rerolls or tuning. A protocol defect invalidates affected results.

**Analysis.** Require an official terminal success and reward 1. Task timeouts, invalid submissions and overflow are nonpasses. Infrastructure, financial and safety interruptions are missing. Report assigned, started, completed, activated, fully scored, fallback and failed counts per task and arm, both success denominators, paired wins and losses, both-pass and both-fail counts, percentage-point differences and adverse missing-outcome bounds. Include fallbacks. Report score coverage, changes and divergences per task. Separate no trigger, fallback only, unchanged ranking and changed selection, flagging mixed fallbacks and divergence before intervention.

Report cumulative supplied tokens, bytes, hashes, calls, latency, wall time, settled spend and liabilities separately. Count CLI cumulative usage once per decision, with cache and reasoning subsets included only once. Missing or all-zero telemetry stays unknown. No inference about private model context, caching or billing follows from these counts.

The exploratory targets are ≥30% lower supplied input via `1 − sum(B)/sum(A)` on common determinate tasks, B−A success ≥−5 percentage points, B above C, no lost protections and no broken exchanges. Include failures, show jointly passing tasks separately and compare B against full input on the same trajectory. A shorter failed trajectory cannot establish efficiency. B versus C includes scoring latency. Avoid causal attribution and statistical superiority claims.

Prefer raw paired outcomes and leave-one-template-out checks. For secondary 95% intervals use 10,000 paired template resamples with seed 42 on success differences, paired token differences and aggregate B/A ratios. Omit undefined or degenerate intervals. With zero events in n independent trials, the illustrative one-sided 95% upper rate is `1 − 0.05^(1/n)`. No such inference is available with zero real trials.
