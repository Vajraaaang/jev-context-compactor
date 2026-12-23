# Jev Context Compactor

A tool-using agent can keep a log and lose the one line that explains a failure. This async Python library preserves the original history, lets **Jev alone** judge optional evidence, and checks exactly which source bytes reach the next decision. It keeps parallel tool exchanges together and refuses a handoff when required evidence is missing.

[Quickstart](#quickstart) · [Jev integration](#connecting-jev) · [CLI and JSONL](#cli-and-jsonl) · [Four workflows](examples/README.md) · [Architecture](ARCHITECTURE.md) · [Migration and security](ARCHITECTURE.md#security-and-migration)

[Scorecard](BENCHMARKS.md) · [Performance](research/JEV-RESULTS.md#planning-cost) · [Reproduce](#reproduce) · [Alternatives](research/FRONTIER.md) · [Public benchmarks](research/PUBLIC.md) · [Limits](#limits)

**Recorded Jev kept every clue in 11 of 12 internal cases. A later local query window matched that result.** They missed different cases. Recency kept all clues in 4 cases and simple word overlap in 10. The [recording](BENCHMARKS.md#replay-the-jev-run) used earlier views. There is no live result for the new page layout, no demonstrated downstream gain and no evidence of lower total cost.

<picture>
  <source media="(max-width: 700px)" srcset="evidence/history-mobile.svg">
  <img src="evidence/history.svg" width="100%" alt="The freezer code is in block 5 of 9. Under a 223-token cap, recency keeps block 9 and misses the code. Recorded Jev scores keep block 5.">
</picture>

## Quickstart

Development version `0.4.0.dev0` requires Python 3.11 or later. Use a full Git checkout with [uv](https://docs.astral.sh/uv/). Setup installs locked dependencies and the offline vocabulary. The demo builds requests locally and never sends them.

```sh
uv sync --locked
.venv/bin/jev-compact demo
```

```text
Offline Jev plan · 382 input tokens · cap 250
2 requests planned · 12 questions · 0 sent
No selection until verified Jev replies arrive.
```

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

## CLI and JSONL

```sh
printf '%s\n' '{"history":[{"id":"n1","text":"Port 8080"}],"task":"Which port?","input_budget":240}' |
  .venv/bin/jev-compact compact
```

`jev-compact worker` reads one independent JSON object per line. A successful reply includes the two payloads and a **private** audit. A `jev_required` error includes sensitive, unsent request bodies and local digests. The authorized host may repeat the same input with a `replies` object mapping each digest to its successful Jev response. The [wire and error contract](ARCHITECTURE.md#cli-and-worker) covers limits, validation and recovery.

## What changed when a clue was lost?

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

- One selected page can omit another necessary fact from the same exchange. Across [432 constructed checks](research/JEV-RESULTS.md#joint-evidence), every required span was individually visible, yet **210 combinations could not fit together**. Neither [two-page alternative](research/JEV-RESULTS.md#would-two-pages-help) met its feasibility and traffic targets. The check needs trusted requirements from the caller. It cannot discover missing obligations, authenticate retrieved text or decide which correction is true.
- At around 164k source tokens the measured [local planning median](research/JEV-RESULTS.md#planning-cost) fell from 19.86 to 3.26 ms on a prepared, repeated workload. First use still cost 20.69 ms after 15.87 ms preparation and separate tokenizer startup. The plan required 24 unsent requests. [Larger batches](research/JEV-RESULTS.md#when-larger-batches-cost-more) sometimes increased repeat traffic. **No provider latency or cache savings were measured.**
- This text protocol cannot reproduce native hidden state, images or arbitrary provider tool schemas. Local counts include the serialized stdin and output schema, excluding any provider wrappers. Hard planning limits are 256 questions, 64 requests and 24,000 bytes per body. See [failure behavior](ARCHITECTURE.md#concurrency-and-faults).

## Reproduce

After setup, run these checks without inference or credentials. [Provenance](research/provenance.py) validates the [original inventory](evidence/integrity.json) and the [Jev development inventory](evidence/jev-integrity.json). It replays historical records using the corresponding Git revisions. Use the [measurement guide](research/JEV-RESULTS.md) for fresh local timings.

```sh
.venv/bin/python -m pilot.replay
.venv/bin/python -m pilot.replay --case log-gap
.venv/bin/python -m research.controls.evaluation --json | cmp evidence/offline.json -
.venv/bin/python -m research.provenance
.venv/bin/python -m research.tables --check
.venv/bin/python -m research.plot --check
.venv/bin/python -m pytest -q
```

[Development](AGENTS.md) · [Economics and objections](research/ADOPTION.md) · [Unsent pilot proposal](research/JEV-PILOT.md) · [MIT](LICENSE) · [Tokenizer notice](NOTICE) · [Geist font license](research/fonts/OFL.txt)
