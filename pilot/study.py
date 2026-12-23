"""Offline feasibility and paired analysis primitives. No live mode or approval parser."""

import json
import random
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from .adapter import Stop
from .reserve import DOLLAR, MAX_SEND

ORDERS = ("ABC", "BCA", "CAB", "ACB", "CBA", "BAC")
MASK = Path(__file__).resolve().parents[1] / "evidence/eligibility.json"


def gate(auth: str | None = None) -> tuple[str, ...]:
    """Report the locked release decision. Credentials and environment cannot unlock it."""
    manifest = json.loads(MASK.read_text(encoding="utf-8"))
    possible = sum(t["status"] == "unqualified" for t in manifest["templates"].values())
    reasons = []
    if auth is not None and auth != "ChatGPT":
        reasons.append("Refused non-ChatGPT authentication")
    if possible < manifest["minimum_templates"]:
        reasons.append(f"At most {possible} template remains, two required")
    return (
        *reasons,
        "Zero internal retries and restricted CLI reads unverified",
        "Account and credit gates closed",
        "No independent clearance for this revision",
        "No qualified development triples or frozen study",
    )


def schedule(
    eligible: set[str],
    dev_charges: tuple[int, int],
    minutes: int,
    spendable: int,
    decision_capacity: int | None = None,
) -> list[tuple[str, str, int]]:
    """Arithmetic on fictional *already qualified* inputs. Never grants permission."""
    blocked = json.loads(MASK.read_text(encoding="utf-8"))["templates"]
    if any(name.rsplit(".", 1)[-1] in blocked for name in eligible):
        raise Stop("no upstream template was qualified")
    if (
        len(eligible) < 2
        or len(dev_charges) != 2
        or any(not 0 <= n <= DOLLAR // 2 for n in dev_charges)
    ):
        raise Stop("two complete development groups required")
    # Round 1.25 times the larger charge plus four full reserves up to a millidollar.
    estimate = ((5 * max(dev_charges) + 16 * MAX_SEND + 3_999_999) // 4_000_000) * 1_000_000
    funds = max(0, min(9 * DOLLAR, spendable))
    max_groups = min(9, len(eligible), funds // estimate)
    capacity = 1080 if decision_capacity is None else max(0, decision_capacity)
    n = min(max_groups, minutes // 24, capacity // 120)
    orders = ORDERS
    if n == 0 and max_groups > 0:
        n = min(max_groups, minutes // 16, capacity // 80)
        orders = ("AB", "BA")
    if n <= 0:
        return []
    ordered = sorted(
        eligible, key=lambda name: sha256(f"jev-pilot-v1|{name}|123".encode()).digest()
    )
    return [(name, orders[i % len(orders)], funds // n) for i, name in enumerate(ordered[:n])]


@dataclass(frozen=True)
class Decision:
    tokens: int
    full_tokens: int
    action: str
    observation: str
    triggered: bool = False
    fully_scored: bool = False
    changed_vs_recency: bool = False
    intervened: bool = False
    fallback: bool = False


def attribution(b: list[Decision], other: list[Decision]) -> dict:
    """Compare one B trajectory against A or C on the same task."""
    if any(
        (d.changed_vs_recency and not d.fully_scored)
        or (d.fully_scored and d.fallback)
        or ((d.fully_scored or d.fallback or d.intervened) and not d.triggered)
        for d in b
    ):
        raise Stop("inconsistent intervention log")
    first = {
        k: next((i for i, d in enumerate(b, 1) if getattr(d, k)), None)
        for k in ("triggered", "fully_scored", "changed_vs_recency", "intervened", "fallback")
    }
    divergence = next(
        (
            i
            for i, (x, y) in enumerate(zip(b, other, strict=False), 1)
            if (x.action, x.observation) != (y.action, y.observation)
        ),
        None,
    )
    if divergence is None and len(b) != len(other):
        divergence = min(len(b), len(other)) + 1
    effect = first["intervened"]
    label = "no trigger"
    for key, category in (
        ("changed_vs_recency", "changed"),
        ("fully_scored", "scored unchanged"),
        ("fallback", "fallback only"),
        ("triggered", "incomplete"),
    ):
        if first[key]:
            label = category
            break
    return {
        **first,
        "divergence": divergence,
        "stratum": label,
        "prior_divergence": divergence is not None and (effect is None or divergence < effect),
        "mixed": bool(first["fully_scored"] and first["fallback"]),
        "b_tokens": sum(d.tokens for d in b),
        "full_on_b": sum(d.full_tokens for d in b),
        "other_tokens": sum(d.tokens for d in other),
    }


@dataclass(frozen=True)
class Pair:
    """One planned template. None means missing. Tokens sum all decisions."""

    b: bool | None
    other: bool | None
    b_tokens: int
    other_tokens: int


def paired(rows: list[Pair]) -> dict:
    common = [r for r in rows if r.b is not None and r.other is not None]
    wins = sum(r.b > r.other for r in common)
    losses = sum(r.b < r.other for r in common)
    both = sum(r.b and r.other for r in common)
    bounds = (
        [
            sum(
                (fallback if r.b is None else r.b) - (1 - fallback if r.other is None else r.other)
                for r in rows
            )
            * 100
            / len(rows)
            for fallback in (0, 1)
        ]
        if rows
        else None
    )

    def reduction(data):
        denom = sum(r.other_tokens for r in data)
        return 1 - sum(r.b_tokens for r in data) / denom if denom else None

    return dict(
        assigned=len(rows),
        missing=len(rows) - len(common),
        wins=wins,
        losses=losses,
        both_pass=both,
        both_fail=len(common) - wins - losses - both,
        delta_pp=(wins - losses) * 100 / len(common) if common else None,
        bounds_pp=bounds,
        reduction=reduction(common),
        joint_pass_reduction=reduction([r for r in common if r.b and r.other]),
    )


def sensitivity(rows: list[Pair]) -> dict:
    """One row per distinct template in this design. Never resample individual decisions."""
    data = [r for r in rows if r.b is not None and r.other is not None]
    rng = random.Random(42)
    draws = {"delta_pp": [], "token_delta": [], "ratio": []}
    if len(data) > 1:
        for _ in range(10_000):
            sample = rng.choices(data, k=len(data))
            b = sum(r.b_tokens for r in sample)
            a = sum(r.other_tokens for r in sample)
            draws["delta_pp"].append(100 * sum(r.b - r.other for r in sample) / len(sample))
            draws["token_delta"].append((b - a) / len(sample))
            if a:
                draws["ratio"].append(b / a)

    def interval(values):
        if len(values) != 10_000:
            return None
        values.sort()
        lo, hi = values[249], values[9749]
        return (lo, hi) if lo < hi else None

    return {
        "leave_one_out": [paired(rows[:i] + rows[i + 1 :]) for i in range(len(rows))],
        "intervals": {k: interval(v) for k, v in draws.items()},
    }


if __name__ == "__main__":
    print("NO-GO for live calibration")
    for reason in gate():
        print(" -", reason)
