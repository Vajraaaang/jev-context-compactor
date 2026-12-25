"""Exact packing equivalence for arbitrary Jev orderings, not quality evaluation."""

import json
import random
from dataclasses import replace

import pytest
from test_invariants import PIECES
from test_jev_product import reply

from jev_compactor import Block, BudgetError, JevLimitError, Transcript, count_tokens, plan


def test_group_packing_matches_independent_wire_recounts_under_pressure():
    rng = random.Random(872)

    def content(n):
        return "".join(rng.choices(PIECES, k=rng.randrange(n)))

    exercised = set()
    for case in range(75):
        history = [Block("host", content(12), unresolved=True)]
        parallel = []
        for step in range(5):
            if rng.random() < 0.4:
                history.append(Block(f"m{step}", content(70)))
                continue
            calls = [
                Block.call(f"c{step}-{i}", "read", json.dumps({"call": i}))
                for i in range(rng.randint(1, 3))
            ]
            results = [Block.result(f"r{c.id}", c.id, content(450)) for c in reversed(calls)]
            parallel.append({b.id for b in [*calls, *results]})
            history.extend([*calls, *results])
        prepared = Transcript(history)
        task = "inspect " + content(4)
        for cap in [rng.randrange(150, 800), rng.randrange(400, 1800), 20000]:
            try:
                p = plan(prepared, task, cap)
            except BudgetError as exc:
                assert plan(history[:1], task, 1000).before == exc.required > cap
                continue
            except JevLimitError:
                with pytest.raises(JevLimitError):
                    plan(tuple(history), task, cap, measure=lambda text: count_tokens(text))
                continue
            comparison = plan(tuple(history), task, cap, measure=lambda text: count_tokens(text))
            assert (p.before, p.minimum, p.requests) == (
                comparison.before,
                comparison.minimum,
                comparison.requests,
            )
            replies = []
            for req in p.requests:
                response = reply(req)
                raw = json.loads(response.body)
                for answer in raw["answers"].values():
                    level = 1 if case % 5 == 0 else rng.randrange(4)
                    answer.update(
                        score=level, probabilities={str(k): int(k == level) for k in range(4)}
                    )
                replies.append(replace(response, body=json.dumps(raw).encode()))
            rng.shuffle(replies)
            out = p.resolve(replies)
            exercised.add(out.policy)
            assert out == replace(comparison.resolve(replies), counting_mode=out.counting_mode)
            p.verify(out)
            out.verify(history, task)
            assert (
                count_tokens(out.stdin.decode()) + count_tokens(out.schema.decode())
                == out.after
                <= cap
            )
            assert out.ids[0] == "host"
            assert out.ids == tuple(b.id for b in history if b.id not in out.omitted_ids)
            for group in parallel:
                assert group.isdisjoint(out.ids) or group.issubset(out.ids)
            if out.before <= cap:
                assert not p.requests and not out.omitted_ids
            for b, d in zip(history, out.audit, strict=True):
                raw = b.text.encode()
                assert b"".join(raw[i:j] for i, j in sorted(d.retained + d.gaps)) == raw
                for i, j in d.retained:
                    raw[i:j].decode()
    assert {"jev", "full"} <= exercised


def test_call_bound_never_constructs_impossible_pages_and_never_applies_to_custom_measure(
    monkeypatch,
):
    from jev_compactor import engine
    from jev_compactor.views import snapshot

    history = Transcript(
        [
            Block.call("a", "fetch", '{"file":"long"}'),
            Block.call("b", "inspect", "{}"),
            Block.result("y", "b", "line 🚀\n" * 32),
            Block.result("x", "a", "second result " * 85),
        ]
    )
    (group,) = snapshot(history)
    floor = plan(history, "explain", 10000).minimum
    call_cost = count_tokens("".join(v.line for v in group.views[:2]))
    original = engine.partition
    visits = []

    def counts(*args, **kwargs):
        visits.append(args[1])
        return original(*args, **kwargs)

    monkeypatch.setattr(engine, "partition", counts)
    for extra in (0, 1, call_cost - 1, call_cost):
        cap = floor + extra
        visits.clear()
        early = plan(history, "explain", cap)
        assert not visits and not early.requests
        slow = plan(history, "explain", cap, measure=lambda s: count_tokens(s))
        if extra:
            assert visits and slow.requests
        assert slow.resolve(reply(r) for r in slow.requests).stdin == early.resolve().stdin
    # A wider cap on the same object must be allowed to page and score.
    assert plan(history, "explain", floor + 230).requests


def test_jsonl_call_prefix_is_strictly_cheaper_than_every_page():
    from jev_compactor.views import pages, snapshot

    for token in PIECES:
        data = json.dumps({"arg": token}, ensure_ascii=False)
        for width in (8, 32, 128):
            history = [
                Block.call("c", "read", data),
                Block.result("r", "c", token + ("雪🌏\n" * 32)),
            ]
            (group,) = snapshot(history)
            assert group.call_tokens < group.tokens
            for part in pages(group, width):
                assert group.call_tokens == part.call_tokens < part.tokens
                assert group.call_tokens + count_tokens(part.views[-1].line) == part.tokens


def test_equality_is_not_wire_or_range_type_integrity():
    from jev_compactor import JevError

    history = [Block("a", "x"), Block("b", "雪")]
    p = plan(history, "review", 999)
    out = p.resolve()
    first, last = out.audit
    for change in (
        dict(stdin=bytearray(out.stdin)),
        dict(schema=bytearray(out.schema)),
        dict(stdin=memoryview(out.stdin)),
        dict(after=float(out.after)),
        dict(before=float(out.before)),
        dict(stdin_bytes=float(out.stdin_bytes)),
        dict(coverage=replace(out.coverage, attempted=False)),
        dict(audit=(replace(first, retained=((False, True),)), last)),
        dict(audit=(replace(first, source_bytes=True), last)),
        dict(audit=(first, replace(last, retained=((0, 3.0),)))),
    ):
        altered = replace(out, **change)
        assert altered == out
        with pytest.raises(JevError):
            p.verify(altered)
        with pytest.raises(ValueError):
            altered.verify(history, "review")
