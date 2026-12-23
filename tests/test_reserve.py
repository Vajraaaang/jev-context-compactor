import json
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from pilot import reserve
from pilot.adapter import Stop
from pilot.reserve import DEV, DOLLAR, FLOOR, MAX_SEND, record


def plan(**opts):
    return {
        "balance": 12 * DOLLAR,
        "limits": {"dev1": DEV, "dev2": DEV},
        "rate": 42,
        "valid_until": int(time.time()) + 3600,
        **opts,
    }


def test_exact_global_limit_one_over_and_balance_floor(tmp_path):
    assert MAX_SEND == 2_752_512 and FLOOR == 10_000_000
    for left in (MAX_SEND, MAX_SEND - 1, 0):
        with record(tmp_path / str(left), create=True, **plan(balance=left + FLOOR)) as log:
            if left == MAX_SEND:
                log.reserve("dev1", "one")
                assert log.totals() == (0, MAX_SEND)
                log.settle("one", 65536)
                assert log.totals() == (MAX_SEND, 0)
            with pytest.raises(Stop):
                log.reserve("dev1", "over")
            assert sum(log.totals()) <= left


def test_group_boundary_and_no_double_count(tmp_path):
    opts = plan(limits={"dev1": MAX_SEND + 42, "dev2": MAX_SEND - 1})
    with record(tmp_path / "p", create=True, **opts) as log:
        log.reserve("dev1", "a")
        log.settle("a", 1)
        log.reserve("dev1", "b")
        assert log.totals() == (42, MAX_SEND)
        log.settle("b", 2)
        with pytest.raises(Stop):
            log.reserve("dev2", "x")
        with pytest.raises(Stop):
            log.reserve("dev1", "c")
        assert log.totals() == (126, 0)


def test_concurrent_admission_with_four_millidollars(tmp_path):
    barrier = Barrier(2)
    with record(tmp_path / "p", create=True, **plan(balance=FLOOR + 4_000_000)) as log:

        def reserve_one(index):
            barrier.wait(timeout=5)
            try:
                log.reserve("dev1", str(index))
                return True
            except Stop:
                return False

        with ThreadPoolExecutor(2) as pool:
            assert sum(pool.map(reserve_one, [1, 2])) == 1
        assert log.totals() == (0, MAX_SEND)


def test_no_fifth_pending_request_or_second_group(tmp_path):
    for other in ("dev1", "dev2"):
        with record(tmp_path / other, create=True, **plan()) as log:
            n = 4 if other == "dev1" else 1
            for i in range(n):
                log.reserve("dev1", str(i))
            with pytest.raises(Stop):
                log.reserve(other, "excess")
            assert log.totals() == (0, n * MAX_SEND)


def test_exclusive_owner_and_crash_before_or_after_dispatch(tmp_path):
    opts = plan()
    for phase in ("before", "after"):
        target = tmp_path / phase
        delivered = []
        with pytest.raises(InterruptedError), record(target, create=True, **opts) as log:
            with pytest.raises(BlockingIOError), record(target, **opts):
                pytest.fail("double owner")
            log.reserve("dev1", "attempt-001")
            if phase == "after":
                delivered.append("attempt-001")
            raise InterruptedError
        with pytest.raises(Stop):
            log.reserve("dev1", "after-close")
        with record(target, **opts) as resumed:
            assert resumed.totals() == (0, MAX_SEND)
            with pytest.raises(Stop):
                resumed.reserve("dev1", "another")
            assert len(delivered) == int(phase == "after")


def test_duplicate_attempts_and_settlements(tmp_path):
    for op in ("reserve", "settle"):
        with record(tmp_path / op, create=True, **plan(rate=21)) as log:
            log.reserve("dev1", "same")
            log.settle("same", 100)
            with pytest.raises(Stop):
                if op == "reserve":
                    log.reserve("dev2", "same")
                else:
                    log.settle("same", 99)
            assert log.totals() == (2100, 0)


@pytest.mark.parametrize("invalid", [None, -1, 0, 1.1, True, 65537])
def test_invalid_usage_keeps_the_full_charge(tmp_path, invalid):
    with record(tmp_path / "p", create=True, **plan()) as log:
        log.reserve("dev1", "a")
        with pytest.raises(Stop):
            log.settle("a", invalid)
        assert log.totals() == (0, MAX_SEND)


@pytest.mark.parametrize(
    "change",
    [
        {"balance": None},
        {"rate": 43},
        {"rate": 0},
        {"balance": FLOOR - 1},
        {"limits": {"dev1": DEV + 1}},
        {"limits": {"scored": 9 * DOLLAR + 1}},
        {"limits": {"a": 42, "b": 39}},
        {"limits": {str(i): 1 for i in range(10)}},
    ],
)
def test_invalid_plan(tmp_path, change):
    with pytest.raises(Stop), record(tmp_path / "p", create=True, **plan(**change)):
        pytest.fail("admitted invalid plan")


def test_stale_price(tmp_path):
    with record(tmp_path / "p", create=True, **plan(valid_until=1)) as log, pytest.raises(Stop):
        log.reserve("dev1", "stale")


def test_atomic_failure_before_settlement_leaves_previous_charge(tmp_path, monkeypatch):
    opts = plan()
    with record(tmp_path / "p", create=True, **opts) as log:
        log.reserve("dev1", "pending")

        def broken(*_):
            raise OSError("disk full")

        with monkeypatch.context() as patch:
            patch.setattr(reserve.os, "replace", broken)
            with pytest.raises(OSError):
                log.settle("pending", 1)
            with pytest.raises(Stop):
                log.reserve("dev1", "never")
    with record(tmp_path / "p", **opts) as log:
        assert log.totals() == (0, MAX_SEND)


def test_missing_corrupt_and_inconsistent_resumes(tmp_path):
    d = tmp_path / "p"
    opts = plan()
    with pytest.raises(FileNotFoundError), record(d, **opts):
        pytest.fail()
    with record(d, create=True, **opts) as log:
        log.reserve("dev1", "pending")
    with pytest.raises(Stop), record(d, **{**opts, "rate": 21}):
        pytest.fail()
    file = d / "charges"
    _, raw = file.read_bytes().split(b"\n", 1)
    state = json.loads(raw)
    state["attempts"]["pending"][1] = 1
    reserve._save(file, state)
    with pytest.raises(Stop), record(d, **opts):
        pytest.fail()
    file.write_bytes(b"broken\n{}")
    with pytest.raises(Stop), record(d, **opts):
        pytest.fail()
    file.unlink()
    with pytest.raises(FileNotFoundError), record(d, **opts):
        pytest.fail()


def test_count_cap_includes_settled_requests(tmp_path):
    opts = plan()
    with record(tmp_path / "p", create=True, **opts) as log:
        state = json.loads(log.path.read_bytes().split(b"\n", 1)[1])
    state["attempts"] = {str(i): ["dev1", MAX_SEND, 1] for i in range(1023)}
    reserve._save(log.path, state)
    with record(tmp_path / "p", **opts) as log:
        log.reserve("dev1", "1024")
        log.settle("1024", 1)
        with pytest.raises(Stop):
            log.reserve("dev1", "1025")
        assert log.totals() == (42 * 1024, 0)
