"""Synthetic offline contracts for the separately versioned candidate. No semantic score claims."""

import json
from dataclasses import replace

import pytest

from examples.agent_window import EvidenceStore
from jev_compactor import Block, EvidenceError, JevError, JevLimitError, JevReply, count_tokens
from jev_compactor.jev import MODEL
from jev_compactor.protocol import dumps
from research.v05.public import SCORE_LIMITS, digest, jc, numeric_score, transcript
from research.v06 import plan
from research.v06.checks import requirements
from research.v06.host import Checked, Lookup, checks, exact_totals, review
from research.v06.intact import evidence_ranges
from research.v06.interventions import Grant, Proposal, joint, joint_offer

TASK = "Which event occurred after the previous checkpoint?"
TOOLS = {"inspect": {"type": "object", "properties": {"name": {"type": "string"}}}}


def history(n=6):
    return tuple(transcript(jc, [f"Read {i} " + ("some text " * 500) for i in range(n)]))


def replies(p, ratings=None):
    answers = []
    cursor = 0
    for q in p.requests:
        values = []
        for _ in range(q.count):
            score = 2 if ratings is None else ratings[cursor]
            values.append([score, 1, *[int(i == score) for i in range(4)]])
            cursor += 1
        answers.append(
            numeric_score(
                jc, q, dict(kind="score", status="ok", values=values, input=70, output=12)
            )
        )
    return answers


def pick(q, label, tied=False):
    opts = q.options
    assert label in opts
    probs = {k: float(k == label) for k in opts}
    if tied:
        probs[label] = 0.5
        probs[next(k for k in opts if k != label)] = 0.5
    obj = dict(
        model=MODEL,
        usage=dict(input_tokens=133, output_tokens=3),
        answers=dict(
            next_step=dict(type="choice", choice=label, confidence=1.0, probabilities=probs)
        ),
    )
    return q.resolve(JevReply(q.request.digest, dumps(obj).encode()))


def base():
    p = plan(history(), TASK, 2600, choice_wire=True)
    out = p.resolve(replies(p))
    return Proposal(p, out, out)


def assessment(proposal, kind="time", last="missing", panel=None):
    packet = panel or proposal.panel
    t = proposal.plan.spec.task
    first = pick(requirements(t), kind)
    todo = checks(t, packet, first)
    answers = [pick(q, last if j + 1 == len(todo) else "s0") for j, q in enumerate(todo)]
    return review(t, packet, first, answers)


def test_full_bypass_tool_cost_and_pins_are_independent():
    h = (
        Block("pin", "trusted", pinned=True),
        Block("open", "not resolved", unresolved=True),
        *history(2),
    )
    p = plan(h, TASK, 100000, tools=TOOLS)
    exact = p.before
    assert not p.requests
    p = plan(h, TASK, exact, tools=TOOLS)
    d = p.resolve()
    wire, schema = p.deliver(d)
    assert d.packet.after == exact == count_tokens(wire.decode()) + count_tokens(schema.decode())
    assert json.loads(wire.splitlines()[0])["tools"] == TOOLS
    assert [e.reason for e in d.packet.entries[:4]] == [
        "pinned",
        "unresolved",
        "structural",
        "full",
    ]
    assert not d.packet.units
    with pytest.raises(ValueError):
        plan(h, TASK, exact).verify(d)
    other = plan(h, TASK, exact - 1, tools=TOOLS)
    assert other.requests and other.binding != p.binding


@pytest.mark.parametrize("layout,anchor", [("intact", 4096), ("fine", 2048)])
def test_scores_match_archived_layout_and_budgets_are_independent(layout, anchor):
    h = history()
    p = plan(h, TASK, 4096, layout=layout)
    small = plan(h, TASK, 2048, layout=layout)
    current = jc.plan(h, TASK, anchor, **SCORE_LIMITS)
    assert p.requests == small.requests == current.requests
    assert [q.transport_key for q in p.requests] == [q.transport_key for q in current.requests]
    assert p.binding != small.binding
    a = p.resolve(replies(p))
    b = small.resolve(replies(p))
    assert a.packet.after <= 4096 and b.packet.after <= 2048
    with pytest.raises(ValueError):
        p.verify(b)
    # One additional exchange can only rebatch the final absolute window.
    more = plan(history(17), TASK, 4096, layout=layout)
    fewer = plan(history(16), TASK, 4096, layout=layout)
    assert [q.transport_key for q in more.requests[: len(fewer.requests)]] == [
        q.transport_key for q in fewer.requests
    ]
    assert not set(q.transport_key for q in p.requests) & set(
        q.transport_key for q in plan(h, TASK + "x", 4096, layout=layout).requests
    )


@pytest.mark.parametrize("position", [0, 2200, 4400])
def test_intact_placement_survives_every_exact_byte_or_none(position):
    source = "abc " * 1100
    clue = " decisive αβ🙂 "
    s = source[:position] + clue + source[position:]
    h = tuple(transcript(jc, [s, "distractor " * 700, "still noise " * 520]))
    p = plan(h, "Report the finding", 1440)
    d = p.resolve(replies(p, [3, 1, 0]))
    key = evidence_ranges(d.packet)["r0"]
    assert key == ((0, len(s.encode())),)
    assert clue.encode() in d.packet.stdin and d.packet.units[0].decision == "selected"
    before = len(s[:position].encode())
    p.deliver(d, required_ranges=[("r0", before, before + len(clue.encode()))])
    too_small = plan(h, "Report the finding", 500)
    omitted = too_small.resolve(replies(too_small, [3, 1, 0]))
    assert not omitted.packet.ready and omitted.packet.status == "no_fit"
    assert omitted.packet.units[0].decision == "budget"
    with pytest.raises(EvidenceError):
        too_small.verify(omitted, required_ranges=[("r0", before, before + 2)])
    with pytest.raises(ValueError):
        too_small.deliver(omitted)


def test_split_character_boundary_never_cuts_an_unrated_excerpt():
    s = ("λ🙂" * 1700) + "end"
    h = tuple(transcript(jc, [s]))
    p = plan(h, TASK, 1700, layout="fine")
    scores = [3] + [0] * (len(p.tiles) - 1)
    d = p.resolve(replies(p, scores))
    picked = [u for u in d.packet.units if u.decision == "selected"]
    assert len(picked) > 0 and len(picked) < len(p.tiles)
    entry = d.packet.entries[1]
    assert entry.omitted and entry.units
    for a, b in entry.retained:
        s.encode()[a:b].decode()
    total = sum(
        y - x for u in picked for name, ranges in u.pieces if name == "r0" for x, y in ranges
    )
    assert total == sum(y - x for x, y in entry.retained)
    assert all(u.body_sha256 == digest(p.requests[u.batch].body) for u in picked)


def test_gaps_across_adjacent_scored_units_only_merge_on_exact_contiguity():
    h = tuple(transcript(jc, ["a " * 4100 + "other"]))
    p = plan(h, TASK, 2540, layout="fine")
    boundary = p.tiles[0].views[-1].ranges[0][1]
    scores = [3, 3] + [0] * (len(p.tiles) - 2)
    d = p.resolve(replies(p, scores), required_ranges=[("r0", boundary - 3, boundary + 3)])
    assert any(a < boundary < b for a, b in d.packet.entries[1].retained)
    tighter = plan(h, TASK, 1430, layout="fine")
    e = tighter.resolve(replies(tighter, scores))
    with pytest.raises(EvidenceError):
        tighter.verify(e, required_ranges=[("r0", boundary - 3, boundary + 3)])


def test_parallel_calls_cannot_leave_an_orphan_or_enlarge_a_scored_sibling():
    h = (
        Block.call("a", "inspect", "{}"),
        Block.call("b", "inspect", "{}"),
        Block.result("aa", "a", "red " * 2000),
        Block.result("bb", "b", "blue " * 2000),
    )
    p = plan(h, TASK, 1630, layout="fine")
    candidate = p.resolve(replies(p))
    assert all(e.retained for e in candidate.packet.entries)
    assert [e.reason for e in candidate.packet.entries] == [
        "structural",
        "structural",
        "scored",
        "scored",
    ]
    assert all(e.omitted for e in candidate.packet.entries[2:])
    p.verify(candidate)


def test_atomic_receipt_failure_and_preflight_limits():
    p = plan(history(), TASK, 2600)
    graded = replies(p)
    with pytest.raises(JevError):
        p.resolve(graded[:-1])
    with pytest.raises(JevError):
        p.resolve([*graded, graded[0]])
    with pytest.raises(JevError):
        p.resolve([replace(graded[0], body=b"{}"), *graded[1:]])
    with pytest.raises(JevLimitError):
        plan([Block("a", "x" * (9 * 1024 * 1024))], TASK, 4096)


@pytest.mark.parametrize(
    "kind",
    ["wire", "role", "source", "length", "range", "decision", "request", "units", "score", "pin"],
)
def test_independent_recount_and_seals_reject_tampering(kind):
    p = base().plan
    d = p.resolve(replies(p))
    packet = d.packet
    unit = packet.units[0]
    first = next(x for x in packet.entries if x.reason == "scored")
    if kind == "wire":
        packet = replace(packet, stdin=packet.stdin + b" ")
    if kind == "source":
        packet = replace(packet, source="0" * 64)
    if kind == "length":
        packet = replace(packet, after=packet.after + 1)
    if kind in ("role", "range", "units"):
        new = replace(
            first,
            **{
                "role": {"reason": "full"},
                "range": {"retained": ((0, 1),)},
                "units": {"units": ()},
            }[kind],
        )
        packet = replace(packet, entries=tuple(new if x is first else x for x in packet.entries))
    if kind in ("request", "score", "decision"):
        data = {
            "decision": {"decision": "budget"},
            "request": {"transport_key": "x"},
            "score": {"score": 0.0},
        }
        packet = replace(packet, units=(replace(unit, **data[kind]), *packet.units[1:]))
    if kind == "pin":
        h = p.spec.history
        p = plan((replace(h[0], pinned=True), *h[1:]), TASK, 2600, choice_wire=True)
    with pytest.raises(ValueError):
        p.deliver(replace(d, packet=packet))


def test_joint_requires_a_feasible_bound_complement():
    a = base()
    o = joint_offer(a.plan, a.base)
    assert o is not None and len(o.alternatives) > 1
    candidate = next(
        i
        for i in o.alternatives
        if all(u.index != i or u.decision != "selected" for u in a.base.packet.units)
    )
    label = list(o.question.options)[o.alternatives.index(candidate)]
    answer = pick(o.question, label)
    b = joint(a.plan, a.base, answer)
    assert candidate in [x.index for x in b.packet.units if x.decision == "selected"]
    assert b.packet.stdin != a.base.packet.stdin
    Proposal(a.plan, a.base, b, answer).verify()
    with pytest.raises(ValueError):
        joint(a.plan, a.base, pick(o.question, label, tied=True))
    with pytest.raises(ValueError):
        joint(a.plan, a.base, pick(requirements(TASK), "direct"))


@pytest.mark.parametrize("status", ["missing", "partial", "conflicting", "unknown"])
def test_no_acceptance_on_uncertain_or_contradicted_evidence(status):
    proposal = base()
    r = assessment(proposal, last=status)
    assert r.report.requirements[-1].status == status
    with pytest.raises(ValueError):
        Checked(proposal, r).deliver()
    good = assessment(proposal, last="s0")
    assert good.report.state == "estimated_supported"
    assert Checked(proposal, good).deliver() == proposal.deliver()
    with pytest.raises(ValueError):
        Checked(proposal, replace(r, report=good.report)).deliver()


def test_requirements_see_task_only_and_exhaustive_veto_is_local():
    p = base()
    q = requirements(TASK)
    assert b"some text" not in q.request.body
    assert json.loads(json.loads(q.request.body)["state"]["stdin"]) == {"task": TASK}
    r = assessment(p, kind="all", last="s0")
    assert r.report.state == "incomplete" and r.report.gap == "coverage"
    assert assessment(p, "unknown").report.state == "unknown"
    assert Lookup(p, r, Grant(p.plan.source, 1, frozenset({"r1"}))).menu() is None


def test_checked_single_fetch_recounts_tools_charges_displacement_and_checks_again():
    p = base()
    initial = assessment(p)
    permitted = frozenset({"r2", "r3"})
    g = Grant(p.plan.source, 4, permitted)
    gate = Lookup(p, initial, g)
    menu = gate.menu()
    assert menu and all(r.id in permitted and r.end - r.start <= 1536 for r in menu.options)
    store = EvidenceStore()
    store.append(p.plan.spec.history, generation=4)
    selection = pick(menu.question, "read0")
    revised = gate.take(selection, store)
    assert revised and revised.panel.key != p.panel.key
    assert b"fetch_evidence" in revised.panel.stdin and revised.displaced
    assert (
        revised.panel.after
        == count_tokens(revised.panel.stdin.decode()) + count_tokens(revised.panel.schema.decode())
        <= 2600
    )
    with pytest.raises(ValueError):
        gate.take(selection, store)
    with pytest.raises(ValueError):
        Checked(p, initial, revised, initial, g, selection).deliver()
    again = assessment(p, last="s0", panel=revised.panel)
    checked = Checked(p, initial, revised, again, g, selection)
    assert checked.deliver() == (revised.panel.stdin, revised.panel.schema)
    with pytest.raises(ValueError):
        replace(checked, revised=replace(revised, generation=3)).deliver()
    store.revoke()
    with pytest.raises(EvidenceError):
        Lookup(p, initial, g).take(selection, store)


def test_structured_totals_require_all_declared_records():
    text = dumps(dict(count=2, rows=[[1, 2], [2, 7]]))
    h = tuple(transcript(jc, [text, "other " * 3000]))
    p = plan(h, TASK, 720)
    d = p.resolve(replies(p))
    a = Proposal(p, d, d)
    assert exact_totals(a, ["r0"]) == (3, 9)
    with pytest.raises(ValueError):
        exact_totals(a, ["r0", "r1"])


@pytest.mark.parametrize(
    "class_name", ["direct", "time", "exception", "link", "compare", "all", "unknown"]
)
def test_closed_question_workflow_round_trips_all_six_matched_arms(class_name):
    from types import SimpleNamespace

    from research.v05.public import choice
    from research.v06 import longbench as lb
    from research.v06.replay import describe

    proposal = base()
    item = SimpleNamespace(number=17, domain=2, length=1, difficulty=0, task=TASK)
    row = dict(
        i=17,
        d=2,
        l=1,
        h=0,
        arm="intact",
        cpu_ns=1,
        elapsed_ns=2,
        rss=0,
        status="packed",
        reader=digest(choice(proposal.panel.stdin).body),
        audit=proposal.base.seal(),
        **describe(proposal),
    )

    class Script:
        def resolve(self, *args, **kwargs):
            return row, proposal

        def add(self, q, key):
            assert key == digest(q.body)
            return key

        def ask(self, q):
            assert len(q.request.body) <= 22500
            return q.key

        def read(self, p):
            return digest(choice(p.stdin).body)

        def pick(self, q, k):
            assert q.key == k
            if q.purpose == "requirements":
                return pick(q, class_name)
            if q.purpose == "joint":
                return pick(q, "unit0")
            if q.purpose == "fetch":
                assert "evidence" in json.loads(q.request.body)["state"]
                return pick(q, "read0")
            return pick(q, "s0" if b"recovery_result" in q.request.body else "missing")

    script = Script()

    def roundtrip(x):
        return json.loads(json.dumps(x))

    first = roundtrip(
        lb.start(script, script, item, {"intact": row, "fine": dict(row, arm="fine")})
    )
    second = roundtrip(lb.second(script, script, item, first))
    third = roundtrip(lb.third(script, script, item, first, second))
    final = roundtrip(lb.last(script, script, item, first, second, third))
    data = lb.close(script, item, first, final)
    assert [x["arm"] for x in data] == list(lb.ARMS)
    assert data[3]["gate"] != "estimated_supported"
    if class_name in ("unknown", "all"):
        assert all(not r.get("offered") for r in data)
    else:
        for r in data[4:]:
            assert r["fetches"] == 1 and r["gate"] == "estimated_supported"
            assert r["after"] <= proposal.plan.spec.budget
            assert r["reader"] != data[0]["reader"]
