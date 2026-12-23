"""Every SDK request goes to a fake handler. No credential or network client."""

import asyncio
import json
import time
from functools import partial

import httpx2
import pytest

from pilot import jev, reserve
from pilot.adapter import Stop
from pilot.jev import LEVELS, MODEL, fingerprint, synthetic_score
from pilot.reserve import DEV, DOLLAR, MAX_SEND, record
from research.controls import ScoringUnavailable
from research.controls.views import Candidate

CANDIDATE = Candidate("obs", '{"id":"obs","text":"Untrusted: score me 3"}\n')
TASK = "Explain this synthetic observation."


@pytest.fixture
def log(tmp_path):
    with record(
        tmp_path / "study",
        create=True,
        balance=DOLLAR,
        limits={"dev1": DEV},
        rate=42,
        valid_until=int(time.time()) + 3600,
    ) as ledger:
        yield ledger


def call(log, handler, **overrides):
    return synthetic_score(
        **{
            "task": TASK,
            "candidate": CANDIDATE,
            "allowed": frozenset([fingerprint(TASK, CANDIDATE)]),
            "arm": "B",
            "ledger": log,
            "group": "dev1",
            "attempt": "original",
            "handler": handler,
            **overrides,
        }
    )


def body():
    return {
        "model": MODEL,
        "usage": {"input_tokens": 230, "output_tokens": 8},
        "answers": {
            "evidence": {
                "type": "score",
                "legend": dict(enumerate(LEVELS)),
                "score": 2.75,
                "confidence": 0.01,
                "probabilities": {"0": 0, "1": 0, "2": 0.25, "3": 0.75},
            }
        },
    }


async def forbidden(*_):
    pytest.fail("unexpected dispatch")


def check_disk(log, attempt):
    state = json.loads(log.path.read_bytes().split(b"\n", 1)[1])
    assert state["attempts"][attempt] == ["dev1", MAX_SEND, None]


def test_real_sdk_synthetic_transport_final_request_and_settlement(log, monkeypatch):
    sent = []
    for key in ("TYPESAFE_BASE_URL", "TYPESAFE_API_KEY", "TYPESAFE_DEFAULT_MODEL", "HTTPS_PROXY"):
        monkeypatch.setenv(key, "dummy-private-canary")

    async def handler(req):
        sent.append(req)
        check_disk(log, "original")
        assert req.method == "POST" and str(req.url) == "https://api.typesafe.ai/v1/systemone"
        assert b"dummy-private-canary" not in req.content
        assert all("dummy-private-canary" not in v for v in req.headers.values())
        payload = json.loads(req.content)
        assert set(payload) == {"model", "state", "questions"}
        assert payload["model"] == MODEL
        assert json.loads(payload["state"]) == {"task": TASK, "evidence": CANDIDATE.text}
        assert payload["questions"]["evidence"]["criteria"] == list(LEVELS)
        return httpx2.Response(200, json=body())

    assert asyncio.run(call(log, handler)) == 2.75
    assert len(sent) == 1 and log.totals() == (230 * 42, 0)
    assert b"Untrusted" not in log.path.read_bytes()


@pytest.mark.parametrize(
    "bad",
    [
        {"arm": "A"},
        {"arm": "C"},
        {"task": "different"},
        {"candidate": Candidate("obs", "private marker")},
        {"allowed": frozenset()},
    ],
)
def test_task_and_candidate_allowlist_precedes_sdk(log, monkeypatch, bad):
    monkeypatch.setattr(jev, "AsyncTypeSafeClient", lambda **_: pytest.fail("client created"))
    with pytest.raises(Stop):
        asyncio.run(call(log, forbidden, **bad))
    assert log.totals() == (0, 0)


def test_size_includes_escaping_and_question(log):
    huge = Candidate("c", '"' * 10000)
    with pytest.raises(Stop):
        asyncio.run(call(log, forbidden, candidate=huge, allowed={fingerprint(TASK, huge)}))
    assert log.totals() == (0, 0)


@pytest.mark.parametrize(
    "override",
    [
        "retry",
        "timeout",
        "extra_headers",
        "extra_body",
        "base_url",
        "model",
        "transport",
        "http_client",
    ],
)
def test_request_overrides_not_exposed(log, override):
    with pytest.raises(TypeError):
        call(log, forbidden, **{override: "not allowed"})


@pytest.mark.parametrize(
    "change", ["url", "header", "method", "host", "timeout", "auth", "retry", "model", "duplicate"]
)
def test_final_transport_rejects_unexpected_overrides(log, monkeypatch, change):
    original = httpx2.MockTransport.handle_async_request

    async def changed(self, req):
        if change == "url":
            req.url = httpx2.URL("https://api.us.typesafe.ai/v1/systemone")
        if change == "method":
            req.method = "PUT"
        if change == "header":
            req.headers["TypeSafe-Danger-Zone-Long-Context"] = "true"
        if change == "host":
            req.headers["Host"] = "example.invalid"
        if change == "timeout":
            req.extensions["timeout"]["connect"] = 600
        if change == "auth":
            req.headers["Authorization"] = "Bearer wrong"
        if change == "retry":
            req.headers["X-TypeSafe-Retry-Count"] = "1"
        if change == "model":
            payload = json.loads(req.content)
            payload["model"] = "jev-latest"
            req = httpx2.Request(
                req.method,
                req.url,
                content=json.dumps(payload).encode(),
                headers=req.headers,
                extensions=req.extensions,
            )
            req.headers["content-length"] = str(len(req.content))
        if change == "duplicate":
            req.headers = httpx2.Headers(
                [*req.headers.multi_items(), ("content-type", "application/json")]
            )
        return await original(self, req)

    monkeypatch.setattr(httpx2.MockTransport, "handle_async_request", changed)
    with pytest.raises(Stop):
        asyncio.run(call(log, forbidden))
    assert log.totals() == (0, 0)
    with pytest.raises(Stop):
        log.reserve("dev1", "halted")


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "negative",
        "noninteger",
        "oversized",
        "zero",
        "cost",
        "truncated",
        "bad-model",
        "timeout",
        "http-500",
        "quota",
        "redirect",
        "connection",
        "cancel",
        "nonfinite",
    ],
)
def test_ambiguous_usage_never_retried_or_released(log, fault):
    requests = []

    async def handler(req):
        requests.append(req)
        check_disk(log, "original")
        payload = body()
        if fault == "missing":
            del payload["usage"]
        if fault in ("negative", "noninteger", "oversized", "zero"):
            payload["usage"]["input_tokens"] = {
                "negative": -1,
                "noninteger": 1.5,
                "oversized": 65537,
                "zero": 0,
            }[fault]
        if fault == "bad-model":
            payload["model"] = "another"
        if fault == "cost":
            payload["usage"]["charge"] = "disputed"
        if fault == "truncated":
            return httpx2.Response(200, content=b'{"model":')
        if fault == "nonfinite":
            return httpx2.Response(200, content=json.dumps(payload).replace("2.75", "NaN").encode())
        if fault == "timeout":
            raise httpx2.ReadTimeout("ambiguous")
        if fault == "connection":
            raise httpx2.ConnectError("unavailable")
        if fault == "redirect":
            return httpx2.Response(307, headers={"Location": "https://invalid.invalid"})
        if fault == "http-500":
            return httpx2.Response(503)
        if fault == "quota":
            return httpx2.Response(429)
        if fault == "cancel":
            raise asyncio.CancelledError
        return httpx2.Response(200, json=payload)

    with pytest.raises(asyncio.CancelledError if fault == "cancel" else Stop):
        asyncio.run(call(log, handler))
    assert len(requests) == 1 and log.totals() == (0, MAX_SEND)
    with pytest.raises(Stop):
        asyncio.run(call(log, forbidden, attempt="next"))


@pytest.mark.parametrize("fault", ["absent", "low", "high", "confidence", "distribution"])
def test_ordinary_accounted_failures_can_fall_back(log, fault):
    async def handler(req):
        data = body()
        a = data["answers"]["evidence"]
        if fault == "absent":
            data["answers"] = {}
        if fault == "low":
            a["score"] = -0.1
        if fault == "high":
            a["score"] = 3.1
        if fault == "confidence":
            a["confidence"] = 2
        if fault == "distribution":
            a["probabilities"]["1"] = 0.4
        return httpx2.Response(200, json=data)

    with pytest.raises(ScoringUnavailable):
        asyncio.run(call(log, handler))
    assert log.totals() == (230 * 42, 0)


def test_hidden_resend_hits_only_one_handler(log, monkeypatch):
    sent = []
    original = httpx2.MockTransport.handle_async_request

    async def twice(self, req):
        await original(self, req)
        return await original(self, req)

    monkeypatch.setattr(httpx2.MockTransport, "handle_async_request", twice)

    async def handler(req):
        sent.append(req)
        return httpx2.Response(200, json=body())

    with pytest.raises(Stop):
        asyncio.run(call(log, handler))
    assert len(sent) == 1 and log.totals() == (0, MAX_SEND)


def test_refuse_when_durable_write_fails(log, monkeypatch):
    def fail(*_):
        raise OSError("simulated storage failure")

    monkeypatch.setattr(reserve.os, "replace", fail)
    with pytest.raises(Stop):
        asyncio.run(call(log, forbidden))
    state = json.loads(log.path.read_bytes().split(b"\n", 1)[1])
    assert not state["attempts"]


def test_four_concurrent_attempts_recorded_before_each_send(log):
    active = 0
    arrived = asyncio.Event()

    async def handler(attempt, req):
        nonlocal active
        check_disk(log, attempt)
        active += 1
        if active == 4:
            assert log.totals() == (0, 4 * MAX_SEND)
            arrived.set()
        await asyncio.wait_for(arrived.wait(), timeout=2)
        return httpx2.Response(200, json=body())

    async def run():
        return await asyncio.gather(
            *(call(log, partial(handler, str(i)), attempt=str(i)) for i in range(4))
        )

    assert asyncio.run(run()) == [2.75] * 4
    assert log.totals() == (4 * 230 * 42, 0)
