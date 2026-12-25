"""Offline price sensitivity for recorded Qwen generations, in integer nanodollars."""

import json
from dataclasses import dataclass
from fractions import Fraction

from research.provenance import DATA
from research.v05.public import ensure, file_digest
from research.v05.tables_public import table

CATALOG = "v05-qwen-prices"
NANO = 10**9
NAMES = {"huggingface": "Hugging Face · NEAR AI", "prime": "Prime Intellect Flex"}


def read(name):
    return json.loads((DATA / (name + ".json")).read_bytes())


@dataclass(frozen=True)
class Workload:
    calls: int
    inputs: int
    outputs: int

    def __post_init__(self):
        ensure(all(type(n) is int and n >= 0 for n in (self.calls, self.inputs, self.outputs)))

    def quote(self, rate):
        return self.inputs * rate["input"] + self.outputs * rate["output"]


def combine(rows):
    rows = tuple(rows)
    return Workload(*(sum(getattr(r, f) for r in rows) for f in ("calls", "inputs", "outputs")))


def observations():
    """Count actual generations once, including calibration and the incomplete coding panel."""

    def counters(rows):
        fresh = [r for r in rows if not r.get("local_reuse") and r.get("reader_input")]
        return Workload(
            len(fresh),
            sum(r["reader_input"] for r in fresh),
            sum(r["reader_local_out"] for r in fresh),
        )

    panels = {}
    for suffix, title in (("cal", "RULER calibration"), ("main", "RULER main")):
        study = read("v05-ruler-" + suffix)
        job = study["local"]
        use = counters(r for item in study["items"] for r in item["arms"].values())
        ensure(use == Workload(job["calls"], job["prompt"], job["output"]))
        panels[title] = use
    extra = read("v06-ruler")
    job = extra["profile"]["jobs"]["rintact"]["inference"]
    use = counters(r["intact"] for r in extra["assignments"])
    ensure(use == Workload(job["calls"], job["prompt"]["total"], job["output"]["total"]))
    panels["RULER Intact additions"] = use
    fit = read("v05-qwen-16k")
    use = counters(r for item in fit["items"] for r in item["arms"].values())
    ensure(use.calls == use.outputs == len(fit["items"]) * 3)
    panels["LongBench 16K, original three methods"] = use
    extra = read("v06-qwen-16k")
    use = counters(item["arms"]["intact"] for item in extra["items"])
    ensure(use.calls == use.outputs == extra["reuse"]["new"])
    panels["LongBench Intact additions"] = use
    agents = read("v05-agent-observations")
    ensure(agents["scope"] == "partial")
    panels["SWE calibration, observed turns"] = combine(
        [Workload(r["generations"], r["prompt"], r["output"]) for r in agents["items"]]
    )
    return panels


def lowest(work, offers):
    """Minimize the joint bill on a single route eligible for the largest tested window."""
    eligible = [r for r in offers if r["context"] >= 16384]
    ensure(eligible and len({r["route"] for r in offers}) == len(offers))
    ensure(all(type(r[k]) is int and r[k] >= 0 for r in eligible for k in ("input", "output")))
    return min(eligible, key=lambda r: (work.quote(r), r["route"]))


def rates():
    d = read(CATALOG)
    ensure(d["model"] == "Qwen/Qwen3.8-27B" and d["unit"] == "nanodollars_per_token")
    ensure(d["mlx_routes"] == 0 and set(d["offers"]) == set(NAMES))
    work = combine(observations().values())
    result = {k: lowest(work, d["offers"][k]) for k in NAMES}
    ensure(result["huggingface"]["route"] == "near-ai")
    ensure(result["prime"]["route"] == "qwen/qwen3.8-27b-flex")
    return result


def standalone(arm, rate):
    """Every deployment pays for its own selection and each delivered reader input."""
    ensure(arm["reader_nano"]["total"] == 0 and arm["held_nano"]["total"] == 0)
    work = Workload(arm["observed"], arm["reader_input"]["total"], arm["reader_local_out"]["total"])
    reader = work.quote(rate)
    selection = arm["score_nano"]["total"]
    ensure(selection == arm["total_nano"])
    total = selection + reader
    return reader, total, Fraction(total, arm["accepted"]) if arm["accepted"] else None


def usd(n, places=9):
    return "—" if n is None else f"${float(n) / NANO:.{places}f}"


def tables():
    panels = observations()
    totals = combine(panels.values())
    rows = []
    catalog = read(CATALOG)
    best = rates()
    for k, r in best.items():
        rows.append(
            [
                NAMES[k],
                len(catalog["offers"][k]),
                f"${r['input'] / 1000:.2f}",
                f"${r['output'] / 1000:.2f}",
                usd(totals.quote(r)),
            ]
        )
    out = [
        table(["Route", "Offers compared", "Input USD / M", "Output USD / M", "Reader USD"], rows)
    ]
    usage = []
    for title, v in [*panels.items(), ("Total", totals)]:
        usage.append(
            [
                title,
                f"{v.calls:,}",
                f"{v.inputs:,}",
                f"{v.outputs:,}",
                *[usd(v.quote(p)) for p in best.values()],
            ]
        )
    out.append(
        table(["Observed work", "Generations", "Input", "Output", "HF USD", "Prime USD"], usage)
    )
    methods = {
        "full": "Full",
        "bm25": "BM25",
        "v04": "Jev v0.4",
        "v05": "Jev v0.5",
        "intact": "Intact v0.6",
        "suffix": "Strict suffix",
        "edges": "Head + tail",
    }
    for name, title in (
        ("v05-qwen-16k", "LongBench · 15 questions"),
        ("v05-ruler-main", "RULER · 260 cases"),
    ):
        report = read(name + "-analysis")
        ensure(report["source"] == file_digest(DATA / (name + ".json")))
        costs = []
        for method, label in methods.items():
            if method not in report["arms"]:
                continue
            arm = report["arms"][method]
            hf = standalone(arm, best["huggingface"])
            pi = standalone(arm, best["prime"])
            costs.append(
                [
                    label,
                    arm["accepted"],
                    f"{arm['reader_input']['total']:,}",
                    f"{arm['reader_local_out']['total']:,}",
                    usd(arm["total_nano"]),
                    usd(hf[1]),
                    usd(hf[2]),
                    usd(pi[1]),
                    usd(pi[2]),
                ]
            )
        out.extend(
            [
                "### " + title,
                table(
                    [
                        "Method",
                        "Correct",
                        "Input",
                        "Output",
                        "Jev USD",
                        "HF total",
                        "HF / correct",
                        "Prime total",
                        "Prime / correct",
                    ],
                    costs,
                ),
            ]
        )
    return "\n\n".join(out)
