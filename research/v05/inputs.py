"""Digest, version and size checks for RULER. No grader data in the public manifest."""

import json
import tarfile
from collections import defaultdict

from research.v05.grading import RULER_EVAL, RULER_METRICS
from research.v05.public import RULER_REV, digest, ensure, file_digest
from research.v05.ruler import FAMILIES, LENGTHS, assignments
from research.v05.statistics import distribution

ARCHIVE = "c0a1d18054f55fde1cd23cbc405feb65d70e9d6a6f398bd25cd72a4446208456"
BACKGROUNDS = {
    "PaulGrahamEssays.json": "58e352531a80cef2d22c205dbebfbfd64a8afe55a32434de845f200718756c65",
    "english_words.json": "affcd6d45fdf3cc843d585c99c97ad615094e760e6c4756b654bab6c73bc2eca",
    "squad.json": "80a5225e94905956a6446d296ca1093975c4d3b3260f1d6c8f68bc2ab77182d8",
    "hotpotqa.json": "e3da074df24e8369009918aa5cdbdd254dadcde4c63f7569d36afd6f2268caa8",
}
SEEDS = dict(cal=50600, main=60000, more=70000, extra=80000)
QA = dict(cal=0, main=10, more=1510, extra=3010)


def source(root):
    archive = root / "repo0.tar.gz"
    ensure(file_digest(archive) == ARCHIVE)
    hashes = {}
    with tarfile.open(archive) as tree:
        for m in tree:
            if not m.isfile():
                continue
            key = m.name.split("/", 1)[1]
            if not key.endswith((".py", ".yaml", ".txt")):
                continue
            hashes[key] = digest(tree.extractfile(m).read())
            ensure(file_digest(root / "ruler" / key) == hashes[key])
    ensure(
        hashes["scripts/eval/evaluate.py"] == RULER_EVAL
        and hashes["scripts/eval/synthetic/constants.py"] == RULER_METRICS
    )
    for name, value in BACKGROUNDS.items():
        ensure(file_digest(root / "ruler/scripts/data/synthetic/json" / name) == value)
    return dict(
        revision=RULER_REV,
        archive=ARCHIVE,
        files=hashes,
        background=BACKGROUNDS,
        wrapper=file_digest(root / "generate.py"),
        template="base",
        tokenizer="o200k_base",
    )


def metadata(series, length, family):
    seed = SEEDS[series] + 10 * length + FAMILIES.index(family)
    offset = (
        QA[series] + LENGTHS.index(length) * (1 if series == "cal" else 300)
        if family.startswith("qa")
        else None
    )
    return seed, offset


def measure(root, series, n):
    ensure(n > 0 and series in SEEDS and (series != "cal" or n == 1))
    cells = defaultdict(list)
    for number, length, family, index in assignments(series, n):
        cells[(length, family)].append((number, index))
    result = []
    unique = set()
    for (length, family), members in cells.items():
        path = root / ("ruler-" + series) / str(length) / family / "validation.jsonl"
        data = path.read_bytes()
        lengths = []
        for raw, (_, expected) in zip(data.splitlines(), members, strict=True):
            o = json.loads(raw)
            ensure(o["index"] == expected and 0 < o["length"] <= length * 1024)
            ensure(o["input"] and o["answer_prefix"])
            whole = digest((o["input"] + o["answer_prefix"]).encode())
            ensure(whole not in unique, "identical generated item")
            unique.add(whole)
            lengths.append(o["length"])
        seed, offset = metadata(series, length, family)
        result.append(
            dict(
                length=length,
                family=family,
                n=n,
                seed=seed,
                qa_offset=offset,
                sha256=digest(data),
                lengths=distribution(lengths),
            )
        )
    return dict(series=series, n=n, assigned=len(unique), cells=result)


def verify(manifest):
    seen = set()
    questions = set()
    ensure(manifest["source"]["revision"] == RULER_REV and manifest["source"]["archive"] == ARCHIVE)
    ensure(manifest["source"]["background"] == BACKGROUNDS)
    for cohort in manifest["cohorts"]:
        series, n = cohort["series"], cohort["n"]
        assignments0 = list(assignments(series, n))
        ensure(cohort["assigned"] == len(assignments0) == sum(x["n"] for x in cohort["cells"]))
        expected = {(length, family) for _, length, family, _ in assignments0}
        ensure(len(cohort["cells"]) == len(expected))
        for c in cohort["cells"]:
            key = c["length"], c["family"]
            ensure(key in expected and c["n"] == n)
            expected.remove(key)
            seed, offset = metadata(series, *key)
            ensure((c["seed"], c["qa_offset"]) == (seed, offset))
            ensure((seed, key) not in seen)
            seen.add((seed, key))
            ensure(
                0
                < c["lengths"]["p50"]
                <= c["lengths"]["p95"]
                <= c["lengths"]["peak"]
                <= c["length"] * 1024
            )
            if offset is not None:
                for index in range(offset, offset + n):
                    ensure((c["family"], index) not in questions)
                    questions.add((c["family"], index))
        ensure(not expected)
