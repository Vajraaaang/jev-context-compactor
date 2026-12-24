# Jev Context Compactor

Select evidence for the next agent decision under an exact local input budget. Jev alone scores relevance. The host keeps the original transcript. The library preserves complete tool relationships, verifies retained UTF-8 ranges and refuses incomplete handoffs when the host supplies the required evidence. A fitting input needs no scoring.

[Quickstart](#quickstart) · [Coding agent](#test-a-real-patch) · [Python](#python) · [Jev transport](#connecting-jev) · [CLI and JSONL](#cli-and-jsonl) · [Architecture](ARCHITECTURE.md) · [Security](ARCHITECTURE.md#security-and-migration) · [Limits](#limits)

[Results](research/AGENT-STUDIES.md) · [SDK boundaries](research/INTEGRATIONS.md) · [Other examples](examples/README.md) · [Scorecard](BENCHMARKS.md) · [Public qualifications](research/QUALIFICATION.md) · [Reproduce](#reproduce)

**Architecture decision.** [Keep the current engine](research/DECISION.md). A clean rewrite reduced small-decision p95 by 14.1% but took 14.0% longer across the cold workload. The [host example](examples/validation.py) kept every required edit and test in 16 scripted audits with zero scoring requests. A research-only layout cut planned calls by 38.6% across eight offline timelines. Its local token advantage depended on returning to an earlier objective. No live quality or billing result exists for the new layout.

[Explore the offline review](research/DECISION.md#reproduce-the-review) · [Tool loop and independent grader](research/CONTINUATION.md) · [Break-even assumptions](research/ADOPTION.md#after-the-offline-comparison)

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

## Quickstart

Development version `0.4.0.dev3` requires Python 3.11 or later. Use a full Git checkout with [uv](https://docs.astral.sh/uv/). Setup installs locked dependencies and the offline vocabulary. The demo builds requests locally and never sends them.

```sh
uv sync --locked
.venv/bin/jev-compact demo
```

```text
Offline Jev plan · 382 input tokens · cap 250
2 requests planned · 12 questions · 0 sent
No selection until verified Jev replies arrive.
```

### Replay the withdrawal

```sh
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.execution.inspect_case
```

The inspector rebuilds the same 810-token history, verifies recorded Jev replies, and checks a 368-token cap. Split selection kept an obsolete approval. The reader answered proceed with 0.99 confidence. Joint selection and explicit mandatory IDs each kept the withdrawal. No new request is sent. [Try another change](examples/README.md#replay-a-real-jev-response).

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
242 mandatory tokens, 3 unsent requests
```

A plain iterable of `Block` also works. Append completed parallel exchanges with one `extend`. Keep the source when objectives change. A snapshot fixes the prefix, and `required_ids` makes whole exchanges mandatory for just that decision. Use `pinned=True` or `unresolved=True` for durable protections on a block.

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

The default `batch_size=8` groups consecutive views and allows exact reuse of unchanged batches. Values 1–8 are supported. Scores from separate calls need not be comparable. Identical cached inputs can still describe obsolete facts. In the [correction study](research/MEASURED.md#v27-and-v28), joint kept 43 additional updates at 2.37× the incremental scoring cost. If your host knows the required source IDs, protect them directly. Mandatory IDs and required byte ranges serve different purposes.

### Large sources

The default decision and session each allow 64 physical requests. Use `max_requests` for an explicitly approved per-decision limit and `JevSession(request_limit=...)` for the session lifetime. Both limits apply. The [offline large-history example](examples/large_history.py) demonstrates the refusal, source verification and exact reuse with 192 archived replies.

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

Use `"batch_size":"joint"` in either JSON interface for one shared judgment. The default is 8. The ordinary `max_requests` ceiling is 256. An explicit `max_plan_bytes` cap of 1–8,388,608 allows up to 512 requests with the same grouping rules. `jev-compact worker` reads one independent JSON object per line. A successful reply includes the two payloads and a **private** audit. A `jev_required` error includes sensitive, unsent request bodies and local digests. The authorized host may repeat the same input with a `replies` object mapping each digest to its successful Jev response. The [wire and error contract](ARCHITECTURE.md#cli-and-worker) covers limits, validation and recovery.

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

## Limits

- [Exact enumeration](research/MEASURED.md#what-is-the-smallest-sufficient-packet) found the smallest packets containing the labeled evidence. Jev reached that minimum in all 128 workflow cases, yet the reader abstained twice. In the parallel logs every sufficient packet also exposed adverse material by construction. [Shifting the sibling window](research/MEASURED.md#why-shifting-parallel-windows-failed) lost useful dependencies.
- Jev kept **37/48** literal targets versus **47/48** for research-only trigrams. On symptom descriptions it kept **43/48** versus **0/48**. [All 16 Jev misses](research/MEASURED.md#v18-logs-and-changing-objectives) kept the correct exchange and chose the wrong page.
- Source verification establishes byte identity. Check live permissions, revision, trust and completeness before any action. An incomplete authorization can still look persuasive. Neither a high confidence nor an unexpired session establishes authority.
- One selected page can omit another necessary fact from the same exchange. Across [432 constructed checks](research/JEV-RESULTS.md#joint-evidence), every required span was individually visible, yet **210 combinations could not fit together**. Neither [two-page alternative](research/JEV-RESULTS.md#would-two-pages-help) met its feasibility and traffic targets. The check needs trusted requirements from the caller. It cannot discover missing obligations, authenticate retrieved text or decide which correction is true.
- At around 164k source tokens the measured [local planning median](research/JEV-RESULTS.md#planning-cost) fell from 19.86 to 3.26 ms on a prepared, repeated workload. First use still cost 20.69 ms after 15.87 ms preparation and separate tokenizer startup. The plan required 24 unsent requests. [Larger batches](research/JEV-RESULTS.md#when-larger-batches-cost-more) sometimes increased repeat traffic. The later [live measurements](research/MEASURED.md#latency-and-throughput) separate compaction, request and local replay costs. Reader cache savings remain unverified.
- This text protocol cannot reproduce native hidden state, images or arbitrary provider tool schemas. Local counts include the serialized stdin and output schema, excluding any provider wrappers. The default view ceiling is 256. The expanded mode requires explicit byte and request limits. Every body stays below or at 24,000 bytes. See [failure behavior](ARCHITECTURE.md#concurrency-and-faults).

## Reproduce

After setup, run these checks without inference or credentials. [Provenance](research/provenance.py) validates the [original inventory](evidence/integrity.json) and the [Jev development inventory](evidence/jev-integrity.json). It replays historical records using the corresponding Git revisions. Use the [measurement guide](research/INDEPENDENT.md#reproduction) for fresh local timings. The [current cumulative accounting](research/AGENT-STUDIES.md#physical-usage) includes the earlier unresolved V8 liability.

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
.venv/bin/python -m research.tables --check
.venv/bin/python -m research.plot --check
.venv/bin/python -m pytest -q
```

[Development](AGENTS.md) · [Economics and objections](research/ADOPTION.md) · [V8 stop report](research/V8-OUTCOME.md) · [MIT](LICENSE) · [Tokenizer notice](NOTICE) · [Geist font license](research/fonts/OFL.txt)
