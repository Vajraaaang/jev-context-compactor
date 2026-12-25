"""Authenticate the public aggregate and independently recheck the blind forecast."""

import json
import math
from hashlib import sha256

from research.provenance import DATA
from research.v05.public import LB_HASH, ensure

FILE = DATA / "v05-calibration.json"
SHA = "3173925c08f939aae7b3ac46f2bcb4f55bffdce97b33c2dde6e48ded33db3cec"


def verify(d):
    ensure(sha256((json.dumps(d, sort_keys=True, indent=2) + "\n").encode()).hexdigest() == SHA)
    ensure(
        d["input_sha256"] == LB_HASH
        and d["unit_rate_nano"] == 21
        and d["reserve_nano"] == 65536 * 42
    )
    jobs = d["jobs"]
    t = d["totals"]
    ensure(
        [j["label"] for j in jobs]
        == ["canary", "longbench_score", "longbench_choice", "ruler_score"]
    )
    ensure([j["count"] for j in jobs] == [1, 2075, 137, 473])
    ensure(sum(j["count"] for j in jobs) == t["calls"] == t["settled"] == 2686)
    ensure(sum(j["count"] - j["valid_answers"] for j in jobs) == t["invalid_answers"] == 1)
    ensure(sum(j["rate_refusals"] for j in jobs) == t["rate_refusals"] == 0)
    ensure(t["closed"] and not t["halt"] and t["unsettled_nano"] == 0)
    ensure(len({j["manifest"] for j in jobs}) == 4)
    for job in jobs:
        ensure(job["wire"]["max"] <= (22500 if job["label"] == "longbench_choice" else 24000))
        ensure(0 < job["input"]["max"] <= 65536)
        ensure(job["charge"]["total"] == job["input"]["total"] * d["unit_rate_nano"])
        for field in ("wire", "input", "local", "latency_ns", "output", "charge"):
            x = job[field]
            ensure(0 <= x["p50"] <= x["p95"] <= x["max"] <= x["total"] <= x["max"] * job["count"])
    ensure(sum(j["input"]["total"] for j in jobs) == t["billed_input"])
    ensure(sum(j["output"]["total"] for j in jobs) == t["billed_output"])
    ensure(sum(j["charge"]["total"] for j in jobs) == t["settled_nano"] == 346982685)
    ensure(t["v8_hold_nano"] == 2752512 and t["buffer_nano"] == 97247488)
    cap = min(14500000000, d["operator_balance_nano"] - t["v8_hold_nano"] - t["buffer_nano"])
    ensure(cap - t["settled_nano"] == t["free_nano"])
    n = t["calls"] + math.ceil(1.5 * t["free_nano"] * t["calls"] / t["settled_nano"])
    ensure(d["physical_cap"] == min(150000, n))
    f = d["forecast"]
    ensure(sum(x[0] for x in f["phases"]) == t["free_nano"])
    ensure(sum(x[1] for x in f["phases"]) + t["calls"] == d["physical_cap"])
    # All as-yet unassigned LongBench arms, including potentially infeasible
    # readers, plus two calls per arm in the recovery panel.
    estimate = f["local_score"] * jobs[1]["input"]["total"] / jobs[1]["local"]["total"]
    estimate += 4559 * (473 * 5 + 89 * 5 * 2) + 2600 * 503 * 5
    ensure(round(estimate * d["unit_rate_nano"]) == f["estimate_nano"] <= f["phases"][0][0])
    ensure(f["new_score_requests"] + 473 * 5 + 503 * 5 + 89 * 5 * 2 <= f["phases"][0][1])
    return t


if __name__ == "__main__":
    print(json.dumps(verify(json.loads(FILE.read_bytes())), sort_keys=True))
