"""Scale down only the simulated journal. The real checkpoint is tested from public receipts."""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_execution import NOW, bodies, grant, record, study

from research.execution import audit
from research.execution import journal as j

TERMS = Path("evidence/grant-amendment-v2.json").read_bytes()


def test_public_checkpoint():
    d = json.loads(TERMS)
    assert j.sha(TERMS) == j.AMENDMENT
    assert j.sha(Path("evidence/independent-usage.json").read_bytes()) == d["checkpoint_sha256"]
    ids = sorted(
        a["body"]
        for v in audit.CAMPAIGNS + audit.FOLLOW_UP
        for a in audit.measurement(v)["attempts"]
    )
    assert j.sha(j.dumps(ids).encode()) == j.CONSUMED
    assert (len(set(ids)), d["confirmed_nano"], d["held_nano"]) == j.CHECKPOINT
    assert d["deadline"] == j.GRANT_DEADLINE
    assert d["limit"] == j.AMENDED_LIMIT and d["original_limit"] == j.MAX_ATTEMPTS
    assert j.AMENDED_LIMIT - len(ids) == d["additional"] == 4625
    assert (
        sum(j.CHECKPOINT[1:]) + d["additional"] * j.MAX_CHARGE
        == d["worst_cumulative_nano"]
        < j.HARD
    )


@pytest.fixture
def prior(tmp_path, monkeypatch):
    path = tmp_path.resolve() / "private"
    g = replace(grant(), deadline=j.GRANT_DEADLINE)
    clock = [NOW]
    monkeypatch.setattr(j, "time", SimpleNamespace(time=lambda: clock[0], monotonic=lambda: 1))
    a = bodies(1)[0]
    monkeypatch.setattr(j, "CHECKPOINT", (1, 2100, 0))
    monkeypatch.setattr(j, "CONSUMED", j.sha(j.dumps([j.sha(a.body)]).encode()))
    monkeypatch.setattr(j, "MAX_ATTEMPTS", 2)
    monkeypatch.setattr(j, "AMENDED_LIMIT", 3)
    with j.locked(path, g, create=True) as owner:
        with pytest.raises(j.Stop):
            owner.amend(TERMS)
        owner.start(study(), [a])
        owner.reserve(a)
        owner.dispatch(a)
        owner.settle(a, record(a))
        owner.finish(1, 1)
    return path, g, clock


def review(z, **kwargs):
    values = dict(
        at=NOW,
        price_nano=21,
        prepaid_remaining_nano=z.grant.available - z.spent,
        prepaid_only=True,
        exclusive=True,
    )
    z.review_terms(**(values | kwargs))


def test_exact_single_transition_and_reopen(prior):
    path, g, _ = prior
    a, b, c = bodies(3)
    nxt = replace(study(2, parallel=2), name="next")
    old = [(path / name).read_bytes() for name in ("events", "witness")]
    with j.locked(path, g) as z:
        assert not z.amended and z.remaining_attempts == 1
        with pytest.raises(j.Stop):
            z.start(nxt, [b, c])
        with pytest.raises(j.Stop):
            z.amend(TERMS + b" ")

        def transition(_):
            try:
                z.amend(TERMS)
                return True
            except j.Stop:
                return False

        with ThreadPoolExecutor(2) as threads:
            assert sum(threads.map(transition, range(2))) == 1
        assert z.remaining_attempts == 2
    for name, prefix in zip(("events", "witness"), old, strict=True):
        assert (path / name).read_bytes().startswith(prefix)
    with j.locked(path, g) as z:
        assert z.amended and z.spent == 2100
        with pytest.raises(j.Stop):
            z.amend(TERMS)
        with pytest.raises(j.Stop):
            z.start(nxt, [b, c])
        review(z)
        with pytest.raises(j.Stop, match="duplicate"):
            z.start(nxt, [a, b])
        z.start(nxt, [b, c])
        with ThreadPoolExecutor(2) as threads:
            list(threads.map(z.reserve, [b, c]))
        assert z.remaining_attempts == 0 and z.liability == 2 * j.MAX_CHARGE
        for r in (c, b):
            z.dispatch(r)
            z.settle(r, record(r))
        z.finish(1, 1)
    with j.locked(path, g) as z:
        assert z.remaining_attempts == 0 and z.spent == 6300
        review(z)
        with pytest.raises(j.Stop):
            z.start(replace(study(), name="more"), [bodies(4)[3]])


@pytest.mark.parametrize("cut", [0, 1, 2])
def test_torn_amendment_latches_stop(prior, monkeypatch, cut):
    path, g, _ = prior
    with j.locked(path, g) as z:
        write = os.write

        def torn(fd, raw):
            nonlocal cut
            cut -= 1
            return write(fd, raw[:-1] if cut < 0 else raw)

        with monkeypatch.context() as m:
            m.setattr(os, "write", torn)
            with pytest.raises(j.Stop):
                z.amend(TERMS)
        with pytest.raises(j.Stop):
            z.amend(TERMS)
    with pytest.raises(j.Stop), j.locked(path, g):
        pytest.fail("torn transition admitted")


def test_killed_after_marker(prior):
    path, g, _ = prior
    # The subprocess dies between a durable marker and the append.
    source = """import os,sys
from pathlib import Path
from research.execution import journal as j
p=Path(sys.argv[1])
fd=os.open(p/j.MARKER,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
os.write(fd,bytes.fromhex(j.AMENDMENT))
j._sync(fd)
os._exit(79)"""
    assert (
        subprocess.run(
            [sys.executable, "-c", source, path],
            cwd=Path(__file__).resolve().parents[1],
            env={"PYTHONPATH": str(Path(__file__).parent / "guard")},
            check=False,
        ).returncode
        == 79
    )
    with pytest.raises(j.Stop), j.locked(path, g):
        pytest.fail("orphan marker accepted")


def test_lower_credit_changed_conditions_and_expiry(prior):
    path, g, clock = prior
    b = bodies(2)[1]
    nxt = replace(study(), name="next")
    with j.locked(path, g) as z:
        z.amend(TERMS)
        for bad in (
            dict(at=NOW - 1),
            dict(at=NOW + 1),
            dict(price_nano=42),
            dict(prepaid_only=False),
            dict(exclusive=False),
            dict(prepaid_remaining_nano=True),
        ):
            review(z)
            with pytest.raises(j.Stop):
                review(z, **bad)
            with pytest.raises(j.Stop):
                z.start(nxt, [b])
        review(z, prepaid_remaining_nano=g.floor + j.MAX_CHARGE - 1)
        with pytest.raises(j.Stop):
            z.start(nxt, [b])
        review(z, prepaid_remaining_nano=g.floor + j.MAX_CHARGE)
        z.start(nxt, [b])
        z.reserve(b)
        clock[0] += j.REVIEW_WINDOW
        with pytest.raises(j.Stop):
            z.dispatch(b)
        assert z.liability == j.MAX_CHARGE
    with j.locked(path, g) as z:
        assert z.halted and z.liability == j.MAX_CHARGE


def test_marker_mutation_and_rollback(prior):
    path, g, clock = prior
    with j.locked(path, g) as z:
        z.amend(TERMS)
        review(z)
        clock[0] -= 1
        with pytest.raises(j.Stop):
            z.start(replace(study(), name="next"), [bodies(2)[1]])
        (path / j.MARKER).write_bytes(bytes(32))
        with pytest.raises(j.Stop):
            z._check()
    with pytest.raises(j.Stop), j.locked(path, g):
        pytest.fail("accepted altered marker")


def test_width_mismatch_precedes_durable_start(tmp_path, monkeypatch):
    monkeypatch.setattr(j, "time", SimpleNamespace(time=lambda: NOW, monotonic=lambda: 1))
    path = tmp_path.resolve() / "private"
    with j.locked(path, grant(), create=True) as z:
        r = replace(bodies(1)[0], count=9)
        with pytest.raises(j.Stop, match="width"):
            z.start(study(), [r])
        assert not z.studies and set(os.listdir(path)) == {"events", "witness"}
        with pytest.raises(j.Stop):
            z.start(replace(study(), name=j.V54), [bodies(1)[0]])
    assert j.question_limit(j.V54) == 8 and j.question_limit(j.V57) == 16


def test_only_exact_empty_failure_can_be_archived(tmp_path):
    raw = Path("evidence/agent-v54-measured.json").read_bytes()
    spec = j.Study(**json.loads(raw)["definition"])
    path = tmp_path.resolve() / "private"
    with j.locked(path, grant(), create=True) as z:
        # Synthetic in-memory terminal event at the recorded, sanitized checkpoint.
        z._apply(dict(event="start", study=json.loads(raw)["definition"], start=NOW))
        z._amended_at = NOW
        z._withheld = j.MAX_CHARGE
        z.spent = 201873147
        z.halted = True
        before = list(audit.CAMPAIGNS + audit.FOLLOW_UP)
        records = [audit.measurement(v) for v in before] + [
            json.loads(Path(f"evidence/agent-v{v}-measured.json").read_bytes()) for v in (52, 53)
        ]
        z._seen = {r["body"] for s in records for r in s["attempts"]}
        with pytest.raises(j.Stop):
            z.archive_empty_v54(raw + b" ")
        z._pending["x"] = {}
        with pytest.raises(j.Stop):
            z.archive_empty_v54(raw)
        z._pending.clear()
        z.studies[spec.name]["attempts"].append({})
        with pytest.raises(j.Stop):
            z.archive_empty_v54(raw)
        z.studies[spec.name]["attempts"].clear()
        history = z._seen.copy()
        z.archive_empty_v54(raw)
        assert (
            z.studies[spec.name]["terminated"]
            and z._seen == history
            and z.liability == j.MAX_CHARGE
            and z.spent == 201873147
        )
        with pytest.raises(j.Stop):
            z.archive_empty_v54(raw)
