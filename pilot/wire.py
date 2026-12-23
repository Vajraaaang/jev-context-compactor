"""Single-use HTTPS transport for the trusted fixture evaluator only."""

import ssl
from dataclasses import dataclass
from hashlib import sha256

import certifi
import httpx2

from .adapter import Stop
from .fixture_plan import frozen_ids
from .reserve import Ledger


@dataclass
class Attempt:
    """Finite diagnostics only. No request, error body or response header is retained."""

    reserved: bool = False
    connected: bool = False
    started: bool = False
    http_status: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    failure: str | None = None


async def deliver(request: httpx2.Request, receipt: Attempt, ledger: Ledger) -> httpx2.Response:
    """Only reached after final request validation and durable admission."""
    if not receipt.reserved or receipt.connected or receipt.started:
        raise Stop("no fresh reservation")
    digest = sha256(request.content).hexdigest()
    if digest not in frozen_ids():
        ledger.stop("unapproved request bytes")
    ledger.dispatch_fixture(digest)
    headers = request.headers.raw
    sent_body = False

    async def guard(event, info):
        nonlocal sent_body
        if event == "connection.connect_tcp.started":
            if receipt.connected or info["host"] != "api.typesafe.ai" or info["port"] != 443:
                raise Stop("unexpected connection")
            receipt.connected = True
        elif event == "connection.start_tls.started":
            if info["server_hostname"] != "api.typesafe.ai":
                raise Stop("unexpected TLS destination")
        elif event == "http11.send_request_headers.started":
            outgoing = info["request"]
            if (
                not receipt.connected
                or receipt.started
                or outgoing.headers != headers
                or outgoing.method != b"POST"
                or outgoing.url.scheme != b"https"
                or outgoing.url.host != b"api.typesafe.ai"
                or outgoing.url.port not in (None, 443)
                or outgoing.url.target != b"/v1/systemone"
            ):
                raise Stop("unexpected physical request")
            receipt.started = True
        elif event == "http11.send_request_body.started":
            if not receipt.started or sent_body:
                raise Stop("unexpected body replay")
            sent_body = True
        elif event.endswith(".retry.started") or event.startswith("http2."):
            raise Stop("unexpected retry or protocol")

    # Use a fresh byte stream from the inspected content, never an attached alternate stream.
    outbound = httpx2.Request(
        "POST",
        "https://api.typesafe.ai/v1/systemone",
        headers=headers,
        content=request.content,
        extensions={**request.extensions, "trace": guard},
    )
    context = ssl.create_default_context(cafile=certifi.where())
    async with httpx2.AsyncHTTPTransport(
        verify=context,
        trust_env=False,
        proxy=None,
        retries=0,
        http1=True,
        http2=False,
        limits=httpx2.Limits(max_connections=1, max_keepalive_connections=0),
    ) as transport:
        response = await transport.handle_async_request(outbound)
        try:
            receipt.http_status = response.status_code
            if (
                not receipt.started
                or not sent_body
                or response.status_code != 200
                or "location" in response.headers
                or "content-encoding" in response.headers
                or response.headers.get("content-type", "").split(";")[0].strip().lower()
                != "application/json"
            ):
                raise Stop("unexpected status or content type")
            data = bytearray()
            async for piece in response.aiter_raw():
                if len(data) + len(piece) > 65536:
                    raise Stop("response too large")
                data.extend(piece)
            length = response.headers.get("content-length")
            encoding = response.headers.get("transfer-encoding", "").lower()
            # httpcore validates the final chunk before the iterator finishes.
            if not (
                (encoding == "chunked" and length is None)
                or (not encoding and length == str(len(data)))
            ):
                raise Stop("ambiguous response framing")
            return httpx2.Response(
                200, content=bytes(data), headers={"content-type": "application/json"}
            )
        finally:
            await response.aclose()
