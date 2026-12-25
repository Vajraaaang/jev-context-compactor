"""Offline adapter for NVIDIA RULER. Separate model-facing inputs from references."""

import json
import os
import sys
from pathlib import Path

from research.v05.packets import Bundle, libraries, materialize, packets, plan_inputs
from research.v05.public import PRIMARY, Item, ensure

FAMILIES = (
    "niah_single_1",
    "niah_single_2",
    "niah_single_3",
    "niah_multikey_1",
    "niah_multikey_2",
    "niah_multikey_3",
    "niah_multivalue",
    "niah_multiquery",
    "vt",
    "cwe",
    "fwe",
    "qa_1",
    "qa_2",
)
CATEGORIES = ("Needle retrieval", "Variable tracking", "Aggregation", "Question answering")
CATEGORY = (0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 2, 3, 3)
LENGTHS = (16, 32, 64, 128, 256)
SERIES = ("cal", "main", "more", "extra")


def assignments(series, n):
    for length in LENGTHS:
        if (series == "cal" and length not in (32, 64)) or (series == "extra" and length != 256):
            continue
        for i, family in enumerate(FAMILIES):
            if series == "cal" and (length, family) in (
                (32, "niah_single_3"),
                (64, "niah_single_2"),
            ):
                continue
            for j in range(n):
                number = (
                    (1 + SERIES.index(series)) * 100000
                    + (LENGTHS.index(length) * len(FAMILIES) + i) * 1000
                    + j
                )
                yield number, length, family, j


def samples(root, series, n):
    previous = None
    for number, length, family, index in assignments(series, n):
        path = root / ("ruler-" + series) / str(length) / family / "validation.jsonl"
        if path != previous:
            rows = [json.loads(x) for x in path.read_bytes().splitlines()]
            ensure(n == len(rows))
            previous = path
        row = rows[index]
        raw = row["input"]
        ensure(row["index"] == index and 0 < row["length"] <= length * 1024)
        k = raw.rfind("\nWhat " if family.startswith("niah") else "\nQuestion:")
        ensure(0 < k < len(raw) - 1 and len(raw) - k < 4096)
        task = raw[k + 1 :] + "\n" + row["answer_prefix"]
        yield Item(number, FAMILIES.index(family), length, 0, raw[: k + 1], task)


def render(root, items, source, prior, output):
    """Verified reader packets and byte spans stay with the private input material."""
    libs = libraries(root)
    prepared = {(r["i"], r["arm"]): r for r in source["rows"]}
    count = 0
    with output.open("x") as f:
        for item in items:
            histories = materialize(item, libs)
            for row, out in packets(
                item, libs, histories, prepared, prior, PRIMARY, full=False, bounded=False
            ):
                if out is not None:
                    ensure(out.after <= PRIMARY)
                    row.update(
                        status="packed", stdin=out.stdin.decode(), schema=out.schema.decode()
                    )
                    row["retained"] = {d.id: d.retained for d in out.audit if d.retained}
                f.write(json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n")
                count += 1
    ensure(count == 5 * len(prepared) // 2)
    print("verified local packets", count)


def main(root, folder, mode, name, series, n, start, stop):
    os.umask(0o077)
    root, folder = Path(root), Path(folder)
    prior = json.loads((folder / "receipts.json").read_bytes())
    seen = {}
    for path in sorted(folder.glob("*.map")):
        m = json.loads(path.read_bytes())
        ensure(not set(seen).intersection(m["bindings"]))
        seen.update(m["bindings"])
    ensure(set(prior) <= set(seen))
    from itertools import islice

    items = islice(samples(root, series, int(n)), int(start), int(stop))
    if mode == "score":
        plan_inputs(root, items, Bundle(folder, name, seen, prior))
    elif mode == "render":
        render(
            root,
            items,
            json.loads((folder / (name + ".map")).read_bytes()),
            prior,
            root / (name + "-packets.jsonl"),
        )
    else:
        raise ValueError("unknown phase")


if __name__ == "__main__":
    ensure("sitecustomize" in sys.modules and hasattr(sys.modules["sitecustomize"], "guard"))
    main(*sys.argv[1:])
