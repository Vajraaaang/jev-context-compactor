"""Development-only examples. No evaluation seed and no inferred relevance."""

import json
from dataclasses import replace

import pytest
from test_jev_product import reply

from jev_compactor import Block, BudgetError, EvidenceError, JevError, Transcript, plan
from jev_compactor.protocol import SCHEMA

ARMS = ("A", "T", "W", "T+", "W+")


def interface():
    from research.correction import comparison as c

    return c


def parallel(n):
    return (
        Block.call("x", "run", "{}"),
        Block.call("y", "test", "{}"),
        Block.result("o2", "y", "brief\n"),
        Block.result("o1", "x", "éx🙂\n" * n),
    )


def dev(n=700):
    return (
        Block("pin", "keep", unresolved=True),
        *parallel(n),
        *(Block(f"n{i}", f"item {i}") for i in range(10)),
    )


def artificial(p):
    return [reply(q) for q in p.requests]


@pytest.mark.parametrize("arm", ARMS)
def test_whole_prefix_and_one_token_shortfall(arm):
    c = interface()
    case = c.Case(dev(2), "audit", 9000, pins=("o2",))
    p = c.prepare(arm, case)
    assert p.requests == ()
    out = p.resolve([])
    assert out.schema == SCHEMA and out.after == p.before and len(out.kept) == len(case.history)
    with pytest.raises(BudgetError):
        c.prepare(arm, replace(case, cap=p.minimum - 1))
    with pytest.raises(EvidenceError):
        c.prepare(arm, replace(case, pins=("unknown",)))
    with pytest.raises(ValueError):
        c.prepare(arm, replace(case, history=dev()[:4]))


@pytest.mark.parametrize("arm", ARMS)
def test_range_veto_missing_duplicate_corrupt_or_foreign_result(arm):
    c = interface()
    case = c.Case(dev(), "audit", 540)
    p = c.prepare(arm, case)
    assert len(p.requests) > 1
    a, *rest = artificial(p)
    packet = p.resolve([*rest, a])
    for bad in (
        rest,
        [a, a, *rest],
        [replace(a, status=500), *rest],
        [replace(a, digest="0" * 64), *rest],
    ):
        with pytest.raises(JevError):
            p.resolve(bad)
    gated = c.prepare(arm, replace(case, ranges=(("o1", 0, 2),)))
    assert p.requests == gated.requests
    with pytest.raises(EvidenceError):
        c.prepare(arm, replace(case, ranges=(("o1", 0, 2), ("o1", 5592, 5594))))
    with pytest.raises(ValueError):
        c.prepare(arm, replace(case, ranges=(("o1", 0, 1),)))
    for field, changed in [
        ("stdin", packet.stdin + b" "),
        ("after", True),
        ("schema", b"{}"),
        ("kept", {}),
    ]:
        with pytest.raises((JevError, ValueError)):
            p.verify(replace(packet, **{field: changed}))
    p.verify(packet)


@pytest.mark.parametrize("n,cap", [(8, 500), (700, 465), (1000, 670), (8000, 35000), (1200, 8000)])
def test_independent_planner_matches_native_bytes_including_sibling_excerpts(n, cap):
    c = interface()
    case = c.Case(dev(n), "check β", cap)
    a = c.prepare("A", case)
    w = c.prepare("W", case)
    assert (a.minimum, a.before, a.requests) == (w.minimum, w.before, w.requests)
    for k in (None, "brief", "item 2"):
        replies = [reply(q, k) for q in a.requests]
        x, y = a.resolve(replies), w.resolve(replies)
        assert x.stdin == y.stdin and x.kept == y.kept and x.after == y.after
    for arm in ("T+", "W+"):
        p = c.prepare(arm, case)
        c.verify_wire(p)
        assert all(len(q.body) <= 24000 for q in p.requests)
        if a.requests:
            assert not set(a.requests).intersection(p.requests)
            with pytest.raises(JevError):
                p.resolve(replies)


def test_independent_unknown_root_closure_over_shared_branches_and_faults():
    c = interface()
    history = tuple(Block(k, k + " evidence") for k in ("a", "b", "shared", "aa", "bb", "junk"))
    cap = plan(history[:3], "audit", 9999).before + 4
    links = c.Links(
        ("a", "b"),
        (("a", ("shared", "aa")), ("b", ("shared", "bb")), ("shared", ()), ("aa", ()), ("bb", ())),
    )
    case = c.Case(history, "audit", cap, links=links)
    for arm in ("T", "W", "T+", "W+"):
        p = c.prepare(arm, case)
        out = p.resolve(reply(q, "a evidence") for q in p.requests)
        assert set(out.kept) == {"a", "shared", "aa"}
        assert json.loads(out.stdin.splitlines()[-1])["task"] == "audit"
        for edges in (
            links.edges[:-2],
            (*links.edges, ("a", ("bb",))),
            (("aa", ("a",)), *links.edges[:3]),
        ):
            broken = replace(case, links=replace(links, edges=edges))
            with pytest.raises(EvidenceError):
                other = c.prepare(arm, broken)
                other.resolve(reply(q, "a evidence") for q in other.requests)


@pytest.mark.parametrize("arm", ARMS)
def test_prepared_prefix_bound_to_source_and_scope(arm):
    c = interface()
    case = c.Case(dev(40), "audit", 390)
    old = c.prepare(arm, case)
    prepared = old.impl.groups if arm.startswith("W") else Transcript(case.history)
    edited = replace(case, history=(*case.history[:-1], Block(case.history[-1].id, "amended")))
    with pytest.raises(ValueError, match="prepared"):
        c.prepare(arm, edited, prepared)
    assert old.requests and set(r.digest for r in old.requests).isdisjoint(
        r.digest for r in c.prepare(arm, replace(case, task="elsewhere")).requests
    )
    other = replace(case, history=(replace(case.history[0], pinned=True), *case.history[1:]))
    assert old.requests[0].body == c.prepare(arm, other).requests[0].body
    assert old.requests[0].digest != c.prepare(arm, other).requests[0].digest


def test_shared_response_contract_rejects_altered_confidence_and_probabilities():
    c = interface()
    for arm in ARMS:
        p = c.prepare(arm, c.Case(dev(33), "inspect", 380))
        first, *others = artificial(p)
        for field, value in [("score", 0), ("confidence", True), ("probabilities", {"0": 1})]:
            data = json.loads(first.body)
            data["answers"]["q0"][field] = value
            bad = replace(first, body=json.dumps(data).encode())
            with pytest.raises(JevError):
                p.resolve([bad, *others])


def test_all_arms_preserve_the_entire_source_of_large_parallel_groups():
    c = interface()
    rows = (*parallel(1675), *parallel_extra())
    case = c.Case(
        rows,
        "audit",
        max(plan(rows[:4], "audit", 500000).before, plan(rows[4:], "audit", 500000).before) + 8,
    )
    for arm in ARMS:
        p = c.prepare(arm, case)
        c.verify_wire(p)
        assert len(p.requests) >= 1
        if arm.endswith("+"):
            assert len(p.indices) > len(p.views)
            other = c.prepare("T+" if arm == "W+" else "W+", case)
            assert other.requests == p.requests
        result = p.resolve(artificial(p))
        p.verify(result)
        assert tuple(result.kept) in [tuple(r.id for r in rows[:4]), tuple(r.id for r in rows[4:])]


def parallel_extra():
    return (Block.call("extra", "read", "{}"), Block.result("res", "extra", "a\n" * 7000))


def test_scorer_only_fragments_count_as_separate_judgments():
    c = interface()
    case = c.Case((*parallel(1675), *parallel_extra()), "review", 15500)
    p = c.prepare("T+", case)
    packet = p.resolve(artificial(p))
    assert len(p.indices) > len(p.views)
    assert packet.native.coverage.scored == sum(q.count for q in p.requests)
