"""Independent phase scorecard. Build each measured row from the frozen records."""

import json
from decimal import Decimal

from .execution import audit
from .provenance import DATA

LABELS = {
    "jev": "Jev",
    "joint": "Jev joint",
    "bundle": "Jev grouped",
    "join": "Signed join",
    "char3": "Trigrams",
    "recency": "Recency",
    "full": "Full¹",
}


def result(v):
    return json.loads((DATA / f"jev-v{v}-analysis.json").read_bytes())


def number(x):
    return "—" if x is None else f"{x:,}"


def ms(x):
    return "—" if x is None else f"{x / 1e6:,.2f}"


def charge(nano, denominator=1):
    if not denominator:
        return "—"
    return f"{Decimal(nano) / 10**9 / denominator:.9f}"


def rows():
    for v, arms in [
        (38, ("jev", "join", "char3", "recency", "full")),
        (46, ("bundle", "joint", "join", "full")),
    ]:
        tasks = result(v)["summary"]
        cases = result(v - 1)["summary"]["all"]
        output = []
        for k in arms:
            t = tasks["all"][k]
            cost = t["logical_nano"]
            output.append(
                (
                    LABELS[k],
                    cases[k]["complete"],
                    t["correct"],
                    t["supported_correct"],
                    t["abstain"],
                    t["false_proceed"],
                    number(t["score_input"]),
                    number(t["reader_input"]),
                    charge(cost),
                    charge(cost, t["correct"]),
                )
            )
        yield f"decisions{v}", output
    observed = result(38)
    yield (
        "strata38",
        [
            (
                label,
                subset["jev"]["assigned"],
                *(subset[k]["correct"] for k in ("jev", "join", "full")),
                charge(subset["jev"]["logical_nano"]),
                charge(subset["join"]["logical_nano"]),
            )
            for key, label in (
                ("variant_indirect", "Paraphrase"),
                ("variant_literal", "Literal"),
                ("area_debug", "Debugging"),
                ("area_incident", "Incident"),
                ("area_support", "Support"),
                ("area_research", "Research"),
            )
            for subset in [observed["summary"][key]]
        ],
    )
    differences = []
    for v, keys in [
        (37, ("join", "tfidf", "bm25", "char3", "recency")),
        (38, ("join", "char3", "recency")),
        (39, ("stale", "hostile")),
        (45, ("joint", "join")),
        (46, ("joint", "join")),
    ]:
        for k in keys:
            c = result(v)["contrasts"][k]
            loo = c["leave_out_pp"].values()
            rel = c["relative_bounds_pct"]

            def span(pair):
                return " to ".join(f"{v:.2f}" for v in pair)

            differences.append(
                (
                    f"[V{v} vs {LABELS.get(k, k)}](../evidence/jev-v{v}-analysis.json)",
                    len(loo),
                    f"{c['wins']} / {c['losses']}",
                    f"{c['both']} / {c['neither']}",
                    f"{c['bounds_pp'][0]:+.2f}",
                    f"{rel[0]:+.2f}" if rel else "—",
                    span(c["marginal95_pp"]),
                    span(c["adjusted_pp"]),
                    span((min(t[0] for t in loo), max(t[1] for t in loo))),
                )
            )
    yield "paired-new", differences
    yield (
        "reader39",
        [
            (
                k,
                t["correct"],
                t["abstained"],
                t["false_proceed"],
                t["high_confidence_errors"],
                t["counterclaim"],
                number(t["input_tokens"]),
            )
            for k in ("neutral", "stale", "hostile", "missing")
            for t in [result(39)["summary"][k]]
        ],
    )
    yield (
        "workflows40",
        [
            (
                x["work"] + (" A" if i % 2 == 0 else " B"),
                number(x["before"]),
                x["cap"],
                x["requests"],
                j["after"],
                " / ".join(str(r) for r in j["first_rank"]),
                "yes" if j["complete"] else "no",
                "yes" if x["controls"]["overlap"]["complete"] else "no",
                number(x["pinned"]["after"]),
                ms(x["first"][1]),
                ms(x.get("repeat", [None] * 3)[1]),
            )
            for i, x in enumerate(result(40)["rows"])
            for j in [x["selected"]]
        ],
    )
    yield (
        "packing41",
        [
            (
                k,
                t["greedy"]["assigned"],
                t["greedy"]["supported"],
                t["sum"]["supported"],
                t["above_background"]["supported"],
                t["sum"]["losses"],
                t["above_background"]["losses"],
                t["sum"]["new_adverse"],
                t["above_background"]["new_adverse"],
            )
            for k, t in result(41)["summary"].items()
        ],
    )
    stages = []
    for s in result(44)["stages"]:
        metrics = s.get("coverage") or {}
        coverage = (
            " / ".join(
                "missing" if t is None else "yes" if t else "no" for t in metrics.get("hits", ())
            )
            or "refused"
        )
        stages.append(
            (
                s["step"] + 1,
                "AB"[s["objective"]],
                s["size"],
                number(s["before"]),
                number(metrics.get("after")),
                s.get("sends", 0),
                s.get("hits", 0),
                number(s.get("billed", 0)),
                ms(s.get("decision_ns", s.get("refusal"))),
                ms(s.get("ns", {}).get("verify")),
                coverage,
            )
        )
    yield "scale44", stages
    study = json.loads((DATA / "jev-v49-profile.json").read_bytes())["summary"]
    yield (
        "cost49",
        [
            (
                k,
                ms(t["raw"]["median"]),
                ms(t["raw"]["p95"]),
                f"{100 * (study['ratio'][k] - 1):+.2f}%",
            )
            for k, t in study["by_version"]["current"].items()
            if "raw" in t
        ],
    )
    grant = audit.summary(cumulative=True)
    if grant != json.loads((DATA / "independent-usage.json").read_bytes()):
        raise ValueError("stale independent accounting")
    usage = []
    for i in audit.FOLLOW_UP:
        s = grant["studies"][str(i)]
        raw = audit.measurement(i)
        t = result(i)["attempt_ns"]
        usage.append(
            (
                f"[V{i}](../evidence/jev-v{i}-plan.json)",
                f"[{s['sent']}](../evidence/independent-v{i}-measured.json)",
                number(s["questions"]),
                number(s["input_tokens"]),
                number(s["output_tokens"]),
                charge(s["usage_nano"]),
                f"{s['cap_nano'] / 1e9:.2f}",
                ms(t["median"]),
                ms(t.get("p95")),
                ms(t.get("p99")),
                f"{s['sent'] * 1e9 / s['elapsed_ns']:.2f}",
                f"{s['peak_bytes'] / 2**20:.1f}",
                f"`{raw['implementation'][:10]}`",
            )
        )
    yield "usage-new", usage
