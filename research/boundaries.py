"""Offline v4. An exhaustive byte-placement check and an actual repeated selection."""

import asyncio
import json
from hashlib import sha256
from itertools import permutations, product
from pathlib import Path

from jev_compactor import Block, Transcript
from research.controls import _focus, compact, word_overlap
from research.controls.views import _windows

from .measure import fingerprint
from .provenance import DATA

PLAN = DATA / "offline-v4-plan.json"


def hits(ranges, labels):
    return [any(i <= a and b <= j for i, j in ranges) for a, b in labels]


def geometry(plan):
    for width, offset, side in product(plan["widths"], plan["offsets"], ("left", "right")):
        a = 2048 + offset - 16
        b = 2048 - width // 2 if side == "left" else 2048 + width // 2 - 12
        row = dict(width=width, offset=offset, side=side, labels=[(a, a + 32), (b, b + 12)])
        if a < b + 12 and b < a + 32:
            yield dict(row, excluded="collision")
            continue
        raw = bytearray(b"\n" * 4096)
        raw[a : a + 32] = b"trigger integrity fault".ljust(32, b".")
        raw[b : b + 12] = b"\nrequire-ok\n"
        focus = _focus(raw.decode(), {"trigger"})
        if len(raw) != 4096 or focus != a + 16:
            raise ValueError("malformed synthetic input")
        fixed = _windows(bytes(raw), width, focus)
        moved = list(fixed)
        if len(fixed) == 3:
            moved[1] = (focus - width // 2, focus + width // 2)
        yield dict(
            row,
            fixed=fixed,
            moved=moved,
            original=hits(fixed, row["labels"]),
            proposal=hits(moved, row["labels"]),
        )


async def recovery():
    blocks = [
        Block("a", "Engine coolant type X7"),
        Block("b", "Dock permit code R3"),
        Block("c", "Canteen opens at noon"),
    ]
    tasks = ("Engine coolant type", "Dock permit code", "Engine coolant type")
    cap = max([(await compact([b], task, 999)).after for task in tasks for b in blocks])
    for perm in permutations(blocks):
        for policy in ("source", "previous"):
            source = Transcript(perm)
            last = None
            steps = []
            for task, key in zip(tasks, "aba", strict=True):
                out = await compact(source, task, cap, scorer=word_overlap)
                out.verify(source, task)
                if len(out.ids) != 1 or any(d.retained and d.gaps for d in out.audit):
                    raise ValueError("expected one complete record")
                prefix = None
                if last is not None:
                    prefix = next(
                        (
                            i
                            for i, (x, y) in enumerate(zip(last, out.stdin, strict=False))
                            if x != y
                        ),
                        min(len(last), len(out.stdin)),
                    )
                steps.append(
                    dict(
                        wanted=key,
                        selected=out.ids[0],
                        hit=out.ids == (key,),
                        before=out.before,
                        after=out.after,
                        prefix_bytes=prefix,
                        source=out.source_sha256,
                        stdin=out.stdin_sha256,
                    )
                )
                last = out.stdin
                if policy == "previous":
                    source = Transcript(b for b in source if b.id in out.ids)
            yield dict(order=[b.id for b in perm], policy=policy, cap=cap, steps=steps)


async def traces():
    return [row async for row in recovery()]


def main():
    plan = json.loads(PLAN.read_bytes())
    return dict(
        study=plan["study"],
        library=fingerprint(),
        plan=sha256(PLAN.read_bytes()).hexdigest(),
        script=sha256(Path(__file__).read_bytes()).hexdigest(),
        grid=list(geometry(plan["geometry"])),
        switches=asyncio.run(traces()),
    )


if __name__ == "__main__":
    print(json.dumps(main(), separators=(",", ":")))
