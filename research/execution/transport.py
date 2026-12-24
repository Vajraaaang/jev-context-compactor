"""Offline HTTP framing and fault simulation. No live route or credential source."""

import asyncio
import ssl
import time
from importlib.metadata import version
from typing import Final

import certifi
import httpcore2
import httpx2

from jev_compactor import JevError, JevReply
from jev_compactor.jev import validate
from jev_compactor.protocol import load_object

from .choice import OPTIONS, PATCHES, ROUTES
from .choice import metrics as choice_metrics
from .diagnostic import inspect
from .journal import Stop, check, integer

HOST: Final = "api.typesafe.ai"
TARGET: Final = b"/v1/systemone"
LIMIT = 128_000


def check_dummy(value):
    check(type(value) is bytes and value == b"test-only", "simulation requires a dummy credential")


def _offline(pool):
    check(isinstance(pool._pool._network_backend, httpcore2.AsyncMockBackend), "offline pool only")


def transport(width, keep_alive):
    """Use a dedicated HTTP/1.1 pool. Never invoke a retry-capable high-level client."""
    check(integer(width, 1, 4) and type(keep_alive) is bool)
    check(version("httpx2") == "2.18.1" and version("httpcore2") == "2.18.1")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_verify_locations(cafile=certifi.where())
    check(tls.check_hostname and tls.verify_mode == ssl.CERT_REQUIRED and not tls.keylog_filename)
    pool = httpx2.AsyncHTTPTransport(
        verify=tls,
        trust_env=False,
        proxy=None,
        retries=0,
        http1=True,
        http2=False,
        limits=httpx2.Limits(
            max_connections=width, max_keepalive_connections=width if keep_alive else 0
        ),
    )
    # Keep the real HTTP/1.1 encoder for fault injection, never its network backend.
    pool._pool._network_backend = httpcore2.AsyncMockBackend([])
    return pool


async def _read(response):
    headers = response.headers
    check("location" not in headers and "content-encoding" not in headers)
    check(headers.get("content-type", "").split(";")[0].strip().lower() == "application/json")
    data = bytearray()
    async for piece in response.aiter_raw():
        check(len(data) + len(piece) <= LIMIT)
        data.extend(piece)
    length = headers.get("content-length")
    encoding = headers.get("transfer-encoding", "").lower()
    check((encoding == "chunked" and length is None) or (not encoding and length == str(len(data))))
    return bytes(data)


def metrics(req, reply):
    receipt = validate(req, reply)
    answers = load_object(reply.body.decode())["answers"]
    numeric = []
    for i in range(req.count):
        a = answers[f"q{i}"]
        numeric.append(
            [a["score"], a["confidence"], *[a["probabilities"][str(k)] for k in range(4)]]
        )
    return dict(
        input_tokens=receipt.input_tokens, output_tokens=receipt.output_tokens, answers=numeric
    )


class Sender:
    """One trusted transport, one precommitted journal and a bounded number of senders."""

    def __init__(self, journal, pool, credential, *, width=1, timeout=60, writer=None):
        check(integer(width, 1, 4) and integer(timeout, 1, 60))
        check_dummy(credential)
        _offline(pool)
        self._auth = b"Bearer " + credential
        self._journal = journal
        self._pool = pool
        self._width = width
        self._timeout = timeout
        self._active = 0
        self._writer = writer
        self._stopped = False
        self.peak = 0
        self._loop = asyncio.get_running_loop()

    async def _persist(self, method, *args):
        # Exactly one awaited operation per admitted sender. At most four
        # submissions, including during cancellation. Never run HTTP here.
        if self._writer is None:
            method(*args)
            return
        done = self._loop.run_in_executor(self._writer, method, *args)
        cancelled = None
        while not done.done():
            try:
                await asyncio.shield(done)
            except asyncio.CancelledError as exc:
                cancelled = exc
        done.result()
        if cancelled is not None:
            raise cancelled

    def note(self, *values):
        self._journal.note(*values)

    async def diagnose(self, req, *, observe=False):
        check(self._journal.diagnostic)
        diagnostic = await self._send(req)
        return diagnostic if observe else None

    async def read_choice(self, req):
        check(self._journal.choice)
        await self._send(req)

    async def __call__(self, req):
        check(not self._journal.diagnostic and not self._journal.choice)
        return await self._send(req)

    async def _send(self, req):
        check(
            not self._stopped
            and self._loop is asyncio.get_running_loop()
            and self._active < self._width,
            "physical backpressure",
        )
        self._journal.validate_send(req)
        _offline(self._pool)
        self._active += 1
        self.peak = max(self.peak, self._active)
        try:
            return await self._attempt(req)
        except BaseException:
            self._stopped = True
            raise
        finally:
            self._active -= 1

    async def _attempt(self, req):
        now = time.perf_counter_ns
        start = now()
        deadline = self._loop.time() + self._timeout
        http = None
        diagnostic = None
        connected = tls = sent = body = False
        tls_ns = wire_start = 0
        stage = "binding"
        auth = self._auth
        headers = [
            (b"Host", HOST.encode()),
            (b"Content-Type", b"application/json"),
            (b"Accept", b"application/json"),
            (b"Accept-Encoding", b"identity"),
            (b"Authorization", auth),
            (b"Content-Length", str(len(req.body)).encode()),
            (b"User-Agent", b"jev-context-compactor/0.4"),
        ]

        async def trace(event, info):
            nonlocal connected, tls, tls_ns, sent, body, wire_start, stage
            if event == "connection.connect_tcp.started":
                check(not connected and not sent and info["host"] == HOST and info["port"] == 443)
                connected = True
            elif event == "connection.start_tls.started":
                check(connected and not tls and info["server_hostname"] == HOST)
                ctx = info["ssl_context"]
                check(
                    ctx.check_hostname
                    and ctx.verify_mode == ssl.CERT_REQUIRED
                    and not ctx.keylog_filename
                )
            elif event == "connection.start_tls.complete":
                check(connected and not tls)
                tls = True
                tls_ns = now() - connect_start
            elif event == "http11.send_request_headers.started":
                stage = "binding"
                r = info["request"]
                check(
                    not sent
                    and connected == tls
                    and r.method == b"POST"
                    and r.url.scheme == b"https"
                    and r.url.host == HOST.encode()
                    and r.url.target == TARGET
                    and r.url.port in (None, 443)
                    and r.headers == headers
                    and self._loop.time() < deadline
                )
                check(not self._stopped)
                await self._persist(self._journal.dispatch, req)
                check(
                    not self._stopped and not self._journal.halted and self._loop.time() < deadline
                )
                wire_start = now()
                sent = True
                stage = "connection"
            elif event == "http11.send_request_body.started":
                check(sent and not body and self._loop.time() < deadline)
                await self._persist(self._journal.check_dispatch, req)
                check(not self._stopped and self._loop.time() < deadline)
                body = True
            elif event.startswith("http2.") or ".retry." in event:
                raise Stop("unexpected retry or protocol")

        outgoing = httpx2.Request(
            "POST",
            "https://api.typesafe.ai/v1/systemone",
            headers=headers,
            content=req.body,
            extensions={
                "trace": trace,
                "timeout": dict.fromkeys(
                    ("connect", "read", "write", "pool"), float(self._timeout)
                ),
            },
        )
        check(outgoing.content == req.body and outgoing.headers.raw == headers)
        await self._persist(self._journal.reserve, req)
        connect_start = now()
        try:
            async with asyncio.timeout_at(deadline):
                stage = "connection"
                _offline(self._pool)
                response = await self._pool.handle_async_request(outgoing)
                try:
                    http = response.status_code
                    stage = "rate_limit" if http == 429 else "status"
                    check(sent and body and http == 200)
                    stage = "framing"
                    payload = await _read(response)
                finally:
                    await response.aclose()
                received = now()
                stage = "invalid_reply"
                reply = JevReply(req.digest, payload, http)
                if self._journal.diagnostic:
                    diagnostic = inspect(req, reply)
                    stage = "invalid_usage"
                    check(diagnostic["model_match"] and diagnostic["usage_valid"])
                    result = dict(diagnostic=diagnostic, **load_object(payload.decode())["usage"])
                elif self._journal.choice:
                    result = choice_metrics(
                        req,
                        reply,
                        ROUTES
                        if self._journal.routing
                        else PATCHES
                        if self._journal.patch_reader
                        else OPTIONS,
                    )
                else:
                    result = metrics(req, reply)
                stage = "deadline"
                check(self._loop.time() < deadline)
                result.update(
                    attempt_ns=now() - start,
                    wire_ns=received - wire_start,
                    exchange_ns=received - connect_start,
                    connected=connected,
                    tls_ns=tls_ns,
                )
        except BaseException as exc:
            if isinstance(exc, asyncio.CancelledError):
                stage = "cancelled"
            elif isinstance(exc, (TimeoutError, httpx2.TimeoutException)):
                stage = "timeout"
            elif isinstance(exc, JevError) and str(exc) == "invalid Jev usage":
                stage = "invalid_usage"
            observation = dict(attempt_ns=now() - start, connected=connected, diagnostic=diagnostic)
            if (
                stage == "invalid_reply"
                and isinstance(exc, JevError)
                and str(exc) != "malformed Jev JSON"
            ):
                # Billing is independent of the decision. Reject a bad score but
                # retain provable usage from an authenticated, fully framed reply.
                data = inspect(req, reply)
                observation["diagnostic"] = data
                if data["usage_valid"] and data["model_match"]:
                    observation["verified_usage"] = load_object(reply.body.decode())["usage"]
            self._stopped = True
            await self._persist(self._journal.fail, req, stage, http, observation)
            if isinstance(exc, (asyncio.CancelledError, KeyboardInterrupt, SystemExit)):
                raise
            raise Stop(stage) from None
        await self._persist(self._journal.settle, req, result)
        if self._loop.time() >= deadline or self._journal.halted:
            self._journal.halt()
            raise Stop("late delivery or sibling failure")
        return diagnostic if self._journal.diagnostic else reply
