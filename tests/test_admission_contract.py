"""No external I/O. Bad requests must leave even the start markers unchanged."""

import json
from dataclasses import replace

import pytest
from test_execution import bodies, fixed_clock, grant, study

from jev_compactor.protocol import dumps
from research.execution import journal as j


def malformed(req, case):
    data = json.loads(req.body)
    if case == "understated":
        return replace(req, count=1)
    if case == "malformed":
        return replace(req, body=b"{")
    if case == "model":
        data["model"] = "unknown"
    elif case == "keys":
        data["questions"]["extra"] = data["questions"].pop("q2")
    elif case == "surplus":
        data["state"]["evidence"]["q8"] = "surplus"
    elif case == "mixed":
        data["questions"]["q0"]["type"] = "choice"
    elif case == "criteria":
        data["questions"]["q0"]["criteria"] = ["irrelevant"]
    elif case == "private":
        data["state"]["required_ranges"] = []
    elif case == "duplicate":
        return replace(req, body=b'{"model":"unknown",' + req.body[1:])
    elif case == "empty":
        data["questions"]["q0"]["instructions"] = ""
    elif case == "dialect":
        data["state"]["evidence"]["q0"] = {"embedded": True}
    elif case == "bytes":
        return replace(req, body=b"x" * 24001)
    else:
        raise AssertionError("unhandled case")
    return replace(req, body=dumps(data).encode())


@pytest.mark.parametrize(
    "case",
    [
        "understated",
        "malformed",
        "model",
        "keys",
        "surplus",
        "mixed",
        "criteria",
        "private",
        "duplicate",
        "empty",
        "dialect",
        "bytes",
        "digest",
    ],
)
def test_full_batch_checked_before_marker(tmp_path, monkeypatch, case):
    fixed_clock(monkeypatch)
    directory = tmp_path.resolve() / "empty"
    a, b = bodies(2)
    bad = replace(b, digest=a.digest) if case == "digest" else malformed(b, case)

    def state():
        return {p.name: p.read_bytes() for p in directory.iterdir()}

    with j.locked(directory, grant(), create=True) as book:
        baseline = state()
        with pytest.raises(j.Stop):
            book.start(study(2), [a, bad])
        assert state() == baseline and not book.studies and not book.liability and not book.halted
        book.start(study(2), [a, b])
        assert list(book.studies) == ["offline"]


def test_choice_role_checked_before_durability(tmp_path, monkeypatch):
    from test_actions import packet

    fixed_clock(monkeypatch)
    directory = tmp_path.resolve() / "check"
    r = packet()
    s = j.Study(j.V21, "a" * 64, 80_000_000, 1, 4, 1200)
    with j.locked(directory, grant(), create=True) as z:
        with pytest.raises(j.Stop):
            z.start(s, bodies(1))
        with pytest.raises(j.Stop):
            z.start(study(), [r])
        frame = json.loads(r.body)
        frame["state"]["schema"] = "{}"
        with pytest.raises(j.Stop):
            z.start(s, [replace(r, body=dumps(frame).encode())])
        assert not z.studies and not z._seen
        z.start(s, [r])


def test_protocol_and_lifetime_limits_apply_to_every_position(monkeypatch, tmp_path):
    import itertools

    fixed_clock(monkeypatch)
    with j.locked(tmp_path.resolve() / "journal", grant(), create=True) as book:
        (r,) = bodies(1)
        for limit in (7, 0, True, 16.0, 17):
            with pytest.raises(j.Stop):
                book.start(study(), [r], protocol_width=limit)
        with pytest.raises(j.Stop):
            book.start(replace(study(), name=j.V56), [r])
        with pytest.raises(j.Stop):
            book.start(study(), itertools.repeat(r))
        assert not book.studies and not book.liability
        book.start(study(), [r], protocol_width=8)


def test_owner_checks_before_transport_or_journal(monkeypatch):
    import asyncio

    from research.execution import owner

    def forbidden(*args, **kwargs):
        pytest.fail("opened transport or executed a study before preflight")

    monkeypatch.setattr(owner, "transport", forbidden)
    (req,) = bodies(1)
    with pytest.raises(j.Stop):
        asyncio.run(owner.collect(None, study(), [replace(req, count=1)], forbidden, b"test-only"))


def test_manifest_binds_actual_sequence():
    from research.execution import agent, v57

    doc, seq = v57.metadata()
    with pytest.raises(j.Stop, match="sequence"):
        agent.freeze(57, (doc, seq[::-1]))
    assert j.preflight(*agent.freeze(57, (doc, seq)))[0] == seq


def test_preflight_that_outlives_deadline_has_no_marker(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from test_execution import NOW

    clock = [NOW]
    monkeypatch.setattr(j, "time", SimpleNamespace(time=lambda: clock[0], monotonic=lambda: 1))
    root = tmp_path.resolve() / "clock"
    (r,) = bodies(1)

    def crossing():
        yield r
        clock[0] += 10_000

    with j.locked(root, grant(), create=True) as z:
        with pytest.raises(j.Stop):
            z.start(study(), crossing())
        assert not z.studies and {p.name for p in root.iterdir()} == {"events", "witness"}
