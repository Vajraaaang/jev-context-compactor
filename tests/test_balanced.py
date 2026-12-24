"""Character and size boundaries for V66 using development-only inputs."""

from dataclasses import replace

import pytest

from jev_compactor import Block, JevError
from research.correction import comparison as c
from research.correction.exercises import artificial


def volume():
    from research.correction import volume

    return volume


def test_balanced_halves_intersect_the_unicode_boundary_and_cover_every_byte():
    v = volume()
    raw = "ø🐈中" * 1501
    name = "p"
    rows = (Block.call(name, "record", "{}"), Block.result("o", name, raw))
    a, b = v.parts(raw.encode())
    assert a[0] == 0 and b[1] == len(raw.encode())
    assert 128 <= a[1] - b[0] <= 134
    for i, j in (a, b):
        assert raw.encode()[i:j].decode()
    p = v.balanced(c.Case(rows, "audit", 200000))
    assert p.requests == () and p.resolve([]).after == p.before


def test_new_layout_never_packs_before_every_response():
    v = volume()
    case = v.trace(57, 13137, 8)[0]
    p = v.balanced(case)
    c.verify_wire(p)
    assert len(p.indices) == 16
    assert all(len(r.body) <= 24000 for r in p.requests)
    with pytest.raises(JevError):
        p.resolve(artificial(r) for r in p.requests[:-1])
    older = c.prepare("T+", case)
    with pytest.raises(JevError):
        p.resolve(artificial(r) for r in older.requests)
    packet = p.resolve(artificial(r) for r in p.requests)
    p.verify(packet)
    prior = p.requests
    p.requests = (replace(prior[0], body=prior[0].body.replace(b"ok", b"NO")), *prior[1:])
    with pytest.raises(ValueError):
        c.verify_wire(p)


def test_balanced_graph_covers_every_order():
    v = volume()
    rows = v.positions(77, ("arrivals", "arrivals", "sent", "delivered"))
    assert len(rows) == 6 and sorted(r["position"] for r in rows) == [0, 0, 1, 1, 2, 2]
    assert sum(r["newest"] for r in rows) == 2 and all(r["bm25"] for r in rows)
    misleading = v.positions(77, ("arrivals", "sent", "delivered", "arrivals"))
    assert all(r["rank"]["bm25"] > 1 for r in misleading)
