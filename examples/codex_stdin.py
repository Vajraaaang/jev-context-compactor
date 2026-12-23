"""Prepare a Codex CLI input locally. This example never starts Codex."""

import asyncio
from pathlib import Path

from jev_compactor import Block, compact


def arguments(schema: Path) -> list[str]:
    return [
        "exec",
        "--ephemeral",
        "--json",
        "--sandbox",
        "read-only",
        "--skip-git-repo-check",
        "--output-schema",
        str(schema),
        "-",
    ]


async def main() -> None:
    history = [Block("rule", "Review the failing run. No writes.", pinned=True)]
    task = "What is permitted?"
    result = await compact(history, task, 300)
    result.verify(history, task)
    print("Offline preview only. No subprocess or inference.")
    print("CLI arguments", arguments(Path("response.schema.json")))
    print("Schema bytes", result.schema_bytes, result.schema_sha256)
    print("Stdin bytes", result.stdin_bytes, result.stdin_sha256)
    print(result.stdin.decode(), end="")


if __name__ == "__main__":
    asyncio.run(main())
