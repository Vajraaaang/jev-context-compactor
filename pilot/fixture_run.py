"""Single-use opt-in evaluator. Only the private, credential-owning parent calls collect."""

import logging
import os
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path

from research.controls import ScoringUnavailable

from .adapter import Stop
from .fixture_plan import FREEZE_SHA256, MODEL, frozen
from .jev import _score
from .reserve import DOLLAR, FLOOR, MAX_SEND, _save, record
from .wire import Attempt

CAP = 5 * DOLLAR
RATE = 21  # nanodollars per input token for the verified December 2026 price window
PRICE_END = 1798761600  # 2027-01-01 00:00 UTC
VERSIONS = {"typesafe-sdk": "0.7.6", "httpx2": "2.18.1", "httpcore2": "2.18.1"}


@dataclass(frozen=True)
class Permit:
    """Nonsecret attestations supplied by the trusted parent. No values are inferred."""

    freeze_sha256: str
    balance_nano: int
    no_automatic_purchases: bool
    no_invoiced_overages: bool
    price_checked: int
    expires: int
    input_rate: int
    output_rate: int

    def check(self, count: int) -> None:
        now = time.time()
        if (
            self.freeze_sha256 != FREEZE_SHA256
            or self.no_automatic_purchases is not True
            or self.no_invoiced_overages is not True
            or type(self.balance_nano) is not int
            or min(CAP, self.balance_nano - FLOOR) < count * MAX_SEND
            or type(self.input_rate) is not int
            or self.input_rate != RATE
            or type(self.output_rate) is not int
            or self.output_rate != 0
            or type(self.price_checked) is not int
            or type(self.expires) is not int
            or not self.price_checked
            <= now
            < self.expires
            <= min(PRICE_END, self.price_checked + 3600)
            or any(version(package) != wanted for package, wanted in VERSIONS.items())
        ):
            raise Stop("invalid authorization, balance, price window or version")


def _clean_parent() -> None:
    if (
        set(os.environ) - {"HOME", "PATH", "LANG", "LC_CTYPE", "TERM", "__CF_USER_TEXT_ENCODING"}
        or not sys.flags.isolated
        or sys.platform != "darwin"
        or logging.root.manager.disable < logging.CRITICAL
    ):
        raise Stop("requires the isolated, non-logging evaluation parent")


def _private_path(private_root: Path) -> Path:
    path = private_root.resolve(strict=True)
    if (
        not path.is_dir()
        or path != private_root
        or path.stat().st_mode & 0o077
        or path.stat().st_uid != os.getuid()
        or path.is_relative_to(Path(__file__).resolve().parents[1])
    ):
        raise Stop("unsafe private root")
    return path


async def collect(
    private_root: Path, permit: Permit, read_once: Callable[[], str], *, live: bool = False
) -> None:
    """Never resume or overwrite. All authorized results stay outside the checkout."""
    if live is not True:
        raise Stop("explicit opt-in required")
    _clean_parent()
    path = _private_path(private_root)
    requests = await frozen()
    permit.check(len(requests))
    allowed = frozenset(requests)
    directory = path / "paid-once"
    with record(
        directory,
        balance=permit.balance_nano,
        limits={"fixtures": len(requests) * MAX_SEND},
        hard_limit=CAP,
        rate=RATE,
        valid_until=permit.expires,
        create=True,
    ) as ledger:
        journal = {"freeze_sha256": FREEZE_SHA256, "model": MODEL, "attempts": []}
        _save(directory / "receipts", journal)
        credential = read_once()
        for digest, (task, candidate) in requests.items():
            permit.check(len(requests))
            receipt = Attempt()
            begin = time.monotonic()
            score = None
            status = "interrupted"
            try:
                score = await _score(
                    task,
                    candidate,
                    arm="B",
                    allowed=allowed,
                    ledger=ledger,
                    group="fixtures",
                    attempt=digest,
                    credential=credential,
                    receipt=receipt,
                    mock=None,
                )
                status = "scored"
            except ScoringUnavailable:
                status = "unusable"
            finally:
                journal["attempts"].append(
                    {
                        "body_sha256": digest,
                        "status": status,
                        "score": score,
                        **asdict(receipt),
                        "elapsed_ms": round(1000 * (time.monotonic() - begin)),
                    }
                )
                _save(directory / "receipts", journal)
        if ledger.totals() != (sum(a["input_tokens"] for a in journal["attempts"]) * RATE, 0):
            ledger.stop("charge mismatch")
