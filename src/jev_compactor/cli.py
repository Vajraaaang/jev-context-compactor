"""One compact request, an independent JSONL stream, or local examples."""

import argparse
import asyncio
import os
import sys
from collections.abc import Iterator
from dataclasses import asdict, fields
from typing import Any, BinaryIO

from .evaluation import demo, evaluate, table
from .protocol import Block, dumps, load_object
from .selection import BudgetError, compact
from .synthetic import overlap
from .tokens import TokenizerError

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
        ranking = obj.pop("ranking", "recency")
        if ranking not in ("recency", "overlap", "tfidf"):
            raise ValueError
        if obj.keys() - {"history", "task", "input_budget", "instructions", "tools", "excerpts"}:
            raise ValueError
        history = obj.pop("history")
        if not isinstance(history, list) or any(
            not isinstance(row, dict) or row.keys() - _FIELDS for row in history
        ):
            raise ValueError
        result = await compact(
            [Block(**item) for item in history],
            scorer="tfidf" if ranking == "tfidf" else overlap if ranking == "overlap" else None,
            **obj,
        )
        return {"ok": True, "result": result.to_dict()}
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
    elif args.command == "evaluate":
        rows = await evaluate()
        if args.json:
            _emit("[\n" + ",\n".join(dumps(asdict(row)) for row in rows) + "\n]")
        else:
            _emit(table(rows))
    else:
        _emit(await demo())
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="jev-compact", description="Offline context selection")
    commands = parser.add_subparsers(required=True, dest="command")
    commands.add_parser("compact", help="read a single JSON request from stdin")
    commands.add_parser("worker", help="read and flush one independent JSON response per line")
    commands.add_parser("demo", help="see what survives a tight budget")
    report = commands.add_parser("evaluate", help="compare synthetic rankings at matched budgets")
    report.add_argument("--json", action="store_true", help="emit all fixture records")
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
