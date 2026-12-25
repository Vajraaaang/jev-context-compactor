"""Verified append path. No model, relevance inference, reduction or partial exchange."""

from dataclasses import replace

from .projection import Provider, Resources, Tools
from .protocol import Block
from .selection import Coverage, Selection, _finish, _prepare
from .tokens import count_tokens
from .views import Group, view


def append_checkpoint(
    previous: Selection,
    prefix: tuple[Block, ...],
    history: tuple[Block, ...],
    task: str,
    high: int,
    *,
    instructions: str,
    tools: Tools | None,
    resources: Resources | None,
    provider: Provider,
) -> Selection | None:
    """Return None if rebuilding is necessary. Changed control metadata is a veto."""
    if len(prefix) > len(history):
        return None
    for old, new in zip(prefix, history, strict=False):
        if old != new and replace(old, pinned=new.pinned, unresolved=new.unresolved) != new:
            return None
    prior_resources = (
        {b.id: resources[b.id] for b in prefix if b.id in resources}
        if resources is not None
        else None
    )
    previous.verify(
        prefix,
        task,
        instructions=instructions,
        tools=tools,
        manifest=True,
        resources=prior_resources,
        provider=provider,
    )
    ctx = _prepare(
        history,
        task,
        high,
        count_tokens,
        instructions,
        tools,
        manifest=True,
        resources=resources,
        provider=provider,
    )
    kept = {row.id: row.retained for row in previous.audit}
    chosen = []
    for group in ctx.groups:
        if group.id not in kept:
            chosen.append(group)
            continue
        spans = tuple(kept[v.block.id] for v in group.views)
        if spans == tuple(v.ranges for v in group.views):
            chosen.append(group)
        elif group.protection:
            return None
        elif any(spans):
            chosen.append(
                Group(
                    group.index,
                    tuple(view(v.block, ranges=r) for v, r in zip(group.views, spans, strict=True)),
                )
            )
    if ctx.before > high and ctx.cost(chosen) > high:
        return None
    return _finish(
        ctx,
        [],
        {},
        {},
        "full" if ctx.before <= high else "checkpoint",
        Coverage(0, 0, 0, 0),
        packed=chosen,
        excerpts="tiles",
    )
