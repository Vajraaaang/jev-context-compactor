"""Reconcile sanitized physical measurements independently of the private journal."""

import json
from collections import Counter
from hashlib import sha256

from ..provenance import DATA
from .journal import FLOOR, HARD, HEX, MAX_ATTEMPTS, MAX_CHARGE, RATE, Study, check, integer
from .records import measured_reply

CAMPAIGNS = (8, 14, 15, 16, 17, 18, 19, 20, 21, 23, 27, 28, 29, 30)
STOPPED = (8, 16, 23)
FOLLOW_UP = (37, 38, 39, 40, 44, 45, 46)


def measurement(version):
    name = f"independent-v{version}" if version > 30 else f"jev-v{version}"
    return json.loads((DATA / f"{name}-measured.json").read_bytes())


def allowed(version):
    path = DATA / ("jev-pilot-v8.json" if version == 8 else f"jev-v{version}-manifest.json")
    return sha256(path.read_bytes()).hexdigest()


def check_one(version, record, identities):
    rows = record["attempts"]
    spec = record["definition"]
    Study(**spec)
    check(spec["manifest"] == allowed(version))
    check(spec["name"].endswith(f"-v{version}"))
    check(record["complete"] is (version not in STOPPED) and 0 < len(rows) <= spec["count"])
    check(all(integer(r["index"], 0, len(rows) - 1) for r in rows))
    check({r["index"] for r in rows} == set(range(len(rows))))
    if record["complete"]:
        check(integer(record["elapsed_ns"], 1, spec["duration"] * 10**9))
        check(integer(record["peak_bytes"], 1, 2**63 - 1))
    if version in FOLLOW_UP or version in (52, 53, 56, 57, 58, 59):
        frozen = json.loads((DATA / f"jev-v{version}-manifest.json").read_bytes())
        bindings = (
            frozen["requests"] if "requests" in frozen else [r["request"] for r in frozen["rows"]]
        )
        check(
            len(bindings) == spec["count"]
            and all(bindings[r["index"]] == [r["body"], r["digest"], r["count"]] for r in rows)
        )
    counts = Counter()
    for row in rows:
        check(HEX.fullmatch(row["body"]) and HEX.fullmatch(row["digest"]))
        check(row["body"] not in identities and row["started"] is True)
        check(integer(row["count"], 1, 16 if version in (28, 29, 37, 45, 57) else 8))
        identities.add(row["body"])
        counts["sent"] += 1
        counts["questions"] += row["count"]
        if "result" in row:
            check("failure" not in row and "observation" not in row)
            data = row["result"]
            check(type(data["connected"]) is bool)
            check(
                all(
                    type(data[k]) is int for k in ("wire_ns", "exchange_ns", "attempt_ns", "tls_ns")
                )
            )
            check(0 <= data["tls_ns"] <= data["exchange_ns"])
            check(data["connected"] == (data["tls_ns"] > 0))
            check(0 < data["wire_ns"] <= data["exchange_ns"] <= data["attempt_ns"])
            if version in (14, 15, 17):
                d = data["diagnostic"]
                check(
                    d["model_match"]
                    and d["usage_valid"]
                    and d["count"] == row["count"] == len(d["cells"])
                )
            elif version in (21, 30, 38, 39, 46, 53, 58, 59):
                from .choice import verify_choice

                check(row["count"] == len(data["answers"]) == 1)
                verify_choice(data["answers"][0])
            else:
                measured_reply(row["digest"], row["count"], data)
            counts["new_connections_valid"] += int(data["connected"])
        else:
            check(version in STOPPED and row["failure"] == "invalid_reply" and row["http"] == 200)
            counts["rejected"] += 1
            counts["rejected_questions"] += row["count"]
            if version == 8:
                check("observation" not in row)
                counts["held"] += MAX_CHARGE
                continue
            detail = row["observation"]
            check(detail["diagnostic"]["model_match"] and detail["diagnostic"]["usage_valid"])
            check(detail["diagnostic"]["count"] == row["count"])
            data = detail["verified_usage"]
        check(
            integer(data["input_tokens"], 1, 65536) and integer(data["output_tokens"], 0, 2**63 - 1)
        )
        counts["input_tokens"] += data["input_tokens"]
        counts["output_tokens"] += data["output_tokens"]
        counts["settled"] += 1
    check(counts["rejected"] == int(version in STOPPED))
    check(not record["complete"] or counts["sent"] == spec["count"])
    # Even all settled costs plus a full concurrent wave must fit here.
    check(counts["input_tokens"] * RATE + spec["parallel"] * MAX_CHARGE <= spec["cap"])
    return dict(
        sent=counts["sent"],
        questions=counts["questions"],
        planned=spec["count"],
        settled=counts["settled"],
        unsettled=counts["sent"] - counts["settled"],
        rejected=counts["rejected"],
        rejected_questions=counts["rejected_questions"],
        new_connections_valid=counts["new_connections_valid"],
        input_tokens=counts["input_tokens"] if counts["settled"] else None,
        output_tokens=counts["output_tokens"] if counts["settled"] else None,
        usage_nano=counts["input_tokens"] * RATE,
        held_nano=counts["held"],
        cap_nano=spec["cap"],
        status="complete" if record["complete"] else "stopped",
        elapsed_ns=record.get("elapsed_ns"),
        peak_bytes=record.get("peak_bytes"),
    )


def summary(*, cumulative=False):
    existing = {p.name for p in DATA.glob("jev-v*-measured.json")}
    check(existing == {f"jev-v{k}-measured.json" for k in CAMPAIGNS}, "unregistered measurement")
    ids = CAMPAIGNS
    scope = "V8 through V30 physical calls under one authorization, excluding V1. Null means no verified usage."
    if cumulative:
        check(
            {p.name for p in DATA.glob("independent-v*-measured.json")}
            == {f"independent-v{k}-measured.json" for k in FOLLOW_UP}
        )
        ids += FOLLOW_UP
        scope = (
            "Cumulative V8 through V46 under one grant, excluding V1. The first V8 cost is unknown."
        )
    identities = set()
    studies = {str(n): check_one(n, measurement(n), identities) for n in ids}
    keys = (
        "sent",
        "settled",
        "unsettled",
        "rejected",
        "rejected_questions",
        "questions",
        "input_tokens",
        "output_tokens",
        "usage_nano",
        "held_nano",
    )
    totals = {k: sum(s[k] or 0 for s in studies.values()) for k in keys}
    check(
        totals["sent"] == len(identities) <= MAX_ATTEMPTS and len(identities) * MAX_CHARGE <= HARD
    )
    check(totals["usage_nano"] + totals["held_nano"] <= HARD)
    check(totals["settled"] + totals["unsettled"] == totals["sent"])
    exposure = totals["usage_nano"] + totals["held_nano"]
    check(totals["usage_nano"] == totals["input_tokens"] * RATE)
    check(totals["held_nano"] == totals["unsettled"] * MAX_CHARGE)
    out = dict(
        model="jev-1.16.0",
        scope=scope,
        rate_nano=RATE,
        authorization=dict(
            limit_nano=HARD,
            floor_nano=FLOOR,
            exposure_nano=exposure,
            remaining_nano=HARD - exposure,
            max_attempts=MAX_ATTEMPTS,
            max_per_request_nano=MAX_CHARGE,
            attempts_left=MAX_ATTEMPTS - totals["sent"],
        ),
        studies=studies,
        totals=totals,
    )

    if cumulative:
        out["new_totals"] = {k: sum(studies[str(n)][k] for n in FOLLOW_UP) for k in keys}
        old = json.loads((DATA / "jev-live-summary.json").read_bytes())
        check(all(totals[k] == old["totals"][k] + out["new_totals"][k] for k in keys))
        check(all(studies[n] == s for n, s in old["studies"].items()))
    return out


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cumulative", action="store_true", help="Include the independent follow-up studies."
    )
    print(
        json.dumps(
            summary(cumulative=parser.parse_args().cumulative),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    )
