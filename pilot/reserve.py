"""Crash-safe admission and accounting in integer nanodollars."""

import fcntl
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Never

from jev_compactor.protocol import dumps, load_object

from .adapter import Stop

DOLLAR = 1_000_000_000
FLOOR = DOLLAR // 100
MAX_SEND = 65_536 * 42
DEV = DOLLAR // 2


def _save(path: Path, state: dict) -> None:
    data = dumps(state).encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(sha256(data).hexdigest().encode() + b"\n" + data)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(tmp.name, path)
            directory = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


class Ledger:
    """One exclusive parent for the entire study. Never auto-create on resume."""

    def __init__(self, path: Path, state: dict):
        self.path = path
        self._state = state
        self._lock = threading.RLock()
        self._owner = os.getpid()
        self._dispatched: set[str] = set()

    def totals(self, group: str | None = None) -> tuple[int, int]:
        with self._lock:
            settled = outstanding = 0
            for name, maximum, tokens in self._state["attempts"].values():
                if group is None or name == group:
                    if tokens is None:
                        outstanding += maximum
                    else:
                        settled += tokens * self._state["rate"]
            return settled, outstanding

    def _check(self) -> None:
        if os.getpid() != self._owner:
            raise Stop("not the active parent")

    def _persist(self) -> None:
        try:
            _save(self.path, self._state)
        except BaseException:
            self._owner = None
            raise

    def halt(self) -> None:
        with self._lock:
            self._check()
            if not self._state["halted"]:
                self._state["halted"] = True
                self._persist()

    def stop(self, reason: str) -> Never:
        self.halt()
        raise Stop(reason)

    def reserve(self, group: str, attempt: str) -> None:
        with self._lock:
            self._check()
            state = self._state
            attempts = state["attempts"]
            if state["halted"] or time.time() >= state["valid_until"]:
                self.stop("halted or stale price")
            pending = [key for key, _, n in attempts.values() if n is None]
            if len(pending) >= 4 or any(key != group for key in pending):
                self.stop("fan-out or overlapping arms")
            if (
                not isinstance(attempt, str)
                or not attempt
                or attempt in attempts
                or group not in state["limits"]
                or sum(key == group for key, _, _ in attempts.values()) >= 1024
                or sum(self.totals(group)) + MAX_SEND > state["limits"][group]
                or sum(self.totals()) + MAX_SEND > state["ceiling"]
            ):
                self.stop("reservation refused")
            attempts[attempt] = [group, MAX_SEND, None]
            self._persist()

    def dispatch_fixture(self, attempt: str) -> None:
        """Consume a durable reservation once. A reopened record cannot send pending work."""
        with self._lock:
            self._check()
            state = self._state
            if (
                state["halted"]
                or time.time() >= state["valid_until"]
                or state["hard_limit"] > 5 * DOLLAR
                or state["rate"] != 21
                or set(state["limits"]) != {"fixtures"}
                or state["limits"]["fixtures"] > 66 * MAX_SEND
                or state["attempts"].get(attempt) != ["fixtures", MAX_SEND, None]
                or attempt in self._dispatched
            ):
                self.stop("no fresh fixture reservation")
            self._dispatched.add(attempt)

    def settle(self, attempt: str, tokens: int) -> None:
        with self._lock:
            self._check()
            row = self._state["attempts"].get(attempt)
            if not row or row[2] is not None or type(tokens) is not int or not 1 <= tokens <= 65536:
                self.stop("missing, disputed or duplicate usage")
            row[2] = tokens
            try:
                self._persist()
            except BaseException:
                row[2] = None
                raise


@contextmanager
def record(
    directory: Path,
    *,
    balance: int,
    limits: dict[str, int],
    rate: int,
    valid_until: int,
    create: bool = False,
    hard_limit: int = 10 * DOLLAR,
):
    """Freeze allocations on creation. Only explicit, matching resumes are readable."""
    if (
        type(hard_limit) is not int
        or not 0 < hard_limit <= 10 * DOLLAR
        or type(balance) is not int
        or balance < FLOOR
        or type(rate) is not int
        or rate not in (21, 42)
        or type(valid_until) is not int
        or not limits
        or any(
            not isinstance(k, str) or not k or type(v) is not int or v <= 0
            for k, v in limits.items()
        )
    ):
        raise Stop("uncertain balance, price or allocation")
    scored = [v for k, v in limits.items() if k not in ("dev1", "dev2")]
    if (
        max(limits.get("dev1", 0), limits.get("dev2", 0)) > DEV
        or len(scored) > 9
        or sum(scored) > 9 * DOLLAR
        or len(set(scored)) > 1
    ):
        raise Stop("invalid group allocations")
    plan = dict(
        version=1,
        balance=balance,
        hard_limit=hard_limit,
        ceiling=min(hard_limit, balance - FLOOR),
        limits=dict(limits),
        rate=rate,
        valid_until=valid_until,
    )
    if create:
        directory.mkdir(mode=0o700)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise Stop("expected a private record directory")
    path = directory / "charges"
    flags = os.O_RDWR | os.O_NOFOLLOW
    if create:
        flags |= os.O_EXCL | os.O_CREAT
    with os.fdopen(os.open(directory / "lock", flags, 0o600), "r+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if create:
            _save(path, dict(**plan, attempts={}, halted=False))
        if path.is_symlink() or path.stat().st_nlink != 1:
            raise Stop("unsafe record")
        digest, data = path.read_bytes().split(b"\n", 1)
        state = load_object(data.decode())
        rows = state.get("attempts")
        if (
            sha256(data).hexdigest().encode() != digest
            or not isinstance(rows, dict)
            or type(state.get("halted")) is not bool
            or dumps({k: v for k, v in state.items() if k not in ("attempts", "halted")})
            != dumps(plan)
        ):
            raise Stop("invalid record or plan change")
        ledger = Ledger(path, state)
        pending = []
        for attempt, row in rows.items():
            if (
                not attempt
                or not isinstance(row, list)
                or len(row) != 3
                or row[0] not in limits
                or row[1] != MAX_SEND
                or type(row[1]) is not int
                or (row[2] is not None and (type(row[2]) is not int or not 1 <= row[2] <= 65536))
            ):
                raise Stop("corrupt attempt")
            if row[2] is None:
                pending.append(row[0])
        if (
            len(pending) > 4
            or len(set(pending)) > 1
            or sum(ledger.totals()) > plan["ceiling"]
            or any(
                sum(ledger.totals(k)) > cap or sum(row[0] == k for row in rows.values()) > 1024
                for k, cap in limits.items()
            )
        ):
            raise Stop("inconsistent reservations")
        if pending:
            state["halted"] = True
            ledger._persist()
        try:
            yield ledger
        finally:
            ledger._owner = None
