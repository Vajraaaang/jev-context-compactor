"""Audit-only handoffs on a matched frozen prefix. The real host uses only the floor."""

import asyncio
from hashlib import sha256

from examples.validation import TASK
from jev_compactor import count_tokens
from research.legacy import plan

from ..controls import matched
from ..correction.exercises import artificial, cost
from ..execution.v53 import contiguous
from .workspace import require


def compare(history, ids, policy_result, floor):
    from jev_compactor.protocol import exchanges

    needed = {
        block.id: ((0, len(block.text.encode())),)
        for group in exchanges(tuple(history))
        if group[0].id in ids or any(b.pinned or b.unresolved for b in group)
        for block in group
    }
    require(set(ids) <= set(needed) and set(floor.ids) == set(needed))
    result = {}

    def note(name, out, reqs=()):
        retained = {v.id: v.retained for v in out.audit}
        complete = all(retained[k] == r for k, r in needed.items())
        result[name] = dict(
            complete=complete, after=out.after, packet=sha256(out.stdin).hexdigest(), **cost(reqs)
        )

    note("floor", floor)
    for pinned in (False, True):
        prefix = history.snapshot(required_ids=ids if pinned else ())
        p = plan(prefix, TASK, 670)
        tied = p.resolve(artificial(q) for q in p.requests)
        p.verify(tied)
        tied.verify(prefix, TASK)
        note("pinned_tie" if pinned else "raw_tie", tied, p.requests)
        controls = {}
        if not pinned:
            controls["full"] = plan(prefix, TASK, p.before).resolve()
            controls["mask"] = contiguous(p, True)
            controls["suffix"] = contiguous(p, False)
        if p.requests:
            weights = asyncio.run(matched.score(TASK, p))
            labels = ("bm25",) if pinned else ("recency", "bm25", "tfidf", "char3")
            for k in labels:
                controls["pinned_bm25" if pinned else k] = matched.control(p, weights[k])
        elif pinned:
            controls["pinned_bm25"] = tied
        else:
            raise ValueError("missing pressure control")
        for name, out in controls.items():
            out.verify(prefix, TASK)
            require(out.after <= 670 or name == "full")
            note(name, out)
    require(
        result["floor"]["after"]
        == count_tokens(floor.stdin.decode()) + count_tokens(floor.schema.decode())
    )
    return result, policy_result in floor.ids
