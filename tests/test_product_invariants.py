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
