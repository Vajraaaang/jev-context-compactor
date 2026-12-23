"""Prepare a Codex CLI input locally. This example never starts Codex."""

import asyncio
from pathlib import Path

from jev_compactor import compact
from jev_compactor.fixtures import cases
from jev_compactor.synthetic import overlap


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
    case = cases()[0]
    result = await compact(case.history, case.task, case.budget, scorer=overlap)
    result.verify(case.history, case.task)
    print("Offline preview only. No subprocess or inference.")
    print("CLI arguments", arguments(Path("response.schema.json")))
    print("Schema bytes", result.schema_bytes, result.schema_sha256)
    print("Stdin bytes", result.stdin_bytes, result.stdin_sha256)
    print(result.stdin.decode(), end="")


if __name__ == "__main__":
    asyncio.run(main())
