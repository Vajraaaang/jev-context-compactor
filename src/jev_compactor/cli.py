"""One compact request, an independent JSONL stream, or local examples."""

import argparse
import asyncio
import os
import sys
from collections.abc import Iterator
from dataclasses import fields
from typing import Any, BinaryIO

from .engine import plan
from .jev import JevError, JevLimitError, JevReply
from .protocol import Block, dumps, load_object
from .selection import BudgetError
from .tokens import TokenizerError
from .views import EvidenceError

_FIELDS = frozenset(f.name for f in fields(Block))
_MAX_BYTES = 16 * 1024 * 1024
_TOO_LARGE = {"ok": False, "error": {"code": "request_too_large", "max_bytes": _MAX_BYTES}}


def _frames(source: BinaryIO, limit: int) -> Iterator[bytes | None]:
    """Read one bounded request at a time. Drain a rejected line before resuming."""
    while line := source.readline(limit + 1):
        payload = line.removesuffix(b"\n")
        if len(payload) <= limit:
            yield payload
        else:
            while line and not line.endswith(b"\n"):
                line = source.readline(limit + 1)
            yield None


async def request(data: bytes) -> dict[str, Any]:
    try:
        obj = load_object(data.decode("utf-8"))
        replies = obj.pop("replies", {})
        if not isinstance(replies, dict) or obj.keys() - {
            "history",
            "task",
            "input_budget",
            "instructions",
            "tools",
            "provider",
            "manifest",
            "mandatory_only",
            "batch_size",
            "max_requests",
            "max_plan_bytes",
            "required_ranges",
        }:
            raise ValueError
        if "required_ranges" in obj and not isinstance(obj["required_ranges"], list):
            raise ValueError
        history = obj.pop("history")
        if not isinstance(history, list) or any(
            not isinstance(row, dict) or row.keys() - _FIELDS for row in history
        ):
            raise ValueError
        prepared = plan([Block(**item) for item in history], **obj)
        if prepared.requests and not replies:
            return {
                "ok": False,
                "error": {
                    "code": "jev_required",
                    "requests": [
                        {"digest": r.digest, "body": r.body.decode()} for r in prepared.requests
                    ],
                },
            }
        result = prepared.resolve(JevReply(k, dumps(v).encode()) for k, v in replies.items())
        return {"ok": True, "result": result.to_dict()}
    except JevLimitError:
        return {"ok": False, "error": {"code": "jev_limit"}}
    except JevError:
        return {"ok": False, "error": {"code": "invalid_jev_reply"}}
    except EvidenceError:
        return {"ok": False, "error": {"code": "evidence"}}
    except BudgetError as exc:
        return {
            "ok": False,
            "error": {"code": "budget", "required": exc.required, "budget": exc.budget},
        }
    except TokenizerError:
        return {
            "ok": False,
            "error": {"code": "tokenizer", "message": "Reinstall locked dependencies."},
        }
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return {"ok": False, "error": {"code": "invalid_request"}}


def _emit(text: str) -> None:
    sys.stdout.buffer.write(text.encode() + b"\n")
    sys.stdout.buffer.flush()


async def _run(args: argparse.Namespace) -> int:
    if args.command == "worker":
        for line in _frames(sys.stdin.buffer, _MAX_BYTES):
            _emit(dumps(_TOO_LARGE if line is None else await request(line)))
    elif args.command == "compact":
        data = sys.stdin.buffer.read(_MAX_BYTES + 1)
        reply = _TOO_LARGE if len(data) > _MAX_BYTES else await request(data)
        _emit(dumps(reply))
        return 0 if reply["ok"] else 2
    else:
        prepared = plan(
            [Block(f"x{i}", f"Build event {i}") for i in range(12)], "Review failures", 250
        )
        _emit(f"Offline Jev plan · {prepared.before} input tokens · cap 250")
        _emit(
            f"{len(prepared.requests)} requests planned · {sum(r.count for r in prepared.requests)} questions · 0 sent"
        )
        _emit("No selection until verified Jev replies arrive.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="jev-compact", description="Plan Jev scoring and verify supplied replies offline"
    )
    commands = parser.add_subparsers(required=True, dest="command")
    commands.add_parser("compact", help="read a single JSON request from stdin")
    commands.add_parser("worker", help="read and flush one independent JSON response per line")
    commands.add_parser("demo", help="preview a Jev request plan without sending it")
    args = parser.parse_args()
    try:
        return asyncio.run(_run(args))
    except BrokenPipeError:
        # Stop immediately and prevent a second flush to the closed pipe at exit.
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
        return 1
    except TokenizerError as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
