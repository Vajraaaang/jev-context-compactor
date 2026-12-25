"""Within-question contrasts across the sealed LongBench views, without new decisions."""

import json
from pathlib import Path

from research.provenance import DATA
from research.v05.public import ARMS, ensure, file_digest
from research.v05.statistics import RESAMPLES, break_even, clustered, counts, pairs
from research.v05.tables_public import LABELS, interval, price, table
from research.v05.usage import check

TAGS = ("lb4096", "lb2048", "lookup")


def panel(data):
    by_id = {k: {x["i"]: x for x in data[k]["items"]} for k in TAGS}
    for tag, rows in by_id.items():
        ensure(len(rows) == len(data[tag]["items"]) == data[tag]["assigned"])
    full, small, fetch = (by_id[t] for t in TAGS)
    ensure(full.keys() == small.keys() == set(range(503)))
    ensure(fetch.keys() == {i for i, row in full.items() if row["d"] in (3, 4)})
    ensure(len(fetch) == 89)
    for i, base in full.items():
        for other in (small[i], fetch.get(i, small[i])):
            ensure(all(base[k] == other[k] for k in ("i", "d", "h", "l", "cal")))
            ensure(all(base["arms"][a]["before"] == other["arms"][a]["before"] for a in ARMS))
    for i, item in fetch.items():
        for arm, out in item["arms"].items():
            before = small[i]["arms"][arm]
            for field in ("score_requests", "score_input", "score_output", "score_nano", "trigger"):
                ensure(before[field] == out[field])
            ensure(0 <= out["evidence"] <= 1536 and out["recovered"] == int(out["evidence"] > 0))
            if not out["recovered"]:
                ensure(before["earned"] == out["earned"] and before["after"] == out["after"])
            else:
                ensure(before["status"] == "graded" and before["after"] < out["after"] <= 4096)
            if before["status"] == "graded":
                ensure(out["reader_requests"] == 2)
    return by_id


def contrast(by_id, left, right, arm, *, n=RESAMPLES):
    ids = sorted(by_id[left])
    rows = [
        dict(
            i=i,
            d=by_id[left][i]["d"],
            arms={tag: by_id[tag][i]["arms"][arm] for tag in (left, right)},
        )
        for i in ids
    ]
    result = pairs(rows, left, right)
    result["arms"] = counts(rows, (left, right))
    result["break_even"] = break_even(result["arms"][left], result["arms"][right])
    # Three tier comparisons per method. All are diagnostics outside the primary gate.
    for label, field in (("domain", "d"), ("item", "i")):
        result[label] = clustered(rows, left, right, field, 3, n)
    if (left, right) == ("lookup", "lb2048"):
        rerun = [x for x in rows if x["arms"][left]["recovered"]]
        # The action precedes answering in deployment. As a separate sensitivity,
        # charge the direct read as well whenever a second answer was actually obtained.
        duplicate = sum(x["arms"][right]["reader_nano"] for x in rerun)
        result["fetches"] = len(rerun)
        result["direct_then_lookup_nano"] = result["arms"][left]["total_nano"] + duplicate
    return result


def analyze(folder=DATA):
    paths = {k: folder / f"v05-{k}.json" for k in TAGS}
    data = {k: json.loads(p.read_bytes()) for k, p in paths.items()}
    by_id = panel(data)
    usage = json.loads((folder / "v05-wave2-usage.json").read_bytes())
    check(usage)
    jobs = usage["physical"]
    primary = {"lbcal", "lbcal_reader", "lbmain", "lbmain_reader"}
    groups = {
        "lb4096": primary,
        "lb2048": {k.replace("lb", "lb2", 1) for k in primary},
        "lookup": {"lookup", "recovered"},
    }
    names = set().union(*groups.values())
    ensure({j["name"] for j in jobs} == names | {"canary", "rcal"} and len(jobs) == len(names) + 2)
    physical = {}
    for tag, members in groups.items():
        selected = [j for j in jobs if j["name"] in members]
        totals = {
            k: sum(j[k] for j in selected)
            for k in ("calls", "input", "output", "settled_nano", "wall_ns")
        }
        union = data[tag]["physical"]
        ensure(union["calls"] >= totals["calls"] and union["cost"] >= totals["settled_nano"])
        physical[tag] = dict(
            **totals,
            prior_calls=union["calls"] - totals["calls"],
            prior_nano=union["cost"] - totals["settled_nano"],
        )
    result = dict(
        sources={k: file_digest(p) for k, p in paths.items()},
        physical=physical,
        contrasts={},
    )
    for a, b in (("lb2048", "lb4096"), ("lookup", "lb2048"), ("lookup", "lb4096")):
        result["contrasts"][a + "_" + b] = {k: contrast(by_id, a, b, k) for k in ARMS}
    return result


def report():
    data = json.loads((DATA / "v05-tiers.json").read_bytes())
    c = data["contrasts"]
    rows = []
    for k in ARMS:
        r = c["lookup_lb2048"][k]
        v = c["lookup_lb4096"][k]
        row = [
            LABELS[k],
            v["arms"]["lb4096"]["accepted"],
            r["arms"]["lb2048"]["accepted"],
            r["fetches"],
            r["win"],
            r["loss"],
            r["arms"]["lookup"]["accepted"],
            interval(r["item"]["ci"]),
            price(r["direct_then_lookup_nano"] / 1e9),
        ]
        rows.append(row)
    return table(
        [
            "Arm",
            "4K",
            "2K",
            "Fetched",
            "Fixed",
            "Spoiled",
            "Final",
            "Δ vs 2K, item CI (pp)",
            "Both reads USD",
        ],
        rows,
    )


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    with args.output.open("x") as out:
        out.write(
            json.dumps(analyze(), separators=(",", ":"), allow_nan=False, sort_keys=True) + "\n"
        )
