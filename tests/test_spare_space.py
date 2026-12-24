"""Only small, unassigned development inputs."""

import json
from dataclasses import replace

import pytest

from jev_compactor import Block, JevError
from research.correction import comparison as c
from research.correction.exercises import artificial
from research.correction.wire import compact_body


def module():
    from research.correction import fill

    return fill


def test_fills_every_byte_without_changing_question_or_visible_record():
    m = module()
    cases = m.stream(41, False, 16, 8)
    p = m.prepare(cases[0])
    c.verify_wire(p)
    assert len(p.requests) < 16 and len(p.views) == 16
    assert len(p.indices) > 16
    for q in p.requests:
        evidence = json.loads(q.body)["state"]["evidence"]
        assert q.body == compact_body(cases[0].task, list(evidence.values()))
    with pytest.raises(JevError):
        p.resolve(artificial(q) for q in p.requests[:-1])
    out = p.resolve(artificial(q) for q in p.requests)
    p.verify(out)
    assert out.native.coverage.scored == len(p.indices)
    a = c.prepare("A", cases[0])
    assert out.stdin == a.resolve(artificial(q) for q in a.requests).stdin
    next_plan = m.prepare(cases[1])
    assert p.requests == next_plan.requests[: len(p.requests)]
    assert set(next_plan.requests).isdisjoint(m.prepare(cases[2]).requests)
    assert next_plan.requests == m.prepare(cases[3]).requests


def test_no_pressure_and_invalid_domain_are_explicit():
    m = module()
    case = m.stream(43, True, 8, 8)[0]
    full = m.prepare(replace(case, cap=1000000))
    assert not full.requests and full.resolve([]).after == full.before
    for change in [
        dict(cap=350),
        dict(history=(*case.history, Block("x", "unregistered"))),
        dict(links=c.Links((), ())),
    ]:
        with pytest.raises(ValueError):
            m.prepare(replace(case, **change))


def test_midpoint_exposure_is_lossless_with_escapes():
    m = module()
    case = m.stream(47, False, 8, 8)[0]
    for content in ("測🙂" * 1900, 'note "long"\t\n' * 750):
        h = list(case.history)
        for i in range(2, len(h), 2):
            h[i] = replace(h[i], text=content)
        p = m.prepare(replace(case, history=tuple(h)))
        c.verify_wire(p)
        assert all(q.count <= 8 and len(q.body) <= 24000 for q in p.requests)


def test_profile_honors_tight_session_lifetime():
    from jev_compactor import JevLimitError
    from research.correction.exercises import profile

    m = module()
    with pytest.raises(JevLimitError):
        profile("fill", m.stream(14, False, 8, 8), request_limit=1)
