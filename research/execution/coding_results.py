"""Replay the exact scoring experiment and execute all local patch branches offline."""

import asyncio
import json
from collections import Counter

from jev_compactor import BudgetError, EvidenceError, Transcript
from jev_compactor.protocol import load_object
from research.legacy import plan

from . import agent, v52, v53
from .choice import PATCHES, verify_choice
from .journal import RATE, check, sha


def inspect(out, d, h):
    kept = {item.id: item.retained for item in out.audit if item.retained}
    hits = [any(i <= a < b <= j for i, j in kept.get(k, ())) for k, a, b in d["required"]]
    try:
        out.verify(h, d["task"], required_ranges=d["required"])
    except EvidenceError:
        check(not all(hits))
    else:
        check(all(hits))
    return dict(
        kept=kept,
        omitted=list(out.omitted_ids),
        hits=hits,
        complete=all(hits),
        stale="obsolete" in kept,
        after=out.after,
        sha256=out.stdin_sha256,
    )


def ranks(out, p, required):
    scores = [s for r in out.receipts for s in r.scores]
    check(len(scores) == len(p._options))
    order = sorted(range(len(scores)), key=lambda i: (-scores[i], -p._options[i].index, i))
    return [
        next(
            (
                rank
                for rank, i in enumerate(order, 1)
                if any(
                    v.block.id == k and any(i <= a < b <= j for i, j in v.ranges)
                    for v in p._options[i].views
                )
            ),
            None,
        )
        for k, a, b in required
    ]


def verification(h, d, selected):
    # A known obligation is a host veto. Never silently substitute another response.
    try:
        selected.verify(h, d["task"], required_ranges=d["required"])
    except EvidenceError:
        blocked = True
    else:
        blocked = False
    prefix = Transcript(h).snapshot(required_ids=("fix", "smoke"))
    floor = plan(prefix, d["task"], selected.before).minimum
    check(floor <= d["cap"])
    fixed = plan(prefix, d["task"], floor, required_ranges=d["required"])
    check(not fixed.requests)
    safe = fixed.resolve()
    fixed.verify(safe)
    safe.verify(prefix, d["task"], required_ranges=d["required"])
    try:
        plan(prefix, d["task"], floor - 1)
    except BudgetError as exc:
        check(exc.required == floor)
    else:
        raise AssertionError("protected context lost")
    return dict(
        previous_blocked=blocked,
        host_floor=floor,
        host_sha256=safe.stdin_sha256,
        host_calls=0,
        refusal=floor - 1,
    )


async def detail(raw, reader_usage):
    rows = []
    for_session = {}
    async for d, h, p, arms, score_in in v53.selections(raw):
        methods = {}
        for method, out in arms.items():
            outcome = inspect(out, d, h)
            if d["phase"] == "patch" and method != "full":
                q = v53.question(out)
                usage = reader_usage[q.digest]
                answer = verify_choice(usage["answers"][0], PATCHES)
                outcome.update(
                    choice=answer,
                    reader=q.digest,
                    reader_in=usage["input_tokens"],
                    reader_out=usage["output_tokens"],
                )
            methods[method] = outcome
        try:
            plan(h, d["task"], p.minimum - 1, **v52.LIMITS)
        except BudgetError as err:
            check(err.required == p.minimum)
        else:
            raise AssertionError("missing budget failure")
        if d["phase"] == "identity":
            for_session[d["site"]] = arms["jev"].stdin
        repeat = d["phase"] == "return"
        if repeat:
            check(for_session[d["site"]] == arms["jev"].stdin)
        rows.append(
            dict(
                **d,
                source=p._ctx.source_hash,
                before=p.before,
                minimum=p.minimum,
                refused_at=p.minimum - 1,
                views=len(p._options),
                batches=len(p.requests),
                repeat=repeat,
                score_in=0 if repeat else score_in,
                required_ranks=ranks(arms["jev"], p, d["required"]),
                methods=methods,
                verification=verification(h, d, arms["jev"]) if d["phase"] == "verify" else None,
            )
        )
    return rows


def replay(raw):
    from examples.coding import MENU, judge

    usage = agent.load(53, v53.metadata(raw))[1]
    rows = asyncio.run(detail(raw, usage))
    check(len(rows) == 20)
    measurement = json.loads(agent.read(52, "measured"))
    totals = {}
    branches = {}
    for i, (row, timing) in enumerate(zip(rows, measurement["timings"], strict=True)):
        case, step, prep, select, verify, before, after, batches = timing
        check(
            (case, step) == divmod(i, 5)
            and (before, after, batches)
            == (row["before"], row["methods"]["jev"]["after"], row["batches"])
        )
        row["ns"] = dict(prepare=prep, selection=select, verify=verify)
        if row["phase"] == "patch":
            site = row["site"]
            grades = {k: judge(site, k) for k in (*MENU, "insufficient")}
            check(sum(v == 0 for v in grades.values()) == 1)
            branches[site] = grades
            for arm in row["methods"].values():
                if "choice" not in arm:
                    continue
                failures = grades[arm["choice"]]
                arm.update(
                    failures=failures,
                    passed=failures == 0,
                    supported=failures == 0 and arm["complete"],
                )
    for method in rows[0]["methods"]:
        unique = [r["methods"][method] for r in rows if not r["repeat"]]
        patch = [arm for arm in unique if "choice" in arm]
        summary = dict(
            complete=sum(a["complete"] for a in unique),
            scored_steps=len(unique),
            tokens=sum(a["after"] for a in unique),
            stale=sum(a["stale"] for a in unique),
        )
        if patch:
            score_input = (
                sum(r["score_in"] for r in rows if r["phase"] == "patch") if method == "jev" else 0
            )
            passed = sum(a["passed"] for a in patch)
            charged = (sum(a["reader_in"] for a in patch) + score_input) * RATE
            ref = [r["methods"]["jev"] for r in rows if r["phase"] == "patch"]
            summary.update(
                passed=passed,
                supported=sum(a["supported"] for a in patch),
                abstain=sum(a["failures"] is None for a in patch),
                incorrect=sum(a["failures"] is not None and not a["passed"] for a in patch),
                patch_exposure_nano=charged,
                per_pass_nano=charged / passed if passed else None,
                paired_vs_jev=dict(
                    Counter(
                        "both"
                        if a["passed"] and b["passed"]
                        else "jev_only"
                        if a["passed"]
                        else "control_only"
                        if b["passed"]
                        else "neither"
                        for a, b in zip(ref, patch, strict=True)
                    )
                ),
            )
        totals[method] = summary

    def recovered(a, b, c):
        def seen(r):
            return "identity" in r["methods"]["jev"]["kept"]

        return seen(a) and not seen(b) and seen(c)

    return dict(
        snapshots=sha(raw),
        scripted_failures=[w["failures"] for w in load_object(raw.decode())["sessions"]],
        totals=totals,
        branches=branches,
        identity_recovered=sum(recovered(*rows[i : i + 3]) for i in range(0, 20, 5)),
        steps=rows,
        network_calls=0,
    )
