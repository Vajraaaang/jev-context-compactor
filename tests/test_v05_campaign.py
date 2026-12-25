"""Offline parent only. All bodies, terms, balances, deadlines and failures are artificial."""

import json
import os
from dataclasses import replace
from hashlib import sha256

import pytest
from test_jev_product import reply

from jev_compactor.jev import build


def module():
    from research.v05 import campaign as c

    return c


def terms(**changes):
    c = module()
    offer = c.Quote(
        endpoint="dummy://score",
        model="jev-1.16.0",
        input_rate=2,
        output_rate=3,
        max_input=1000,
        max_output=10,
        quantum=10,
        prepaid=True,
        exclusive=True,
        auto_topup=False,
        overage=False,
        hold_already_deducted=False,
    )
    policy = c.Policy(
        quote=offer,
        balance=2_000_000_000,
        approved=12500,
        floor=1_880_000_000,
        margin=1_000_000,
        deadline=250,
        parallel=2,
        attempts=21,
        stages=(c.Stage(1, 8000, 19, "1" * 64), c.Stage(2, 4500, 2, "2" * 64)),
    )
    return replace(policy, **changes)


def q(i):
    return build("offline synthetic", [(str(i), b"a" * 32)], b"b" * 32)


def test_full_historical_registry_and_two_balance_envelopes():
    c = module()
    registry = c.consumed()
    assert len(registry) == 6067 and c.V8_BODY in registry
    assert c.HOLD == 2752512
    base = terms(balance=14_600_000_000, approved=14_600_000_000, margin=0)
    assert base.free == 12_717_247_488 and base.quote.reserve == 2030
    free = replace(base, floor=0, zero_floor_approved=True)
    assert free.free == 14_597_247_488
    assert (
        replace(base, quote=replace(base.quote, hold_already_deducted=True)).free == 12_720_000_000
    )
    with pytest.raises(ValueError):
        replace(base, floor=0)
    for key, value in [
        ("parallel", 5),
        ("parallel", True),
        ("attempts", 0),
        ("deadline", 0),
        ("balance", 1),
        ("margin", -1),
        ("approved", 9999),
    ]:
        with pytest.raises(ValueError):
            terms(**{key: value})
    for changes in [
        dict(overage=True),
        dict(auto_topup=True),
        dict(exclusive=False),
        dict(prepaid=False),
        dict(endpoint="https://invalid.invalid"),
        dict(hold_already_deducted=None),
        dict(max_input=True),
        dict(quantum=0),
    ]:
        with pytest.raises(ValueError):
            replace(base.quote, **changes)


def test_settlement_refunds_only_unused_reserve_and_applies_rounding(tmp_path):
    c = module()
    p = terms()
    path = tmp_path.resolve() / "account"
    with c.create(path, p, clock=lambda: 100) as book:
        book.begin(1, "1" * 64)
        assert book.view.remaining == p.free == 12500
        for i in range(15):  # well beyond floor(12500 / 2030) attempts
            r = q(i)
            book.reserve(r, p.quote)
            assert book.view.held == 2030 and book.view.charged == i * 220
            book.dispatch(r, p.quote)
            book.settle(r, reply(r), p.quote)
            assert not book.view.held and book.view.charged == (i + 1) * 220
        assert book.view.attempts == 15 and book.view.remaining == 9200
        anchor = book.anchor
        expected = book.view
    assert c.inspect(path, p, anchor=anchor) == expected
    assert not any(b"offline synthetic" in f.read_bytes() for f in path.iterdir())
    with pytest.raises((FileExistsError, c.Stop)), c.create(path, p, clock=lambda: 101):
        pytest.fail("reused a campaign directory")


def test_unknown_dispatch_blocks_replay_keeps_liability_and_settles_siblings(tmp_path):
    c = module()
    p = terms()
    root = tmp_path.resolve() / "attempt"
    with c.create(root, p, clock=lambda: 100) as b:
        b.begin(1, "1" * 64)
        a, z = q(1), q(2)
        for r in (a, z):
            b.reserve(r, p.quote)
            b.dispatch(r, p.quote)
        with pytest.raises(c.Stop):
            b.settle(a, replace(reply(a), status=429, body=b""), p.quote)
        b.settle(z, reply(z), p.quote)
        assert b.view.halted and b.view.held == 2030 and b.view.charged == 220
        with pytest.raises(c.Stop):
            b.reserve(q(3), p.quote)
        with pytest.raises(c.Stop):
            b.settle(a, reply(a), p.quote)
        mark = b.anchor
        expected = b.view
    assert c.inspect(root, p, anchor=mark) == expected


@pytest.mark.parametrize(
    "fault",
    ["price", "scope", "usage", "malformed", "redirect", "deadline", "timeout", "duplicate"],
)
def test_any_uncertainty_or_closed_body_is_a_hard_stop(tmp_path, fault):
    c = module()
    now = [50]
    p = terms()
    path = tmp_path.resolve() / "denied"
    with c.create(path, p, clock=lambda: now[0]) as b:
        b.begin(1, "1" * 64)
        r = q(0)
        b.reserve(r, p.quote)
        with pytest.raises(c.Stop):
            if fault == "price":
                b.dispatch(r, replace(p.quote, input_rate=3))
            elif fault == "deadline":
                now[0] = 250
                b.dispatch(r, p.quote)
            elif fault == "scope":
                b.dispatch(replace(r, digest="a" * 64), p.quote)
            elif fault == "duplicate":
                b.reserve(replace(r, digest="a" * 64), p.quote)
            else:
                b.dispatch(r, p.quote)
                payload = json.loads(reply(r).body)
                payload["usage"]["input_tokens"] = 1001
                if fault == "timeout":
                    b.fail(r, "timeout")
                else:
                    bad = {
                        "usage": replace(reply(r), body=json.dumps(payload).encode()),
                        "malformed": replace(reply(r), body=b"{"),
                        "redirect": replace(reply(r), status=307),
                    }[fault]
                    b.settle(r, bad, p.quote)
        assert b.view.halted and b.view.held == 2030 and b.view.charged == 0
        with pytest.raises(c.Stop):
            b.reserve(q(1), p.quote)
        mark = b.anchor
    assert c.inspect(path, p, anchor=mark).held == 2030


@pytest.mark.parametrize("point", [1, 2])
def test_disk_failure_in_either_chain_stops_before_attempt(tmp_path, monkeypatch, point):
    c = module()
    p = terms()
    calls = []
    original = c.storage.sync

    def inject(fd):
        calls.append(fd)
        if len(calls) == point:
            raise OSError("injected write fault")
        original(fd)

    with c.create(tmp_path.resolve() / "bad", p, clock=lambda: 100) as b:
        b.begin(1, "1" * 64)
        monkeypatch.setattr(c.storage, "sync", inject)
        with pytest.raises(OSError):
            b.reserve(q(1), p.quote)
        with pytest.raises(c.Stop):
            b.dispatch(q(1), p.quote)
        assert b.view.attempts == 0


@pytest.mark.parametrize(
    "how", ["witness", "event", "rollback", "hardlink", "extra", "permission", "symlink"]
)
def test_crash_custody_and_independent_anchor(tmp_path, how):
    c = module()
    p = terms()
    root = tmp_path.resolve() / "store"
    with c.create(root, p, clock=lambda: 100) as b:
        before = {f: f.read_bytes() for f in root.iterdir()}
        b.begin(1, "1" * 64)
        b.reserve(q(1), p.quote)
        b.dispatch(q(1), p.quote)
        mark = b.anchor
        with pytest.raises((c.Stop, OSError)):
            c.inspect(root, p, anchor=mark)
    view = c.inspect(root, p, anchor=mark)
    assert view.held == 2030 and not view.charged and view.attempts == 1
    leaf = root / "events"
    if how == "witness":
        (root / "witness").write_bytes(b"")
    elif how == "event":
        leaf.write_bytes(leaf.read_bytes()[:-1] + b"?")
    elif how == "rollback":
        for f, raw in before.items():
            f.write_bytes(raw)
    elif how == "hardlink":
        os.link(leaf, tmp_path / "alias")
    elif how == "extra":
        (root / "other").touch()
    elif how == "permission":
        leaf.chmod(0o640)
    elif how == "symlink":
        dest = tmp_path / "redirect"
        leaf.rename(dest)
        leaf.symlink_to(dest)
    with pytest.raises((c.Stop, OSError)):
        c.inspect(root, p, anchor=mark)


def test_historical_body_quarantine_and_stage_admission(tmp_path):
    c = module()
    p = terms()
    with c.create(tmp_path.resolve() / "legacy", p, clock=lambda: 100) as b:
        b.begin(1, "1" * 64)
        for key in (c.V8_BODY, next(iter(c.consumed()))):
            assert not b.available(key)
        with pytest.raises(c.Stop):
            b.begin(2, sha256(b"wrong plan").hexdigest())
        assert not b.view.attempts and b.view.halted


@pytest.mark.parametrize("when", ["dispatch", "settle"])
@pytest.mark.parametrize("chain", [1, 2])
def test_no_artificial_release_on_half_durable_attempt(tmp_path, monkeypatch, when, chain):
    c, p = module(), terms()
    root = tmp_path.resolve() / "fault"
    with c.create(root, p, clock=lambda: 20) as book:
        book.begin(1, "1" * 64)
        r = q(0)
        book.reserve(r, p.quote)
        if when == "settle":
            book.dispatch(r, p.quote)
        old = book.anchor
        sync = c.storage.sync
        calls = []

        def broken(fd):
            calls.append(fd)
            if len(calls) == chain:
                raise OSError("injected sync failure")
            sync(fd)

        monkeypatch.setattr(c.storage, "sync", broken)
        with pytest.raises(OSError):
            if when == "dispatch":
                book.dispatch(r, p.quote)
            else:
                book.settle(r, reply(r), p.quote)
        assert book.view.halted and book.view.charged == 0 and book.view.held == p.quote.reserve
        with pytest.raises(c.Stop):
            book.reserve(q(2), p.quote)
    with pytest.raises(c.Stop):
        c.inspect(root, p, anchor=old)


def test_stages_cannot_recycle_physical_bodies_and_unreconciled_sends(tmp_path):
    c, p = module(), terms()
    with c.create(tmp_path.resolve() / "ok", p, clock=lambda: 10) as b:
        b.begin(1, "1" * 64)
        r = q(9)
        b.reserve(r, p.quote)
        b.dispatch(r, p.quote)
        b.settle(r, reply(r), p.quote)
        b.begin(2, "2" * 64)
        assert b.view.stage_charged == b.view.stage_attempts == 0
        assert b.view.charged == 220 and b.view.remaining == p.free - 220
        with pytest.raises(c.Stop):
            b.reserve(r, p.quote)
        assert b.view.halted
    with c.create(tmp_path.resolve() / "bad", p, clock=lambda: 10) as b:
        b.begin(1, "1" * 64)
        b.reserve(r, p.quote)
        with pytest.raises(c.Stop):
            b.begin(2, "2" * 64)
        assert b.view.halted and b.view.held == p.quote.reserve


@pytest.mark.parametrize(
    "why", ["stage_attempts", "lifetime", "concurrent", "stage_dollars", "deadline", "rollback"]
)
def test_each_limit_is_independent_and_precedes_dispatch(tmp_path, why):
    c, p = module(), terms()
    t = [40]
    if why == "stage_attempts":
        p = replace(p, stages=(replace(p.stages[0], attempts=1),))
    elif why == "lifetime":
        p = replace(p, attempts=1)
    elif why == "stage_dollars":
        p = replace(p, stages=(replace(p.stages[0], cap=2 * p.quote.reserve),))
    with c.create(tmp_path.resolve() / "limits", p, clock=lambda: t[0]) as b:
        b.begin(1, "1" * 64)
        r = q(1)
        b.reserve(r, p.quote)
        b.dispatch(r, p.quote)
        if why == "concurrent":
            b.reserve(q(2), p.quote)
        else:
            b.settle(r, reply(r), p.quote)
        if why == "deadline":
            t[0] = p.deadline
        elif why == "rollback":
            t[0] -= 1
        with pytest.raises(c.Stop):
            b.reserve(q(3), p.quote)
        assert b.view.attempts == 1 and b.view.halted and b.view.remaining >= 0


def test_4_in_flight_partial_settlement_and_exact_output_ceiling(tmp_path):
    c, p = module(), terms()
    p = replace(p, parallel=4, stages=(c.Stage(1, p.free, 16, "1" * 64),))
    path = tmp_path.resolve() / "four"
    with c.create(path, p, clock=lambda: 1) as b:
        b.begin(1, "1" * 64)
        for i in range(4):
            b.reserve(q(i), p.quote)
            b.dispatch(q(i), p.quote)
        assert b.view.held == 4 * p.quote.reserve
        for i in (2, 3, 0):
            r = q(i)
            data = json.loads(reply(r).body)
            data["usage"] = {"input_tokens": p.quote.max_input, "output_tokens": p.quote.max_output}
            b.settle(r, replace(reply(r), body=json.dumps(data).encode()), p.quote)
        assert b.view.charged == 3 * p.quote.reserve and b.view.held == p.quote.reserve
        with pytest.raises(c.Stop):
            b.reserve(q(4), p.quote)
        b.settle(q(1), reply(q(1)), p.quote)
        assert b.view.halted and not b.view.held and b.view.settled == 4
        head = b.anchor
    with pytest.raises(c.Stop):
        c.inspect(path, replace(p, deadline=251), anchor=head)


def test_budget_drift_or_storage_change_between_sync_and_dispatch(tmp_path, monkeypatch):
    c, p = module(), terms()
    path = tmp_path.resolve() / "expired"
    t = [10]
    with c.create(path, p, clock=lambda: t[0]) as b:
        b.begin(1, "1" * 64)
        b.reserve(q(1), p.quote)
        original = c.storage.sync

        def delayed(fd):
            original(fd)
            t[0] = p.deadline

        with monkeypatch.context() as m:
            m.setattr(c.storage, "sync", delayed)
            with pytest.raises(c.Stop, match="expired"):
                b.dispatch(q(1), p.quote)
        assert b.view.held == p.quote.reserve and b.view.halted
    path = tmp_path.resolve() / "changed"
    with c.create(path, p, clock=lambda: 5) as b:
        b.begin(1, "1" * 64)
        b.reserve(q(1), p.quote)
        (path / "witness").write_bytes(b"impersonator")
        with pytest.raises(c.Stop):
            b.dispatch(q(1), p.quote)
        assert b.view.attempts == 0 and b.view.halted


def test_history_rejected_even_when_the_digest_and_scope_are_new(tmp_path, monkeypatch):
    c, p = module(), terms()
    blocked = q(42)
    old = c.consumed()
    monkeypatch.setattr(c, "consumed", lambda: old | {sha256(blocked.body).hexdigest()})
    with c.create(tmp_path.resolve() / "old", p, clock=lambda: 1) as b:
        b.begin(1, "1" * 64)
        with pytest.raises(c.Stop):
            b.reserve(replace(blocked, digest="f" * 64), p.quote)
        assert b.view.halted and b.view.attempts == 0
