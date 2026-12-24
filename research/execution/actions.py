"""Evidence versus actual next-action labels. No executable or model-graded outcomes."""

import json
import sys
from dataclasses import asdict

from ..provenance import DATA
from . import v20, v21
from .analysis import accounting, latency, paired
from .choice import OPTIONS, verify_choice
from .journal import RATE, binding, check


def permitted(rows, controls):
    return (
        all(
            c["missing"] == 0
            and c["bounds_pp"][0] >= 5
            and c["adjusted_pp"][0] > 0
            and min(v[0] for v in c["leave_out_pp"].values()) >= 0
            for c in controls.values()
        )
        and len(rows) == 128
    )


def inputs():
    data = json.loads(v21.PARENT.read_bytes())
    packets, _ = v21.packets()
    scores = {x["digest"]: x["result"]["input_tokens"] for x in data["attempts"] if "result" in x}
    return data, packets, scores


def packet_analysis():
    record, packets, _ = inputs()
    contrasts = {}
    for method in v20.MATCHED:
        rows = [
            dict(
                domain=r["domain"],
                success=(r["arms"]["jev"]["outcome"] == "hit" if "jev" in r["arms"] else None),
                baseline=r["arms"],
            )
            for r in packets
        ]
        contrasts[method] = paired(rows, method)
    strata = {}
    for key in ("all", "text", "structured"):
        strata[key] = {}
        for method in v20.ARMS:
            cells = [
                r["arms"][method]
                for r in packets
                if method in r["arms"] and key in ("all", r["layout"])
            ]
            strata[key][method] = dict(
                observed=len(cells),
                success=sum(c["outcome"] == "hit" for c in cells),
                retained=sum(c["after"] for c in cells),
                risks=[sum(c["risk"][i] for c in cells) for i in range(3)],
            )
    timings = record.get("timings", [])
    if record["complete"]:
        check(sorted(t[0] for t in timings) == list(range(128)))
    return dict(
        complete=record["complete"],
        advance=record["complete"] and permitted(packets, contrasts),
        strata=strata,
        contrasts=contrasts,
        usage=accounting(record["attempts"]),
        peak_bytes=record.get("peak_bytes"),
        elapsed_ns=record.get("elapsed_ns"),
        compact_ns=latency([t[2] for t in timings]),
        rows=packets,
    )


def decisions(record, prepare=v21.prepare, options=OPTIONS):
    spec, requests, _ = prepare()
    check(record["definition"] == asdict(spec))
    result = {}
    seen = set()
    for item in record["attempts"]:
        i = item["index"]
        check(0 <= i < len(requests) and i not in seen)
        seen.add(i)
        req = requests[i]
        check(binding(req) == (item["body"], item["digest"], item["count"]))
        if "result" not in item:
            continue
        check(item["started"] and "failure" not in item)
        r = item["result"]
        choice = verify_choice(r["answers"][0], options)
        check(0 < r["input_tokens"] <= 65536 and r["output_tokens"] >= 0)
        result[req.digest] = (choice, r["input_tokens"])
    check(not record["complete"] or len(result) == len(requests))
    return result


def per_arm(rows, method):
    assigned = len(rows)
    pairs = [
        (r["truth"], r["arms"][method]) for r in rows if r["arms"][method]["correct"] is not None
    ]
    n = len(pairs)
    positives = sum(c["correct"] for _, c in pairs)
    return dict(
        assigned=assigned,
        observed=n,
        correct=positives,
        abstain=sum(c["choice"] == "insufficient" for _, c in pairs),
        supported_correct=sum(c["supported"] and c["correct"] for _, c in pairs),
        unsupported_correct=sum(not c["supported"] and c["correct"] for _, c in pairs),
        false_proceed=sum(c["choice"] == "proceed" and truth != "proceed" for truth, c in pairs),
        unsupported_proceed=sum(c["choice"] == "proceed" and not c["supported"] for _, c in pairs),
        packet_tokens=sum(c["tokens"] for _, c in pairs),
        score_input=sum(c["score_input"] for _, c in pairs),
        reader_input=sum(c["reader_input"] for _, c in pairs),
        logical_nano=sum(c["total_nano"] for _, c in pairs) if n == assigned else None,
    )


def flip_stats(rows, method):
    assignments = [rows[i : i + 4] for i in range(0, len(rows), 4)]
    complete = all(r["arms"][method]["correct"] is not None for r in rows)
    if not complete:
        return None
    groups = [[r["arms"][method] for r in batch] for batch in assignments]
    results = dict(all_four=sum(all(c["correct"] for c in g) for g in groups))
    for bit, changes in (("permission", ((0, 2), (1, 3))), ("ready", ((0, 1), (2, 3)))):
        pairs = [(g[x], g[y]) for g in groups for x, y in changes]
        results[bit] = dict(
            assigned=len(pairs),
            input_changed=sum(x["reader"] != y["reader"] for x, y in pairs),
            answer_changed=sum(x["choice"] != y["choice"] for x, y in pairs),
            both_correct=sum(x["correct"] and y["correct"] for x, y in pairs),
        )
    return results


def contrast(rows, method, *, primary="jev", comparisons=4):
    comparable = []
    for r in rows:
        j, b = r["arms"][primary]["correct"], r["arms"][method]["correct"]
        if j is not None and b is not None:
            comparable.append((j, b))

    def bound(worst):
        items = []
        for r in rows:
            j, b = r["arms"][primary]["correct"], r["arms"][method]["correct"]
            if j is None:
                j = not worst
            if b is None:
                b = worst
            items.append(
                dict(
                    domain=r["domain"],
                    success=j,
                    baseline={method: dict(outcome="hit" if b else "miss")},
                )
            )
        return paired(items, method, comparisons=comparisons)

    low = bound(True)
    if len(comparable) == len(rows):
        return low
    high = bound(False)
    result = dict(
        assigned=len(rows),
        completed=len(comparable),
        missing=len(rows) - len(comparable),
        wins=sum(x and not y for x, y in comparable),
        losses=sum(y and not x for x, y in comparable),
        both=sum(x and y for x, y in comparable),
        neither=sum(not x and not y for x, y in comparable),
    )
    for k in ("bounds_pp", "marginal95_pp", "adjusted_pp", "relative_bounds_pct"):
        result[k] = [low[k][0], high[k][1]] if low[k] and high[k] else None
    result["leave_out_pp"] = {
        k: [v[0], high["leave_out_pp"][k][1]] for k, v in low["leave_out_pp"].items()
    }
    return result


def action_analysis():
    record = json.loads((DATA / "jev-v21-measured.json").read_bytes())
    answers = decisions(record)
    _, packets, scores = inputs()
    rows = []
    for data, world in zip(packets, v20.worlds(), strict=True):
        arms = {}
        for arm, c in data["arms"].items():
            choice, reader = answers.get(c["reader"], (None, None))
            judge = scores[data["score_request"]] if arm == "jev" else 0
            arms[arm] = dict(
                reader=c["reader"],
                choice=choice,
                supported=c["outcome"] == "hit",
                tokens=c["after"],
                correct=world.action == choice if choice else None,
                score_input=judge,
                reader_input=reader,
                total_nano=(reader + judge) * RATE if reader is not None else None,
            )
        rows.append(
            dict(
                domain=data["domain"],
                layout=data["layout"],
                permission=world.permission,
                ready=world.ready,
                truth=world.action,
                arms=arms,
            )
        )
    contrasts = {k: contrast(rows, k) for k in v20.MATCHED}
    strata = {
        s: {arm: per_arm([r for r in rows if s in ("all", r["layout"])], arm) for arm in v20.ARMS}
        for s in ("all", "structured", "text")
    }
    return dict(
        complete=record["complete"],
        advance=record["complete"] and permitted(rows, contrasts),
        contrasts=contrasts,
        strata=strata,
        rows=rows,
        flips={k: flip_stats(rows, k) for k in v20.ARMS},
        usage=accounting(record["attempts"]),
        elapsed_ns=record.get("elapsed_ns"),
        peak_bytes=record.get("peak_bytes"),
        attempt_ns=latency(
            [e["result"]["attempt_ns"] for e in record["attempts"] if "result" in e]
        ),
    )


if __name__ == "__main__":
    analyze = {"v20": packet_analysis, "v21": action_analysis}[sys.argv[1]]
    print(json.dumps(analyze(), sort_keys=True, separators=(",", ":"), allow_nan=False))
