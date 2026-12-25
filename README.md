# Jev Context Compactor

**Can a smaller context help a model solve more tasks for less money?**

[Results](#results) · [Full-context comparison](#when-full-context-fits) · [Failure analysis](#what-the-reader-lost) · [Methods](#evaluation-design) · [Quickstart](#quickstart) · [Reproduce](#reproduce)

Jev Context Compactor turns an agent transcript into a smaller, verifiable input for the next decision. This study measured what the downstream model actually answered correctly and how much each correct answer cost.

> **Decision · Keep the verification layer. Do not enable paid selection by default.**
>
> On LongBench v2, Jev v0.5 answered **35 more questions** correctly than BM25, but each correct answer cost **50.28×** as much. Against the previous Jev implementation it gained only three answers. A separate experiment with a local Qwen reader showed a large reduction in time per correct answer on 15 questions. That sample is too small to establish preserved accuracy or cash savings.

## Results

### LongBench v2

For each of the 503 questions, every method used the same Jev 1.16.0 reader and four answer options. The complete input, including schema, had to fit 4,096 local tokens and a 22,500-byte request. A missing answer earned zero. Each row includes the selection and reading charges that method would incur on its own.

<!-- begin report-cost -->

| Method | Correct | Accuracy | Missing | Total USD | USD / correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Jev v0.5 | 281/503 | 55.86% | 12 | $2.708840 | $0.009639998 |
| Jev v0.4 | 278/503 | 55.27% | 13 | $2.646759 | $0.009520715 |
| Intact v0.6 | 272/503 | 54.08% | 13 | $2.705004 | $0.009944868 |
| BM25 | 246/503 | 48.91% | 0 | $0.047169 | $0.000191743 |
| Head + tail | 216/503 | 42.94% | 0 | $0.047429 | $0.000219581 |
| Strict suffix | 206/503 | 40.95% | 0 | $0.043124 | $0.000209342 |

<!-- end report-cost -->

**Where the gain came from.** Jev v0.5 won 82 questions against BM25 and lost 47. Both answered 199 correctly and both missed 175. The gain was **6.96 percentage points** with a Bonferroni-adjusted 95% interval of **+1.44 to +16.44** across six domains. Medium-length questions accounted for 30 of the 35 net wins. On the longest questions BM25 led 61–58. On repository understanding Jev led 28–27 out of 50.

**Why the gain was expensive.** Selection consumed 126.6 million billed input tokens. Reading the selected packets consumed another 2.39 million. At the measured rate, selection accounted for 98.1% of the v0.5 bill. Keeping selections, answers and token counts fixed, the reader would have to cost **$14.98 per million input tokens** for v0.5 to break even with BM25. The measured reader price was $0.021. Against v0.4, v0.5 used more selection and reader tokens per success, so no nonnegative reader price closed the gap.

<picture>
  <source media="(max-width: 700px)" srcset="evidence/v05-longbench-mobile.svg">
  <img src="evidence/v05-longbench.svg" width="100%" alt="LongBench v2 accuracy fell for every method when the cap fell from 4,096 to 2,048. Jev v0.5 led at 4,096 and v0.4 led at 2,048.">
</picture>

At 2,048 units, v0.5 fell to **248/503**, behind v0.4 at **260/503**. On the 89 code and dialogue questions, one bounded evidence lookup improved v0.5 from 37 to 39 correct. Going directly to 4,096 yielded 52. Every tested retrospective rule for expanding from 2K to 4K cost more per success than starting at 4K.

[Domain, length and difficulty tables](research/V05-LONGBENCH.md) · [Paired outcomes](evidence/v05-lb4096-analysis.json) · [Recovery analysis](evidence/v05-tiers.json) · [Price calculator for local use](research/v05/economics.html)

### When full context fits

No uncompressed LongBench question fit the Jev Choice wire limit. We therefore ran a separate comparison using **Qwen3.8-27B, 4-bit Apple MLX**. No original fit an 8K window. Fifteen fit 16K, including ten multi-document questions and no coding questions. All four methods used the same reader, prompt template and one-token answer allowance.

<!-- begin report-fit -->

| Input | Correct | Native input tokens | Selection USD | Metered s / correct |
| --- | ---: | ---: | ---: | ---: |
| Full context | 7/15 | 198,268 | $0.000000000 | 215.99 |
| BM25 | 6/15 | 59,514 | $0.000000000 | 83.79 |
| Jev v0.5 | 9/15 | 64,537 | $0.004999533 | 61.60 |
| Intact v0.6 | 9/15 | 61,690 | $0.004999533 | 58.51 |

<!-- end report-fit -->

Intact reduced metered time per correct answer by **72.91%** against full context. It won three answers and lost one. The adjusted item-level interval for accuracy ranged from **−20.00 to +46.67 points**. The data remain consistent with a material loss. The 32K cohort has no measured result.

Metered time includes the observed overhead of startup and failed loads, allocated across the four methods. The selection column prices a fresh deployment. The experiment itself reused verified scoring receipts and paid no separate Qwen fee. At the observed speed and accuracy, Intact would reach parity with full input at **$0.0127 per host-hour**, or with BM25 at **$0.0791 per host-hour**. These are hypothetical prices. No GPU rental or cloud savings were measured.

[Eligibility and reader settings](research/V05-QWEN.md) · [Four-way comparison and timing definitions](research/V06-RESULTS.md) · [Local measurements](evidence/v06-qwen-16k.json)

### When full context overflows

We generated **260 fresh NVIDIA RULER cases** across 13 variants and five lengths from 16K to 256K. Every original exceeded the 8K Qwen window. Each selector had 4,096 local units. The official metric awards partial credit for multi-target extraction. Full credit requires every requested target or an accepted QA answer.

<!-- begin report-ruler -->

| Selector | Mean official score | Full credit | Active seconds / full credit |
| --- | ---: | ---: | ---: |
| Jev v0.5 | 72.85% | 166/260 | 54.95 |
| Jev v0.4 | 69.74% | 162/260 | 50.46 |
| BM25 | 66.33% | 153/260 | 51.61 |

<!-- end report-ruler -->

The v0.5 lead over BM25 was sensitive to the unit of resampling. The adjusted interval was +1.81 to +18.38 points across four broad categories and −2.69 to +16.54 across 13 variants. **Every method missed all 20 variable-tracking chains.** Jev v0.5 kept 48 of the 100 individual assignments. It never preserved a complete chain.

[Results by task and length](research/V05-RULER.md) · [Generator and input hashes](evidence/v05-ruler-main-inputs.json) · [Memory and timing](evidence/v05-mlx-main.json)

## What the reader lost

On LongBench question 466, Jev ranked the decisive passage third. The packer kept its edges and discarded the clue in the middle. A correct ranking did not guarantee that the reader received the evidence.

<picture>
  <source media="(max-width: 700px)" srcset="evidence/v06-coverage-mobile.svg">
  <img src="evidence/v06-coverage.svg" width="100%" alt="Source-byte coverage for question 466. The original packet cuts through the clue. Finer scoring retains a second explanation, yet the reader still answers incorrectly.">
</picture>

The [separate v0.6 candidate](research/V06-CANDIDATE.md) keeps each scored unit intact or records why it was omitted. It verifies the selected bytes and recounts the final input, including tools and schema. This makes omissions auditable. It cannot prove that the surviving facts are sufficient.

- **Packing.** Intact recovered 11 of the 47 BM25-only successes but preserved only 62 of the 82 Jev-only successes. Smaller independently scored units got 268/503. Joint evaluation got 269. Every new variant missed question 466, including one that delivered a second explanation.
- **Checking and recovery.** A requirement check accepted 140 correct answers. One lookup raised that to 146. Combining joint selection, checks and recovery reached 149. On controlled inputs, the checker detected all 48 necessary-fact deletions and missed eight of 48 contradictions. The reader was highly confident on all eight.
- **Independent check.** On a blinded 130-case RULER subset, Intact earned 79 full credits against 78 for v0.5. Its fractional score fell from 71.05% to 70.08%. On the 104 cases whose reader decisions had not begun at preregistration, Intact trailed 61–62 in full credits.

[Failure audit](research/V05-LOSSES.md) · [Preregistration](research/V06-PLAN.md) · [Ablations](research/V06-RESULTS.md) · [Controlled perturbations](research/V06-CONTROLS.md) · [Blinded comparison](research/V06-RULER.md)

## Evaluation design

The unit of comparison is the same task given to the same reader. The host freezes task order and budgets, keeps labels outside selection, then scores the delivered packet. The original five-arm comparison used seeded arm order. Intact was evaluated separately after the LongBench outcomes were known. Its LongBench numbers are development evidence.

- **Decision rule.** Require either a gain of at least three percentage points with a positive adjusted lower bound and cost per success at most 1.25× the comparator, or at least 15% lower cost with an accuracy lower bound of −2 points or better. Also require a clear improvement over the prior implementation and no safety or integrity regression.
- **Uncertainty.** Use 10,000 paired bootstrap samples of whole domains or task families, with Bonferroni adjustment across the declared comparisons. Keep refusals and failures in the denominator. The detailed reports include item-level sensitivity and adverse missing-outcome bounds.
- **Accounting.** The [campaign record](evidence/v06-development-usage.json) reconciles **115,858 physical calls**, **515,060,226 billed inputs** and **$10.816264746** of Jev usage. All calls settled, including 26 rejected numerical answers. Shared requests count once in that bill. The standalone method costs above must never be added together. Local compute is measured separately.
- **Scope.** [Autonomous coding remains unverified](research/V05-AGENTS.md). Seven SWE-bench-Live runs produced no patch. One additional image exceeded the disk guard. The remaining two SWE tasks and five Terminal-Bench tasks were unrun. No autonomous completion rate or localization result is claimed.

[Public protocol](research/V05-PUBLIC.md) · [Offline comparison](research/V05-OFFLINE.md) · [Numerical audit](research/v06/audit.py) · [Evidence inventory](evidence/jev-integrity.json)

## What to use

| Situation | Recommendation |
| --- | --- |
| The complete input fits | Pass it through. The library bypasses scoring and preserves every original byte of evidence. |
| The host knows what must survive | Protect the required exchanges and verify exact ranges before the reader acts. Reject incomplete handoffs. |
| The original exceeds the window | Compare against a low-cost control on the real task mix. Paid selection needs to justify both its fee and its failure rate. |
| A task requires exhaustive records, approvals or test results | Verify coverage against trusted host records. A model’s confidence cannot establish completeness. |

The runtime uses **Jev alone for relevance**. BM25, recency and masking are research controls. The v0.5 redesign reduced simulated cache misses by 88.77% on rotating pins and eliminated measured unused budget on pressured logs. Those engineering improvements did not establish an economic win. The [first failed run](evidence/v05-ablation-initial.json) remains available.

[Architecture](ARCHITECTURE.md) · [Security](ARCHITECTURE.md#security-and-migration) · [Python](#python) · [Agent delivery](#agent-delivery) · [Jev transport](#connecting-jev) · [CLI](#cli-and-jsonl) · [Examples](examples/README.md) · [Limits](#limits)

## Quickstart

Development version `0.5.0.dev0` requires Python 3.11 or later. Use a full Git checkout with [uv](https://docs.astral.sh/uv/). Setup installs locked dependencies and the offline vocabulary. The demo builds requests locally and never sends them.

```sh
uv sync --locked
.venv/bin/jev-compact demo
```

```text
Offline Jev plan · 382 input tokens · cap 250
2 requests planned · 12 questions · 0 sent
No selection until verified Jev replies arrive.
```

<details>
<summary>Replay an earlier withdrawal decision</summary>

```sh
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.execution.inspect_case
```

The inspector rebuilds the same 810-token history, verifies recorded Jev replies, and checks a 368-token cap. Split selection kept an obsolete approval. The reader answered proceed with 0.99 confidence. Joint selection and explicit mandatory IDs each kept the withdrawal. No new request is sent. [Try another change](examples/README.md#replay-a-real-jev-response).

</details>

### Python

Use one `Transcript` per conversation. The example keeps a required test result with its call and checks the first six UTF-8 bytes of the result. An alternative tight cap requires Jev. Inspecting that plan needs no credentials.

```python
import asyncio
from jev_compactor import Block, Transcript, compact, plan


async def main():
    history = Transcript([Block("rule", "Review only. No writes.", pinned=True)])
    history.extend(
        [
            Block.call("ci", "test", '{"suite":"clock"}'),
            Block.result("log", "ci", "Offset applied twice."),
        ]
    )
    for i in range(24):
        history.append(Block(f"job{i}", f"Worker {i} finished."))

    task = "Explain the clock failure."
    prefix = history.snapshot(required_ids=["log"])
    out = await compact(prefix, task=task, input_budget=16_000)
    out.verify(prefix, task, required_ranges=[("log", 0, 6)])
    print(out.policy, out.before, out.after)
    tight = plan(prefix, task, 320)
    print(tight.minimum, "mandatory tokens,", len(tight.requests), "unsent requests")


asyncio.run(main())
```

```text
full 674 674
242 mandatory tokens, 4 unsent requests
```

A plain iterable of `Block` also works. Append completed parallel exchanges with one `extend`. Keep the source when objectives change. A snapshot fixes the prefix, and `required_ids` makes whole exchanges mandatory for just that decision. Use `pinned=True` or `unresolved=True` for durable protections on a block.

### Agent delivery

Use `provider="responses"`, `"chat"` or `"anthropic"` for a local text and function-tool projection. The same parameters must be supplied at verification. This example exercises the full-input bypass.

```python
from jev_compactor import Block, Transcript, plan

source = Transcript(
    [
        Block.call("c", "read", '{"path":"build.log"}'),
        Block.result("r", "c", "Syntax error in parser.py"),
    ]
)
tools = {"read": {"type": "object", "properties": {"path": {"type": "string"}}}}
snapshot = source.snapshot(required_ids=["r"])
options = dict(provider="responses", tools=tools, manifest=True)
decision = plan(snapshot, "Review the error", 2048, **options)
packet = decision.resolve()
decision.verify(packet)
packet.verify(snapshot, "Review the error", **options)
assert packet.policy == "full" and not packet.receipts
```

- With a complete host index, pin the required exchanges and set `mandatory_only=True`. A fitting full history still wins. A missing or over-budget obligation blocks transfer.
- The [host examples](examples/agent_window.py) include a native `Window`, a generation-tagged `EvidenceStore` and `CheckpointEpoch(high=16384, low=12288)`. A checkpoint keeps previously selected bytes between reductions. New mandatory records can force an earlier rebuild.
- `Selection.manifest` lists omitted or partial IDs without source text. Set `manifest=True` only with an authorized host implementation of `fetch_evidence(id, start, end)`. This includes and charges the visible handles and tool declaration. Bare JSONL keeps the list in the local result. The [review host](examples/review_host.py) revokes handles on the next decision.
- Use `ObligationLedger` to register the full write set and required suites. Callers must provide authentic executor events. A failed suite blocks completion on that generation. Every new edit requires all suites to run again.

## Connecting Jev

The library does no network I/O. Supply a conversation-scoped `JevSession` backed by a trusted host transport. The host is responsible for approving the task and all optional candidate text for disclosure, authenticating the endpoint, enforcing physical request and cost limits, and bounding response reads. The function below accepts the host's existing async HTTP operation. It accepts exact request bytes and returns the HTTP status and raw response bytes.

```python
import asyncio
from jev_compactor import JevReply, JevSession, compact


def conversation(post_jev):
    async def send(request):
        status, body = await post_jev(request.body)
        return JevReply(request.digest, body, status)

    return JevSession(send, concurrency=2, request_limit=64, timeout=10)


async def prepare(session, history, task, budget, required):
    prefix = history.snapshot()
    spans = tuple(required)
    deadline = asyncio.get_running_loop().time() + 20
    out = await compact(
        prefix,
        task=task,
        input_budget=budget,
        jev=session,
        required_ranges=spans,
        batch_size="joint",
        deadline=deadline,
    )
    out.verify(prefix, task, required_ranges=spans)
    if asyncio.get_running_loop().time() >= deadline:
        raise TimeoutError("Handoff expired")
    return out
```

Bind the host operation to a single authorized [System One](https://docs.typesafe.ai/api/system-one) POST with no hidden retries. The pinned model is `jev-1.16.0`. Create the session once, share it only within that conversation and event loop, and call `session.close()` when done. Check the live tenant, source, task, permission and request revision atomically before accepting a result. Forward only `out.stdin` and `out.schema`. The audit and receipts stay local. See the [concurrent support example](examples/support.py) and [Codex input preview](examples/codex_stdin.py).

- **No judgment needed.** Full input fits, only mandatory content can fit, or all admissible complete groups fit. The result identifies the case with `full`, `mandatory` or `admissible`.
- **Judgment needed.** Jev scores each eligible exchange or page. No configured session raises `JevRequired`. An invalid or incomplete answer stops selection. There is no alternate ranker.
- **Known obligations.** Supply `required_ranges=[("log", start, end)]` for a veto, with an exclusive end byte. This checks feasibility before scoring and the actual result afterward. It never changes Jev's ranking. Use a mandatory ID when the whole record must survive.

### Choosing a batch

The example uses `batch_size="joint"` for a decision where an update may supersede a previous report. Every admissible view must fit one request, up to **16 views and 24,000 serialized bytes**. A larger decision raises `JevLimitError` before any send. It never silently splits. One changed item can force the whole batch to be judged again.

The default `batch_size=8` uses stable source positions and fixed wire boundaries. The cache key covers the task, ordered request bytes and complete parent identities. Local pins, caps and instructions stay bound to the decision. Changing an input can still change its tile. Sessions retain 1,024 validated receipts by default, with a maximum of 4,096. A consumed body without a matching retained receipt is refused. Values 1–8 are supported. Scores from separate calls need not be comparable. Identical cached inputs can still describe obsolete facts. In the [correction study](research/MEASURED.md#v27-and-v28), joint kept 43 additional updates at 2.37× the incremental scoring cost. If your host knows the required source IDs, protect them directly. Mandatory IDs and required byte ranges serve different purposes.

### Large sources

The default plan admits at most 64 requests and the session allows 64 physical sends. All four optional roles can be segmented. Jev sees UTF-8 source intervals once, with up to 16,384 source bytes per nominal tile in wide windows. The reader can receive several disjoint ranges of an exchange. Incomplete call arguments are delivered as inert historical data in native formats. Use `max_requests` for an explicitly approved per-decision limit and `JevSession(request_limit=...)` for the session lifetime. Both limits apply. The [offline large-history example](examples/large_history.py) demonstrates the refusal, source verification and exact reuse with 192 archived replies.

```sh
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.large_history
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.orchestration
```

One [1,341,724-token stream](research/INDEPENDENT.md#one-million-source-tokens) reached 21,181 tokens with both final facts. Six local controls produced identical bytes and Jev missed an earlier objective. The last append took 9.22 s with deliberate pacing. An exact repeat took 31.6 ms. The default still refuses 257 views. To opt into wider planning, pass both `max_requests=257` and `max_plan_bytes=8388608` and provision the session separately. The [257-exchange live trace](research/AGENT-STUDIES.md#large-histories) changed objectives at 1.33 million source tokens. Its cold switch took 41.58 seconds under deliberate pacing. BM25 also kept both required observations. The final exhausted return was refused before any send.

## CLI and JSONL

```sh
printf '%s\n' '{"history":[{"id":"n1","text":"Port 8080"}],"task":"Which port?","input_budget":240}' |
  .venv/bin/jev-compact compact
```

The JSON interfaces also accept `provider`, `manifest` and `mandatory_only`. Use `"batch_size":"joint"` in either JSON interface for one shared judgment. The default is 8. The ordinary `max_requests` ceiling is 256. An explicit `max_plan_bytes` cap of 1–8,388,608 allows up to 512 requests with the same grouping rules. `jev-compact worker` reads one independent JSON object per line. A successful reply includes the two payloads and a **private** audit. A `jev_required` error includes sensitive, unsent request bodies and local digests. The authorized host may repeat the same input with a `replies` object mapping each digest to its successful Jev response. The [wire and error contract](ARCHITECTURE.md#cli-and-worker) covers limits, validation and recovery.

## Limits

- [Exact enumeration](research/MEASURED.md#what-is-the-smallest-sufficient-packet) found the smallest packets containing the labeled evidence. Jev reached that minimum in all 128 workflow cases, yet the reader abstained twice. In the parallel logs every sufficient packet also exposed adverse material by construction. [Shifting the sibling window](research/MEASURED.md#why-shifting-parallel-windows-failed) lost useful dependencies.
- Jev kept **37/48** literal targets versus **47/48** for research-only trigrams. On symptom descriptions it kept **43/48** versus **0/48**. [All 16 Jev misses](research/MEASURED.md#v18-logs-and-changing-objectives) kept the correct exchange and chose the wrong page.
- Source verification establishes byte identity. Check live permissions, revision, trust and completeness before any action. An incomplete authorization can still look persuasive. Neither a high confidence nor an unexpired session establishes authority.
- An excerpt can still omit a necessary fact. In the historical single-page implementation, across [432 constructed checks](research/JEV-RESULTS.md#joint-evidence), every required span was individually visible, yet **210 combinations could not fit together**. Neither [two-page alternative](research/JEV-RESULTS.md#would-two-pages-help) met its feasibility and traffic targets. The check needs trusted requirements from the caller. It cannot discover missing obligations, authenticate retrieved text or decide which correction is true.
- At around 164k source tokens the measured [local planning median](research/JEV-RESULTS.md#planning-cost) fell from 19.86 to 3.26 ms on a prepared, repeated workload. First use still cost 20.69 ms after 15.87 ms preparation and separate tokenizer startup. The plan required 24 unsent requests. [Larger batches](research/JEV-RESULTS.md#when-larger-batches-cost-more) sometimes increased repeat traffic. The later [live measurements](research/MEASURED.md#latency-and-throughput) separate compaction, request and local replay costs. Reader cache savings remain unverified.
- Native projection covers explicit text and function calls. Hidden state, images, SDK-added content, server templates and exact provider billing remain outside the contract. The local count includes the serialized input with tool declarations plus the separate response schema. The default view ceiling is 256. The expanded mode requires explicit byte and request limits. Every body stays below or at 24,000 bytes. See [failure behavior](ARCHITECTURE.md#concurrency-and-faults).

## Reproduce

Use the complete Git history and the locked environment from [Quickstart](#quickstart). The commands below reconstruct the reported statistics from sanitized numeric records, validate the tables and run the offline tests. They require no credentials. Raw upstream corpora, live responses, private ledgers and model weights are excluded. Replaying the analysis does not regenerate model decisions.

```sh
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.v06.audit
.venv/bin/python -m research.tables --check
.venv/bin/python -m research.plot --check
.venv/bin/python -m pytest -q
```

<details>
<summary>Verify historical records and local examples</summary>

[Provenance](research/provenance.py) validates the [original inventory](evidence/integrity.json) and the [Jev development inventory](evidence/jev-integrity.json). It replays historical records using the corresponding Git revisions. Use the [measurement guide](research/INDEPENDENT.md#reproduction) for fresh local timings. The [historical accounting](research/AGENT-STUDIES.md#physical-usage) includes the earlier unresolved V8 liability.

```sh
.venv/bin/python -m pilot.replay
.venv/bin/python -m pilot.replay --case log-gap
.venv/bin/python -m research.controls.evaluation --json | cmp evidence/offline.json -
.venv/bin/python -m research.provenance
.venv/bin/python -m research.execution.audit --cumulative | cmp evidence/independent-usage.json -
.venv/bin/python -m research.qualification.audit
.venv/bin/python -m research.qualification.recount
.venv/bin/python -m research.execution.reconcile | cmp evidence/agent-usage.json -
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.handoffs | cmp evidence/jev-v62-handoffs.json -
```

</details>

[Development](AGENTS.md) · [Economics and objections](research/ADOPTION.md) · [V8 stop report](research/V8-OUTCOME.md) · [MIT](LICENSE) · [Tokenizer notice](NOTICE) · [Geist font license](research/fonts/OFL.txt)

<details>
<summary>Historical case studies and offline patch replay</summary>

## Test a real patch

```sh
uv sync --locked
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.coding
```

The [offline coding workflow](examples/coding.py) rebuilds four disposable projects, inspects files in parallel, applies a failing change and replays real Jev choices among four two-file fixes or abstention. Each branch gets a clean workspace and 197 tests. **Jev and BM25 both selected four passing repairs. Jev cost 39.95× as much per pass.** All four final Jev verification packets omitted the smoke result. The host vetoed them and separately demonstrated a safe handoff using known IDs. No generated patch, API key or live request is needed.

<picture>
  <source media="(max-width: 700px)" srcset="evidence/catalog-mobile.svg">
  <img src="evidence/catalog.svg" width="100%" alt="The Cedar run loses and recovers the identity rule, then misses the smoke test at verification.">
</picture>

**Where Jev helped.** When ownership changed, a [research-only grouping method](research/AGENT-STUDIES.md#reassigning-an-issue) supported 31 of 32 decisions versus 12 for a TF-IDF lookup with the same trusted graph. Grouping cost 3.95% less per correct decision but spent more in total. Full history cost less per correct decision. This was a synthetic classification experiment. No independent benchmark or general savings claim has cleared review.

## What changed when a clue was lost?

A verified record may have been superseded. In an earlier study, split batches led to eight false permissions. [Joint scoring](research/MEASURED.md#two-record-release-decisions) eliminated those eight and tied a cheaper lookup. [See the host gate](examples/review_host.py) for duplicate, stale and revoked delivery checks.

The [original recording](BENCHMARKS.md#replay-the-jev-run) kept every clue in **11 of 12** internal cases. Recency kept 4. A later query-window control tied Jev while missing a different case.

<picture>
  <source media="(max-width: 700px)" srcset="evidence/history-mobile.svg">
  <img src="evidence/history.svg" width="100%" alt="The freezer code is in block 5 of 9. Under a 223-token cap, recency keeps block 9 and misses the code. Recorded Jev scores keep block 5.">
</picture>

<picture>
  <source media="(max-width: 700px)" srcset="evidence/log-gap-mobile.svg">
  <img src="evidence/log-gap.svg" width="100%" alt="On the 7,760-byte log, all original policies missed the error beginning at byte 1,978. An exploratory local query window recovered it at the same cap.">
</picture>

The original scorer never saw the decisive line. Searching locally before excerpting fixed this example, but word matching still preferred a misleading instruction in another case. The new method was developed after seeing the miss. This comparison cannot establish a general ranking advantage.

<details>
<summary>Original frozen comparison · 12 cases, 10 requiring scores</summary>

<!-- begin recorded -->

| Policy | All clues kept | Among 10 scored cases | Packed tokens |
| --- | ---: | ---: | ---: |
| Jev 1.16.0 (recorded) | 11/12 | 9/10 | 3,056 |
| Recency | 4/12 | 2/10 | 2,902 |
| Word overlap | 10/12 | 8/10 | 3,066 |
| All scores tied | 4/12 | 2/10 | 2,902 |
| Reversed overlap | 3/12 | 1/10 | 2,903 |

<!-- end recorded -->

Jev used **5.3% more packed tokens** than recency under the same caps. There were 66 distinct requests, no retries or fallbacks and **$0.000529662** of usage at published rates. See [frozen inputs](evidence/jev-freeze.json), [recorded scores](evidence/jev-scores.json) and [baseline records](evidence/offline.json).

</details>

</details>
