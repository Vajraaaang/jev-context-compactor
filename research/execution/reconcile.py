"""Reconstruct amended lifetime usage from sanitized measurements. No private storage."""

import json

from jev_compactor.protocol import dumps

from ..provenance import DATA
from . import agent, audit
from . import journal as j
from .analysis import latency
from .journal import check, sha

VERSIONS = (52, 53, 54, 56, 57, 58, 59)


def summary():
    prior = audit.summary(cumulative=True)
    old = (DATA / "independent-usage.json").read_bytes()
    terms = (DATA / "grant-amendment-v2.json").read_bytes()
    check(sha(terms) == j.AMENDMENT and json.loads(terms)["checkpoint_sha256"] == sha(old))
    check(json.loads(old) == prior)
    identities = {
        a["body"]
        for v in audit.CAMPAIGNS + audit.FOLLOW_UP
        for a in audit.measurement(v)["attempts"]
    }
    check(sha(dumps(sorted(identities)).encode()) == j.CONSUMED)
    check(
        {p.name for p in DATA.glob("agent-v*-measured.json")}
        == {f"agent-v{v}-measured.json" for v in VERSIONS}
    )
    stopped = {r[0] for r in json.loads(agent.read(54, "manifest"))["requests"]}
    studies = {}
    total = prior["totals"].copy()
    check((len(identities), total["usage_nano"], total["held_nano"]) == j.CHECKPOINT)
    for v in VERSIONS:
        raw = agent.read(v, "measured")
        record = json.loads(raw)
        design = json.loads(agent.read(v, "plan"))
        spec = record["definition"]
        check(
            spec["name"] == design["id"]
            and spec["cap"] == design["cost_limit_nano"]
            and spec["count"] <= design["max_requests"]
        )
        check(spec["duration"] == design["seconds"] and spec["parallel"] == design["parallel"])
        check(spec["manifest"] == sha(agent.read(v, "manifest")))
        if v == 54:
            check(sha(raw) == j.V54_STOP and record["attempts"] == [] and not record["complete"])
            check(sha(dumps(sorted(identities)).encode()) == j.V54_HISTORY)
            studies[str(v)] = dict(
                status="stopped_before_reservation", planned=spec["count"], sent=0, usage_nano=0
            )
            continue
        result = audit.check_one(v, record, identities)
        for key in total:
            total[key] += result[key]
        result["attempt_ns"] = latency([row["result"]["attempt_ns"] for row in record["attempts"]])
        studies[str(v)] = result
    check(not identities & stopped)
    check(total["settled"] + total["unsettled"] == total["sent"] == len(identities))
    check(total["usage_nano"] == total["input_tokens"] * j.RATE)
    check(total["unsettled"] == 1 and total["held_nano"] == j.MAX_CHARGE)
    exposure = total["usage_nano"] + total["held_nano"]
    spare = j.AMENDED_LIMIT - len(identities)
    check(spare >= 0 and exposure + spare * j.MAX_CHARGE <= j.HARD)
    return dict(
        studies=studies,
        totals=total,
        increment={k: total[k] - prior["totals"][k] for k in total},
        prior=sha(old),
        terms=sha(terms),
        rate_nano=j.RATE,
        authorization=dict(
            attempts_left=spare,
            max_attempts=j.AMENDED_LIMIT,
            limit_nano=j.HARD,
            held_nano=total["held_nano"],
            floor_nano=j.FLOOR,
            exposure_nano=exposure,
            remaining_nano=j.HARD - exposure,
            deadline=j.GRANT_DEADLINE,
            worst_remaining_inclusive_nano=exposure + spare * j.MAX_CHARGE,
        ),
    )


if __name__ == "__main__":
    print(json.dumps(summary(), sort_keys=True, separators=(",", ":")))
