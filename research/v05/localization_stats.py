"""Post-selection, repository-clustered evidence localization. Never an executable success."""

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from research.v05.localization import ARMS
from research.v05.public import BOOTSTRAP, ensure
from research.v05.statistics import RESAMPLES, compare, interval


def cluster_recall(items, left, right, level, n=RESAMPLES, adjust=3):
    hit, total = ("file_hits", "files") if level == "file" else ("hunk_hits", "hunks")
    buckets = defaultdict(list)
    for item in items:
        a, b = (item["arms"][k] for k in (left, right))
        ensure(a[total] == b[total] and 0 <= a[hit] <= a[total] and 0 <= b[hit] <= b[total])
        buckets[item["d"]].append((a[total], a[hit] - b[hit]))
    ids = sorted(buckets)
    values = [tuple(map(sum, zip(*buckets[k], strict=True))) for k in ids]
    denominator, difference = map(sum, zip(*values, strict=True))
    ensure(denominator > 0 and len(ids) >= 2)
    rng = random.Random(BOOTSTRAP)
    estimates = []
    for _ in range(n):
        size, gain = map(sum, zip(*rng.choices(values, k=len(ids)), strict=True))
        if size:
            estimates.append(gain / size)
    return dict(
        gain=difference,
        denominator=denominator,
        delta=difference / denominator,
        clusters=len(ids),
        replicates=n,
        multiplicity=adjust,
        undefined=n - len(estimates),
        ci=interval(estimates, adjust),
        leave_one_out={
            str(k): (difference - x) / (denominator - d) if denominator > d else None
            for k, (d, x) in zip(ids, values, strict=True)
        },
    )


def evaluate(data, *, n=RESAMPLES):
    items = data["items"]
    extended = "increment" in data
    arms = (*ARMS, "intact") if extended else ARMS
    ensure(len(items) == data["assigned"] == len({x["i"] for x in items}))
    repos = Counter(x["d"] for x in items)
    ensure(len(repos) == data["clusters"] and max(repos.values()) <= 3)
    ensure(data["cap"] == 4096 and data["study"] == "localization")
    charges = data["physical"]
    ensure(charges["cost"] == charges["input"] * 21 and charges["absent"] == charges["held"] == 0)
    ensure(data["integrity"] is True and sum(x["bytes"] for x in items) == data["source_bytes"])
    ensure(
        charges["logical"]
        == sum(
            r["reader_requests"] + r["score_requests"] for x in items for r in x["arms"].values()
        )
    )
    for x in items:
        ensure(25000 <= x["bytes"] <= 180000 and set(x["arms"]) == set(arms))
        ensure(x["l"] == x["bytes"] // 50000)
        for feature in ("available", "before", "files", "hunks", "no_preimage"):
            ensure(len({z[feature] for z in x["arms"].values()}) == 1)
        for k, z in x["arms"].items():
            ensure(
                z["score_nano"] == 21 * z["score_input"]
                and z["reader_nano"] == 21 * z["reader_input"]
            )
            ensure(not z["absent"] and not z["held_nano"])
            ensure(z["wire"] is None or z["wire"] <= 22500)
            ensure(z["after"] is None or z["after"] <= 4096)
            ensure(z["available"] in (0, 1) and bool(z["trigger"]) == (z["before"] > 4096))
            ensure((z["earned"] is None) == (z["status"] != "graded"))
            ensure(z["earned"] is None or (z["earned"] in (0, 1) and z["earned"] <= z["available"]))
            ensure(
                0 <= z["file_hits"] <= z["files"]
                and 0 <= z["hunk_hits"] <= z["hunk_overlap"] <= z["hunks"] - z["no_preimage"]
            )
            ensure(bool(z["available"]) or not z["file_hits"])
            if k not in ("v04", "v05", "intact") or not z["trigger"]:
                ensure(z["score_requests"] == 0)
            if extended:
                cap = x["ceiling"]
                ensure(
                    z["files"] == cap["files"]
                    and z["hunks"] == cap["hunks"]
                    and z["no_preimage"] == cap["no_preimage"]
                )
                ensure(
                    z["available"] == int(cap["file_hits"] > 0)
                    and z["file_hits"] <= cap["file_hits"] <= z["files"]
                )
                ensure(
                    z["hunk_hits"]
                    <= cap["hunk_hits"]
                    <= cap["hunk_overlap"]
                    <= z["hunks"] - z["no_preimage"]
                )
                ensure(z["hunk_overlap"] <= cap["hunk_overlap"])
                ensure(z["confident"] in (0, 1) and z["chosen_seen"] in (0, 1))
                ensure(z["earned"] is not None or not (z["confident"] or z["chosen_seen"]))
                ensure(not (z["earned"] and z["chosen_seen"]) or z["file_hits"])
        if extended:
            a, b = x["arms"]["intact"], x["arms"]["v05"]
            ensure(
                all(
                    a[k] == b[k]
                    for k in ("score_nano", "score_requests", "score_input", "score_output")
                )
            )
    controls = ("bm25", "mask", "suffix")
    if extended:
        from research.v06.statistics import summary

        results = summary(items, "v05", controls, field="d", integrity=data["integrity"], n=n)
        # Keep leave-one-out results without a per-repo catalogue of the task records.
        results["strata"].pop("d")
        results["ceiling"] = {
            k: sum(x["ceiling"][k] for x in items)
            for k in ("file_hits", "files", "hunk_hits", "hunks", "hunk_overlap", "no_preimage")
        }
        left = "intact"
    else:
        results = compare(
            items, ARMS, field="d", integrity=data["integrity"], controls=controls, n=n
        )
        left = "v05"
    for k, record in results["pairs"].items():
        for level in ("file", "hunk"):
            record[level] = cluster_recall(
                items,
                left,
                k,
                level,
                n=n,
                adjust=len(arms) - 1 if extended else (1 if k == "v04" else len(controls)),
            )
    for k in arms:
        rows = [it["arms"][k] for it in items]
        results["arms"][k].update(
            available=sum(r["available"] for r in rows),
            overlap=sum(r["hunk_overlap"] for r in rows),
            no_preimage=sum(r["no_preimage"] for r in rows),
            any_hit=sum(r["file_hits"] > 0 for r in rows),
            all_files=sum(r["file_hits"] == r["files"] for r in rows),
            all_hunks=sum(r["hunk_hits"] == r["hunks"] > 0 for r in rows),
            wrong_despite_file=sum(r["earned"] == 0 and r["file_hits"] > 0 for r in rows),
            wrong_despite_hunk=sum(r["earned"] == 0 and r["hunk_hits"] > 0 for r in rows),
            right_without_file=sum(r["earned"] == 1 and r["file_hits"] == 0 for r in rows),
        )
        if extended:
            results["arms"][k].update(
                right_chosen_file_seen=sum(r["earned"] == 1 and r["chosen_seen"] for r in rows),
                chosen_file_seen=sum(r["chosen_seen"] for r in rows),
            )
    return dict(**results, clusters=len(repos), sizes=dict(Counter(repos.values())))


def bind(data, original):
    from research.v05.public import file_digest

    ensure(file_digest(original) == data["original"])
    a = json.loads(original.read_bytes())
    for k in (
        "assigned",
        "study",
        "clusters",
        "cap",
        "assignment",
        "release",
        "source_bytes",
        "integrity",
    ):
        ensure(data[k] == a[k])
    for k in ("input", "output", "cost", "calls", "local", "wire"):
        ensure(data["physical"][k] == a["physical"][k] + data["increment"][k])
    for old, new in zip(a["items"], data["items"], strict=True):
        ensure(all(new[k] == old[k] for k in ("i", "d", "l", "bytes")))
        for key, r in old["arms"].items():
            ensure(
                new["arms"][key]
                == dict(
                    r,
                    confident=new["arms"][key]["confident"],
                    chosen_seen=new["arms"][key]["chosen_seen"],
                )
            )


def verify(folder, prefix="v05"):
    from research.v05.public import file_digest

    source = folder / (prefix + "-localization.json")
    data = json.loads(source.read_bytes())
    report = json.loads((folder / (prefix + "-localization-analysis.json")).read_bytes())
    ensure(report.pop("source") == file_digest(source))
    ensure((prefix == "v06") == ("increment" in data))
    if prefix == "v06":
        bind(data, folder / "v05-localization.json")
    ensure(report == json.loads(json.dumps(evaluate(data))))
    return report


if __name__ == "__main__":
    import argparse

    from research.v05.public import digest

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--source", type=Path)
    cli.add_argument("--prefix", choices=("v05", "v06"), default="v05")
    args = cli.parse_args()
    if args.source:
        raw = args.source.read_bytes()
        data = json.loads(raw)
        if args.prefix == "v06":
            bind(data, args.folder / "v05-localization.json")
        result = evaluate(data)
        with (args.folder / (args.prefix + "-localization.json")).open("xb") as f:
            f.write(raw)
        with (args.folder / (args.prefix + "-localization-analysis.json")).open("x") as f:
            f.write(
                json.dumps(
                    dict(source=digest(raw), **result),
                    allow_nan=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
        print("sealed", digest(raw))
    checked = verify(args.folder, args.prefix)
    print("verified", checked.get("passed", checked.get("numerical_gate")))
