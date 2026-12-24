"""Authorized compatibility checks only. Changed request bytes never use these answers."""

import asyncio
from dataclasses import asdict

from . import comparison as c
from .exercises import digest, ensure


def _record(version, spec, requests):
    from ..execution.analysis import responses
    from ..execution.audit import measurement

    record = measurement(version)
    ensure(record["complete"] and record["definition"] == asdict(spec))
    return responses(requests, record)


def _replay(case, requests, answers, required):
    rows = {}
    for arm in ("A", "T", "W"):
        p = c.prepare(arm, case)
        c.verify_wire(p)
        ensure(p.requests == requests, "changed historical request")
        packet = p.resolve(answers[q.digest] for q in p.requests)
        p.verify(packet)
        complete = all(
            any(x <= a < b <= y for x, y in packet.kept.get(k, ())) for k, a, b in required
        )
        rows[arm] = dict(
            packet=digest(packet.stdin),
            source=packet.source,
            after=packet.after,
            score_in=sum(r.input_tokens for r in packet.receipts),
            complete=complete,
        )
    ensure(rows["T"] == rows["W"], "rewrite discrepancy on historical requests")
    return rows


def workflows():
    from ..execution import v40
    from ..workflow_probe import collect

    raw = collect()
    spec, requests, _ = v40.prepare(raw)
    answers = _record(40, spec, requests)
    result = []
    for d, h, p, _ in v40.plans(raw):
        case = c.Case(h, d["task"], d["cap"], instructions=d["rule"])
        rows = _replay(case, p.requests, answers, d["required"])
        original = p.resolve(answers[q.digest] for q in p.requests)
        p.verify(original)
        ensure(
            rows["A"] == rows["T"]
            and rows["A"]["packet"] == original.stdin_sha256
            and rows["A"]["source"] == original.source_sha256
        )
        result.append(rows)
    ensure(len(result) == 8)
    return result


def bundles():
    from ..execution import v45
    from ..execution.v59 import first_hop

    spec, requests, _ = v45.prepare()
    answers = _record(45, spec, requests)
    result = []
    for w, cue in v45.situations():
        task = w.case
        p, qs = v45.variants(w)
        paths = v45.partition(p)
        # Root role and ticket membership are stipulated by the original host.
        items = [next(g for g in path if g.views[0].block.name == "catalog") for path in paths]
        edges = []
        for root, path in zip(items, paths, strict=True):
            edges.append((root.id, tuple(g.id for g in path if g != root)))
            edges.extend((g.id, ()) for g in path if g != root)
        case = c.Case(
            tuple(task.history),
            task.task,
            task.cap,
            links=c.Links(tuple(g.id for g in items), tuple(edges)),
            joint=True,
        )
        ensure(qs["joint"] in requests and qs["bundle"] in requests)
        rows = _replay(case, (qs["joint"],), answers, task.required)
        joint = p.resolve([answers[qs["joint"].digest]])
        p.verify(joint)
        ensure(
            rows["A"]["packet"] == joint.stdin_sha256 and rows["A"]["source"] == joint.source_sha256
        )
        scores = {g.id: s for g, s in zip(p._options, joint.receipts[0].scores, strict=True)}
        first = max(items, key=lambda g: (scores[g.id], g.index))
        grouped = v45.resolve(p, qs["bundle"], answers[qs["bundle"].digest])
        grouped.verify(task.history, task.task)
        needed = {k for k, _, _ in task.required}
        choices = asyncio.run(first_hop(cue, [(r,) for r in items]))
        rows["roots"] = {
            "joint_root": first.views[1].block.id in needed,
            **{name: items[i].views[1].block.id in needed for name, i in choices.items()},
        }
        rows["same_grouped"] = rows["T"]["packet"] == grouped.stdin_sha256
        rows["grouped_complete"] = needed.issubset(grouped.ids)
        rows["variant"] = task.variant
        result.append(rows)
    ensure(len(result) == 14)
    return result
