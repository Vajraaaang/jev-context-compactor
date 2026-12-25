"""Supplementary mechanical diagnostics for the frozen protocol. No provider transport."""

import asyncio
import json
import resource
import sys
import time
from pathlib import Path

import jev_compactor as jc
from jev_compactor import Block, JevLimitError, JevSession, Transcript, count_tokens, plan
from jev_compactor.protocol import dumps
from research.correction.exercises import artificial
from research.v05.cases import CAPS, CASES, PRIMARY, SIZES, log, logs, rotation
from research.v05.paired import WIDE, common, digest, timeline

JOBS = (
    ("v04", "projection"),
    ("v05", "projection"),
    ("v05", "turn"),
    ("v05", "epoch"),
    ("v04", "capacity"),
    ("v04", "wide"),
    ("v05", "wide"),
)


def check(value, error="invalid mechanism trace"):
    if not value:
        raise ValueError(error)


def verify_items(provider, items, history, packet):
    """Independently match output rows to actual UTF-8 result bytes and call IDs."""
    a, b, y, x = history[1:]
    if provider == "responses":
        check([item["call_id"] for item in items[:-1]] == [a.id, b.id, b.id, a.id])
        check([item["arguments"] for item in items[:2]] == [a.text, b.text])
        values = [item["output"] for item in items[2:4]]
    elif provider == "chat":
        calls = items[0]["tool_calls"]
        check([c["id"] for c in calls] == [a.id, b.id])
        check([c["function"]["arguments"] for c in calls] == [a.text, b.text])
        check([i["tool_call_id"] for i in items[1:3]] == [b.id, a.id])
        values = [i["content"] for i in items[1:3]]
    else:
        calls = items[0]["content"]
        check([c["id"] for c in calls] == [a.id, b.id])
        check([dumps(c["input"]) for c in calls] == [a.text, b.text])
        results = items[1]["content"]
        check([o["tool_use_id"] for o in results] == [b.id, a.id])
        values = [o["content"] for o in results]
    check(values[0] == y.text and items[-1]["content"] == PRIMARY)
    row = packet.audit[-1]
    if not row.gaps:
        check(values[1] == x.text)
        return
    wrapper = json.loads(values[1])["evidence_excerpt"]
    check(
        (wrapper["id"], wrapper["call_id"], wrapper["source_bytes"])
        == (x.id, a.id, len(x.text.encode()))
    )
    raw = x.text.encode()
    check(
        wrapper["excerpts"]
        == [{"start": s, "end": e, "text": raw[s:e].decode()} for s, e in row.retained]
    )


def projections(version):
    from examples.agent_window import Window

    schema = {
        "type": "object",
        "$defs": {"path": {"type": "string"}},
        "properties": {"path": {"anyOf": [{"$ref": "#/$defs/path"}, {"type": "null"}]}},
        "additionalProperties": False,
    }
    for size in SIZES:
        blocks = (
            Block("policy", "No writes", unresolved=True),
            Block.call("a", "read", '{"path":"a"}'),
            Block.call("b", "read", '{"path":"b"}'),
            Block.result("y", "b", "unrelated"),
            Block.result("x", "a", log(size, size)),
        )
        for cap in CAPS:
            for provider in (
                ("responses",) if version == "v04" else ("responses", "chat", "anthropic")
            ):
                opts = {} if version == "v04" else dict(provider=provider, tools={"read": schema})
                win = Window(blocks, PRIMARY, cap, **opts)
                start = time.perf_counter_ns()
                cpu = time.process_time_ns()
                row = dict(size=size, cap=cap, provider=provider)
                try:
                    p = plan(
                        blocks,
                        PRIMARY,
                        cap,
                        **opts,
                        **({} if version == "v04" else {"manifest": True}),
                    )
                    out = p.resolve(artificial(q) for q in p.requests)
                    p.verify(out)
                    row.update(
                        before=out.before, after=out.after, spans=len(out.audit[-1].retained)
                    )
                    items = win.project(out)
                except (JevLimitError, jc.EvidenceError) as exc:
                    if version != "v04":
                        raise
                    row["refusal"] = str(exc)
                else:
                    if version == "v05":
                        wire = json.loads(out.stdin)
                        check(
                            wire["tools"]
                            and items == wire["input" if provider == "responses" else "messages"]
                        )
                        check(
                            out.after
                            == count_tokens(out.stdin.decode()) + count_tokens(out.schema.decode())
                            <= cap
                        )
                    body = items[2:] if provider == "chat" else items[1:]
                    verify_items(provider, body, blocks, out)
                    row.update(exported=True, native_budget_verified=version == "v05")
                row.update(
                    wall_ns=time.perf_counter_ns() - start, cpu_ns=time.process_time_ns() - cpu
                )
                yield row


def fetch(store, out):
    """Read a bounded fixed prefix of every wholly omitted record, using visible handles only."""
    listed = [row for line in out.stdin.splitlines() for row in json.loads(line).get("omitted", [])]
    check(listed == [o.row() for o in out.manifest])
    original = {b.id: b for b in store.history}
    absent = set(out.omitted_ids)
    seen = set()
    for key, role, tool, size, label, generation in listed:
        block = original[key]
        check(tool == (original[block.call_id].name if block.call_id else block.name))
        check(
            role == block.role
            and size == len(block.text.encode())
            and label is None
            and generation == 1
        )
        if key in absent:
            check(key not in seen)
            seen.add(key)
            # Generated beginnings are ASCII. No knowledge of probe positions is used.
            check(store.fetch_evidence(key, 0, min(size, 4)).encode() == block.text.encode()[:4])
    check(seen == absent)
    return len(seen)


async def checkpoints(job, label, frames, cap):
    from examples.agent_window import CheckpointEpoch, EvidenceStore

    sent = []

    async def dummy(q):
        sent.append(q.body)
        return artificial(q)

    session = JevSession(dummy, cache_size=4096, request_limit=50000)
    epoch = CheckpointEpoch(high=cap, low=cap * 3 // 4)
    store = EvidenceStore()
    h = Transcript()
    rows = []
    prior = None
    for index, frame in enumerate(frames):
        added = frame.blocks[len(h) :]
        store.append(added, generation=1)
        h.extend(added)
        source = h.snapshot(required_ids=frame.pins)
        resources = store.resources
        old = session.usage
        start = time.perf_counter_ns()
        cpu = time.process_time_ns()
        before = epoch.checkpoints
        if job == "epoch":
            out = await epoch.select(source, frame.task, session, resources=resources)
            reset = epoch.checkpoints > before
        else:
            out = await jc.compact(
                source, frame.task, cap, jev=session, resources=resources, manifest=True, **WIDE
            )
            out.verify(source, frame.task, manifest=True, resources=resources)
            reset = bool(out.receipts)
        cpu = time.process_time_ns() - cpu
        wall = time.perf_counter_ns() - start
        check(out.after <= cap and all(k in out.ids for k in frame.pins))
        body = out.stdin.rsplit(b'{"task":', 1)[0]
        previous = len(prior) if prior else 0
        shared = common(prior, body) if prior else 0
        if prior and job == "epoch" and not reset:
            check(previous == shared, "checkpoint prefix drift")
        if job == "epoch" and reset:
            check(out.after <= epoch.low)
        prior = body
        recovered = fetch(store, out)
        rows.append(
            dict(
                timeline=label,
                cap=cap,
                turn=index,
                reset=reset,
                before=out.before,
                after=out.after,
                trigger=out.before > cap,
                prefix_bytes=shared,
                previous=previous,
                recovered=recovered,
                omitted=len(out.omitted_ids),
                cpu_ns=cpu,
                wall_ns=wall,
                source=out.source_sha256,
                hits=session.usage.cache_hits - old.cache_hits,
                misses=session.usage.requests - old.requests,
            )
        )
    check(len(sent) == len(set(sent)) == session.usage.requests and not session.usage.unsettled)
    session.close()
    return rows


def capacity():
    """Old planner with sufficient slots, then scope-only reuse. No reply creation."""
    for family, source in CASES.items():
        if family == "logs":
            continue
        for label, frames in source():
            for cap in CAPS:
                scopes, bodies = set(), set()
                h = Transcript()
                for index, frame in enumerate(frames):
                    h.extend(frame.blocks[len(h) :])
                    src = h.snapshot(required_ids=frame.pins)
                    try:
                        p = plan(src, frame.task, cap, **WIDE)
                    except JevLimitError as exc:
                        yield dict(
                            family=family, timeline=label, cap=cap, turn=index, refusal=str(exc)
                        )
                        continue
                    a, b = len(scopes), len(bodies)
                    at = 0
                    for q in p.requests:
                        groups = p._options[at : at + q.count]
                        parents = b"".join(p._ctx.groups[g.index].parent_digest for g in groups)
                        scopes.add(q.digest)
                        bodies.add(digest(parents + q.body))
                        at += q.count
                    check(len(scopes) <= 4096 and len(bodies) <= 4096)
                    yield dict(
                        family=family,
                        timeline=label,
                        cap=cap,
                        turn=index,
                        decision_misses=len(scopes) - a,
                        transport_misses=len(bodies) - b,
                    )


def worker(version, job):
    check((version, job) in JOBS)
    count_tokens("warm tokenizer")
    if job == "projection":
        rows = list(projections(version))
    elif job == "wide":
        rows = [
            row
            for label, frames in logs()
            for row in asyncio.run(timeline(version, "logs", label, frames, 65536))
        ]
    elif job == "capacity":
        rows = list(capacity())
    else:
        rows = [
            row
            for label, frames in rotation()
            for cap in CAPS
            for row in asyncio.run(checkpoints(job, label, frames, cap))
        ]
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    root = Path(jc.__file__).parent
    return dict(
        version=version,
        job=job,
        rows=rows,
        peak_bytes=rss if sys.platform == "darwin" else rss * 1024,
        runtime={p.name: digest(p.read_bytes()) for p in sorted(root.glob("*.py"))},
    )


if __name__ == "__main__":
    if "sitecustomize" not in sys.modules or not hasattr(sys.modules["sitecustomize"], "guard"):
        raise SystemExit("offline guard required")
    print(json.dumps(worker(*sys.argv[1:]), separators=(",", ":")))
