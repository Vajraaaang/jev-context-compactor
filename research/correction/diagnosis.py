"""Closed V63 retrospective. Its one-pass source is preserved at 1827413."""

import heapq
import itertools
import json
import math
from collections import Counter

from examples.coding import capture
from jev_compactor import Transcript, plan
from jev_compactor.jev import MAX_BYTES, build
from jev_compactor.protocol import dumps
from jev_compactor.tokens import _encoding

from ..execution import agent, v52, v53, v56, v57, v58, v59
from ..execution.analysis import latency, paired
from ..execution.journal import check, sha
from ..qualification import preflight


def _retired(_operation):
    def closed():
        raise preflight.Rejected("V63 is closed. Inspect the frozen numeric record.")

    return closed


def inside(text):
    """Exact UTF-8 payload between the two JSON string delimiters."""
    return dumps(text)[1:-1].encode()


class Bill:
    """Left-edge BPE attribution and exact disjoint wire lengths, including escapes."""

    def __init__(self):
        self.wire = Counter()
        self.tokens = Counter()
        self.raw = Counter()
        self.inner_escape = 0
        self.outer_escape = 0
        self.total = 0
        self.views = 0
        self.requests = 0

    def count(self, body, spans):
        self.total += len(body)
        self.requests += 1
        cursor = 0
        ends = []
        for a, b, label in sorted(spans):
            check(cursor <= a <= b <= len(body))
            if cursor < a:
                self.wire["protocol"] += a - cursor
                ends.append((a, "protocol"))
            if b > a:
                self.wire[label] += b - a
                ends.append((b, label))
            cursor = b
        if cursor < len(body):
            self.wire["protocol"] += len(body) - cursor
            ends.append((len(body), "protocol"))
        encoding = _encoding()
        at = i = 0
        for token in encoding.encode_ordinary(body.decode()):
            while at >= ends[i][0]:
                i += 1
            self.tokens[ends[i][1]] += 1
            at += len(encoding.decode_single_token_bytes(token))
        check(at == len(body))

    def decision(self, p, task):
        # Byte intervals are charged once per source within one cold decision.
        high = {}
        seen = set()
        options = iter(p._options)
        for number, q in enumerate(p.requests):
            doc = json.loads(q.body)
            check(doc["state"]["task"] == task)
            spans = []

            def tag(key, data, start, body=q.body, spans=spans):
                a = body.index(data, start)
                spans.append((a, a + len(data), key))
                return a + len(data)

            cursor = tag("task_repeat" if number else "task", inside(task), 0)
            for text in doc["state"]["evidence"].values():
                g = next(options)
                check(g.lines == text)
                self.views += 1
                for v in g.views:
                    wire = inside(v.line)
                    i = q.body.index(wire, cursor)
                    self.outer_escape += len(wire) - len(v.line.encode())
                    b = v.block
                    raw = b.text.encode()
                    ((a, z),) = v.ranges
                    prior = high.get(b.id, 0)
                    check(0 <= a <= prior and z <= len(raw))
                    end = min(z, prior)
                    role = (
                        "call"
                        if b.role == "call"
                        else "result"
                        if b.role == "result"
                        else "dialogue"
                    )
                    redundant = (
                        "repeated_call"
                        if role == "call"
                        else "repeated_sibling"
                        if (b.id, a, z) in seen
                        else "overlap"
                    )
                    new = max(a, end)
                    segments = [(redundant, a, new), (role, new, z)]
                    data = inside(inside(raw[a:z].decode()).decode())
                    start = i + wire.rindex(data) if data else i
                    spans.append((i, start, "evidence_frame"))
                    for label, left, right in segments:
                        if left == right:
                            continue
                        pure = raw[left:right]
                        encoded = inside(pure.decode())
                        self.inner_escape += len(encoded) - len(pure)
                        part = inside(encoded.decode())
                        check(q.body[start : start + len(part)] == part)
                        self.raw[label] += len(pure)
                        spans.append((start, start + len(part), label))
                        start += len(part)
                    cursor = i + len(wire)
                    spans.append((start, cursor, "evidence_frame"))
                    seen.add((b.id, a, z))
                    high[b.id] = max(prior, z)
            for question in doc["questions"].values():
                cursor = tag("instructions", inside(question["instructions"]), cursor)
                cursor = tag("criteria", dumps(question["criteria"]).encode(), cursor)
            self.count(q.body, spans)
        check(next(options, None) is None)
        check(
            all(high[v.block.id] == len(v.block.text.encode()) for g in p._options for v in g.views)
        )

    def report(self):
        check(sum(self.wire.values()) == self.total)
        layered = dict(
            **self.raw,
            inner_content_escape=self.inner_escape,
            outer_evidence_escape=self.outer_escape,
        )
        for name in ("task", "task_repeat", "instructions", "criteria", "protocol"):
            layered[name] = self.wire[name]
        layered["record_framing"] = self.total - sum(layered.values())
        check(layered["record_framing"] > 0)
        return dict(
            requests=self.requests,
            views=self.views,
            bytes=self.total,
            layers=layered,
            local_tokens=sum(self.tokens.values()),
            token_bins=self.tokens,
            wire_bins=self.wire,
        )


def legal_minimum(task, p):
    """Shortest path over all legal consecutive partitions of the unchanged item list."""
    options = p._options
    counts = [len(options) + 1] * len(options) + [0]
    for i in reversed(range(len(options))):
        for end in range(i + 1, min(len(options), i + 8) + 1):
            q = build(task, [(g.lines, b"") for g in options[i:end]], b"")
            if len(q.body) <= MAX_BYTES:
                counts[i] = min(counts[i], 1 + counts[end])
    check(counts[0] == len(p.requests))
    return counts[0]


def verification(d, h, p, out):
    a = [s for receipt in out.receipts for s in receipt.scores]
    best = {}
    for g, s in zip(p._options, a, strict=True):
        if g.index not in best or best[g.index][0] < s:
            best[g.index] = (s, g)
    order = sorted(best.values(), key=lambda x: (-x[0], -x[1].index))
    free = p._ctx.budget - p.minimum
    selected = set(out.ids)
    needed = {k for k, _, _ in d["required"]}
    rows = []
    for rank, (score, g) in enumerate(order, 1):
        actual = p._ctx.groups[g.index]
        check(actual is g or actual.tokens > p._ctx.budget - p.minimum)
        if g.id in selected or any(v.block.id in needed for v in g.views):
            rows.append(
                dict(
                    group=g.id,
                    rank=rank,
                    score=score,
                    cost=g.tokens,
                    free=free,
                    included=g.id in selected,
                    whole=actual is g,
                    required=any(v.block.id in needed for v in g.views),
                )
            )
        check((g.tokens <= free) == (g.id in selected))
        if g.id in selected:
            free -= g.tokens
    check(free == p._ctx.budget - out.after)
    complete = Transcript(h).snapshot(required_ids=sorted(needed))
    floor = plan(complete, d["task"], p.before).minimum
    check(floor <= p._ctx.budget)
    return dict(
        site=d["site"],
        required_floor=floor,
        cap=p._ctx.budget,
        minimum=p.minimum,
        free=free,
        ordered=rows,
    )


@_retired
def catalog():
    raw = capture()
    meter = Bill()
    recorded = json.loads(agent.read(53, "analysis"))
    answers, score_usage = agent.scores(52, v52.metadata(raw))
    _, reader_usage = agent.load(53, v53.metadata(raw))
    steps = []
    verified = []
    counts = Counter()
    prior = {}
    for i, (d, h, p) in enumerate(v52.plans(raw)):
        reference = recorded["steps"][i]
        check(reference["source"] == p._ctx.source_hash)
        used = prior.setdefault(d["site"], dict(keys=set(), bodies=set(), content=set()))
        keys = {q.digest for q in p.requests}
        bodies = {sha(q.body) for q in p.requests}
        content = {sha(dumps(json.loads(q.body)["state"]["evidence"]).encode()) for q in p.requests}
        views = Counter(g.index for g in p._options)
        row = dict(
            site=d["site"],
            phase=d["phase"],
            groups=len(views),
            views=sum(views.values()),
            requests=len(keys),
            hits=len(keys & used["keys"]),
            same_body=len(bodies & used["bodies"]),
            evidence_only=len(content & used["content"]),
            score_tokens=sum(score_usage[key]["input_tokens"] for key in keys - used["keys"]),
        )
        for k, values in (("keys", keys), ("bodies", bodies), ("content", content)):
            used[k].update(values)
        check(row["score_tokens"] == reference["score_in"])
        steps.append(row)
        if d["phase"] not in ("patch", "verify"):
            continue
        out = p.resolve(answers[q.digest] for q in p.requests)
        p.verify(out)
        check(out.stdin_sha256 == reference["methods"]["jev"]["sha256"])
        if d["phase"] == "verify":
            diag = verification(d, h, p, out)
            diag["complete"] = [k for k, v in reference["methods"].items() if v["complete"]]
            verified.append(diag)
            continue
        meter.decision(p, d["task"])
        for method in ("jev", "bm25"):
            r = reference["methods"][method]
            check(r["passed"] and r["reader_in"] == reader_usage[r["reader"]]["input_tokens"])
            counts[method + "_reader"] += r["reader_in"]
        counts["sender_input"] += row["score_tokens"]
        counts["sender_output"] += sum(score_usage[key]["output_tokens"] for key in keys)
        counts["minimum_requests"] += legal_minimum(d["task"], p)
        counts["original_exchanges"] += len(views)
        counts["paged_exchanges"] += sum(n > 1 for n in views.values())
        counts["page_views"] += sum(n for n in views.values() if n > 1)
        counts["single_views"] += sum(n == 1 for n in views.values())
        counts["selected_views"] += sum(
            g.id in out.ids
            and all(
                v.ranges == next(x.retained for x in out.audit if x.id == v.block.id)
                for v in g.views
            )
            for g in p._options
        )
        counts["permitted_scoring_at_parity"] += (
            reference["methods"]["bm25"]["reader_in"] - reference["methods"]["jev"]["reader_in"]
        )
        row["source_bytes"] = sum(
            len(v.block.text.encode()) for g in p._ctx.groups if g.index in views for v in g.views
        )
        row["log_views"] = [
            dict(group=p._ctx.groups[k].id, count=n) for k, n in views.items() if n > 1
        ]
    bill = meter.report()
    check(
        sum(r.get("source_bytes", 0) for r in steps)
        == sum(bill["layers"][k] for k in ("call", "result", "dialogue"))
    )
    return dict(steps=steps, patch=counts, wire=bill, verification=verified)


@_retired
def switch():
    """Exact decomposition of elapsed time, then an explicitly conditional scheduling replay."""
    record = json.loads(agent.read(56, "measured"))
    samples = {r["index"]: r["result"] for r in record["attempts"]}
    timings = record["timings"]
    seq = agent.freeze(56, v56.metadata())[1]
    stages = []
    for t in timings:
        if t[0] != 0:
            continue
        jobs = [
            (r[3] + r[4], r[5], r[3], r[4], r[2]) for r in timings if r[0] == 1 and r[1] == t[1]
        ]
        jobs.sort()
        if not jobs:
            continue
        first = jobs[0][0]
        floor = 160_000_000 * (len(jobs) - 1)
        overhead = jobs[-1][0] - first - floor
        drain = t[4] - jobs[-1][0]
        check(overhead >= 0 and drain >= jobs[-1][1] and t[3] + t[4] + t[5] == t[8])
        check(all(b[0] - a[0] >= 160_000_000 for a, b in itertools.pairwise(jobs)))
        stages.append(
            dict(
                step=t[1],
                calls=len(jobs),
                decision_ns=t[8],
                before_resolve=t[3],
                first_delay=first,
                floor_ns=floor,
                excess_gap=overhead,
                drain_ns=drain,
                after_resolve=t[5],
                verify_ns=t[6],
                replan_ns=t[7],
            )
        )
    check(stages[-1]["step"] == 4 and len(jobs) == 257)
    metrics = {
        k: latency([samples[idx][k] for *_, idx in jobs])
        for k in ("attempt_ns", "wire_ns", "exchange_ns", "tls_ns")
    }
    metrics.update(
        queue_ns=latency([j[2] for j in jobs]),
        paced_wait_ns=latency([j[3] for j in jobs]),
        callback_ns=latency([j[1] for j in jobs]),
    )
    rebased = {}
    for concurrency in (1, 2, 4):
        for spacing in (0, 40, 80, 160):
            clock = 0
            for wave in (jobs[:256], jobs[256:]):
                workers = [clock] * concurrency
                for _, duration, *_ in wave:
                    a = max(clock, heapq.heappop(workers))
                    heapq.heappush(workers, a + duration)
                    clock = a + spacing * 1_000_000
                last = max(workers)
                clock = max(last, clock)
            rebased[f"{concurrency}/{spacing}"] = last
    lengths = [len(seq[j[-1]].body) for j in jobs]
    check(
        all(
            2 * len(json.loads(seq[j[-1]].body)["state"]["evidence"]["q0"].encode()) > MAX_BYTES
            for j in jobs
        )
    )
    return dict(
        stages=stages,
        metrics=metrics,
        modeled_ns=rebased,
        body_bytes=sum(lengths),
        min_body_bytes=min(lengths),
        max_body_bytes=max(lengths),
        paid_inputs=sum(samples[j[-1]]["input_tokens"] for j in jobs),
        new_connections=sum(samples[j[-1]]["connected"] for j in jobs),
    )


@_retired
def attribution():
    """Replay all original score outputs against exact recorded reader bodies only."""
    v57data = v57.metadata()
    replies, usage = agent.scores(57, v57data)
    _, a = agent.load(58, v58.metadata())
    _, b = agent.load(59, v59.metadata())
    original = json.loads(agent.read(58, "analysis"))["rows"]
    observed = a | b
    from ..execution.lineage_results import classify
    from ..execution.v54 import select

    rows = []
    for w, ref in zip(v57.worlds(), original, strict=True):
        p, groups, requests = v57.variants(w)
        joint = p.resolve([replies[requests["joint"].digest]])
        check(joint.stdin_sha256 == ref["arms"]["joint"]["stdin"])
        scores = {g.index: s for g, s in zip(p._options, joint.receipts[0].scores, strict=True)}
        paths = groups["linked"]
        arms = {}
        for method in ("first", "sum", "weakest", "peak"):

            def value(path, method=method, scores=scores):
                values = [scores[g.index] for g in path]
                return dict(
                    first=values[0], sum=math.fsum(values), weakest=min(values), peak=max(values)
                )[method]

            chosen = max(paths, key=lambda part: (value(part), part[0].index))
            packet = select(p, chosen)
            digest = v58.question(packet).digest
            item = classify(w, packet, usage[requests["joint"].digest], observed)
            check(item["reader"] == digest)
            arms[method] = item
        for k in ("linked", "joint", "join", "full"):
            arms[k] = ref["arms"][k]
        rows.append(
            dict(
                domain=w.domain,
                arms={
                    k: {
                        f: t[f]
                        for f in (
                            "complete",
                            "supported",
                            "correct",
                            "false_proceed",
                            "abstain",
                            "adverse",
                            "reader_in",
                            "score_in",
                            "reader",
                        )
                    }
                    for k, t in arms.items()
                },
            )
        )
    metrics = {}
    for arm in rows[0]["arms"]:
        metrics[arm] = {
            m: sum(r["arms"][arm][m] for r in rows)
            for m in (
                "complete",
                "supported",
                "correct",
                "false_proceed",
                "abstain",
                "adverse",
                "score_in",
                "reader_in",
            )
        }
    contrasts = {}
    for x, y in (
        ("first", "joint"),
        ("linked", "first"),
        ("linked", "sum"),
        ("linked", "weakest"),
        ("linked", "peak"),
    ):
        items = [
            dict(
                domain=r["domain"],
                success=r["arms"][x]["supported"],
                baseline={y: dict(outcome="hit" if r["arms"][y]["supported"] else "miss")},
            )
            for r in rows
        ]
        contrasts[x + "-" + y] = paired(items, y, comparisons=5)
    return dict(rows=rows, totals=metrics, pairs=contrasts)


def analyze():
    preflight.claim(analyze)
    return dict(catalog=catalog(), switch=switch(), routes=attribution(), provider_requests=0)


if __name__ == "__main__":
    raise SystemExit("V63 is closed. Inspect evidence/jev-v63-analysis.json.")
