"""Intact on the same issue histories, verified entirely before the gold join."""

import time
from types import SimpleNamespace

from jev_compactor import JevLimitError
from jev_compactor.tiles import merge
from research.v05.localization import construct, item_for, ranges, reader, recall
from research.v05.packets import resident, stats
from research.v05.public import PRIMARY, digest, ensure, jc, numeric_score
from research.v06.intact import plan


def available_spans(history, files):
    # Upper bound on what any selector can retain from these tool results.
    spans = {}
    for r in history.reads:
        ensure(r.source == digest(files[r.path]))
        ensure(0 <= r.start < r.end <= len(files[r.path]))
        spans.setdefault(r.path, []).append((r.start, r.end))
    return {p: merge(r) for p, r in spans.items()}


def candidate(item, history, files, origin, receipts, bindings):
    """Return a verified result or a refusal. Never create a second scoring job."""
    s = time.perf_counter_ns()
    c = time.process_time_ns()
    ensure(origin["i"] == item.number and origin["d"] == item.domain)
    ensure(origin["arm"] == "v05" and origin["cap"] == PRIMARY)
    row = stats(item, "intact", PRIMARY)
    row.update(
        menu=list(history.paths),
        spans={},
        source_bytes=history.bytes_read,
        before=origin["before"],
        trigger=origin["trigger"],
    )

    def finish(status, q=None):
        row.update(
            status=status,
            pack_wall=time.perf_counter_ns() - s,
            pack_cpu=time.process_time_ns() - c,
            rss=resident(),
        )
        return row, q

    src = history.source(jc)
    if origin["status"] in ("fixed_over_cap", "parent_collision"):
        ensure(not origin["scores"])
        return finish(origin["status"])
    try:
        p = plan(src, item.task, PRIMARY, choice_wire=True)
    except JevLimitError as e:
        ensure(
            origin["status"] == "plan_limit" and not origin["scores"] and str(e) == origin["detail"]
        )
        row.update(detail=str(e))
        return finish("plan_limit")
    ensure(origin["status"] == "planned" and p.before == origin["before"])
    hashes = [digest(q.body) for q in p.requests]
    ensure(hashes == origin["scores"])
    ensure(
        all(
            k in receipts and bindings[k] == q.transport_key
            for k, q in zip(hashes, p.requests, strict=True)
        ),
        "source parent binding differs",
    )
    row.update(scores=hashes, minimum=p.minimum)
    if any(receipts[h]["status"] != "ok" for h in hashes):
        return finish("score_unavailable")
    answers = [numeric_score(jc, q, receipts[h]) for h, q in zip(hashes, p.requests, strict=True)]
    out = p.resolve(answers)
    packet = out.packet
    row.update(
        packet=digest(packet.stdin),
        source=packet.source,
        audit=out.seal(),
        after=packet.after,
        units=len(packet.units),
    )
    if not packet.ready:
        return finish(packet.status)
    request = reader(packet, history.paths)
    row.update(
        wire=len(request.body),
        reader=digest(request.body),
        spans=ranges(history, SimpleNamespace(audit=packet.entries), files),
    )
    return finish("packed", request)


def prepare(cases, source, bundle):
    assignments = {r["i"]: r for r in source["rows"] if r["arm"] == "v05"}
    ensure(len(assignments) * 2 == len(source["rows"]))
    for i, d, issue, files in cases:
        history = construct(issue, files)
        item = item_for(i, d, issue, history)
        row, q = candidate(item, history, files, assignments.pop(i), bundle.prior, bundle.seen)
        if q is not None:
            ensure(bundle.append([q], [digest(q.body)]) == [row["reader"]])
        else:
            bundle.counts[row["status"]] += 1
        row["ceiling"] = available_spans(history, files)
        bundle.rows.append(row)
    ensure(not assignments)
    return bundle.finish()


def enrich(item, rows, gold, source, receipts):
    """Join after the final decision. Report file reachability separately from recall."""
    ensure(set(r["arm"] for r in rows) == set(item["arms"]) and len(rows) == len(item["arms"]))
    ref = next(r for r in rows if r["arm"] == "intact")
    ensure(
        all(r["i"] == item["i"] and r["d"] == item["d"] and r["menu"] == ref["menu"] for r in rows)
    )
    ensure(set(ref["menu"]) == set(ref["ceiling"]))
    ceiling = recall(gold, ref["ceiling"], source)
    item["ceiling"] = ceiling
    for r in rows:
        record = item["arms"][r["arm"]]
        for name, pairs in r["spans"].items():
            ensure(all(any(a <= u < v <= b for a, b in ref["ceiling"][name]) for u, v in pairs))
        ensure(
            record["file_hits"] <= ceiling["file_hits"]
            and record["hunk_hits"] <= ceiling["hunk_hits"]
        )
        record["confident"] = 0
        record["chosen_seen"] = 0
        if record["earned"] is None:
            continue
        pos, _, *probs = receipts[r["reader"]]["values"][0]
        ensure(len(probs) == len(r["menu"]) and probs[pos] == max(probs))
        record["confident"] = int(probs[pos] >= 0.9)
        record["chosen_seen"] = int(r["menu"][pos] in r["spans"])
    return item
