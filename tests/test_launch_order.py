"""Invalid environments, cohorts and journals must be silent at the outer boundary."""

import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace

import httpcore2
import pytest
from test_environment_gate import WORKER, seal
from test_execution import DUMMY, NOW, bodies, fixed_clock, grant, study

from research.correction import diagnosis
from research.execution import journal as j
from research.execution import owner, transport, v8
from research.qualification import preflight as gate


def forbidden(*args, **kwargs):
    pytest.fail("crossed a forbidden boundary")


def test_cap_exceeds_grant_leaves_no_start(tmp_path, monkeypatch):
    fixed_clock(monkeypatch)
    root = tmp_path.resolve() / "cap"
    with j.locked(root, replace(grant(), cap=j.MAX_CHARGE), create=True) as book:
        before = {p.name: p.read_bytes() for p in root.iterdir()}
        with pytest.raises(j.Stop):
            book.start(study(cap=j.MAX_CHARGE + 1), bodies(1))
        assert before == {p.name: p.read_bytes() for p in root.iterdir()}
        book.start(study(cap=j.MAX_CHARGE), bodies(1))


@pytest.fixture(scope="module")
def cohort():
    return v8.frozen()[2]


@pytest.mark.parametrize(
    "case", ["time", "cap", "sequence", "scope", "width", "credential", "seen", "old", "storage"]
)
def test_owner_stops_before_opening_pool(case, cohort, tmp_path, monkeypatch):
    root = tmp_path.resolve() / "mock"
    money = grant()
    width = 16
    requests = cohort
    value = DUMMY
    if case == "time":
        money = replace(money, deadline=NOW + v8.SPEC.duration)
    if case == "cap":
        money = replace(money, cap=v8.SPEC.cap - 1)
    if case == "sequence":
        requests = cohort[::-1]
    if case == "scope":
        requests = (*cohort[:-1], replace(cohort[-1], digest="d" * 64))
    if case == "width":
        width = 7
    if case == "credential":
        value = b"other-stand-in"
    fixed_clock(monkeypatch)
    monkeypatch.setattr(owner, "transport", forbidden)
    with j.locked(root, money, create=True) as book:
        if case == "seen":
            book._seen.add(j.sha(requests[-1].body))
        if case == "old":
            book._clock = NOW + 1
        if case == "storage":
            (root / "witness").touch()
            (root / "witness").write_bytes(b"corrupt")
        before = {p.name: p.read_bytes() for p in root.iterdir()}
        with pytest.raises(j.Stop):
            asyncio.run(
                owner.collect(book, v8.SPEC, requests, forbidden, value, protocol_width=width)
            )
        assert {p.name: p.read_bytes() for p in root.iterdir()} == before
        assert not book.studies and not book.liability


def test_time_changed_during_pool_setup_blocks_durable_start(cohort, tmp_path, monkeypatch):
    clock = [NOW]
    monkeypatch.setattr(j, "time", SimpleNamespace(time=lambda: clock[0], monotonic=lambda: 1))
    root = tmp_path.resolve() / "clock"

    def elapsed(width, keep):
        clock[0] += 10000
        return transport.transport(width, keep)

    monkeypatch.setattr(owner, "transport", elapsed)
    with j.locked(root, grant(), create=True) as book:
        with pytest.raises(j.Stop):
            asyncio.run(owner.collect(book, v8.SPEC, cohort, forbidden, DUMMY))
        assert not book.studies and {p.name for p in root.iterdir()} == {"events", "witness"}


def test_default_research_pool_cannot_connect_or_receive_a_live_credential():
    async def run():
        async with transport.transport(1, True) as pool:
            assert isinstance(pool._pool._network_backend, httpcore2.AsyncMockBackend)
            with pytest.raises(j.Stop):
                transport.Sender(None, pool, b"other-stand-in")
            pool._pool._network_backend = object()
            with pytest.raises(j.Stop):
                transport.Sender(None, pool, DUMMY)

    asyncio.run(run())


def test_v63_closed_before_any_original_assignment(monkeypatch):
    monkeypatch.setattr(diagnosis, "capture", forbidden)
    monkeypatch.setattr(diagnosis.agent, "read", forbidden)
    monkeypatch.setattr(diagnosis.v57, "metadata", forbidden)
    for route in [diagnosis.analyze, diagnosis.catalog, diagnosis.switch, diagnosis.attribution]:
        with pytest.raises(gate.Rejected):
            route()
    args = seal(gate.environment(WORKER))
    raw = json.dumps(json.loads(args["raw"]) | {"id": "v63-retrospective"}).encode()
    with pytest.raises(gate.Rejected, match="closed"):
        gate.run(**(args | dict(study="v63-retrospective", raw=raw, seal=gate.digest(raw))))


def test_gate_checks_before_import_and_issues_one_invocation(monkeypatch):
    args = seal(gate.environment(WORKER))
    args.pop("entry")
    reads = []
    monkeypatch.setattr(diagnosis, "catalog", lambda: reads.append("opened"))
    monkeypatch.setattr(diagnosis, "switch", lambda: None)
    monkeypatch.setattr(diagnosis, "attribution", lambda: None)
    assert hasattr(gate, "launch")
    with monkeypatch.context() as patch:
        patch.setattr(gate, "import_module", forbidden)
        with pytest.raises(gate.Rejected):
            gate.launch(**(args | dict(seal="0" * 64)))
        stale = json.loads(args["raw"])
        stale["environment"]["lock"] = "0" * 64
        raw = json.dumps(stale).encode()
        with pytest.raises(gate.Rejected):
            gate.launch(**(args | dict(raw=raw, seal=gate.digest(raw))))
    assert reads == []
    gate.launch(**args)
    with pytest.raises(gate.Rejected):
        diagnosis.analyze()
    assert reads == ["opened"]


def test_a_worker_cannot_reenter_after_consuming_its_permit(monkeypatch):
    args = seal(gate.environment(WORKER))

    def repeat():
        with pytest.raises(gate.Rejected, match="nested"):
            gate.run(**args)

    monkeypatch.setattr(diagnosis, "catalog", repeat)
    monkeypatch.setattr(diagnosis, "switch", lambda: None)
    monkeypatch.setattr(diagnosis, "attribution", lambda: None)
    gate.run(**args)


def test_environment_rechecked_after_import(monkeypatch):
    args = seal(gate.environment(WORKER))
    args.pop("entry")
    source = gate._file

    def corrupt_on_import(_name):
        def stale(p):
            data = source(p)
            return data + b"!" if p.name == "sitecustomize.py" else data

        monkeypatch.setattr(gate, "_file", stale)
        return diagnosis

    monkeypatch.setattr(gate, "import_module", corrupt_on_import)
    monkeypatch.setattr(diagnosis, "catalog", forbidden)
    with pytest.raises(gate.Rejected, match="mismatch"):
        gate.launch(**args)


def test_offline_guard_refuses_credential_bridges_without_loading_them(tmp_path):
    from test_offline import run

    for event, name in [
        ("import", "keyring.backends.macOS"),
        ("import", "Security"),
        ("ctypes.dlsym/handle", "SecKeychainFindGenericPassword"),
        ("ctypes.dlsym", "SecItemCopyMatching"),
    ]:
        run(tmp_path, "-c", f"import sys; sys.audit({event!r}, {name!r})", expected=91)
