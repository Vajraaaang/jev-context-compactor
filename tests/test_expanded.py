"""Challenge explicit wide admission and shared bounds using synthetic faults only."""

import asyncio
import json
from dataclasses import asdict

import pytest
from test_jev_product import notes, reply
from test_offline import cli

from jev_compactor import JevLimitError, JevSession, Transcript, compact, plan


def test_default_ceiling_and_worker_frames(tmp_path):
    h = notes(72)
    data = dict(history=[asdict(b) for b in h], task="review", input_budget=250, batch_size=1)
    with pytest.raises(JevLimitError, match="too many Jev requests"):
        plan(h, "review", 250, batch_size=1)
    p = plan(h, "review", 250, batch_size=1, max_requests=72)
    assert p.requests == plan(h, "review", 250, batch_size=1, max_requests=256).requests
    with pytest.raises(JevLimitError, match="questions"):
        plan(notes(257), "review", 250, batch_size=1, max_requests=256)
    wire = json.dumps({**data, "max_requests": 72}).encode()
    question = json.loads(cli(tmp_path, "compact", expected=2, data=wire))
    assert question["error"]["requests"] == [
        dict(body=r.body.decode(), digest=r.digest) for r in p.requests
    ]
    responses = {r.digest: json.loads(reply(r).body) for r in reversed(p.requests)}
    output = cli(
        tmp_path,
        "worker",
        data=json.dumps(data).encode()
        + b"\n"
        + json.dumps({**data, "max_requests": 72, "replies": responses}).encode()
        + b"\n",
    )
    refusal, result = map(json.loads, output.splitlines())
    assert refusal["error"]["code"] == "jev_limit"
    assert result["result"]["stdin"] == p.resolve(reply(r) for r in p.requests).stdin.decode()


@pytest.mark.parametrize("n", [True, False, 0, 257, -1, 1.0, "32", None])
def test_reject_implicit_ceiling_changes(n):
    with pytest.raises(ValueError):
        plan([], "review", 2000, max_requests=n)


def test_wide_session_is_bounded_and_exact_joins_need_no_more_slots():
    async def run():
        ready = asyncio.Event()
        go = asyncio.Event()
        unique = set()

        async def send(req):
            assert req.digest not in unique
            unique.add(req.digest)
            if len(unique) == 4:
                ready.set()
            await go.wait()
            return reply(req)

        history = Transcript(notes(256))

        def decide(s, task):
            return compact(history, task, 250, batch_size=1, max_requests=256, jev=s)

        with pytest.raises(JevLimitError, match="remaining request limit"):
            await decide(JevSession(send), "q1")
        assert not unique
        s = JevSession(send, request_limit=1024, cache_size=256)
        async with asyncio.timeout(10):
            a = asyncio.create_task(decide(s, "q1"))
            await ready.wait()
            b = asyncio.create_task(decide(s, "q1"))
            await asyncio.sleep(0)
            assert len(s._pending) == s.usage.shared == 256 and s.usage.in_flight == 4
            with pytest.raises(JevLimitError, match="pending request limit"):
                await decide(s, "q2")
            assert len(unique) == 4
            go.set()
            x, y = await asyncio.gather(a, b)
            assert x.stdin == y.stdin and len(unique) == 256
            assert not s._pending and not s._reserved and not s.usage.unsettled
            z = await decide(s, "q1")
            assert z.stdin == x.stdin and s.usage.cache_hits == 256
            z.verify(history, "q1")
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(run())
