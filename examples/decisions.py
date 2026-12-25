"""Local, sanitized handoff diagnostics. No credentials, transport or reader actions."""

import asyncio
import json

from jev_compactor import BudgetError, EvidenceError, JevLimitError, JevRequired
from research.legacy import compact, plan


def span(source, phrase):
    raw, needle = source.text.encode(), phrase.encode()
    if not needle or raw.count(needle) != 1:
        raise ValueError("expected one occurrence of the source event")
    start = raw.index(needle)
    return source.id, start, start + len(needle)


def audit(out, required):
    return dict(
        policy=out.policy,
        source=out.source_sha256,
        stdin=out.stdin_sha256,
        schema=out.schema_sha256,
        before=out.before,
        after=out.after,
        budget=out.budget,
        required=required,
        retained={d.id: d.retained for d in out.audit if d.retained},
        omitted=out.omitted_ids,
    )


def preview(prefix, task, budget, instructions, required=()):
    """Diagnose a fixed cap. Never fabricate a reply or substitute another policy."""
    full = plan(prefix, task, 1_000_000, instructions=instructions).resolve()
    full.verify(prefix, task, instructions=instructions)
    info = dict(
        source=full.source_sha256,
        before=full.before,
        budget=budget,
        required=required,
        requests_sent=0,
    )
    try:
        p = plan(prefix, task, budget, instructions=instructions, required_ranges=required)
    except BudgetError as exc:
        return dict(**info, status="budget", minimum=exc.required)
    except EvidenceError:
        return dict(**info, status="evidence")
    except JevLimitError:
        return dict(**info, status="jev_limit")
    try:
        out = p.resolve()
    except JevRequired:
        return dict(
            **info,
            status="jev_required",
            minimum=p.minimum,
            requests=len(p.requests),
            questions=sum(r.count for r in p.requests),
            body_bytes=sum(len(r.body) for r in p.requests),
        )
    p.verify(out)
    out.verify(prefix, task, instructions=instructions, required_ranges=required)
    return dict(status="verified", requests_sent=0, **audit(out, required))


async def mandatory(prefix, task, instructions, required):
    """A distinct host request for only the already identified commitments.

    The host deliberately gives this decision no discretionary space. It is never
    invoked automatically after a failed score. This cap is NOT a matched arm.
    """
    floor = plan(prefix, task, 1_000_000, instructions=instructions).minimum
    out = await compact(prefix, task, floor, instructions=instructions, required_ranges=required)
    out.verify(prefix, task, instructions=instructions, required_ranges=required)
    if out.policy != "mandatory" or out.after != floor:
        raise RuntimeError("expected the mandatory payload alone")
    return out


def show(run):
    print(json.dumps(asyncio.run(run()), sort_keys=True, indent=2, ensure_ascii=False))
