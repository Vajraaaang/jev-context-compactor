"""Bind a trusted worker to an exact environment before opening any assignments.

The operator supplies a pinned plan digest and implementation revision separately.
Inputs stay with the caller until the gate admits the worker. This module grants
no access to datasets, models, credentials or network resources.
"""

import hashlib
import importlib.metadata
import json
import platform
import re
import sys
from collections.abc import Callable
from contextvars import ContextVar
from importlib import import_module
from pathlib import Path
from types import FunctionType
from typing import TypeVar, cast

import jev_compactor
from jev_compactor.protocol import load_object

ROOT = Path(__file__).resolve().parents[2]
CLOSED = frozenset(
    (
        "bfcl-static-q1",
        "bfcl-static-q2",
        "inventory-p1",
        "inventory-t1",
        "jev-paths-v54",
        "jev-path-reader-v55",
        "v63-retrospective",
        "v64-architecture",
        "v65-continuation",
        "v66-position-and-volume",
        "v67-spare-space",
    )
)
T = TypeVar("T")
# Copies of an execution context share the same single-use permit.
_entry: ContextVar[list[tuple[Callable[..., object], bytes]] | None] = ContextVar(
    "admitted_entry", default=None
)


class Rejected(RuntimeError):
    """The assigned workload must still be unopened."""


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _file(path: Path) -> bytes:
    if path.resolve() != path or not path.is_file() or path.stat().st_size > 16 * 2**20:
        raise Rejected("missing or invalid trusted file")
    return path.read_bytes()


def environment(worker: str, dependencies: tuple[str, ...] = ()) -> dict[str, object]:
    """Use actual installed versions and the imported checkout. Never take paths from a plan."""
    if not re.fullmatch(r"research/(?:qualification|correction)/[a-z][a-z0-9_]*\.py", worker):
        raise Rejected("worker outside the audited source tree")
    library = ROOT / "src/jev_compactor"
    if Path(jev_compactor.__file__).resolve() != library / "__init__.py":
        raise Rejected("different runtime imported")
    files = sorted(library.glob("*.py"))
    if not files or sys.flags.optimize:
        raise Rejected("invalid interpreter or runtime")
    try:
        installed = {
            name: importlib.metadata.version(name)
            for name in sorted({"puretiktoken", "tiktoken", *dependencies})
        }
        vocab = Path(
            str(
                importlib.metadata.distribution("puretiktoken").locate_file(
                    "puretiktoken/data/o200k_base.tiktoken.gz"
                )
            )
        )
        return dict(
            library=digest(b"".join(f.name.encode() + b"\0" + _file(f) for f in files)),
            lock=digest(_file(ROOT / "uv.lock")),
            worker=digest(_file(ROOT / worker)),
            preflight=digest(_file(Path(__file__).resolve())),
            # Only trusted implementation files. Never walk an assignment directory.
            support={
                p.relative_to(ROOT).as_posix(): digest(_file(p))
                for p in sorted(
                    [
                        ROOT / "tests/guard/sitecustomize.py",
                        ROOT / "research/offline.sb",
                        *(ROOT / "research").rglob("*.py"),
                        *(ROOT / "examples").rglob("*.py"),
                    ]
                )
            },
            dependencies=installed,
            vocabulary=digest(_file(vocab.absolute())),
            implementation=sys.implementation.name,
            python=platform.python_version(),
            python_sha256=digest(Path(sys.executable).resolve().read_bytes()),
            machine=platform.machine(),
            system=platform.system(),
            release=platform.release(),
        )
    except (OSError, importlib.metadata.PackageNotFoundError):
        raise Rejected("incomplete environment") from None


def admit(
    raw: bytes,
    *,
    seal: str,
    study: str,
    revision: str,
    worker: str,
    dependencies: tuple[str, ...] = (),
) -> None:
    """The recorded plan cannot choose its validator, source path or expected digest."""
    if type(raw) is not bytes or not 0 < len(raw) <= 1 << 20 or digest(raw) != seal:
        raise Rejected("wrong plan digest")
    try:
        plan = load_object(raw.decode())
    except (ValueError, OverflowError, TypeError, RecursionError):
        raise Rejected("invalid plan encoding") from None
    if (
        study in CLOSED
        or not re.fullmatch("[a-z][a-z0-9-]{1,63}", study)
        or plan.get("id") != study
    ):
        raise Rejected("closed or unexpected study")
    if not re.fullmatch("[a-f0-9]{40}", revision) or plan.get("implementation") != revision:
        raise Rejected("wrong implementation")
    if plan.get("worker") != worker or plan.get("scope") != "offline-project":
        raise Rejected("unapproved worker or scope")
    actual = environment(worker, dependencies)
    expected = plan.get("environment")
    if type(expected) is not dict or set(expected) != set(actual):
        raise Rejected("incomplete or unexpected fingerprint fields")
    # Compare canonical JSON including numeric types, with mapping order ignored.
    if any(
        json.dumps(expected[k], sort_keys=True) != json.dumps(v, sort_keys=True)
        for k, v in actual.items()
    ):
        raise Rejected("environment fingerprint mismatch")


def run(
    raw: bytes,
    *,
    seal: str,
    study: str,
    revision: str,
    worker: str,
    entry: Callable[[], T],
    dependencies: tuple[str, ...] = (),
) -> T:
    """Do not prefetch, enumerate, stat or deserialize the assignments before this point."""
    admit(raw, seal=seal, study=study, revision=revision, worker=worker, dependencies=dependencies)
    if (
        not isinstance(entry, FunctionType)
        or entry.__qualname__ != "analyze"
        or Path(entry.__code__.co_filename).resolve() != ROOT / worker
    ):
        raise Rejected("unexpected entry point")
    if _entry.get() is not None:
        raise Rejected("nested study launch")
    permit = [(entry, raw)]
    token = _entry.set(permit)
    try:
        return cast(Callable[[], T], entry)()
    finally:
        permit.clear()
        _entry.reset(token)


def claim(entry: Callable[..., object]) -> dict[str, object]:
    """First operation in a worker. No direct, nested or repeated invocation."""
    current = _entry.get()
    if not current or current[0][0] is not entry:
        raise Rejected("worker requires an admitted launch")
    return load_object(current.pop()[1].decode())


def launch(
    raw: bytes,
    *,
    seal: str,
    study: str,
    revision: str,
    worker: str,
    dependencies: tuple[str, ...] = (),
) -> object:
    """Check the independent pins before worker import, then recheck before entry."""
    admit(raw, seal=seal, study=study, revision=revision, worker=worker, dependencies=dependencies)
    module = import_module(worker.removesuffix(".py").replace("/", "."))
    return run(
        raw,
        seal=seal,
        study=study,
        revision=revision,
        worker=worker,
        entry=module.analyze,
        dependencies=dependencies,
    )
