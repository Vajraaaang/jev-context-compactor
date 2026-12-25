"""Append a separate blinded reader queue using only unmodified 8K input protocols."""

import json
from collections import defaultdict
from pathlib import Path

from research.v05.local_usage import COUNTER, PACKETS, settings
from research.v05.public import SCHEMA, digest, ensure, file_digest
from research.v05.ruler import assignments
from research.v06.replay import packets

SOURCE = "cf81ebb354b5bf04d848cc5ebb9f9c2adb3f4da6e92b3ea88b0d40abdf1230e6"


def prompt(row, system, limits):
    ensure(row["schema"] == SCHEMA.decode() and digest(row["stdin"].encode()) == row["packet"])
    question = row["stdin"] + "\nInput schema:\n" + row["schema"]
    return digest(json.dumps([system, question, limits[row["d"]]], separators=(",", ":")).encode())


def schedule(root, folder):
    ensure(file_digest(folder / "ruler.jsonl") == SOURCE)
    main = root / "rmain-packets.jsonl"
    ensure(file_digest(main) == PACKETS and file_digest(root / "rmain-counts.json") == COUNTER)
    config = settings(root / "run_local_metered.py")
    # Do not open the control answers. Preflight original packet and token identities only.
    seen = defaultdict(list)
    with main.open("rb") as fd:
        for line in fd:
            r = json.loads(line)
            if r["status"] == "packed":
                seen[prompt(r, *config)].append((r["i"], r["arm"], r["source"], r["packet"]))
    ensure(len(seen) == 1126)
    cases = [i for i, _, _, j in assignments("main", 4) if j in (2, 3)]
    new = []
    mapped = []
    for r, i in zip(packets(folder, "ruler"), cases, strict=True):
        ensure(i == r["i"] and r["arm"] == "ruler")
        ref = None
        h = None
        if r["status"] == "packed":
            h = prompt(r, *config)
            if h in seen:
                ensure(all((i, r["source"], r["packet"]) == (j, s, p) for j, _, s, p in seen[h]))
                ref = seen[h][0][1]
            else:
                new.append(
                    {
                        **{k: v for k, v in r.items() if k not in ("trace", "blocks")},
                        "arm": "intact",
                    }
                )
        else:
            ensure(r["status"] == "score_unavailable")
        mapped.append(dict(i=i, status=r["status"], input_sha=h, prior=ref))
    ensure(
        len(mapped) == 130 and len(new) == 31 and len({prompt(r, *config) for r in new}) == len(new)
    )
    return new, mapped


def prepare(root, folder):
    new, bindings = schedule(root, folder)
    files = [root / "rintact-packets.jsonl", folder / "rintact-link.jsonl"]
    for path, values in zip(files, (new, bindings), strict=True):
        with path.open("x") as fd:
            for v in values:
                fd.write(json.dumps(v, ensure_ascii=False, separators=(",", ":")) + "\n")
        print(path.name, len(values), file_digest(path))
    return files


if __name__ == "__main__":
    import os
    import sys

    os.umask(0o077)
    prepare(*map(Path, sys.argv[1:]))
