"""Bounded, flat snapshots for stopped writers. Supply a trusted, open directory FD."""

import os
import re
import stat

MAX_FILES = 32
MAX_BYTES = 4 << 20


def _check(directory: int, names: frozenset[str]) -> None:
    if not stat.S_ISDIR(os.fstat(directory).st_mode) or not 0 < len(names) <= MAX_FILES:
        raise ValueError("invalid directory or file count")
    if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}", n) for n in names):
        raise ValueError("expected a flat allowlist")
    if len({n.lower() for n in names}) != len(names):
        raise ValueError("ambiguous output names")


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
        info.st_nlink,
    )


def snapshot(directory: int, allowed: frozenset[str]) -> dict[str, bytes]:
    """Apply identically to service inputs, service replies and final submissions."""
    _check(directory, allowed)
    root = os.fstat(directory)
    remaining = MAX_BYTES
    files = {}
    for name in sorted(allowed):
        before = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_dev != root.st_dev
            or before.st_size > remaining
        ):
            raise ValueError("unsafe snapshot member")
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(name, flags, dir_fd=directory), "rb") as reader:
            signature = _identity(before)
            if _identity(os.fstat(reader.fileno())) != signature:
                raise ValueError("file replaced before read")
            data = reader.read(before.st_size + 1)
            last = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if (
                len(data) != before.st_size
                or _identity(last) != signature
                or _identity(os.fstat(reader.fileno())) != signature
            ):
                raise ValueError("file changed during read")
        remaining -= len(data)
        files[name] = data
    if _identity(os.fstat(directory)) != _identity(root):
        raise ValueError("directory changed during transfer")
    return files


def restore(directory: int, allowed: frozenset[str], files: dict[str, bytes]) -> None:
    """Import bytes into a fresh private scratch directory. Discard it on any failure."""
    _check(directory, allowed)
    if files.keys() != allowed or os.listdir(directory):
        raise ValueError("expected exact allowlist and empty destination")
    if (
        any(type(b) is not bytes for b in files.values())
        or sum(map(len, files.values())) > MAX_BYTES
    ):
        raise ValueError("invalid snapshot")
    for name, data in files.items():
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(name, flags, 0o600, dir_fd=directory), "wb") as target:
            target.write(data)
    if snapshot(directory, allowed) != files:
        raise ValueError("restored bytes differ")
