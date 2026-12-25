"""Independent trace and feasibility audit on all assigned inputs, without any new inference."""

import json
from collections import Counter, defaultdict
from pathlib import Path

from jev_compactor import count_tokens
from jev_compactor.tiles import merge
from research.provenance import DATA
from research.v05.discordance import ANCHORS, read_map
from research.v05.public import CHOICE_LIMIT, SCHEMA, choice, digest, ensure, file_digest
from research.v05.statistics import distribution
from research.v06.replay import Frozen, packets

PINS = {
    "intact": "e58726fe0923be80eead907433b4a9ae978c2a3e3301df469db7e2294c5d4d03",
    "fine": "692e821b7039c89705d7bc331ab019d41af657eba922c71d950e37d26dfb7cac",
    "stable": "f83c72a1864af4540a23427c56bb788adf7cdd548abbda0c50664a5b901047b3",
    "ruler": "cf81ebb354b5bf04d848cc5ebb9f9c2adb3f4da6e92b3ea88b0d40abdf1230e6",
}


def independent(r, keys, bindings):
    """Every retained result byte must belong to the union of selected scoring units."""
    groups = {}
    owners = defaultdict(list)
    actual = {}
    reasons = {}
    for name, sha, size, reason, units in r["blocks"]:
        ensure(name not in groups and len(sha) == 64)
        groups[name] = size
        reasons[name] = reason
        parts = r["retained"].get(name, [])
        if reason == "scored":
            ensure(parts and units)
            actual[name] = tuple(tuple(p) for p in parts)
        elif reason == "structural":
            ensure(not units and parts == [[0, size]])
        else:
            ensure(reason == "omitted" and not parts and not units)
    seen = set()
    ranges = defaultdict(list)
    slots = Counter()
    for j, unit in enumerate(r["trace"]):
        idx, g, batch, slot, rank, decision, pieces, key, binding, question, parent = unit
        ensure([key_ for key_, _ in pieces] == [f"c{g}", f"r{g}"])
        ensure(
            idx not in seen and rank == j + 1 and keys[batch] == key and bindings[key] == binding
        )
        ensure(len(question) == len(parent) == 64)
        seen.add(idx)
        slots[batch, slot] += 1
        for name, spans in pieces:
            ensure(name in groups)
            if decision == "selected" and spans and not name.startswith("c"):
                ensure(reasons[name] == "scored")
                owners[name].append(idx)
                for a, b in spans:
                    ensure(0 <= a < b <= groups[name])
                    ranges[name].append((a, b))
    ensure(len(slots) == len(seen) == r["units"] and set(slots.values()) == {1})
    ensure(seen == set(range(r["units"])))
    ensure(actual == {k: merge(v) for k, v in ranges.items()}, "an unscored excerpt was delivered")
    for name, _, _, reason, refs in r["blocks"]:
        if reason == "scored":
            ensure(refs == owners[name])
    return sum(len(v) for v in ranges.values())


def difference(a, b):
    """Set difference of byte ranges per source record."""
    out = {}
    for key, ranges in a.items():
        for start, stop in ranges:
            pos = start
            for left, right in b.get(key, ()):
                if right <= pos or left >= stop:
                    continue
                if left > pos:
                    out.setdefault(key, []).append([pos, left])
                pos = max(pos, right)
            if pos < stop:
                out.setdefault(key, []).append([pos, stop])
    return out


def clue(retained):
    return [
        int(any(a <= start and end <= b for a, b in retained.get(str(g), ())))
        for g, start, end in ANCHORS[466]
    ]


def example(original, retained):
    return dict(
        kept=retained,
        removed=difference(original, retained),
        added=difference(retained, original),
        coverage=clue(retained),
    )


def stable_trace(row, anchor):
    """The smaller layout uses the same immutable question set, with its own delivery choices."""
    ensure(row["scores"] == anchor["scores"] and row["source"] == anchor["source"])
    selected = defaultdict(list)
    trace = []
    for unit in anchor["trace"]:
        n, g = unit[:2]
        key, pieces = unit[6][1]
        ensure(key == f"r{g}" and pieces)
        spans = row["retained"].get(key, [])
        hit = all(any(i <= a < b <= j for i, j in spans) for a, b in pieces)
        if hit:
            selected[key].append(n)
        trace.append([*unit[:5], "selected" if hit else "budget", *unit[6:]])
    ensure(sum(map(len, selected.values())) == row["decisions"]["selected"])
    blocks = [
        [
            key,
            sha,
            size,
            "scored" if key in selected else "structural" if key in row["retained"] else "omitted",
            selected.get(key, []),
        ]
        for key, sha, size, _, _ in anchor["blocks"]
    ]
    return dict(row, trace=trace, blocks=blocks)


def audit(folder, jobs, original):
    old = next(r for r in read_map(original) if r["i"] == 466)
    before = {str(k): v for k, v in old["kept"].items()}
    frozen = Frozen(jobs)
    record = dict(source=PINS, clue={"v05": example(before, before)}, panels={})
    for mode, pin in PINS.items():
        ensure(file_digest(folder / f"{mode}.jsonl") == pin)
        rows = []
        anchors = packets(folder, "intact") if mode == "stable" else None
        for r in packets(folder, mode):
            if anchors:
                anchor = next(anchors)
                ensure(anchor["i"] == r["i"])
                if r["status"] == "packed":
                    r = stable_trace(r, anchor)
            origin = frozen.sources[r["i"], "v05", 2048 if mode == "fine" else 4096]
            s = {
                k: r[k]
                for k in (
                    "i",
                    "d",
                    "l",
                    "before",
                    "cap",
                    "status",
                    "cpu_ns",
                    "elapsed_ns",
                    "adapter_ns",
                    "rss",
                )
            }
            s.update(
                top_skipped=int(r.get("skipped_top", 0)),
                calls=len(r["scores"]),
                score_input=sum(frozen.receipts[k]["input"] for k in r["scores"]),
                choice_bytes=r.get("wire", 0),
                after=0,
                previous=origin["status"],
                verified_ranges=0,
            )
            if s["status"] == "packed":
                ensure(r["scores"] == origin["scores"])
                ensure(
                    count_tokens(r["stdin"]) + count_tokens(SCHEMA.decode())
                    == r["after"]
                    <= r["cap"]
                )
                if mode != "ruler":
                    req = choice(r["stdin"].encode())
                    ensure(
                        len(req.body) == s["choice_bytes"] <= CHOICE_LIMIT
                        and digest(req.body) == r["reader"]
                    )
                s["verified_ranges"] = independent(r, r["scores"], frozen.bound)
                s["after"] = r["after"]
                if r["i"] == 466:
                    now = {k[1:]: v for k, v in r["retained"].items() if k.startswith("r")}
                    record["clue"][mode] = example(before, now)
            rows.append(s)
        record["panels"][mode] = sorted(rows, key=lambda z: z["i"])
    return record


def verify(d):
    ensure(d["source"] == PINS and d["clue"]["v05"]["coverage"] == [0, 1, 0])
    original = d["clue"]["v05"]["kept"]
    for item in d["clue"].values():
        ensure(item == example(original, item["kept"]))
    out = {}
    for tag in PINS:
        rows = d["panels"][tag]
        ensure(len({r["i"] for r in rows}) == len(rows) == (130 if tag == "ruler" else 503))
        ok = [r for r in rows if r["status"] == "packed"]
        ensure(
            all(
                (r["after"] > 0) == (r["status"] == "packed") and r["after"] <= r["cap"]
                for r in rows
            )
        )
        ensure(all(r["verified_ranges"] > 0 for r in ok))
        ensure(all(r["choice_bytes"] <= CHOICE_LIMIT for r in rows))
        out[tag] = dict(
            statuses=dict(Counter(r["status"] for r in rows)),
            top=sum(r["top_skipped"] for r in rows),
            **{
                k: distribution([r[k] for r in rows])
                for k in (
                    "score_input",
                    "calls",
                    "cpu_ns",
                    "elapsed_ns",
                    "adapter_ns",
                    "after",
                    "rss",
                    "verified_ranges",
                )
            },
        )
    base = json.loads((DATA / "v05-lb2048.json").read_bytes())["items"]
    stable = d["panels"]["stable"]
    ensure([r["i"] for r in stable] == list(range(503)))
    delta = Counter()
    for r, prior in zip(stable, base, strict=True):
        ensure(r["i"] == prior["i"])
        k = prior["arms"]["v05"]
        key = (
            ("yes" if k["earned"] is not None else "no")
            + "_"
            + ("yes" if r["status"] == "packed" else "no")
        )
        delta[key] += 1
        delta[key + "_input"] += r["score_input"]
    return dict(layouts=out, stable_transition=dict(delta))


if __name__ == "__main__":
    import sys

    result = audit(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[4]))
    result["summary"] = verify(result)
    serialized = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    with Path(sys.argv[3]).open("x") as f:
        f.write(serialized)
    print(digest(serialized.encode()), result["summary"]["stable_transition"])
