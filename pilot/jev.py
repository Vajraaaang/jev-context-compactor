"""Official asynchronous SDK contract. Only the separately gated fixture parent sends."""

import asyncio
import math
import platform
import sys
from collections.abc import Awaitable, Callable
from contextlib import suppress

import httpx2
from typesafe_sdk import AsyncTypeSafeClient, RetryPolicy, Score

from jev_compactor.protocol import dumps, load_object
from research.controls import ScoringUnavailable
from research.controls.views import Candidate

from .adapter import Stop
from .fixture_plan import BASE, LEVELS, MODEL, RUBRIC, fingerprint, frozen_ids, request_body
from .reserve import Ledger
from .wire import Attempt, deliver

_DUMMY = "synthetic-only"
Handler = Callable[[httpx2.Request], Awaitable[httpx2.Response]]


class _Guard(httpx2.AsyncBaseTransport):
    def __init__(self, dispatch: Handler):
        self.dispatch = dispatch

    async def handle_async_request(self, request):
        return await self.dispatch(request)


def _validate(request: httpx2.Request, expected: dict, credential: str) -> None:
    """Inspect the final serialized SDK request immediately before durable admission."""
    headers = {
        "host": "api.typesafe.ai",
        "accept-encoding": "identity",
        "connection": "keep-alive",
        "authorization": f"Bearer {credential}",
        "content-type": "application/json",
        "accept": "application/json",
        "content-length": str(len(request.content)),
        "user-agent": "typesafe-sdk/0.7.6",
        "x-typesafe-sdk": "typesafe-sdk/0.7.6",
        "x-typesafe-runtime": f"python/{platform.python_version()} ({sys.platform}; {platform.machine()})",
    }
    if (
        request.method != "POST"
        or str(request.url) != BASE + "/v1/systemone"
        or sorted(request.headers.multi_items()) != sorted(headers.items())
        or request.extensions
        != {"timeout": dict.fromkeys(("connect", "read", "write", "pool"), 60)}
        or len(request.content) > 30_000
        or request.content != dumps(expected).encode()
    ):
        raise Stop("request changed")


async def synthetic_score(
    task: str,
    candidate: Candidate,
    *,
    arm: str,
    allowed: frozenset[str],
    ledger: Ledger,
    group: str,
    attempt: str,
    handler: Handler,
) -> float:
    """Exactly one question per mock physical request, charged only in the test record."""
    if handler is None:
        raise Stop("mock handler required")
    return await _score(
        task,
        candidate,
        arm=arm,
        allowed=allowed,
        ledger=ledger,
        group=group,
        attempt=attempt,
        credential=_DUMMY,
        receipt=Attempt(),
        mock=handler,
    )


async def _score(
    task: str,
    candidate: Candidate,
    *,
    arm: str,
    allowed: frozenset[str],
    ledger: Ledger,
    group: str,
    attempt: str,
    credential: str,
    receipt: Attempt,
    mock: Handler | None,
) -> float:
    digest = fingerprint(task, candidate)
    if arm != "B" or digest not in allowed:
        ledger.stop("not authorized for this evidence")
    if mock is None:
        if (
            allowed != frozen_ids()
            or group != "fixtures"
            or attempt != digest
            or credential == _DUMMY
            or not credential
            or not credential.isascii()
            or not credential.isprintable()
            or " " in credential
        ):
            ledger.stop("invalid fixture dispatch")
    elif credential != _DUMMY:
        ledger.stop("no real keys in tests")
    expected = request_body(task, candidate)
    state = expected["state"]
    # Bound the entire one-question JSON in bytes, including escaping and the rubric.
    # A local estimate is insufficient to approve a real provider request.
    if len(dumps(expected).encode()) > 30_000:
        ledger.stop("candidate too large")
    sent = False

    async def dispatch(request: httpx2.Request) -> httpx2.Response:
        nonlocal sent
        if sent:
            ledger.stop("unexpected resend")
        _validate(request, expected, credential)
        ledger.reserve(group, attempt)
        sent = True
        receipt.reserved = True
        response = (
            await mock(request) if mock is not None else await deliver(request, receipt, ledger)
        )
        if (
            response.status_code != 200
            or "location" in response.headers
            or "content-encoding" in response.headers
            or response.headers.get("content-length") != str(len(response.content))
        ):
            ledger.stop("unexpected or incomplete response")
        body = load_object(response.content.decode())
        if set(body) != {"usage", "model", "answers"} or body["model"] != MODEL:
            ledger.stop("unrecognized response")
        usage = body["usage"]
        if (
            not isinstance(usage, dict)
            or set(usage) != {"input_tokens", "output_tokens"}
            or any(type(n) is not int or n < 0 for n in usage.values())
            or not 1 <= usage["input_tokens"] <= 65_536
        ):
            ledger.stop("unverified usage")
        receipt.input_tokens = usage["input_tokens"]
        receipt.output_tokens = usage["output_tokens"]
        return response

    transport = httpx2.MockTransport(dispatch) if mock is not None else _Guard(dispatch)
    http = httpx2.AsyncClient(
        transport=transport,
        trust_env=False,
        follow_redirects=False,
        max_redirects=0,
        timeout=60,
        headers={"accept-encoding": "identity"},
    )
    try:
        async with (
            asyncio.timeout(60),
            AsyncTypeSafeClient(
                api_key=credential,
                model=MODEL,
                base_url=BASE,
                http_client=http,
                compression=False,
                retry=RetryPolicy(max_retries=0),
            ) as client,
        ):
            reply = await client.system_one(
                state=state,
                questions={"evidence": Score(instructions=RUBRIC, criteria=list(LEVELS))},
            )
        if (
            not sent
            or reply.usage.input_tokens != receipt.input_tokens
            or reply.usage.output_tokens != receipt.output_tokens
            or reply.model != MODEL
        ):
            ledger.stop("unverified SDK usage")
        ledger.settle(attempt, reply.usage.input_tokens)
    except asyncio.CancelledError:
        receipt.failure = "cancelled"
        with suppress(Stop):
            ledger.halt()
        raise
    except Exception as exc:
        if not receipt.reserved:
            receipt.failure = "before_reservation"
        elif isinstance(exc, (TimeoutError, httpx2.TimeoutException)):
            receipt.failure = "timeout"
        elif receipt.http_status and receipt.http_status != 200:
            receipt.failure = "provider_status"
        elif not receipt.started:
            receipt.failure = "before_headers"
        elif receipt.http_status == 200:
            receipt.failure = "invalid_reply"
        else:
            receipt.failure = "transport"
        with suppress(Stop):
            ledger.halt()
        raise Stop("unverified response or transport failure") from None

    if set(reply.answers) != {"evidence"} or "evidence" not in reply.scores:
        raise ScoringUnavailable("no usable score after settlement")
    answer = reply.scores["evidence"]
    probabilities = answer.probabilities
    if (
        answer.legend != dict(enumerate(LEVELS))
        or set(probabilities) != set(range(4))
        or not all(0 <= p <= 1 for p in probabilities.values())
        or not math.isclose(sum(probabilities.values()), 1, abs_tol=0.001)
        or not 0 <= answer.confidence <= 1
        or not 0 <= answer.score <= 3
    ):
        raise ScoringUnavailable("invalid score after settlement")
    return answer.score
