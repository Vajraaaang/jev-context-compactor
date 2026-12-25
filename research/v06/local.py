"""Assemble the fourth local view without altering or rerunning the original three arms."""

import json
from collections import Counter
from pathlib import Path

from research.provenance import DATA
from research.v05 import fit
from research.v05.grading import PARSER, functions, longbench_labels
from research.v05.public import SCHEMA, digest, ensure, file_digest
from research.v05.resources import REV
from research.v05.statistics import RESAMPLES
from research.v06.geometry import PINS
from research.v06.replay import packets
from research.v06.statistics import summary

FRESH = {
    16: "4924a4502d25260b8cc73d21c16d78062d26baf1cb68700bf478e9172096039d",
    32: "dd47b9672661df42b90fb15ca4504cbb364f7d6a1ce9a8570b6f15a8d1f1b09d",
}
MATCHED = {
    16: "32abf780cc7c9e39bad115a8b43008f5017537e4b33c4fec625707e1c50a2326",
    32: "cc6d054406ec47c787fad60b64e2eddd494a8ecfbcae5bc77e96ac2827a57fb3",
}
NAMES = ("intact", "v05", "bm25", "full")


def verified_results(root, private, window, jobs):
    k = window * 1024
    name = f"{window}k"
    target = root / "v06-fit"
    ensure(file_digest(target / f"matched-{name}.json") == MATCHED[window])
    ensure(file_digest(target / (name + ".json")) == FRESH[window])
    ensure(file_digest(private / "intact.jsonl") == PINS["intact"])
    previous, _, old, links = fit.roster(root, k, jobs)
    ensure(previous == fit.roster_file(root / "qwen-fit", k))
    earlier = fit.read_outputs(root / "qwen-fit" / name, previous, old)
    roster = json.loads((target / f"matched-{name}.json").read_bytes())
    fresh = json.loads((target / (name + ".json")).read_bytes())
    ensure([r["i"] for r in roster] == sorted({i for i, _, _ in previous}))
    ensure(fresh == [[r["i"], "intact", r["key"]] for r in roster if r["prior"] is None])
    ensure(len(set(row["identity"] for row in roster)) == len(roster))
    scheduled = {r["i"] for r in roster}
    selected = {r["i"]: r for r in packets(private, "intact") if r["i"] in scheduled}
    prompts = {}
    for r in roster:
        i = r["i"]
        path = target / f"{i}-intact.json"
        ensure(file_digest(path) == r["key"])
        q = json.loads(path.read_bytes())
        row = selected[i]
        ensure(row["scores"] == links[i, "v05"]["scores"])
        ensure(row["source"] == old[i, "full"]["source"])
        ensure(q["i"] == i and q["arm"] == "intact" and q["tokens"] == r["tokens"] < k)
        ensure(q["system"] == old[i, "full"]["system"] and q["prefix"] == old[i, "full"]["prefix"])
        ensure(q["user"] == row["stdin"] + "\nInput schema:\n" + SCHEMA.decode())
        ensure(q["source"] == row["packet"])
        prompts[i, "intact"] = q
    original_ids = {r["identity"] for r in earlier.values()}
    new = fit.read_outputs(target / name, fresh, prompts)
    ensure(original_ids.isdisjoint(r["identity"] for r in new.values()))
    for r in roster:
        i = r["i"]
        proposal = prompts[i, "intact"]
        if r["prior"]:
            prior = old[i, r["prior"]]
            ensure(proposal["user"] == prior["user"] and proposal["sha"] == prior["sha"])
            result = earlier[i, r["prior"]]
        else:
            result = new[i, "intact"]
        ensure(result["identity"] == r["identity"] and result["template"] == proposal["sha"])
        r["response"] = result
    return roster, selected, fit.resources(target / name, new)


def extract(root, private, folder, jobs, window):
    expected = folder / f"v05-qwen-{window}k.json"
    fit.verify(folder, window * 1024)
    base = json.loads(expected.read_bytes())
    roster, views, profile = verified_results(root, private, window, jobs)
    answers = longbench_labels(root / "longbench.json")
    (parse,) = functions(root / "longbench/pred.py", PARSER, "extract_answer")
    result = []
    for x, r in zip(base["items"], roster, strict=True):
        i = x["i"]
        ensure(r["i"] == i)
        row = views[i]
        prediction = r["response"]
        legacy = x["arms"]["v05"]
        token = prediction["text"]
        ensure(parse(f"The correct answer is ({token})") == token)
        host = prediction["end"] - prediction["start"]
        # The measured selector span and fees are common. Charge each cold deployment in full.
        new = dict(
            legacy,
            earned=int(token == answers[i][0]),
            reader_input=r["tokens"],
            after=row["after"],
            reader_wall_ns=host,
            engine_ns=prediction["ns"],
            reader_cpu_ns=prediction["cpu"],
            cpu_ns=prediction["cpu"] + row["cpu_ns"],
            rss=prediction["rss"],
            mlx_peak=prediction["peak"],
            pack_ns=row["elapsed_ns"],
            adapter_ns=row["adapter_ns"],
            wall_ns=host + row["elapsed_ns"] + legacy["network_span_ns"],
            local_reuse=int(bool(r["prior"])),
        )
        result.append({**x, "arms": {**x["arms"], "intact": new}})
    return dict(
        items=result,
        previous=file_digest(expected),
        window=window,
        model=REV,
        schedule=FRESH[window],
        roster=MATCHED[window],
        resources=profile,
        reuse=dict(sorted(Counter(x["prior"] or "new" for x in roster).items())),
        extra_api_nano=0,
    )


def analyze(data, folder=DATA, *, n=RESAMPLES):
    window = data["window"]
    path = folder / f"v05-qwen-{window}k.json"
    ensure(data["previous"] == file_digest(path) and data["extra_api_nano"] == 0)
    ensure(
        data["model"] == REV
        and data["schedule"] == FRESH[window]
        and data["roster"] == MATCHED[window]
    )
    old = json.loads(path.read_bytes())
    items = data["items"]
    durations = []
    for row, recorded in zip(items, old["items"], strict=True):
        arms = row["arms"]
        ensure({**row, "arms": {a: arms[a] for a in fit.ARMS}} == recorded)
        x = arms["intact"]
        ensure(
            set(arms) == set(NAMES)
            and x["reader_local_out"] == 1
            and 0 < x["reader_input"] < window * 1024
        )
        ensure(0 < x["after"] <= 4096 and x["earned"] in (0, 1))
        ensure(x["wall_ns"] == x["reader_wall_ns"] + x["pack_ns"] + x["network_span_ns"])
        for f in (
            "before",
            "score_input",
            "score_nano",
            "score_requests",
            "network_span_ns",
            "active_ns",
        ):
            ensure(x[f] == arms["v05"][f])
        if not x["local_reuse"]:
            durations.append(x["reader_wall_ns"])
    ensure(sum(data["reuse"].values()) == len(items) and data["reuse"]["new"] == len(durations))
    ensure(sum(durations) == data["resources"]["host_ns"])
    result = summary(items, "v05", ("full", "bm25"), n=n)
    # Shared calibration overhead is spread over equally sized method assignments.
    histories = [old["resources"], data["resources"]]
    overhead = sum(r["monitor_ns"] - r["host_ns"] for r in histories) / 4
    gap = sum(r["gap_ns"] for r in histories) / 4
    for name, r in result["arms"].items():
        cells = [x["arms"][name] for x in items]
        resident = r["wall_ns"]["total"]
        warm = sum(x["wall_ns"] - x["network_span_ns"] for x in cells)
        r["time"] = dict(
            reader=r["reader_wall_ns"]["total"],
            ready=resident,
            metered=resident + overhead,
            continuous=resident + overhead + gap,
            warm=warm + overhead,
        )
        r["peak_mlx"] = max(x["mlx_peak"] for x in cells)
    a = result["arms"]["intact"]
    for name, c in result["pairs"].items():
        b = result["arms"][name]
        c["input_saved"] = 1 - a["reader_input"]["total"] / b["reader_input"]["total"]
        c["time"] = {}
        for mode, duration in a["time"].items():
            ref = b["time"][mode]
            u, v = a, b
            if mode == "warm":
                u, v = dict(a, total_nano=0), dict(b, total_nano=0)
            c["time"][mode] = dict(
                **fit.crossover(u, v, duration, ref),
                saved=1 - duration / ref,
                saved_per_correct=1 - duration * b["accepted"] / (ref * a["accepted"])
                if a["accepted"] and b["accepted"]
                else None,
            )
        c["time_uncertainty"] = {
            level: fit.time_sensitivity(items, "intact", name, field, overhead / len(items), n)
            for level, field in (("domain", "d"), ("item", "i"))
        }
    return result


def verify(folder, window):
    tag = f"v06-qwen-{window}k"
    path = folder / f"{tag}.json"
    data = json.loads(path.read_bytes())
    report = json.loads((folder / f"{tag}-analysis.json").read_bytes())
    ensure(report.pop("source") == file_digest(path))
    ensure(analyze(data, folder) == report)
    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("window", type=int, choices=MATCHED)
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--private", type=Path)
    parser.add_argument("--jobs", type=Path)
    args = parser.parse_args()
    if args.scratch:
        result = extract(args.scratch, args.private, args.folder, args.jobs, args.window)
        report = analyze(result, args.folder)
        base = args.folder / f"v06-qwen-{args.window}k"
        raw = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        with base.with_suffix(".json").open("x") as f:
            f.write(raw)
        with (base.parent / (base.name + "-analysis.json")).open("x") as f:
            f.write(
                json.dumps(
                    dict(source=digest(raw.encode()), **report),
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                )
                + "\n"
            )
    print("verified", verify(args.folder, args.window)["numerical_gate"])
