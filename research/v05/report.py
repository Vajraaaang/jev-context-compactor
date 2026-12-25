"""Read-only reduction of sanitized offline measurements. Never launch a worker."""

import json
import math
from collections import Counter
from hashlib import sha256
from statistics import median

from research.provenance import DATA
from research.v05.cases import ARMS, BASE, CAPS, FAMILIES, SIZES, TREE
from research.v05.collect import CANDIDATE, DESIGN, EQUAL, INITIAL
from research.v05.equal_cache import IDENTITY, METRICS, reduce_record, reference

FILE = DATA / "v05-ablation.json"
FIRST = DATA / "v05-ablation-initial.json"
CORRECTED_SHA = "0fac2296882715ab507f5ad0337cc708a91de718a771a05d49d3c6305d022080"
FIRST_SHA = "03e91f9d8756d44fbb83b27bd2734fb4048c499518cc6dc162349cefcb6eadf2"
RAW = {
    "native": "4420730ef27a4e1747e8052cf073c4822d24daa99cb6938f20a5f93ba12beb06",
    "fill": "0de79fe20b1621bfa4d2144201b1589af704448f7fb8c5d1594ae33443b3c237",
}
CELLS = {
    "logs": (5, 1),
    "rotation": (4, 24),
    "v52": (4, 5),
    "v56": (1, 6),
    "v65": (8, 2),
    "v67": (8, 4),
}


def check(ok, reason="inconsistent offline record"):
    if not ok:
        raise ValueError(reason)


def numeric(value):
    return type(value) is int and value >= 0


def timing(rows):
    result = {}
    for key in ("wall_ns", "cpu_ns"):
        raw = sorted(r[key] for r in rows)
        check(raw and all(numeric(v) and v > 0 for v in raw))
        result[key] = dict(total=sum(raw), p50=median(raw), p95=raw[math.ceil(0.95 * len(raw)) - 1])
    return result


def equal(records):
    """Bind fresh, numeric-only per-turn measurements to the original request and packet hashes."""
    archive = reference()
    expected = reduce_record()
    check(records.keys() == RAW.keys())
    result = {}
    for arm, d in records.items():
        check(d["arm"] == arm and d["capacity"] == 512 and d["totals"] == expected[arm])
        raw = (json.dumps(d, separators=(",", ":"), allow_nan=False) + "\n").encode()
        check(sha256(raw).hexdigest() == RAW[arm], "equal-cache worker record changed")
        rows = d["rows"]
        check(len(rows) == 32 and numeric(d["peak_bytes"]) and d["peak_bytes"] > 0)
        for i, row in enumerate(rows):
            check((row["timeline"], row["turn"]) == divmod(i, 4))
            ref = archive[f"{i // 4}-0-{arm}"][i % 4]
            check(all(ref[k] == row[k] for k in IDENTITY))
            check(row["misses"] + row["hits"] == row["requests"])
            if i % 4 == 3:
                check(row["misses"] == row["wire"] == row["questions"] == row["score_local"] == 0)
            else:
                check(all(row[k] == ref[k] for k in METRICS))
        check(all(sum(r[k] for r in rows) == expected[arm][k] for k in METRICS))
        result[arm] = {**expected[arm], **timing(rows), "peak_bytes": d["peak_bytes"]}
    result["fill_minus_native"] = {k: result["fill"][k] - result["native"][k] for k in METRICS}
    return result


def reduction(prior, current):
    return 1 - current / prior if prior else None


def prefix(rows):
    transitions = [r for r in rows if r.get("previous", 0)]
    stable = sum(r["prefix_bytes"] == r["previous"] for r in transitions)
    return dict(
        stable=stable,
        transitions=len(transitions),
        shared_bytes=sum(r["prefix_bytes"] for r in transitions),
        previous_bytes=sum(r["previous"] for r in transitions),
        fraction=stable / len(transitions) if transitions else None,
    )


def totals(rows):
    traffic = {
        k: sum(r[k] for r in rows)
        for k in ("misses", "hits", "duplicates", "questions", "scoring", "wire")
    }
    attempts = traffic["misses"] + traffic["hits"]
    pressured = [r for r in rows if r["before"] > r["cap"]]
    return dict(
        **traffic,
        assignments=len(rows),
        triggered=len(pressured),
        refusals=dict(Counter(r["refusal"] for r in rows if "refusal" in r)),
        hit_rate=traffic["hits"] / attempts if attempts else None,
        prefix=prefix(rows),
        multi_range=sum(r.get("spans", 0) for r in rows),
        unused=sum(r["cap"] - r["after"] for r in pressured),
        reader=sum(r["after"] for r in rows),
        probes=sum(r.get("probes", 0) for r in rows),
        retained=sum(r.get("retained", 0) for r in rows),
        **timing(rows),
    )


def key(row):
    return row["family"], row["timeline"], row["cap"], row["turn"]


def paired(cells):
    """A missing assignment, malformed cell or unequal history can never earn a pass."""
    check(set(cells) == {f"{f}-{arm}" for f in FAMILIES for arm in ARMS})
    data = {}
    result = {}
    for arm in ARMS:
        indexed = {}
        families = {}
        peaks = []
        for f in FAMILIES:
            c = cells[f"{f}-{arm}"]
            check((c["family"], c["arm"]) == (f, arm))
            peak = c["peak_bytes"]
            check(numeric(peak) and 0 < peak < 2**31)
            peaks.append(peak)
            rows = c["rows"]
            n, steps = CELLS[f]
            labels = {row["timeline"] for row in rows}
            check(len(labels) == n and len(rows) == n * steps * len(CAPS))
            check(
                {key(r) for r in rows}
                == {(f, t, b, j) for t in labels for b in CAPS for j in range(steps)}
            )
            if f == "logs":
                check(labels == set(map(str, SIZES)))
            for row in rows:
                check(
                    all(
                        numeric(row[k])
                        for k in (
                            "turn",
                            "cap",
                            "before",
                            "after",
                            "hits",
                            "misses",
                            "duplicates",
                            "questions",
                            "scoring",
                            "wire",
                        )
                    )
                )
                check(row["after"] <= row["cap"] and row["duplicates"] <= row["misses"])
                check(
                    row["wire"] <= 24000 * row["misses"]
                    and row["misses"] <= row["questions"] <= 8 * row["misses"]
                )
                if arm not in ("v04", "v05") or row["before"] <= row["cap"]:
                    check(not row["hits"] and not row["misses"])
                if "refusal" in row:
                    check(row["after"] == row["misses"] == 0 and row["before"] > row["cap"])
                else:
                    check(row["trigger"] is (row["before"] > row["cap"]))
                    check(len(row["source"]) == len(row["packet"]) == 64)
                    check(0 <= row["prefix_bytes"] <= row["previous"])
                    check(row["trigger"] or row["before"] == row["after"])
                indexed[key(row)] = row
            families[f] = {**totals(rows), "peak_bytes": peak}
        data[arm] = indexed
        check(indexed.keys() == data["v04"].keys())
        result[arm] = {
            **totals(list(indexed.values())),
            "families": families,
            "peak_bytes": max(peaks),
        }
    for k in data["v04"]:
        aligned = [data[a][k] for a in ARMS]
        check(
            len({r["before"] for r in aligned})
            == len({r["source"] for r in aligned if "source" in r})
            == 1
        )
        if aligned[0]["before"] <= aligned[0]["cap"]:
            check(len({r["packet"] for r in aligned}) == 1)
    old, new = result["v04"], result["v05"]

    def cut(f):
        a, b = old["families"][f], new["families"][f]
        return reduction(a["misses"], b["misses"])

    def multi(arm):
        return sum(r["misses"] for f, r in arm["families"].items() if f != "logs")

    shared = [
        k
        for k, r in data["v04"].items()
        if k[0] == "logs"
        and r["before"] > k[2]
        and all("refusal" not in data[arm][k] for arm in ("v04", "v05"))
    ]

    def leftover(arm):
        return sum(k[2] - data[arm][k]["after"] for k in shared)

    logs = reduction(old["families"]["logs"]["unused"], new["families"]["logs"]["unused"])
    all_multi = reduction(multi(old), multi(new))
    rotation = cut("rotation")
    check(
        bool(shared and rotation is not None and all_multi is not None and logs is not None),
        "missing primary denominator",
    )
    return dict(
        arms=result,
        miss_reduction={f: cut(f) for f in FAMILIES if f != "logs"},
        multi_turn_reduction=all_multi,
        waste_reduction=logs,
        successful_pairs=len(shared),
        successful_waste_reduction=reduction(leftover("v04"), leftover("v05")),
        pass_thresholds=bool(
            not new["duplicates"]
            and not new["refusals"]
            and rotation >= 0.50
            and all_multi >= 0.50
            and logs >= 0.80
        ),
    )


def services(cells, raw_pairs):
    """Reduce complete service diagnostics only. Missing arms and timepoints are fatal."""
    wanted = {
        "turn-v05",
        "epoch-v05",
        "projection-v04",
        "projection-v05",
        "wide-v04",
        "wide-v05",
        "capacity-v04",
    }
    check(set(cells) == wanted)
    for label, cell in cells.items():
        check(label == cell["job"] + "-" + cell["version"])
        check(numeric(cell["peak_bytes"]) and 0 < cell["peak_bytes"] < 2**31)
    by_turn = {}
    results = {}
    for name in ("turn", "epoch"):
        cell = cells[name + "-v05"]
        rows = cell["rows"]
        indexed = {(r["timeline"], r["cap"], r["turn"]): r for r in rows}
        check(len(rows) == len(indexed) == 288)
        check(
            set(indexed)
            == {(str(i), cap, j) for i in range(501, 505) for cap in CAPS for j in range(24)}
        )
        check(all(0 < r["after"] <= r["cap"] and r["recovered"] == r["omitted"] for r in rows))
        if name == "epoch":
            check(all(r["reset"] or r["prefix_bytes"] == r["previous"] for r in rows))
        by_turn[name] = indexed
        results[name] = {
            **timing(rows),
            "prefix": prefix(rows),
            "peak_bytes": cell["peak_bytes"],
            **{
                k: sum(r[k] for r in rows)
                for k in ("hits", "misses", "after", "recovered", "omitted", "reset")
            },
        }
    check(all(r["source"] == by_turn["turn"][k]["source"] for k, r in by_turn["epoch"].items()))
    for version in ("v04", "v05"):
        name = "projection-" + version
        rows = cells[name]["rows"]
        providers = ("responses",) if version == "v04" else ("responses", "chat", "anthropic")
        expected = {(p, n, cap) for p in providers for n in SIZES for cap in CAPS}
        check(
            len(rows) == len(expected)
            and {(r["provider"], r["size"], r["cap"]) for r in rows} == expected
        )
        for r in rows:
            check(bool(r.get("exported")) != ("refusal" in r))
        results[name] = {
            **timing(rows),
            "attempts": len(rows),
            "verified": sum(bool(r.get("native_budget_verified")) for r in rows),
            "exported": sum(bool(r.get("exported")) for r in rows),
            "multi_span_exports": sum(
                bool(r.get("exported")) and r.get("spans", 0) > 1 for r in rows
            ),
            "refusals": dict(Counter(r["refusal"] for r in rows if "refusal" in r)),
        }
        wide = cells["wide-" + version]["rows"]
        check(len(wide) == 5 and {r["timeline"] for r in wide} == set(map(str, SIZES)))
        check(all(r["cap"] == 65536 and r["after"] <= r["cap"] for r in wide))
        results["wide-" + version] = totals(wide)
    cap = cells["capacity-v04"]["rows"]
    wanted_keys = {key(r) for f in FAMILIES if f != "logs" for r in raw_pairs[f + "-v04"]["rows"]}
    check({key(r) for r in cap} == wanted_keys and len(cap) == len(wanted_keys))
    results["capacity"] = {
        k: sum(r.get(k, 0) for r in cap) for k in ("decision_misses", "transport_misses")
    }
    results["capacity"]["refusals"] = sum("refusal" in r for r in cap)
    results["pass_services"] = bool(
        results["projection-v05"]["verified"] == 45
        and results["epoch"]["recovered"] > 0
        and results["epoch"]["prefix"]["fraction"] > results["turn"]["prefix"]["fraction"]
        and not results["wide-v05"]["refusals"]
        and not results["wide-v05"]["duplicates"]
    )
    return results


def verify_artifact(data, *, initial=False):
    check(data["design"] == DESIGN and data["base"] == BASE and data["base_tree"] == TREE)
    expected = INITIAL if initial else CANDIDATE
    check(data["candidate"] == expected and data["equal_revision"] == EQUAL)
    check(data["external_attempts"] == data["external_spend_nano"] == 0)
    check(data["equal_summary"] == equal(data["equal_records"]))
    check(data["paired"] is not None and data["services"] is not None, "missing assignments")
    env = data["collection"]
    check(env["candidate"] == expected and env["freeze"] == DESIGN and env["base"] == BASE)
    check(env["base_tree"] == TREE)
    raw = (
        json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()
    check(
        sha256(raw).hexdigest() == (FIRST_SHA if initial else CORRECTED_SHA),
        "worker record changed",
    )
    if not initial:
        check(env["candidate_tree"] == "5bbb2f2cdbdca54d7d5e4fea698fabb3ff7df74a")
        check(
            env["runner"]
            == sha256((DATA.parent / "research/v05/collect.py").read_bytes()).hexdigest()
        )
        check(
            env["runtime"]["v04"] == json.loads(FIRST.read_bytes())["collection"]["runtime"]["v04"]
        )
    p = paired(data["paired"])
    m = services(data["services"], data["paired"])
    check(data["paired_summary"] == p and data["services_summary"] == m)
    check(
        data["decision"]
        == ("eligibility_only" if p["pass_thresholds"] and m["pass_services"] else "withhold")
    )


if __name__ == "__main__":
    verify_artifact(json.loads(FIRST.read_bytes()), initial=True)
    data = json.loads(FILE.read_bytes())
    verify_artifact(data)
    print(
        json.dumps(
            dict(
                decision=data["decision"],
                equal=data["equal_summary"],
                paired=data["paired_summary"],
                services=data["services_summary"],
            ),
            sort_keys=True,
        )
    )
