import asyncio
import hashlib
import json
import os
import signal
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from examples.codex_stdin import arguments
from pilot.adapter import Arm, Limit, Outcome, Stop, parse_events, prepare
from research.controls import ScoringUnavailable, compact
from research.controls.fixtures import cases
from research.controls.synthetic import overlap

EMPTY = {"type": "object", "properties": {}, "additionalProperties": False}
TOOLS = {s: EMPTY for s in ("read", "claim_done", "write")}
PASS = Outcome(True, False, 1, True)


def action(name, args="{}"):
    return {"name": name, "arguments_json": args}


def events(message, usage=None):
    return [
        {"type": "thread.started", "thread_id": "test"},
        {"type": "turn.started"},
        {
            "type": "item.completed",
            "item": {"id": "m1", "type": "agent_message", "text": json.dumps(message)},
        },
        {"type": "turn.completed", "usage": usage},
    ]


def stream(rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def batch(*names):
    return stream(
        events({"kind": "actions", "actions": [action(name) for name in names], "final": None})
    )


def forbidden(*_):
    pytest.fail("unexpected side effect")


def test_mixed_claim_and_final_step_exactly_once():
    arm = Arm(TOOLS)
    seen = []

    def tool(name, args, call_id):
        seen.append((name, call_id))
        return "ok", True

    def grade(mapping):
        assert [m["id"] for m in mapping["data"]] == [i for _, i in seen]
        assert mapping["type"] == "tool"
        assert [m["function"]["name"] for m in mapping["data"]] == [
            "claim_done",
            "read",
            "claim_done",
        ]
        return PASS

    arm.begin()
    assert arm.finish(batch("claim_done", "read", "claim_done"), tool, grade).passed
    assert arm.calls == 3 and arm.stopped
    with pytest.raises(Stop):
        arm.finish(batch("read"), forbidden, forbidden)
    with pytest.raises(Stop):
        arm.begin()


def test_failed_claim_is_an_observation_plain_final_steps_once():
    arm = Arm(TOOLS)
    arm.begin()
    assert arm.finish(batch("claim_done"), lambda *_: ("disallowed", False), forbidden) is None
    assert arm.history[-1].text == "disallowed" and not arm.stopped
    calls = []

    def grade(mapping):
        calls.append(mapping)
        return Outcome(False, True, 1, True)

    arm.begin()
    out = arm.finish(
        stream(events({"kind": "final", "actions": [], "final": "done"})), forbidden, grade
    )
    assert calls == [{"type": "normal", "data": ["done"]}]
    assert arm.stopped and not out.passed
    assert not Outcome(True, False, 0, True).passed
    assert not Outcome(True, False, 1, False).passed
    assert not Outcome(True, False, 1, True, True).passed


def test_whole_batch_is_validated_and_duplicate_mutations_cannot_repeat():
    for data, exception in [
        (batch("write", "unknown"), ValueError),
        (batch("write", "write"), Stop),
    ]:
        arm = Arm(TOOLS)
        arm.begin()
        with pytest.raises(exception):
            arm.finish(data, forbidden, forbidden)
        assert arm.stopped and arm.calls == 0
    arm = Arm(TOOLS)
    arm.begin()
    arm.finish(batch("write"), lambda *_: ("not acknowledged", False), forbidden)
    arm.begin()
    with pytest.raises(Stop):
        arm.finish(batch("write"), forbidden, forbidden)
    assert arm.calls == 1


def test_count_limits_and_overflow_never_partially_run():
    arm = Arm(TOOLS, frozenset({"read"}))
    for _ in range(10):
        arm.begin()
        arm.finish(batch(*["read"] * 8), lambda *_: ("ok", True), forbidden)
    assert arm.calls == 80 and len(arm.history) == 160
    with pytest.raises(Limit):
        arm.begin()
    arm = Arm(TOOLS, calls=79)
    arm.begin()
    with pytest.raises(Limit):
        arm.finish(batch("read", "claim_done"), forbidden, forbidden)
    assert arm.calls == 79
    with pytest.raises(Limit):
        Arm(TOOLS, decisions=40).begin()
    with pytest.raises(Limit):
        Arm(TOOLS, deadline=0).begin()


def test_interruption_and_reentrant_decision_fail_closed():
    arm = Arm(TOOLS)
    arm.begin()
    with pytest.raises(Stop):
        arm.begin()

    def interrupted(*_):
        raise TimeoutError

    with pytest.raises(TimeoutError):
        arm.finish(batch("write", "claim_done"), interrupted, forbidden)
    assert arm.stopped and arm.calls == 1
    with pytest.raises(Stop):
        arm.begin()


@pytest.mark.parametrize(
    "message",
    [
        {"kind": "final", "actions": [], "final": ""},
        {"kind": "final", "actions": [action("read")], "final": "ok"},
        {"kind": "actions", "actions": [], "final": None},
        {"kind": "actions", "actions": [action("read")] * 9, "final": None},
        {"kind": "actions", "actions": [action("read")], "final": "not null"},
        {"kind": "actions", "actions": [action("read")], "final": None, "thought": "private"},
        *[
            {"kind": "actions", "actions": [action("read", bad)], "final": None}
            for bad in (
                "[]",
                "null",
                "{x:1}",
                '{"x":1}',
                "NaN",
                '{"x":1,"x":2}',
                '"{}"',
                "print(1)",
                '{"x":1e309}',
            )
        ],
    ],
)
def test_invalid_actions_never_dispatch(message):
    arm = Arm(TOOLS)
    arm.begin()
    with pytest.raises(ValueError):
        arm.finish(stream(events(message)), forbidden, forbidden)
    assert arm.stopped


def test_event_stream_and_nonadditive_usage():
    response = {"kind": "final", "actions": [], "final": "ok"}
    for missing in [None, {}, {"input_tokens": 0, "output_tokens": 0}]:
        assert parse_events(stream(events(response, missing)))[1] is None
    good = events(response, {"input_tokens": 100, "cached_input_tokens": 90, "output_tokens": 8})
    assert parse_events(stream(good))[1]["input_tokens"] == 100
    for changed in [
        [*good, *good],
        good[:-1],
        [*good[:2], {"type": "warning"}, *good[2:]],
        [*good[:2], {"type": "item.completed", "item": {"type": "command_execution"}}, good[-1]],
        [*good[:3], {"type": "turn.completed", "usage": {"input_tokens": -1}}],
        [*good[:3], {"type": "turn.completed", "truncated": True}],
        [{"type": "error", "message": "quota"}],
        [{"type": "context_compacted"}, *good],
    ]:
        with pytest.raises(Stop):
            parse_events(stream(changed))
    for line in [stream(good)[:-2], b"noise\n" + stream(good), b'{"type":"x","type":"x"}\n']:
        with pytest.raises(Stop):
            parse_events(line)
    with pytest.raises(Stop):
        parse_events(stream(good), stderr=b"rerouted")
    with pytest.raises(Stop):
        parse_events(stream(good), status=1)


def fake_cli(tmp_path, picked, timeout=4):
    schema = tmp_path / "output.json"
    schema.write_bytes(picked.schema)
    fake = Path(__file__).with_name("fake_codex.py")
    with subprocess.Popen(
        [sys.executable, "-I", str(fake), *arguments(schema)],
        cwd=tmp_path,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        env={"LANG": "C", "TERM": "dumb", "PATH": str(tmp_path)},
    ) as p:
        try:
            stdout, stderr = p.communicate(picked.stdin, timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.communicate()
            raise
        return parse_events(stdout, p.returncode, stderr)


def test_exact_payloads_for_three_arms_and_fallback(tmp_path, monkeypatch):
    for key in ("OPENAI_API_KEY", "TYPESAFE_API_KEY", "GITHUB_TOKEN", "CODEX_API_KEY"):
        monkeypatch.setenv(key, "dummy-must-never-cross")
    c = cases()[0]

    def run(arm, scorer, ceiling=1000):
        return asyncio.run(prepare(arm, c.history, c.task, {}, c.budget, ceiling, scorer=scorer))

    a, _ = run("A", forbidden)
    b, shadow = run("B", overlap)
    recent, _ = run("C", forbidden)
    assert a.policy == "full" and a.ids == tuple(b.id for b in c.history)
    assert b.ids != recent.ids and shadow == recent
    with pytest.raises(Limit):
        run("A", forbidden, ceiling=300)
    with pytest.raises(Stop):
        run("B", None)

    async def unavailable(*_):
        raise ScoringUnavailable

    fallback, _ = run("B", unavailable)
    assert fallback.stdin == recent.stdin
    for picked in (a, b, recent, fallback):
        expected = hashlib.sha256(picked.stdin + picked.schema).hexdigest()
        assert fake_cli(tmp_path, picked)[0]["final"] == expected
        for change in (
            {"stdin": b"tamper"},
            {"schema": b"{}"},
            {"after": 0},
            {"stdin_sha256": ""},
            {"schema_bytes": 1},
            {"audit": picked.audit[::-1]},
        ):
            with pytest.raises(ValueError):
                replace(picked, **change).verify(c.history, c.task)


def test_fake_timeout_and_quota_are_terminal(tmp_path):
    with pytest.raises(subprocess.TimeoutExpired):
        fake_cli(tmp_path, asyncio.run(compact([], "timeout", 300)), timeout=0.1)
    with pytest.raises(Stop):
        fake_cli(tmp_path, asyncio.run(compact([], "quota", 300)))


def test_action_is_decoded_once_and_kept_verbatim(monkeypatch):
    from jev_compactor import protocol

    wire = '{ "name" : "☾", "n": 2 }'
    decoded = []
    original = json.loads

    def spy(raw, *args, **kwargs):
        if raw == wire:
            decoded.append(raw)
        return original(raw, *args, **kwargs)

    monkeypatch.setattr(protocol.json, "loads", spy)
    arm = Arm({"send": {"type": "object"}})
    arm.begin()
    seen = []

    def tool(name, args, call_id):
        seen.append(dict(args))
        args.clear()
        return "ok", True

    data = stream(events({"kind": "actions", "actions": [action("send", wire)], "final": None}))
    arm.finish(data, tool, forbidden)
    assert decoded == [wire] and seen == [{"name": "☾", "n": 2}]
    assert arm.history[0].text == wire
