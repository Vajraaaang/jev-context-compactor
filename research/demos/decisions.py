"""Shared instrumentation for local examples. No credentials or downstream action."""

import asyncio
import json

from jev_compactor import BudgetError, EvidenceError
from research.controls import compact, word_overlap


def span(source, phrase):
    raw, needle = source.text.encode(), phrase.encode()
    if not needle or raw.count(needle) != 1:
        raise ValueError("expected exactly one event in the source")
    start = raw.index(needle)
    return source.id, start, start + len(needle)


async def compare(prefix, task, budget, required, *, instructions):
    """One immutable prefix and cap. Check known application requirements after ranking."""
    results = {}
    before = source = None
    for name, rank, mode in (
        ("recency", None, "anchors"),
        ("overlap", word_overlap, "anchors"),
        ("query", word_overlap, "query"),
    ):
        out = await compact(
            prefix, task, budget, instructions=instructions, scorer=rank, excerpts=mode
        )
        if source is not None and source != out.source_sha256:
            raise RuntimeError("incomparable inputs")
        source = out.source_sha256
        before = out.before
        missing = []
        try:
            out.verify(prefix, task, instructions=instructions, required_ranges=required)
        except EvidenceError:
            out.verify(prefix, task, instructions=instructions)
            for item in required:
                try:
                    out.verify(prefix, task, instructions=instructions, required_ranges=[item])
                except EvidenceError:
                    missing.append(item)
            if not missing:
                raise
        # In a live integration, dispatch only after checking that the session is
        # still current. Only out.stdin and out.schema belong at that boundary.
        results[name] = dict(
            after=out.after,
            status="hold" if missing else "ready",
            kept={d.id: d.retained for d in out.audit if d.retained},
            omitted=out.omitted_ids,
            missing=missing,
            stdin_sha256=out.stdin_sha256,
        )
    return dict(
        task=task,
        source_sha256=source,
        before=before,
        budget=budget,
        required=required,
        policies=results,
    )


async def refuse(prefix, task, budget, instructions):
    try:
        await compact(prefix, task, budget, instructions=instructions)
    except BudgetError as e:
        return dict(error="budget", required=e.required, budget=e.budget)
    raise RuntimeError("expected mandatory overflow")


def show(run):
    print(json.dumps(asyncio.run(run()), sort_keys=True, indent=2, ensure_ascii=False))
