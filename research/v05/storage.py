"""Private append-only dummy campaign storage with dual sync and an external head."""

import fcntl
import os
import stat
import sys
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from jev_compactor.protocol import dumps, load_object

ZERO = bytes(32)
ROOT = Path(__file__).resolve().parents[2]
NAMES = ("events", "witness")


class Stop(RuntimeError):
    """Quarantine the campaign. Never repair or continue an ambiguous write."""


def require(condition, message="invalid campaign history"):
    if not condition:
        raise Stop(message)


def sync(fd):
    os.fsync(fd)
    if sys.platform == "darwin":
        fcntl.fcntl(fd, fcntl.F_FULLFSYNC)


def stamp(path, fd, *, directory=False):
    link = path.lstat()
    value = os.fstat(fd)
    require(os.path.samestat(link, value) and value.st_uid == os.getuid(), "object replaced")
    if directory:
        require(stat.S_ISDIR(value.st_mode) and stat.S_IMODE(value.st_mode) == 0o700)
    else:
        require(
            stat.S_ISREG(value.st_mode)
            and value.st_nlink == 1
            and stat.S_IMODE(value.st_mode) == 0o600,
            "unsafe file custody",
        )
    return value.st_dev, value.st_ino, value.st_size, value.st_ctime_ns, value.st_mtime_ns


@dataclass(frozen=True, slots=True)
class Anchor:
    length: int
    head: bytes
    witness: bytes

    def advance(self, raw):
        head = sha256(b"event-v2\0" + self.head + raw).digest()
        witness = sha256(
            b"witness-v2\0" + self.witness + head + self.length.to_bytes(8, "big")
        ).digest()
        return Anchor(self.length + 1, head, witness)


class Chains:
    def __init__(self, path, directory, data, witness, writable):
        self.path, self.directory = path, directory
        self.data, self.witness = data, witness
        self.writable = writable
        self.anchor = Anchor(0, ZERO, ZERO)
        self.poisoned = False
        self.identity = self._identity()

    def _identity(self):
        require(self.path.resolve(strict=True) == self.path, "noncanonical campaign path")
        require(set(os.listdir(self.directory)) == set(NAMES), "unexpected campaign file")
        return (
            stamp(self.path, self.directory, directory=True),
            stamp(self.path / "events", self.data),
            stamp(self.path / "witness", self.witness),
        )

    def check(self):
        require(not self.poisoned, "damaged or closed storage")
        try:
            require(self.identity == self._identity(), "campaign files changed")
        except BaseException:
            self.poisoned = True
            raise

    def append(self, payload):
        self.check()
        require(self.writable)
        raw = (
            dumps({"n": self.anchor.length, "previous": self.anchor.head.hex(), "entry": payload})
            + "\n"
        ).encode()
        require(len(raw) <= 4096, "oversized entry")
        new = self.anchor.advance(raw)
        size, count = self.identity[1][2], self.identity[2][2]
        self.poisoned = True
        require(os.write(self.data, raw) == len(raw), "partial event write")
        sync(self.data)
        require(os.write(self.witness, new.witness) == 32, "partial witness write")
        sync(self.witness)
        fingerprint = self._identity()
        require(fingerprint[0] == self.identity[0])
        require(fingerprint[1][2] == size + len(raw) and fingerprint[2][2] == count + 32)
        require(
            os.pread(self.data, len(raw), size) == raw
            and os.pread(self.witness, 32, count) == new.witness
        )
        self.anchor, self.identity = new, fingerprint
        self.poisoned = False

    def read(self, anchor, bound):
        self.check()
        require(
            not self.writable
            and type(anchor) is Anchor
            and type(anchor.length) is int
            and 1 <= anchor.length <= bound
            and type(anchor.head) is bytes
            and type(anchor.witness) is bytes
        )
        require(
            self.identity[2][2] == 32 * anchor.length
            and self.identity[1][2] <= 4096 * anchor.length,
            "unpaired chains or lost suffix",
        )
        with os.fdopen(os.dup(self.data), "rb") as stream:
            for _ in range(anchor.length):
                raw = stream.readline(4097)
                require(0 < len(raw) <= 4096 and raw.endswith(b"\n"))
                try:
                    obj = load_object(raw.decode())
                except (ValueError, RecursionError, OverflowError):
                    raise Stop("corrupt event bytes") from None
                require(
                    set(obj) == {"n", "previous", "entry"}
                    and type(obj["n"]) is int
                    and obj["n"] == self.anchor.length
                    and obj["previous"] == self.anchor.head.hex()
                    and (dumps(obj) + "\n").encode() == raw
                )
                self.anchor = self.anchor.advance(raw)
                require(os.read(self.witness, 32) == self.anchor.witness, "corrupt witness")
                yield obj["entry"]
            require(not stream.read(1) and self.anchor == anchor, "external checkpoint mismatch")
        self.check()


@contextmanager
def opened(path, *, create):
    """Exclusive creator or read-only inspection. No writable reopen or truncation."""
    require(
        type(create) is bool
        and isinstance(path, Path)
        and path.is_absolute()
        and path.resolve() == path
        and not path.is_relative_to(ROOT),
        "non-private destination",
    )
    with ExitStack() as files:

        def acquire(name, flags, parent=None):
            fd = os.open(
                name, flags | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=parent
            )
            files.callback(os.close, fd)
            return fd

        parent = acquire(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        if create:
            os.mkdir(path.name, 0o700, dir_fd=parent)
            os.fsync(parent)
        d = acquire(path.name, os.O_RDONLY | os.O_DIRECTORY, parent)
        stamp(path, d, directory=True)
        fcntl.flock(d, fcntl.LOCK_NB | fcntl.LOCK_EX)
        mode = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_APPEND if create else os.O_RDONLY
        descriptors = [acquire(name, mode, d) for name in NAMES]
        if create:
            os.fsync(d)
        chains = Chains(path, d, *descriptors, create)
        try:
            yield chains
        finally:
            chains.poisoned = True
