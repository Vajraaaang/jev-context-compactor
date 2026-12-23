"""Exercise SDK serialization and the complete HTTP/1.1 stack on memory streams only."""

import asyncio
import json
import ssl
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import httpcore2
import httpx2
import pytest

from pilot import fixture_plan, fixture_run, reserve
from pilot.adapter import Stop
from pilot.fixture_plan import FREEZE_SHA256, LEVELS, MODEL, frozen
from pilot.fixture_run import CAP, Permit, collect
from pilot.reserve import DOLLAR, FLOOR, MAX_SEND

NOW = 1_798_000_000
PERMIT = Permit(FREEZE_SHA256, FLOOR + 66 * MAX_SEND, True, True, NOW - 5, NOW + 900, 21, 0)
FAKE = "offline-credential-canary"


def read(path):
    checksum, data = path.read_bytes().split(b"\n", 1)
    assert sha256(data).hexdigest().encode() == checksum
    assert FAKE.encode() not in data
    return json.loads(data)


def response(mode="ok"):
    data = {
        "model": MODEL,
        "usage": {"input_tokens": 210, "output_tokens": 8},
        "answers": {
            "evidence": {
                "type": "score",
                "score": 1.5,
                "confidence": 0.5,
                "legend": dict(enumerate(LEVELS)),
                "probabilities": {"0": 0, "1": 0.5, "2": 0.5, "3": 0},
            }
        },
    }
    if mode == "usage":
        data.pop("usage")
    if mode == "invalid":
        data["answers"] = {}
    body = json.dumps(data).encode()
    prefix = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
    if mode == "redirect":
        return b"HTTP/1.1 307 Temporary Redirect\r\nLocation: https://invalid.invalid/\r\nContent-Length: 0\r\n\r\n"
    if mode == "quota":
        return b"HTTP/1.1 429 Too Many Requests\r\nRetry-After: 0\r\nContent-Length: 0\r\n\r\n"
    if mode == "chunked":
        return (
            prefix
            + b"Transfer-Encoding: chunked\r\n\r\n%X\r\n" % len(body)
            + body
            + b"\r\n0\r\n\r\n"
        )
    if mode == "unframed":
        return prefix + b"\r\n" + body
    if mode == "huge":
        body = b"x" * 65537
    total = len(body) + (1 if mode == "truncated" else 0)
    return prefix + b"Content-Length: %d\r\n\r\n" % total + body


@pytest.fixture
def harness(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    root.chmod(0o700)
    state = SimpleNamespace(root=root, opens=0, connects=0, starts=0, payloads=[], modes=["ok"])
    monkeypatch.setattr(fixture_run, "_clean_parent", lambda: None)
    monkeypatch.setattr(fixture_run, "time", SimpleNamespace(time=lambda: NOW, monotonic=lambda: 5))
    monkeypatch.setattr(reserve, "time", SimpleNamespace(time=lambda: NOW))

    class Stream(httpcore2.AsyncMockStream):
        async def start_tls(self, ssl_context, server_hostname=None, **kwargs):
            assert server_hostname == "api.typesafe.ai" and ssl_context.check_hostname
            assert ssl_context.verify_mode == ssl.CERT_REQUIRED and kwargs["timeout"] == 60
            return self

        async def write(self, buffer, **kwargs):
            if buffer.startswith(b"POST "):
                assert buffer.startswith(b"POST /v1/systemone HTTP/1.1\r\n")
                assert b"host: api.typesafe.ai" in buffer.lower() and b"proxy" not in buffer.lower()
                assert b"retry-count" not in buffer.lower() and b"danger-zone" not in buffer.lower()
                assert FAKE.encode() in buffer
                state.starts += 1
            elif buffer:
                assert FAKE.encode() not in buffer and b"labels" not in buffer
                digest = sha256(buffer).hexdigest()
                ledger = read(root / "paid-once/charges")
                assert ledger["attempts"][digest] == ["fixtures", MAX_SEND, None]
                assert digest not in state.payloads
                state.payloads.append(digest)

    async def connect(self, host, port, **kwargs):
        assert host == "api.typesafe.ai" and port == 443
        state.connects += 1
        if state.connects > 66:
            pytest.fail("resend")
        mode = state.modes[min(state.connects - 1, len(state.modes) - 1)]
        if mode == "connect":
            raise httpcore2.ConnectError("simulated connect failure")
        if mode == "cancel":
            raise asyncio.CancelledError
        return Stream([response(mode)])

    monkeypatch.setattr(httpcore2.AutoBackend, "connect_tcp", connect)

    def key():
        assert not state.opens
        state.opens += 1
        return FAKE

    state.run = lambda grant=PERMIT, opt=True: asyncio.run(collect(root, grant, key, live=opt))
    return state


def test_ordinary_invocation_cannot_access_key(tmp_path):
    for opts in ({}, {"live": True}):
        with pytest.raises(Stop):
            asyncio.run(collect(tmp_path, PERMIT, lambda: pytest.fail("credential read"), **opts))


@pytest.mark.parametrize(
    "changes",
    [
        {"balance_nano": FLOOR + 66 * MAX_SEND - 1},
        {"balance_nano": None},
        {"no_automatic_purchases": False},
        {"no_invoiced_overages": False},
        {"no_automatic_purchases": 1},
        {"freeze_sha256": "changed"},
        {"expires": NOW},
        {"expires": NOW + 4000},
        {"price_checked": NOW + 2},
        {"input_rate": 42},
        {"output_rate": 1},
    ],
)
def test_refuse_before_credentials(harness, changes):
    with pytest.raises(Stop):
        harness.run(replace(PERMIT, **changes))
    assert harness.opens == harness.connects == 0


def test_changed_freeze_fails_before_credential(harness, monkeypatch):
    altered = harness.root / "plan"
    altered.write_bytes(fixture_plan.FREEZE.read_bytes() + b" ")
    monkeypatch.setattr(fixture_plan, "FREEZE", altered)
    with pytest.raises(ValueError):
        harness.run()
    assert harness.opens == harness.connects == 0


def test_sdk_entire_frozen_request_set(harness, monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "wrong")
    monkeypatch.setenv("TYPESAFE_BASE_URL", "https://invalid.invalid")
    monkeypatch.setenv("HTTPS_PROXY", "https://invalid.invalid")
    harness.modes = ["chunked", "invalid", "ok"]
    harness.run()
    assert harness.opens == 1
    assert harness.starts == harness.connects == len(harness.payloads) == 66
    assert list(asyncio.run(frozen())) == harness.payloads
    d = harness.root / "paid-once"
    ledger = read(d / "charges")
    assert ledger["ceiling"] == 66 * MAX_SEND and ledger["hard_limit"] == 5 * DOLLAR == CAP
    assert all(row == ["fixtures", MAX_SEND, 210] for row in ledger["attempts"].values())
    attempts = read(d / "receipts")["attempts"]
    assert len(attempts) == 66 and attempts[1]["status"] == "unusable"
    assert all(
        a["status"] == "scored" and a["score"] == 1.5 for i, a in enumerate(attempts) if i != 1
    )
    with pytest.raises(FileExistsError):
        harness.run()
    assert harness.opens == 1 and harness.connects == 66


@pytest.mark.parametrize(
    "mode", ["connect", "cancel", "redirect", "quota", "truncated", "usage", "huge", "unframed"]
)
def test_no_retries_and_maximum_unresolved(harness, mode):
    harness.modes = [mode]
    with pytest.raises(asyncio.CancelledError if mode == "cancel" else Stop):
        harness.run()
    d = harness.root / "paid-once"
    state = read(d / "charges")
    assert state["halted"] and list(state["attempts"].values()) == [["fixtures", MAX_SEND, None]]
    assert harness.connects == 1
    assert harness.starts == int(mode not in ("connect", "cancel"))
    assert read(d / "receipts")["attempts"][0]["status"] == "interrupted"
    with pytest.raises(FileExistsError):
        harness.run()
    assert harness.connects == 1


def test_durable_refusal_precedes_transport(harness, monkeypatch):
    original = reserve._save

    def fail(path, data):
        if data.get("attempts"):
            raise OSError("failed reservation")
        original(path, data)

    monkeypatch.setattr(reserve, "_save", fail)
    with pytest.raises(Stop):
        harness.run()
    assert harness.connects == harness.starts == 0


def test_hidden_physical_resend_aborts(harness, monkeypatch):
    original = httpx2.AsyncHTTPTransport.handle_async_request

    async def duplicate(self, request):
        first = await original(self, request)
        await first.aread()
        return await original(self, request)

    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", duplicate)
    with pytest.raises(Stop):
        harness.run()
    assert harness.starts == harness.connects == 1
    attempts = read(harness.root / "paid-once/charges")["attempts"]
    assert list(attempts.values()) == [["fixtures", MAX_SEND, None]]


def test_time_window_ends_even_with_future_confirmation(harness):
    with pytest.raises(Stop):
        harness.run(replace(PERMIT, expires=fixture_run.PRICE_END + 1))
    assert harness.connects == 0
