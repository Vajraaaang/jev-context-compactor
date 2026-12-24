"""The guard must finish verification before the first possible assignment read."""

import json
from pathlib import Path

import pytest

from research.correction import diagnosis
from research.qualification import bfcl, inventory, q2
from research.qualification import preflight as gate

WORKER = "research/correction/diagnosis.py"
REVISION = "a" * 40


def seal(env):
    raw = json.dumps(
        dict(
            id="synthetic",
            implementation=REVISION,
            worker=WORKER,
            scope="offline-project",
            environment=env,
        ),
        sort_keys=True,
    ).encode()
    return dict(
        raw=raw,
        seal=gate.digest(raw),
        study="synthetic",
        worker=WORKER,
        revision=REVISION,
        entry=diagnosis.analyze,
    )


def test_read_only_after_all_fingerprints_match(monkeypatch):
    reads = []
    monkeypatch.setattr(diagnosis, "catalog", lambda: reads.append("opened"))
    monkeypatch.setattr(diagnosis, "switch", lambda: None)
    monkeypatch.setattr(diagnosis, "attribution", lambda: None)
    env = gate.environment(WORKER)
    for name in env:
        for bad in ({**env, name: "wrong"}, {k: v for k, v in env.items() if k != name}):
            with pytest.raises(gate.Rejected):
                gate.run(**seal(bad))
            assert not reads
    stale = json.loads(Path("evidence/bfcl-q2-plan.json").read_bytes())["environment"]
    for name in ["library", "lock"]:
        with pytest.raises(gate.Rejected, match="mismatch"):
            gate.run(**seal({**env, name: stale[name]}))
    correct = seal(env)
    for change in [
        dict(seal="f" * 64),
        dict(study="inventory-p1"),
        dict(revision="f" * 40),
        dict(entry=diagnosis.catalog),
        dict(worker="../outside.py"),
    ]:
        with pytest.raises(gate.Rejected):
            gate.run(**(correct | change))
    assert not reads
    gate.run(**correct)
    assert reads == ["opened"]


def test_stale_program_or_actual_files_refused_before_access(monkeypatch):
    contract = seal(gate.environment(WORKER))
    monkeypatch.setattr(diagnosis, "catalog", lambda: pytest.fail("unexpected input access"))
    actual = gate._file
    for target in [
        "uv.lock",
        "engine.py",
        "diagnosis.py",
        "preflight.py",
        "o200k_base.tiktoken.gz",
    ]:

        def corrupt(p, name=target):
            data = actual(p)
            return data + b"changed" if p.name == name else data

        monkeypatch.setattr(gate, "_file", corrupt)
        with pytest.raises(gate.Rejected, match="mismatch"):
            gate.run(**contract)
    monkeypatch.setattr(gate, "_file", actual)
    with pytest.raises(gate.Rejected):
        gate.environment("research/qualification/../q2.py")
    with pytest.raises(gate.Rejected):
        gate.run(**contract, dependencies=("jsonschema",))


@pytest.mark.parametrize("key", ["q1", "q2", "p1", "t1"])
def test_closed_dispatchers_refuse_before_traversal(key):
    class Untouchable:
        def __getattribute__(self, name):
            pytest.fail("observed closed inventory")

        def __iter__(self):
            pytest.fail("enumerated closed inventory")

        def __getitem__(self, key):
            pytest.fail("read closed inventory")

    obj = Untouchable()
    with pytest.raises(ValueError, match="closed inventory"):
        if key in ("q1", "q2"):
            (bfcl if key == "q1" else q2).run(obj, obj, lambda: pytest.fail())
        else:
            inventory.assess(key, obj)
