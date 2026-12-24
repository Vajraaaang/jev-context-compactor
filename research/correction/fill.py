"""Offline V67. Cut only a whole, single-result exchange at a body boundary."""

import math
import random
from hashlib import sha256
from statistics import median

from jev_compactor import Block, JevLimitError, JevRequest, Transcript, count_tokens
from jev_compactor.protocol import dumps
from jev_compactor.selection import _prepare, _protection, _wire

from . import comparison as c
from .contract import BODIES, LIMIT, PLAN_BYTES
from .exercises import ensure
from .report import percentile
from .wire import compact_body, compact_row


def stream(seed, upper, n=144, extra=16):
    rng = random.Random(seed)
    h = [Block("control", "Observe only. No external changes.", unresolved=True)]
    for i in range(n + extra):
        size = rng.randint(13600, 17700) if upper else rng.randint(9800, 14300)
        rows = [
            f"check {i}.{j} sample={rng.randint(0, 99999):05} state=ok label={rng.choice(('é', '东', 'ß', 'a'))}\n"
            for j in range(size // 27)
        ]
        for j in range(0, len(rows), 19):
            rows[j] = f'item {j}: "review" \\path\\ {i}\n'
        rows[91] = f"shard {i} stale result, do not retry\n"
        fragment = "".join(rows).encode()[:size].decode(errors="ignore")
        text = fragment + "." * (size - len(fragment.encode()))
        tag = f"v{i}"
        h.extend([Block.call(tag, "read", dumps(dict(ref=i))), Block.result(f"r{i}", tag, text)])
    task = "Find any stale observation, with supporting output."
    a = c.Case(tuple(h[: 1 + 2 * n]), task, 16384)
    b = c.Case(tuple(h), task, 16384)
    return a, b, c.Case(tuple(h), "Determine which operation cannot be retried.", 16384), b


class Whole(c.Targeted):
    """Limited domain. Keep the existing host snapshot, renderer, packer and source verifier."""

    def __init__(self, case, prepared):
        ensure(
            not case.joint and not case.links and not case.ranges and not case.pins,
            "unsupported comparison domain",
        )
        self.case = case
        self.source = (prepared if prepared is not None else Transcript(case.history)).snapshot()
        ensure(tuple(self.source) == case.history, "stale prepared history")
        self.ctx = ctx = _prepare(
            self.source, case.task, case.cap, count_tokens, case.instructions, None
        )
        self.links = None
        self.custom = True
        self.groups = ctx.groups
        self.views = tuple(g for g in self.groups if not g.protection)
        self.before, self.minimum = ctx.before, ctx.minimum
        fixed = _wire(ctx.head, ctx.tail, ctx.protected).encode()
        self.scope = sha256(
            b"v67-spare\0" + fixed + dumps([case.cap, 8, _protection(ctx.protected)]).encode()
        ).digest()


class Filled(c.Trial):
    def __init__(self, impl):
        self.case = impl.case
        self.impl = impl
        self.before = impl.before
        self.minimum = impl.minimum
        self.compact = True
        self.views = impl.views
        self.requests, self.indices = assemble(
            self.case.task, self.views, impl.scope, self.case.cap - self.minimum
        )


def assemble(task, views, scope, room):
    # Use the exact JSON skeleton. Only evidence values vary at a given width.
    prefix, _ = compact_body(task, []).rsplit(b'{}},"questions":')
    fixed = prefix + b"{"
    tails = [
        b'}},"questions":' + compact_body(task, [""] * n).rsplit(b'}},"questions":', 1)[1]
        for n in range(9)
    ]
    keys = [f'"q{i}":'.encode() for i in range(8)]
    calls = []
    indices = []
    total = 0
    entries = []
    parents = []
    used = len(fixed)

    def flush():
        nonlocal used, total
        body = fixed + b",".join(entries) + tails[len(entries)]
        total += len(body)
        if not entries or len(body) > LIMIT or total > PLAN_BYTES or len(calls) >= BODIES:
            raise JevLimitError("invalid body or plan limit")
        calls.append(
            JevRequest(sha256(scope + b"".join(parents) + body).hexdigest(), body, len(entries))
        )
        entries.clear()
        parents.clear()
        used = len(fixed)

    def available():
        return (
            LIMIT
            - used
            - len(keys[len(entries)])
            - len(tails[len(entries) + 1])
            - int(bool(entries))
        )

    for start in range(0, len(views), 8):
        for i, g in enumerate(views[start : start + 8], start):
            if len(g.views) != 2 or g.views[0].block.role != "call" or g.tokens > room:
                raise ValueError("requires complete, individually affordable single-result calls")
            call, result = g.views
            data = result.block.text.encode()
            size = len(data)
            head = compact_row(call)
            base = compact_row(result)[:5]

            def encode(a, b, head=head, base=base, data=data):
                return dumps(dumps([head, [*base, a, b, data[a:b].decode()]])).encode()

            def add(value, i=i, parent=g.parent_digest):
                nonlocal used
                ensure(len(value) <= available())
                item = keys[len(entries)] + value
                used += len(item) + int(bool(entries))
                entries.append(item)
                indices.append(i)
                parents.append(parent)

            value = encode(0, size)
            if len(value) > LIMIT - len(fixed) - len(keys[0]) - len(tails[1]):
                raise JevLimitError("individual result exceeds the study domain")
            if len(value) > available():
                # Estimate once from the exact average escape density. Back off on actual bytes.
                end = min(size - 1024, int((available() - 256) * size / len(value)))
                while end >= 1024:
                    while data[end] & 192 == 128:
                        end -= 1
                    if end < 1024:
                        break
                    left = encode(0, end)
                    over = len(left) - available()
                    if over <= 0:
                        add(left)
                        offset = end - 128
                        while data[offset] & 192 == 128:
                            offset -= 1
                        value = encode(offset, size)
                        break
                    end -= over + 1
                flush()
            add(value)
        flush()
    return tuple(calls), tuple(indices)


def prepare(case, prepared=None):
    impl = Whole(case, prepared)
    if impl.before <= case.cap:
        return c.prepare("A", case, prepared)
    return Filled(impl)


def jobs(contract):
    arms = contract["arms"]
    return [
        f"{i}-{r}-{arm}"
        for i in range(contract["units"])
        for r in range(contract["rounds"])
        for arm in arms[r:] + arms[:r]
    ]


def trial(job, contract):
    from .exercises import profile

    i, _, arm = job.split("-")
    trace = stream(contract["seed"] * 100 + int(i), int(i) >= 4)
    count_tokens("setup")
    rows = profile(arm, trace, request_limit=contract["limits"]["request_limit"])
    for case, row in zip(trace, rows, strict=True):
        row["raw"] = sum(len(b.text.encode()) for b in case.history if b.role == "result")
    return rows


def aggregate(contract, data):
    check = ensure
    check(list(data) == jobs(contract))
    results = {}
    for arm in contract["arms"]:
        series = []
        times = []
        for i in range(contract["units"]):
            rows = [data[f"{i}-{r}-{arm}"] for r in range(contract["rounds"])]
            durations = []
            for group in rows:
                check(
                    len(group) == 4
                    and group[1]["packet"] == group[3]["packet"]
                    and group[2]["hits"] == 0
                )
                for j, row in enumerate(group):
                    check(
                        row["after"] <= 16384
                        and row["requests"] <= 512
                        and row["hits"] + row["misses"] == row["requests"]
                    )
                    check(row["wall_ns"] == sum(row["stage_ns"]) > 0 and row["cpu_ns"] > 0)
                    check(
                        all(
                            row[k] == rows[0][j][k]
                            for k in (
                                "source",
                                "scope",
                                "packet",
                                "raw",
                                "misses",
                                "wire",
                                "score_local",
                                "questions",
                                "hits",
                            )
                        )
                    )
                    native = data[f"{i}-0-native"][j]
                    check(
                        row["source"] == native["source"]
                        and row["packet"] == native["packet"]
                        and row["after"] == native["after"]
                    )
                durations.append(sum(x["wall_ns"] for x in group))
            row = {
                k: sum(x[k] for x in rows[0])
                for k in ("misses", "hits", "questions", "wire", "score_local", "after")
            }
            row.update(
                switch=rows[0][2]["misses"],
                lower_bound=math.ceil(rows[0][2]["raw"] / LIMIT),
                floor_ms=160 * (rows[0][2]["misses"] - 1),
                time_ns=median(durations),
                turns=[x["misses"] for x in rows[0]],
            )
            series.append(row)
            times.extend(rows)
        results[arm] = dict(
            series=series,
            totals={k: sum(u[k] for u in series) for k in series[0] if k != "turns"},
            p95_ns=[percentile([r[j]["wall_ns"] for r in times], 0.95) for j in range(4)],
        )

    def ratios(excluded=None):
        def total(arm, k):
            return sum(x[k] for i, x in enumerate(results[arm]["series"]) if i != excluded)

        return {
            k: total("fill", k) / total("native", k)
            for k in ("switch", "misses", "score_local", "time_ns")
        }

    measured = ratios()
    limits = contract["gates"]
    max_one = max(
        a["switch"] / b["switch"]
        for a, b in zip(results["fill"]["series"], results["native"]["series"], strict=True)
    )
    passed = (
        measured["switch"] <= limits["max_cold_switch_request_ratio"]
        and measured["misses"] <= limits["max_total_request_ratio"]
        and measured["score_local"] <= limits["max_total_local_scoring_ratio"]
        and max_one <= limits["max_single_timeline_switch_ratio"]
        and measured["time_ns"] <= limits["max_lifecycle_time_ratio"]
    )
    return dict(
        arms=results,
        ratios=measured,
        leave_out=[ratios(i) for i in range(8)],
        max_one=max_one,
        through_time=passed,
    )
