"""Q1 numeric reaggregation. This module accepts no upstream documents or network source."""

import json
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "evidence"


def insist(test):
    if not test:
        raise ValueError("invalid qualification evidence")


def summary(record):
    rows = record["records"]
    insist(len(rows) == 200 and [r["index"] for r in rows] == list(range(200)))
    insist(len({r["sha256"] for r in rows}) == 200)
    ok = [r for r in rows if r.get("serialization_ok") is True]
    sizes = []
    for r in ok:
        insist(len(r["counts"]) == sum(r["boundaries"]) == r["turns"])
        for minimum, total, raw, digest in r["counts"]:
            insist(
                all(type(v) is int for v in (minimum, total, raw))
                and 0 < minimum <= total
                and raw > 0
                and len(digest) == 64
            )
            sizes.append((minimum, total))
    insist(
        record["eligible"] is False
        and record["cost_nano"] == record["requests_sent"] == record["actions"] == 0
        and record["grade"] is None
    )
    budgets = {}
    for cap in (8192, 16384):
        budgets[str(cap)] = dict(
            mandatory_exceeds=sum(max(c[0] for c in r["counts"]) > cap for r in ok),
            prefix_exceeds=sum(max(c[1] for c in r["counts"]) > cap for r in ok),
            turns_exceed=sum(t > cap for _, t in sizes),
        )
    counted = dict(
        assigned=len(rows),
        represented=len(ok),
        literal=sum(r["literal"] for r in ok),
        turns=len(sizes),
        failures=dict(Counter(r["failure"] for r in rows if "failure" in r)),
        simulator_required=sum(r["needs_upstream_simulator"] for r in ok),
        multiple_classes=sum(r["classes"] > 1 for r in ok),
        state_bound=sum(r["state_bound"] for r in ok),
        budget=budgets,
        highest_floor=max(m for m, _ in sizes),
        highest_full=max(t for _, t in sizes),
    )
    insist(counted == record["summary"])
    resources = record["resources"]
    insist(
        resources["exit"] == resources["stderr_bytes"] == 0
        and resources["inputs_removed"]
        and 0
        < resources["worker_ms"]
        <= resources["elapsed"] * 1000
        <= resources["seconds_through_removal"] * 1000
        < 1800_000
    )
    for k, v in (
        ("parent_child_peak", 2**31),
        ("sampled_peak", 2**31),
        ("downloaded_payload_bytes", 2**28),
        ("scratch_file_bytes_before_removal", 2**30),
    ):
        insist(0 < resources[k] < v)
    return counted


if __name__ == "__main__":
    print(json.dumps(summary(json.loads((DATA / "bfcl-q1.json").read_bytes())), sort_keys=True))
