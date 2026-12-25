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


def test_scale_manifest_does_not_allow_a_single_changed_call_or_scope():
    from dataclasses import replace

    from research.execution import v44
    from research.execution.journal import Stop

    spec, requests, _ = v44.prepare()
    assert spec.count == len(requests) == len({q.body for q in requests}) == 200
    assert max(map(lambda q: len(q.body), requests)) <= 24000
    h = v44.primary()
    with pytest.raises(JevLimitError, match="requests"):
        plan(h, v44.scale.TASKS[0], v44.CAP)
    out = v44.wide(h, 0)
    assert out.before == 1341724 and len(out.requests) == 192
    with pytest.raises(Stop):
        replace(spec, cap=spec.cap + 1)
    with pytest.raises(Stop):
        replace(spec, manifest="f" * 64)


def test_at_scale_injected_transport_refusal_never_starts_second_wave():
    from research.execution import v44

    class Fault:
        def __init__(self):
            self.seen = 0

        def note(self, *args):
            pytest.fail("recorded a partial decision")

        async def __call__(self, req):
            self.seen += 1
            raise ConnectionError("injected disconnect")

    _, _, run = v44.prepare()
    callback = Fault()
    with pytest.raises(ConnectionError, match="disconnect"):
        asyncio.run(run(callback))
    assert callback.seen == 1


def test_million_scale_real_wire_replay_in_both_command_modes(tmp_path):
    from research.execution import v44
    from research.execution.analysis import responses
    from research.execution.audit import measurement

    history = v44.primary()
    p = v44.wide(history, 0)
    replies = responses(v44.prepare()[1], measurement(44))
    frame = dict(
        task=v44.scale.TASKS[0],
        input_budget=v44.CAP,
        history=list(map(asdict, history)),
        max_requests=192,
        required_ranges=v44.targets(history, 0),
    )

    def encode(data):
        return json.dumps(data, separators=(",", ":")).encode()

    blocked = json.loads(
        cli(tmp_path, "compact", data=encode(dict(frame, max_requests=64)), expected=2)
    )
    assert blocked["error"]["code"] == "jev_limit"
    frame["replies"] = {q.digest: json.loads(replies[q.digest].body) for q in reversed(p.requests)}
    packet = encode(frame)
    one = cli(tmp_path, "compact", data=packet)
    stream = cli(tmp_path, "worker", data=packet + b"\n")
    assert stream == one
    actual = json.loads(one)
    previous = p.resolve([replies[q.digest] for q in p.requests])
    assert previous.after == 21181
    current = plan(
        history,
        frame["task"],
        frame["input_budget"],
        max_requests=192,
        required_ranges=frame["required_ranges"],
    )
    assert current.requests == p.requests  # identical body, parents, cap and task only
    selected = current.resolve([replies[q.digest] for q in current.requests])
    current.verify(selected)
    selected.verify(history, frame["task"], required_ranges=frame["required_ranges"])
    assert actual["ok"] and actual["result"]["after"] == selected.after <= v44.CAP
    assert actual["result"]["stdin"] == selected.stdin.decode()
