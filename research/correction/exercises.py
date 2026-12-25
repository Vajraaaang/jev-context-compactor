"""Mechanical interventions and matched local costs. Never an estimate of Jev quality."""

import asyncio
import time
from dataclasses import replace
from hashlib import sha256

from jev_compactor import BudgetError, EvidenceError, JevReply, JevSession, Transcript, count_tokens
from jev_compactor.jev import LEVELS, MODEL, build
from jev_compactor.protocol import dumps
from research.legacy import last_launch as bind

from . import comparison as c
from .contract import LIMIT
from .rewrite import read

ARMS = ("A", "T", "W", "T+", "W+")
clock = time.perf_counter_ns


def ensure(value, reason="comparison invariant"):
    if not value:
        raise ValueError(reason)


def digest(value):
    return sha256(value).hexdigest()


def artificial(request, scores=None):
    """One-hot fixtures, independent of any target, including dummy usage."""
    scores = (1,) * request.count if scores is None else scores
    answers = {
        f"q{i}": dict(
            type="score",
            score=v,
            confidence=1,
            legend=dict(enumerate(LEVELS)),
            probabilities={k: int(k == v) for k in range(4)},
        )
        for i, v in enumerate(scores)
    }
    return JevReply(
        request.digest,
        dumps(
            dict(model=MODEL, answers=answers, usage=dict(input_tokens=1, output_tokens=0))
        ).encode(),
    )


def cost(requests):
    return dict(
        requests=len(requests),
        questions=sum(q.count for q in requests),
        wire=sum(len(q.body) for q in requests),
        score_local=sum(count_tokens(q.body.decode()) for q in requests),
    )


def validation_case(scene):
    case = scene.case
    result = {}
    for arm in ("A0", *ARMS):
        status = "block"
        reason = None
        metrics = cost(())
        after = 0
        try:
            if arm == "A0":
                p = c.prepare("A", case)
            else:
                audit = bind(case.history, scene.change, scene.suite, scene.runs)
                p = c.prepare(arm, replace(case, pins=audit.ids))
            c.verify_wire(p)
            metrics = cost(p.requests)
            packet = p.resolve(artificial(q) for q in p.requests)
            p.verify(packet)
            after = packet.after
            if arm == "A0":
                audit = bind(case.history, scene.change, scene.suite, scene.runs)
            if all(i in packet.kept for i in audit.ids):
                ensure(
                    all(packet.kept.get(b.id) == ((0, len(b.text.encode())),) for b in scene.pair),
                    "lost validation bytes",
                )
                status = "pass" if audit.passed else "fail"
            else:
                reason = "omitted"
        except (EvidenceError, BudgetError) as exc:
            reason = type(exc).__name__
        result[arm] = dict(
            status=status, correct=status == scene.expected, reason=reason, after=after, **metrics
        )
    return result


def _linked_controls(scene, p):
    from ..controls import matched
    from ..execution.v53 import contiguous
    from ..execution.v59 import first_hop

    native = p.impl.plan
    ctx = native._ctx
    roots = [g for g in p.views if g.id in scene.case.links.roots]
    answers = asyncio.run(first_hop(scene.cue, [(g,) for g in roots]))
    index = {g.id: g for g in p.views}
    links = scene.case.links
    controls = {}

    def record(k, winner, members, tokens):
        known = winner == scene.correct
        expected = scene.intended[scene.correct]
        supported = known and winner not in scene.invalid and set(expected) <= members
        controls[k] = dict(
            root=known,
            complete=supported,
            after=tokens,
            abstain=winner is None,
            adverse=expected[-1] in members,
        )

    def follow(k, root):
        try:
            members = links.route(root)
        except EvidenceError:
            record(k, root, set(), 0)
        else:
            chosen = [index[g] for g in members]
            size = ctx.minimum + sum(g.tokens for g in chosen)
            ensure(size <= scene.case.cap)
            record(k, root, members, size)

    for name, i in answers.items():
        follow(name, roots[i].id)
    # Most recently observed linked report, using timestamps represented by source order.
    recency = []
    for g in roots:
        try:
            end = max(index[k].index for k in links.route(g.id))
        except EvidenceError:
            continue
        recency.append((end, g.index, g.id))
    if recency:
        follow("metadata", max(recency)[2])
    else:
        record("metadata", None, set(), 0)
    follow("known", scene.correct)
    for k, selection in [
        ("recency", matched.control(native, {str(i): 0.0 for i in range(len(p.views))})),
        ("suffix", contiguous(native, False)),
        ("mask", contiguous(native, True)),
    ]:
        selection.verify(scene.case.history, scene.case.task)
        ids = set(selection.ids)
        winner = next((r.id for r in reversed(roots) if r.id in ids), None)
        record(k, winner, ids, selection.after)
    # The uncapped history is an availability ceiling only and discovers no root.
    controls["full"] = dict(
        root=None,
        complete=scene.correct not in scene.invalid,
        after=p.before,
        abstain=False,
        adverse=True,
    )
    return controls


def _presentation(case, p):
    """Volume only. Emit no question if any graph declaration is incomplete."""
    index = {g.id: g for g in p.views}
    try:
        parts = [case.links.route(k) for k in case.links.roots]
    except EvidenceError:
        return None
    members = set().union(*parts)
    parts.extend({k} for k in index if k not in members)
    lines = ["".join(g.lines for g in p.views if g.id in ids) for ids in parts]
    ensure(set(index) == set().union(*parts))
    req = build(case.task, [(line, b"") for line in lines], b"v64-group-volume-only")
    ensure(req.count <= 16 and len(req.body) <= LIMIT)
    return cost((req,))


def graph_case(scene):
    case = scene.case
    trials = {k: c.prepare(k, case) for k in ARMS}
    a = trials["A"]
    ensure(a.requests == trials["T"].requests == trials["W"].requests)
    ensure(trials["T+"].requests == trials["W+"].requests)
    for p in trials.values():
        c.verify_wire(p)
        ensure(len(p.requests) == 1 and len(p.views) == len(p.indices))
    controls = _linked_controls(scene, a)
    roots = [g.id for g in a.views if g.id in case.links.roots]
    probes = []
    for root, mode in [
        *((k, m) for k in roots for m in ("coherent", "competing")),
        (roots[-1], "tied"),
    ]:
        intended = scene.intended[root]
        valid = root not in scene.invalid
        arms = {}
        # Sweep *every* possible anchor. Neither correct identity nor labels enter a request.
        for name, p in trials.items():
            scores = []
            for g in p.views:
                score = 3 if g.id == root else int((g.id in intended) == (mode == "coherent")) * 2
                scores.append(1 if mode == "tied" else score)
            try:
                packet = p.resolve([artificial(p.requests[0], scores)])
                p.verify(packet)
            except EvidenceError:
                arms[name] = dict(complete=False, blocked=True, adverse=False, after=0, packet=None)
            else:
                complete = valid and all(k in packet.kept for k in intended)
                arms[name] = dict(
                    complete=complete,
                    blocked=False,
                    adverse=scene.adverse[root] in packet.kept,
                    after=packet.after,
                    packet=digest(packet.stdin),
                )
        probes.append(
            dict(
                mode=mode,
                valid=valid,
                anchor=roots.index(root),
                target=root == scene.correct,
                arms=arms,
            )
        )
    return dict(
        probes=probes,
        controls=controls,
        joint=cost(a.requests),
        compact=cost(trials["T+"].requests),
        grouped=_presentation(case, a),
    )


def profile(arm, trace, *, request_limit=2048):
    """Use the same bounded host scheduler for all arms and instrument every miss."""

    async def run():
        queue = []
        inflight = 0
        peak = 0

        async def fixture(q):
            nonlocal peak, inflight
            queue.append(clock() - t1)
            inflight += 1
            peak = max(peak, inflight)
            try:
                await asyncio.sleep(0)
                return artificial(q)
            finally:
                inflight -= 1

        session = JevSession(fixture, cache_size=256, concurrency=4, request_limit=request_limit)
        prepared = () if arm.startswith("W") else Transcript()
        prev = ()
        results = []
        try:
            for case in trace:
                queue.clear()
                peak = 0
                cpu = time.process_time_ns()
                start = clock()
                ensure(case.history[: len(prev)] == prev)
                new = case.history[len(prev) :]
                if arm.startswith("W"):
                    prepared += read(new, len(prepared))
                else:
                    prepared.extend(new)
                prev = case.history
                t0 = clock()
                if arm == "fill":
                    from .fill import prepare

                    p = prepare(case, prepared)
                elif arm == "balanced":
                    from .volume import balanced

                    p = balanced(case, prepared)
                else:
                    p = c.prepare("A" if arm == "native" else arm, case, prepared=prepared)
                t1 = clock()
                resolved = await session._resolve(p.requests, None)
                t2 = clock()
                packet = p._pack(resolved)
                t3 = clock()
                p.verify(packet)
                stop = clock()
                cpu = time.process_time_ns() - cpu
                # Metering and the separate wire audit are outside the latency clock.
                c.verify_wire(p)
                missing = tuple(
                    q for q, r in zip(p.requests, resolved, strict=True) if r.origin == "sent"
                )
                ensure(len(missing) == len(queue) and not session.usage.unsettled and peak <= 4)
                data = cost(missing)
                results.append(
                    dict(
                        before=p.before,
                        after=packet.after,
                        source=packet.source,
                        packet=digest(packet.stdin),
                        scope=digest(dumps([q.digest for q in p.requests]).encode()),
                        views=len(p.views),
                        requests=len(p.requests),
                        hits=len(p.requests) - len(missing),
                        misses=data.pop("requests"),
                        **data,
                        peak=peak,
                        queue_ns=sorted(queue),
                        cpu_ns=cpu,
                        wall_ns=stop - start,
                        stage_ns=[t0 - start, t1 - t0, t2 - t1, t3 - t2, stop - t3],
                    )
                )
        finally:
            session.close()
        ensure(not session._pending and not session._reserved and not inflight)
        return results

    return asyncio.run(run())
