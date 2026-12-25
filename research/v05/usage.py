"""Unique physical accounting, with no ledger copies, answers, source text or credentials."""

import json
import math
from collections import Counter

from research.v05.calibration import FILE, verify
from research.v05.public import ensure, file_digest
from research.v05.statistics import RATE, distribution

BUDGET = 14500000000
RESERVE = 2752512
MARGIN = 97247488
BALANCE = 14600000000
LIMIT = 150000


def completed_job(name, period, rows):
    records = list(rows)
    statuses = Counter(x["status"] for x in records)
    ensure(len(records) == period["calls"])
    ensure(statuses["reject"] == period["rejected"])
    ensure(sum(r["input"] for r in records) == period["input"])
    ensure(sum(r["output"] for r in records) == period["output"])
    ensure(sum(r["cost"] for r in records) == period["settled_nano"])
    return dict(
        name=name,
        **period,
        states=dict(sorted(statuses.items())),
        metrics={
            k: distribution([x[k] for x in records])
            for k in ("input", "output", "local", "wire", "ns", "cost", "held")
        },
    )


def reduce(folder, ending):
    """Use the isolated owner's numeric export only after a clean terminal marker."""
    calibration = json.loads(FILE.read_bytes())
    verify(calibration)
    periods = json.loads((folder / "periods.json").read_bytes())
    first = calibration["jobs"][0]
    ensure(periods[0]["job"] == first["manifest"] and periods[0]["calls"] == 1)
    results = [
        dict(
            name="canary",
            **periods[0],
            states={"ok": 1},
            metrics={
                "input": first["input"],
                "output": first["output"],
                "ns": first["latency_ns"],
                "wire": first["wire"],
                "cost": first["charge"],
                "local": first["local"],
                "held": distribution([0]),
            },
        )
    ]
    manifest = {}
    for path in folder.glob("*.map"):
        m = json.loads(path.read_bytes())
        job = m["job"]
        if not job["unique"]:
            continue
        ensure(job["name"] == path.stem and job["sha"] not in manifest)
        manifest[job["sha"]] = path
    receipts = json.loads((folder / "receipts.json").read_bytes())
    seen = set()
    for period in periods[1:]:
        path = manifest[period["job"]]
        ensure(file_digest(path.with_suffix(".jsonl")) == period["job"])
        doc = json.loads(path.read_bytes())
        keys = set(doc["bindings"])
        ensure(len(keys) == doc["job"]["unique"] and not keys.intersection(seen))
        seen.update(keys)
        records = [receipts[k] for k in sorted(keys) if k in receipts]
        ensure(all(r["stage"] == period["stage"] for r in records))
        results.append(completed_job(path.stem, period, records))
    ensure(set(receipts) <= seen)
    ensure(sorted(r["n"] for r in receipts.values()) == list(range(2, ending["calls"] + 1)))
    report = dict(
        start_nano=BALANCE,
        cap_nano=BUDGET,
        reserve_nano=RESERVE,
        buffer_nano=MARGIN,
        historical_hold_nano=RESERVE,
        other_external_nano=0,
        rate_nano=RATE,
        usage_balance_nano=BALANCE - ending["settled_nano"],
        balance_lower_nano=BALANCE - ending["settled_nano"] - ending["unsettled_nano"] - RESERVE,
        totals=ending,
        physical=results,
    )
    check(report)
    return report


def check(data):
    z = data["totals"]
    ensure(data["start_nano"] == BALANCE and data["cap_nano"] == BUDGET)
    ensure(data["reserve_nano"] == data["historical_hold_nano"] == z["v8_hold_nano"] == RESERVE)
    ensure(data["rate_nano"] == RATE and data["other_external_nano"] == 0)
    ensure(data["buffer_nano"] == z["buffer_nano"] == MARGIN)
    ensure(z["closed"] and z["calls"] <= LIMIT)
    calls = settled = inputs = outputs = held = bad = rate = prior = 0
    identities = set()
    for job in data["physical"]:
        ensure(job["job"] not in identities and prior <= job["stage"] <= min(4, prior + 1))
        prior = job["stage"]
        identities.add(job["job"])
        states = job["states"]
        ensure(
            states.keys() <= {"ok", "reject", "rate", "hold"}
            and sum(states.values()) == job["calls"]
        )
        ensure(job["input"] * RATE == job["settled_nano"])
        ensure(
            job["wall_ns"] > 0
            and (
                job["calls"] == 0
                or job["metrics"]["wire"]["peak" if "peak" in job["metrics"]["wire"] else "max"]
                <= 24000
            )
        )
        if job["calls"]:
            for field, count in (
                ("input", job["input"]),
                ("output", job["output"]),
                ("held", states.get("hold", 0) * RESERVE),
                ("cost", job["settled_nano"]),
            ):
                ensure(job["metrics"][field]["total"] == count)
        calls += job["calls"]
        settled += states.get("ok", 0) + states.get("reject", 0)
        bad += states.get("reject", 0)
        rate += states.get("rate", 0)
        inputs += job["input"]
        outputs += job["output"]
        held += states.get("hold", 0) * RESERVE
    ensure(
        (calls, settled, inputs, outputs, bad, rate, held)
        == tuple(
            z[k]
            for k in (
                "calls",
                "settled",
                "billed_input",
                "billed_output",
                "invalid_answers",
                "rate_refusals",
                "unsettled_nano",
            )
        )
    )
    charge = inputs * RATE
    ensure(z["settled_nano"] == charge and z["free_nano"] == BUDGET - charge - held >= 0)
    ensure(data["usage_balance_nano"] == BALANCE - charge)
    ensure(data["balance_lower_nano"] == BALANCE - charge - held - RESERVE)
    ensure(z["free_nano"] + MARGIN == data["balance_lower_nano"])
    ensure(prior == z["stage"] and math.isfinite(charge))
    return z
