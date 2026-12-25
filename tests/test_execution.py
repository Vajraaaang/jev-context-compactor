"""Fault injection only. Real HTTP/1.1 serialization against an in-memory socket backend."""

import asyncio
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import httpcore2
import pytest
from test_jev_product import notes, reply

from jev_compactor import plan
from research.execution import journal as j
from research.execution.transport import Sender, metrics, transport

GUARD = str(Path(__file__).parent / "guard")
DUMMY = b"test-only"
NOW = 1798066462


def fixed_clock(monkeypatch):
    # Test the historical price window without changing expiry in real execution.
    monkeypatch.setattr(j, "time", SimpleNamespace(time=lambda: NOW, monotonic=time.monotonic))


@pytest.fixture(autouse=True)
def simulated_date(monkeypatch):
    fixed_clock(monkeypatch)


def grant():
    return j.Grant("a" * 64, NOW + 10000, j.HARD + j.FLOOR)


def study(n=1, cap=50_000_000, parallel=1):
    return j.Study("offline", "b" * 64, cap, n, parallel, 600)


def bodies(n):
    return plan(notes(8 * n), "review", 245).requests


def record(req):
    return dict(
        **metrics(req, reply(req)),
        attempt_ns=9,
        wire_ns=5,
        exchange_ns=6,
        connected=False,
        tls_ns=0,
    )


def test_grant_and_v8_hard_limits():
    g = grant()
    v = j.Study(j.V8, j.V8_MANIFEST, 50_000_000, 128, 1, 1800)
    for changes in [
        dict(cap=g.cap + 1),
        dict(available=g.available - 1),
        dict(floor=g.floor - 1),
        dict(rate=42),
        dict(reserve=0),
        dict(deadline=j.PRICE_END + 1),
        dict(cap=True),
    ]:
        with pytest.raises(j.Stop):
            replace(g, **changes)
    for changes in [
        dict(count=129),
        dict(parallel=2),
        dict(cap=v.cap + 1),
        dict(manifest="a" * 64),
        dict(duration=1801),
    ]:
        with pytest.raises(j.Stop):
            replace(v, **changes)
    assert g.cap > j.MAX_ATTEMPTS * j.MAX_CHARGE and g.available - g.cap >= g.floor


def test_reopened_grant_remembers_spending_duplicates_and_cumulative_ceiling(tmp_path):
    path = tmp_path.resolve() / "private"
    a, b = bodies(2)
    g = replace(grant(), cap=j.MAX_CHARGE + 100 * 21 - 1)
    spec = study(cap=j.MAX_CHARGE)
    with j.locked(path, g, create=True) as owner:
        owner.start(spec, [a])
        owner.reserve(a)
        assert owner.liability == j.MAX_CHARGE
        owner.dispatch(a)
        owner.settle(a, record(a))
        assert (owner.spent, owner.liability) == (2100, 0)
        owner.finish(1000, 1000)
    with pytest.raises(j.Stop):
        owner.start(spec, [b])
    with pytest.raises(j.Stop), j.locked(path, replace(g, cap=g.cap + 1)):
        pytest.fail("accepted altered grant")
    with j.locked(path, g) as owner:
        with pytest.raises(j.Stop):
            owner.start(spec, [b])
        other = replace(spec, name="new")
        with pytest.raises(j.Stop):
            owner.start(other, [a])
        owner.start(other, [b])
        with pytest.raises(j.Stop, match="cumulative"):
            owner.reserve(b)
    with j.locked(path, g) as owner:
        assert owner.spent == 2100 and owner.halted


def test_racing_reservations_do_not_exceed_study_ceiling(tmp_path):
    reqs = bodies(4)
    g = grant()
    path = tmp_path.resolve() / "private"
    with j.locked(path, g, create=True) as owner:
        owner.start(study(4, j.MAX_CHARGE * 2, 4), reqs)

        def attempt(r):
            try:
                owner.reserve(r)
            except j.Stop:
                return False
            return True

        with ThreadPoolExecutor(max_workers=4) as pool:
            assert sum(pool.map(attempt, reqs)) == 2
    with j.locked(path, g) as owner:
        assert owner.halted and owner.liability == 2 * j.MAX_CHARGE


@pytest.mark.parametrize("event", ["reserve", "dispatch", "settle", "finish"])
def test_process_exit_recovery_and_process_exclusion(tmp_path, event):
    p = tmp_path.resolve() / "private"
    g = grant()
    cmd = f"""
import os
from pathlib import Path
from research.execution import journal as j
from jev_compactor import Block,plan
from types import SimpleNamespace
j.time = SimpleNamespace(time=lambda: {NOW}, monotonic=j.time.monotonic)
req,=plan([Block(str(i),'healthy') for i in range(8)],'review',230).requests
with j.locked(Path({str(p)!r}),{g!r}) as owner:
    owner.start({study()!r},[req])
    owner.reserve(req)
    if {event!r}=='reserve':os._exit(79)
    owner.dispatch(req)
    if {event!r}=='dispatch':os._exit(79)
    owner.settle(req,dict(answers=[[1,1,0,1,0,0]]*8,input_tokens=100,output_tokens=1,
                          attempt_ns=9,wire_ns=5,exchange_ns=6,connected=False,tls_ns=0))
    if {event!r}=='settle':os._exit(79)
    owner.finish(100,10000)
    os._exit(79)
""".replace("Grant(", "j.Grant(").replace("Study(", "j.Study(")

    def child():
        return subprocess.run(
            [sys.executable, "-c", cmd],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            timeout=10,
            env={"PYTHONPATH": GUARD, "HOME": str(tmp_path)},
        )

    with j.locked(p, g, create=True):
        blocked = child()
        assert blocked.returncode != 0 and b"BlockingIOError" in blocked.stderr
    proc = child()
    assert proc.returncode == 79 and proc.stderr == b"offline guard active\n", proc.stderr
    with j.locked(p, g) as owner:
        assert owner.halted == (event != "finish")
        assert owner.liability == (j.MAX_CHARGE if event in ("reserve", "dispatch") else 0)
        assert owner.spent == (2100 if event in ("settle", "finish") else 0)
        with pytest.raises(j.Stop):
            owner.start(study(), bodies(1))


@pytest.mark.parametrize(
    "fault", ["events", "witness", "rollback", "link", "mode", "torn", "remove"]
)
def test_corruption_refuses_reopen(tmp_path, fault):
    p = tmp_path.resolve() / "private"
    g = grant()
    with j.locked(p, g, create=True) as owner:
        snap = {q: q.read_bytes() for q in p.iterdir()}
        owner.start(study(), bodies(1))
        owner.reserve(bodies(1)[0])
    event = p / "events"
    if fault in ("events", "witness"):
        raw = (p / fault).read_bytes()
        (p / fault).write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    elif fault == "rollback":
        for q, data in snap.items():
            q.write_bytes(data)
    elif fault == "link":
        os.link(event, tmp_path / "alias")
    elif fault == "mode":
        event.chmod(0o644)
    elif fault == "torn":
        with event.open("ab") as out:
            out.write(b"{")
    else:
        event.unlink()
    with pytest.raises((j.Stop, OSError)), j.locked(p, g):
        pytest.fail("opened an invalid record")


def test_failed_persistence_cannot_issue_dispatch(tmp_path, monkeypatch):
    g = grant()
    p = tmp_path.resolve() / "private"
    (req,) = bodies(1)
    with j.locked(p, g, create=True) as owner:
        owner.start(study(), [req])

        def full(fd):
            raise OSError("simulated full disk")

        monkeypatch.setattr(j, "_sync", full)
        with pytest.raises(OSError):
            owner.reserve(req)
        with pytest.raises(j.Stop):
            owner.dispatch(req)
    with pytest.raises(j.Stop), j.locked(p, g):
        pytest.fail("accepted a torn reservation")


def response(raw, status=200, headers=None):
    frame = f"HTTP/1.1 {status} test\r\nContent-Type: application/json\r\n"
    return frame.encode() + (headers or f"Content-Length: {len(raw)}\r\n".encode()) + b"\r\n" + raw


@pytest.mark.parametrize(
    "fault",
    [
        "valid",
        "redirect",
        "rate",
        "auth",
        "status",
        "truncated",
        "oversize",
        "compressed",
        "schema",
        "nan",
        "extra",
        "usage",
        "empty",
        "repeat",
    ],
)
def test_actual_http_boundary_without_network(tmp_path, fault):
    p = tmp_path.resolve() / "private"
    g = grant()
    (req,) = bodies(1)
    raw = reply(req).body
    if fault == "schema":
        raw = b"{}"
    if fault == "nan":
        raw = raw.replace(b'"score": 1', b'"score": NaN')
    if fault == "usage":
        raw = raw.replace(b'"input_tokens": 100', b'"input_tokens": 65537')
    if fault == "extra":
        raw = b'{"model":"bad",' + raw[1:]
    if fault == "oversize":
        raw = b"x" * 128001
    status = {"redirect": 307, "rate": 429, "auth": 401, "status": 503}.get(fault, 200)
    frame = response(raw, status)
    if fault == "truncated":
        frame = frame[:-6]
    if fault == "empty":
        frame = b""
    if fault == "compressed":
        frame = response(raw, headers=b"Content-Encoding: gzip\r\nContent-Length: 10\r\n")
    writes = []

    class Stream(httpcore2.AsyncMockStream):
        async def write(self, buffer, **kwargs):
            writes.append(buffer)

    class Backend(httpcore2.AsyncMockBackend):
        async def connect_tcp(self, **kw):
            return Stream([frame])

    async def run(owner):
        async with transport(1, True) as pool:
            pool._pool._network_backend = Backend([])
            sender = Sender(owner, pool, DUMMY)
            owner.start(study(), [req])
            if fault in ("valid", "repeat"):
                result = await sender(req)
                assert result.body == raw and writes[1] == req.body
                if fault == "repeat":
                    with pytest.raises(j.Stop):
                        await sender(req)
                owner.finish(1_000_000, 100000)
            else:
                with pytest.raises(j.Stop):
                    await sender(req)

    with j.locked(p, g, create=True) as owner:
        asyncio.run(run(owner))
    assert len([chunk for chunk in writes if chunk.startswith(b"POST ")]) == 1
    assert writes[0].startswith(b"POST /v1/systemone HTTP/1.1\r\nHost: api.typesafe.ai")
    assert DUMMY not in (p / "events").read_bytes()
    with j.locked(p, g) as owner:
        if fault in ("valid", "repeat"):
            assert not owner.halted and owner.spent == 2100 and owner.liability == 0
        else:
            assert owner.halted and owner.liability == j.MAX_CHARGE and not owner.spent


def test_permissions_replacement_and_duplicate_dispatch(tmp_path):
    g = grant()
    (req,) = bodies(1)
    p = tmp_path.resolve() / "private"
    with j.locked(p, g, create=True) as owner:
        owner.start(study(), [req])
        with pytest.raises(j.Stop):
            owner.reserve(replace(req, body=req.body + b" "))
        owner.reserve(req)
        with pytest.raises(j.Stop):
            owner.reserve(req)
        owner.dispatch(req)
        with pytest.raises(j.Stop):
            owner.dispatch(req)
    with j.locked(p, g) as inspection:
        assert inspection.liability == j.MAX_CHARGE and inspection.halted
        with pytest.raises(j.Stop):
            inspection.settle(req, record(req))


def test_changed_persistence_after_reservation_blocks_send(tmp_path):
    (req,) = bodies(1)
    p = tmp_path.resolve() / "private"
    with j.locked(p, grant(), create=True) as owner:
        owner.start(study(), [req])
        owner.reserve(req)
        with (p / "witness").open("ab") as f:
            f.write(b"!")
        with pytest.raises(j.Stop):
            owner.dispatch(req)


@pytest.mark.parametrize("mode", ["disconnect", "deadline"])
def test_sender_timeout_or_disconnect_never_allows_resend(tmp_path, mode):
    event = asyncio.Event()
    seen = []

    class Stream(httpcore2.AsyncMockStream):
        async def read(self, *args, **kwargs):
            event.set()
            await asyncio.Event().wait()

        async def aclose(self):
            seen.append("closed")
            await super().aclose()

    class Backend(httpcore2.AsyncMockBackend):
        async def connect_tcp(self, **kw):
            return Stream([])

    (req,) = bodies(1)

    async def run(owner):
        async with transport(1, True) as pool:
            pool._pool._network_backend = Backend([])
            send = Sender(owner, pool, DUMMY, timeout=1)
            owner.start(study(), [req])
            async with asyncio.timeout(4):
                job = asyncio.create_task(send(req))
                await event.wait()
                if mode == "disconnect":
                    job.cancel()
                with pytest.raises(asyncio.CancelledError if mode == "disconnect" else j.Stop):
                    await job
                with pytest.raises(j.Stop):
                    await send(req)
        assert owner.halted and owner.liability == j.MAX_CHARGE and seen
        assert len(owner.studies["offline"]["attempts"]) == 1

    with j.locked(tmp_path.resolve() / "private", grant(), create=True) as owner:
        asyncio.run(run(owner))


def test_frozen_v8_interruption_keeps_every_missing_assignment():
    from dataclasses import asdict

    from research.execution.v8 import SPEC, frozen
    from research.execution.v8_results import analyze

    _, decisions, reqs = frozen()
    assert len(decisions) == 72 and len(reqs) == 128
    req = reqs[0]
    row = dict(
        index=0,
        body=j.sha(req.body),
        digest=req.digest,
        count=req.count,
        started=True,
        failure="connection",
        http=None,
    )
    sample = dict(definition=asdict(SPEC), attempts=[row], complete=False)
    report = analyze(sample)
    assert not report["advance"] and len(report["rows"]) == 64 and len(report["subset"]) == 8
    assert report["totals"]["liability_nano"] == j.MAX_CHARGE
    assert report["contrasts"]["tfidf"]["bounds_pp"] == [-25, 75]
    assert all(x["missing"] == 64 for x in report["contrasts"].values())
    with pytest.raises(j.Stop):
        analyze(dict(sample, complete=True))
    with pytest.raises(j.Stop):
        analyze(dict(sample, attempts=[dict(row, digest="0" * 64)]))


def test_full_v8_dry_wire_checks_only(tmp_path, monkeypatch):
    """Exercise all real request serialization and account gates. No test outcome is saved."""
    from research.execution import owner as host
    from research.execution.v8 import SPEC, execute, frozen

    _, decisions, requests = frozen()
    # Distinct dummy scores are not needed for a framing/safety check.
    frames = [response(reply(req).body) for req in requests]
    writes = []

    class Stream(httpcore2.AsyncMockStream):
        async def write(self, buffer, **kwargs):
            if buffer.startswith(b"{"):
                writes.append(buffer)

    class Backend(httpcore2.AsyncMockBackend):
        async def connect_tcp(self, **kwargs):
            return Stream(frames)

    def isolated(width, reuse):
        pool = transport(width, reuse)
        pool._pool._network_backend = Backend([])
        return pool

    monkeypatch.setattr(host, "transport", isolated)

    async def run(send):
        await execute(decisions, send)

    p = tmp_path.resolve() / "test-only"
    g = grant()
    with j.locked(p, g, create=True) as owner:
        asyncio.run(host.collect(owner, SPEC, requests, run, DUMMY))
        assert writes == [r.body for r in requests] and not frames
        assert owner.spent == 128 * 100 * 21 and not owner.liability
        assert owner.studies[j.V8]["complete"]
    with j.locked(p, g) as owner, pytest.raises(j.Stop):
        asyncio.run(host.collect(owner, SPEC, requests, run, DUMMY))


def test_v8_is_permanently_sealed_without_debit_release(tmp_path, monkeypatch):
    from research.execution import owner as host
    from research.execution import v8, v14
    from research.provenance import DATA

    sealed = (DATA / "jev-v8-measured.json").read_bytes()
    g = grant()
    p = tmp_path.resolve() / "private"
    _, _, reqs = v8.frozen()
    with j.locked(p, g, create=True) as owner:
        owner.start(v8.SPEC, reqs)
        owner.reserve(reqs[0])
        owner.dispatch(reqs[0])
        owner.fail(reqs[0], "invalid_reply", 200)
    with j.locked(p, g) as owner:
        with pytest.raises(j.Stop):
            owner.quarantine_original_rejection(sealed + b"1")
        owner.quarantine_original_rejection(sealed)
        assert owner.spent == 0 and owner.liability == j.MAX_CHARGE
        with pytest.raises(j.Stop):
            owner.start(v8.SPEC, reqs)
        with pytest.raises(j.Stop):
            owner.start(study(), [reqs[0]])
    spec, requests, execute = v14.prepare()
    broken = reply(requests[0]).body.replace(b'"score": 1', b'"score": 2')

    def isolated(width, reuse):
        pool = transport(width, reuse)
        pool._pool._network_backend = httpcore2.AsyncMockBackend([response(broken)])
        return pool

    monkeypatch.setattr(host, "transport", isolated)
    with j.locked(p, g) as owner:
        asyncio.run(host.collect(owner, spec, requests, execute, DUMMY))
        assert owner.liability == j.MAX_CHARGE and owner.spent == 2100
        assert (
            owner.studies[j.V14]["attempts"][0]["result"]["diagnostic"]["stage"] == "distribution"
        )
    with j.locked(p, g) as owner:
        assert owner.liability == j.MAX_CHARGE and owner.spent == 2100 and not owner.halted
        assert not owner.studies[j.V8]["complete"]
        with pytest.raises(j.Stop):
            owner.quarantine_original_rejection(sealed)


def test_diagnostic_does_not_emit_unknown_provider_strings():
    import json

    from research.execution.diagnostic import inspect

    req = bodies(1)[0]
    raw = reply(req)
    obj = json.loads(raw.body)
    obj["answers"]["q3"]["confidence"] = "sensitive"
    obj["unknown"] = "sensitive"
    observed = inspect(req, replace(raw, body=json.dumps(obj).encode()))
    assert observed["usage_valid"] and observed["stage"] == "envelope"
    assert "sensitive" not in str(observed)


def test_distribution_bins_are_constrained_and_precision_sensitive():
    from research.execution.precision import feasible

    assert feasible([0.66, 0.21, 0.09, 0.04], 0.52)
    assert not feasible([0.66, 0.21, 0.09, 0.04], 0.60, residual=True)
    assert not feasible([0.25, 0.25, 0.25, 0.20], 1.45)
    assert not feasible([0.25, 0.25, 0.25, 0.25], 1.501)
    assert feasible([1, 0, 0, 0], 0.02)  # Closed bins intersect exactly at 0.015.
    assert not feasible([1, 0, 0, 0], 0.03)
    assert not feasible([0, 0, 0, 1], 2.97)
    for x in [True, float("nan"), float("inf"), 1.1, -0.01]:
        assert not feasible([x, 0, 0, 0], 0)


def test_diagnostic_refuses_corrupt_reports():
    import copy
    import json

    from research.execution.v15 import acceptable, prepare
    from research.provenance import DATA

    observed = json.loads((DATA / "jev-v14-measured.json").read_bytes())["attempts"][0]["result"][
        "diagnostic"
    ]
    assert acceptable(observed)
    for key in ("keys_match", "usage_valid", "fields_match", "model_match"):
        assert not acceptable(dict(observed, **{key: False}))
    for k, v in (
        ("score", None),
        ("mass_error", 0.04),
        ("mean_error", 0.06),
        ("kind", False),
        ("confidence", 2),
    ):
        data = copy.deepcopy(observed)
        data["cells"][0][k] = v
        assert not acceptable(data)
    spec, reqs, _ = prepare()
    assert len(reqs) == spec.count == len({j.binding(r)[0] for r in reqs})


def test_invalid_score_settles_only_independently_verified_usage_and_halts(tmp_path):
    from research.execution.analysis import accounting

    (req,) = bodies(1)
    p = tmp_path.resolve() / "private"
    g = grant()

    async def run(owner):
        async with transport(1, True) as pool:
            raw = reply(req).body.replace(b'"score": 1', b'"score": 2')
            pool._pool._network_backend = httpcore2.AsyncMockBackend([response(raw)])
            send = Sender(owner, pool, DUMMY)
            owner.start(study(), [req])
            with pytest.raises(j.Stop):
                await send(req)

    with j.locked(p, g, create=True) as owner:
        asyncio.run(run(owner))
    with j.locked(p, g) as owner:
        assert owner.halted and not owner.liability and owner.spent == 2100
        rows = owner.studies["offline"]["attempts"]
        assert "result" not in rows[0] and rows[0]["failure"] == "invalid_reply"
        assert accounting(rows)["cost_nano"] == 2100


def test_checks_precede_every_v16_send_and_singleton_has_no_changed_views():
    from collections import Counter

    from jev_compactor.protocol import load_object
    from research.execution import v16

    spec, requests, _ = v16.prepare()
    assert len(requests) == spec.count == 448
    assert len({j.binding(r)[0] for r in requests}) == 448
    assert sum(r.count for r in requests) == 1792
    counts = Counter()
    options = {}
    for i, c, arm, p in v16.staged():
        offered = [
            s
            for r in p.requests
            for s in load_object(r.body.decode())["state"]["evidence"].values()
        ]
        assert len(offered) == 8 and options.setdefault(i, offered) == offered
        assert all("independent approval remains outstanding" not in s for s in offered)
        if arm == "grouped" and c.variant == "literal":
            counts[c.required[0][0]] += 1
    assert len(options) == 192 and list(counts.values()) == [4] * 8


def test_terminal_rejection_never_releases_verified_usage_or_permits_replay(tmp_path):
    import json

    from research.execution.owner import sanitized

    (req,) = bodies(1)
    p = tmp_path.resolve() / "private"
    g = grant()
    with j.locked(p, g, create=True) as owner:
        owner.start(study(), [req])
        owner.reserve(req)
        owner.dispatch(req)
        owner.fail(
            req,
            "invalid_reply",
            200,
            dict(
                diagnostic=dict(model_match=True, usage_valid=True),
                verified_usage=dict(input_tokens=700, output_tokens=3),
            ),
        )
        raw = json.dumps(sanitized(owner, "offline")).encode()
    with j.locked(p, g) as review:
        with pytest.raises(j.Stop):
            review.retire_settled(raw, "0" * 64)
        review.retire_settled(raw, j.sha(raw))
        assert review.studies["offline"]["terminated"] and review.spent == 700 * 21
        with pytest.raises(j.Stop):
            review.start(replace(study(), name="different"), [req])
    with j.locked(p, g) as final:
        assert final.spent == 700 * 21 and final.liability == 0


def test_v17_plan_and_scheduling_accounting():
    from research.execution.v17 import ARMS, design, prepare
    from research.execution.v17_results import contrast

    spec, reqs, _ = prepare()
    assert spec.count == len(reqs) == 512 and spec.parallel == 4 and all(x.count == 8 for x in reqs)
    scheduled = list(design())
    for start in range(0, 128, 4):
        assert {block.arm for block in scheduled[start : start + 4]} == set(ARMS)
    effect = contrast({i: (1, 2) for i in range(32)})
    assert effect["adjusted_pct"] == [50, 50] and effect["faster"] == 32
    with pytest.raises(j.Stop):
        contrast({i: (1, 2) for i in range(31)})


def test_four_way_diagnostic_dispositions_and_durable_notes(tmp_path):
    from research.execution.v17 import design, prepare, run_block

    spec, reqs, _ = prepare()
    quartet = next(x for x in design() if x.arm == "reuse4")
    frame = response(reply(quartet.requests[0]).body)
    gate = asyncio.Event()

    started = asyncio.Event()

    class Staggered(httpcore2.AsyncMockBackend):
        count = 0

        async def connect_tcp(self, **kw):
            self.count += 1
            if self.count == 4:
                started.set()
            await gate.wait()
            return httpcore2.AsyncMockStream([frame])

    async def run(owner):
        async with transport(4, True) as pool:
            pool._pool._network_backend = Staggered([])
            sender = Sender(owner, pool, DUMMY, width=4)
            owner.start(spec, reqs)
            async with asyncio.timeout(10):
                block = asyncio.create_task(run_block(quartet, sender))
                await started.wait()
                assert sender.peak == 4
                assert owner.liability == 4 * j.MAX_CHARGE
                gate.set()
                await block
        assert owner.spent == 4 * 100 * 21 and owner.liability == 0
        assert len(owner.studies[j.V17]["timings"]) == 1

    with j.locked(tmp_path.resolve() / "private", grant(), create=True) as owner:
        asyncio.run(run(owner))


@pytest.mark.parametrize("stage", ["reserve", "dispatch", "settle"])
def test_cancelled_writer_is_drained_and_never_sends_early(tmp_path, stage, monkeypatch):
    from threading import Event

    (req,) = bodies(1)
    p = tmp_path.resolve() / "private"
    g = grant()
    writes = []

    class Stream(httpcore2.AsyncMockStream):
        async def write(self, buffer, **kwargs):
            writes.append(buffer)

    class Backend(httpcore2.AsyncMockBackend):
        async def connect_tcp(self, **kwargs):
            return Stream([response(reply(req).body)])

    async def run(owner):
        loop = asyncio.get_running_loop()
        entered = asyncio.Event()
        release = Event()
        completed = Event()
        real = getattr(owner, stage)

        def blocked(*args):
            loop.call_soon_threadsafe(entered.set)
            if not release.wait(5):
                raise RuntimeError("unreleased writer")
            real(*args)
            completed.set()

        monkeypatch.setattr(owner, stage, blocked)
        async with transport(1, True) as pool:
            pool._pool._network_backend = Backend([])
            with ThreadPoolExecutor(max_workers=1) as worker:
                send = Sender(owner, pool, DUMMY, writer=worker)
                owner.start(study(), [req])
                task = asyncio.create_task(send(req))
                async with asyncio.timeout(10):
                    await entered.wait()
                    task.cancel()
                    await asyncio.sleep(0)
                    task.cancel()
                    release.set()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                    assert completed.is_set()
                    with pytest.raises(j.Stop):
                        await send(req)
                assert bool(writes) == (stage == "settle")
                assert owner.spent == (2100 if stage == "settle" else 0)
                assert owner.liability == (0 if stage == "settle" else j.MAX_CHARGE)

    with j.locked(p, g, create=True) as owner:
        asyncio.run(run(owner))
    with j.locked(p, g) as owner:
        assert owner.halted


def test_worker_and_direct_latency_arms_are_balanced():
    from research.execution.v19 import ARMS, design, prepare

    spec, reqs, _ = prepare()
    assert len(reqs) == spec.count == 384
    pairs = list(design())
    assert [b.arm for b in pairs[:4]] == [*ARMS, *reversed(ARMS)]
    assert all(
        a.block == b.block and a.arm != b.arm for a, b in zip(pairs[::2], pairs[1::2], strict=True)
    )


@pytest.mark.parametrize("event", ["settle", "fail"])
@pytest.mark.parametrize("mismatch", ["digest", "count"])
def test_terminal_events_require_entire_original_reservation(tmp_path, event, mismatch):
    p = tmp_path.resolve() / "private"
    g = grant()
    (req,) = bodies(1)
    wrong = replace(req, **({"digest": "0" * 64} if mismatch == "digest" else {"count": 1}))
    with j.locked(p, g, create=True) as owner:
        owner.start(study(), [req])
        owner.reserve(req)
        owner.dispatch(req)
        with pytest.raises(j.Stop):
            if event == "settle":
                owner.settle(wrong, record(req))
            else:
                owner.fail(wrong, "timeout", None)
        assert owner.spent == 0 and owner.liability == j.MAX_CHARGE
    with j.locked(p, g) as owner:
        assert owner.halted and owner.spent == 0 and owner.liability == j.MAX_CHARGE
        assert "failure" not in owner.studies["offline"]["attempts"][0]


def test_four_owners_race_and_one_dispatched_body_survives_process_kill(tmp_path):
    from contextlib import ExitStack
    from queue import Queue

    root = tmp_path.resolve() / "shared"
    g = replace(grant(), cap=j.MAX_CHARGE)
    with j.locked(root, g, create=True):
        pass
    script = f"""
from pathlib import Path
from types import SimpleNamespace
from research.execution import journal as j
from jev_compactor import Block,plan
j.time=SimpleNamespace(time=lambda:{NOW},monotonic=j.time.monotonic)
req,=plan([Block(str(i),'event') for i in range(8)],'read',245).requests
print("ready",flush=True)
input()
try:
    with j.locked(Path({str(root)!r}),{g!r}) as owner:
        owner.start(j.Study('offline','b'*64,j.MAX_CHARGE,1,1,600),[req])
        owner.reserve(req)
        owner.dispatch(req)
        print("issued",flush=True)
        input()
except BlockingIOError:
    print("busy",flush=True)
""".replace("Grant(", "j.Grant(")
    with ExitStack() as stack:
        workers = []

        def terminate(child):
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)

        for _ in range(4):
            child = stack.enter_context(
                subprocess.Popen(
                    [sys.executable, "-c", script],
                    cwd=Path(__file__).resolve().parents[1],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env={"PYTHONPATH": GUARD, "HOME": str(tmp_path)},
                )
            )
            stack.callback(terminate, child)
            workers.append(child)
        queue = Queue()

        def collect(child):
            queue.put(child.stdout.readline())

        pool = ThreadPoolExecutor(max_workers=4)
        try:
            for w in workers:
                pool.submit(collect, w)
            assert [queue.get(timeout=10) for _ in workers] == [b"ready\n"] * 4
            for w in workers:
                pool.submit(collect, w)
                w.stdin.write(b"go\n")
                w.stdin.flush()
            assert sorted(queue.get(timeout=10) for _ in workers) == [b"busy\n"] * 3 + [b"issued\n"]
        finally:
            for child in workers:
                terminate(child)
            pool.shutdown()
    with j.locked(root, g) as recovered:
        assert recovered.halted and recovered.liability == j.MAX_CHARGE
        assert len(recovered.studies["offline"]["attempts"]) == 1
        assert recovered.studies["offline"]["attempts"][0]["started"]
        with pytest.raises(j.Stop):
            recovered.start(study(cap=j.MAX_CHARGE), bodies(1))
