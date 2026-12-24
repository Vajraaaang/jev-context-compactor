"""One private single-writer grant. No credentials, network, prompts or raw replies."""

import fcntl
import hashlib
import os
import re
import stat
import threading
import time
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass
from itertools import islice
from pathlib import Path

from jev_compactor.jev import LEVELS, MAX_BYTES, MODEL, JevRequest
from jev_compactor.protocol import SCHEMA, dumps, load_object

from .choice import OPTIONS, PATCHES, ROUTES, verify_choice
from .records import measured_reply

RATE = 21  # nanodollars per input token
MAX_CHARGE = 65_536 * 42  # reserve at the higher standard rate
HARD = 13_000_000_000
FLOOR = 1_880_000_000
MAX_ATTEMPTS = 4700  # worst case below the grant even without any settlement
AMENDED_LIMIT = 9300
AMENDMENT = "08549da2fc8fddf8772066a368ef2188c72658aaa60e41790d74fc9ff616d0d2"
CHECKPOINT = (4675, 179_347_140, 2_752_512)
CONSUMED = "e8b72888242a9204dd419237b8141d37e571447f8ea860602a7eabfd8dea2b39"
GRANT_DEADLINE = 1798152862
MARKER = "authorized-v2"
REVIEW_WINDOW = 6 * 3600
PRICE_END = 1798761600  # 2027-01-01 UTC
V8 = "jev-native-v8"
V8_MANIFEST = "d38c36b6b60144f36265aaccf36c70a42648f33cab6a3626af3309c6112e13b4"
V8_REJECTION = "1fb039671a3346a4d36a999ba44bb0254fc3b68accd193503deedf1ec8f128bb"
V14 = "jev-contract-v14"
V14_MANIFEST = "d3d826dcb2bcb00a324ce9ec10c75502b7bd95ccbc25e1e67ea2659f87defdae"
V15 = "jev-precision-v15"
V15_MANIFEST = "04512afdc6cc8365502bcba1668d184d2d269a62c1cf094054ef27ef83cf37a8"
V29 = "jev-transfer-v29"
V30 = "jev-transfer-actions-v30"
V37 = "jev-links-v37"
V38 = "jev-link-decisions-v38"
V23 = "jev-incidents-v23"
V24 = "jev-compare-v24"
V25 = "jev-routing-v25"
V20 = "jev-packets-v20"
V21 = "jev-actions-v21"
V17 = "jev-wire-v17"
V17_MANIFEST = "845cf5a5bf773d223e0bd8e0753ce30980a2da06f63bc9515ed31c064754f247"
V39 = "jev-companions-v39"
V45 = "jev-bundles-v45"
V46 = "jev-bundle-reader-v46"
V52 = "jev-catalog-v52"
V53 = "jev-patch-reader-v53"
V54 = "jev-paths-v54"
V55 = "jev-path-reader-v55"
V56 = "jev-stream-v56"
V57 = "jev-lineage-v57"
V58 = "jev-lineage-reader-v58"
V59 = "jev-structural-reader-v59"
V54_STOP = "da04cfeb9b7ac2169cf4c72dc0a0acdbc5c3734073d1ff480043249f348ef9ad"
V54_HISTORY = "d25539dcd76699734e191f302151199f6b355745526541b2affbc1228910e5db"
V54_MANIFEST = "d0c0161d36b5b6d2bab3ba203cce080c22e930db1a1210718ea3422f755ae8b9"
AGENT_STUDIES = (V52, V53, V54, V55, V56, V57, V58, V59)
CHOICE_STUDIES = (V21, V25, V30, V38, V39, V46, V53, V55, V58, V59)
MAX_LINE = 8192
MAX_EVENTS = AMENDED_LIMIT * 7 + 128
HEX = re.compile("[0-9a-f]{64}")
FAILURES = frozenset(
    {
        "timeout",
        "cancelled",
        "connection",
        "status",
        "framing",
        "invalid_reply",
        "binding",
        "unexpected",
        "deadline",
        "interrupted",
        "invalid_usage",
        "rate_limit",
    }
)


class Stop(RuntimeError):
    """Admission denied. Do not retry or automatically recover a stopped study."""


def check(condition, message="inconsistent journal"):
    if not condition:
        raise Stop(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def integer(n, lower, upper):
    return type(n) is int and lower <= n <= upper


@dataclass(frozen=True)
class Grant:
    identity: str
    deadline: int
    available: int
    cap: int = HARD
    floor: int = FLOOR
    rate: int = RATE
    reserve: int = MAX_CHARGE

    def __post_init__(self):
        check(isinstance(self.identity, str) and HEX.fullmatch(self.identity))
        check(integer(self.deadline, 1, PRICE_END))
        check(
            integer(self.available, FLOOR, 2**63 - 1) and integer(self.floor, FLOOR, self.available)
        )
        check(integer(self.cap, 1, HARD) and self.cap + self.floor <= self.available)
        check(integer(self.rate, RATE, RATE) and integer(self.reserve, MAX_CHARGE, MAX_CHARGE))


@dataclass(frozen=True)
class Study:
    name: str
    manifest: str
    cap: int
    count: int
    parallel: int
    duration: int

    def __post_init__(self):
        check(isinstance(self.name, str) and re.fullmatch("[a-z][a-z0-9-]{1,47}", self.name))
        check(isinstance(self.manifest, str) and HEX.fullmatch(self.manifest))
        check(integer(self.cap, 1, HARD) and integer(self.count, 1, MAX_ATTEMPTS))
        check(integer(self.parallel, 1, 4) and integer(self.duration, 1, 7200))
        if self.name == "jev-decisions-v16":
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (
                    "23f155390083957f3cdef6b08cca6458f412f1af79bb1ec5510e1ec23c9db107",
                    120_000_000,
                    448,
                    1,
                    1800,
                )
            )
        if self.name == "jev-scheduling-v19":
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (
                    "4cddb440970205b6b0a498256982d3612c1889ace1839e40c9fb17377e204a27",
                    100_000_000,
                    384,
                    4,
                    1200,
                )
            )
        if self.name == V37:
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (
                    "0e2092082e51583260d7cb630228eab9de3c7dd522ab1d509b2123fd7be2ebab",
                    80_000_000,
                    96,
                    4,
                    1200,
                )
            )
        if self.name == V38:
            check(
                self.count == 350
                and self.manifest
                == "c7ea5daa2febd763df7219bc14ac9bcfba53feb03cca0062c8e18d24feb9129a"
                and (self.cap, self.parallel, self.duration) == (80_000_000, 4, 1500)
            )
        if self.name == V39:
            check(
                (self.manifest, self.count, self.cap, self.parallel, self.duration)
                == (
                    "100db8d9c25b39ed244f1a7cbb54262fde7eb4c5c5de6868aca9237d087861f1",
                    128,
                    50_000_000,
                    4,
                    1000,
                )
            )
        if self.name == "jev-workflows-v40":
            check(
                (self.manifest, self.count, self.cap, self.parallel, self.duration)
                == (
                    "1b0e22ff2e51265f43a0163e4d41308d389c14ccee010edc56a8cd300193d88f",
                    52,
                    50_000_000,
                    4,
                    1200,
                )
            )
        if self.name == "jev-wide-v44":
            check(
                (self.manifest, self.count, self.cap, self.parallel, self.duration)
                == (
                    "36419ebf7691b6a4b3bb22e73336666721187b7a7af3435f02e138369f14f4e2",
                    200,
                    200_000_000,
                    4,
                    1200,
                )
            )
        if self.name == V45:
            check(
                (self.manifest, self.count, self.cap, self.parallel, self.duration)
                == (
                    "8987bcdd3af251985f142881d281e6b69a97b801cd0d411953f181775ba62342",
                    28,
                    30_000_000,
                    4,
                    600,
                )
            )
        if self.name == V46:
            check(
                self.count == 35
                and self.manifest
                == "fed246ccf40ae3122270fe559a1349bc340d092ea76c199e3437c2ab5a372979"
                and (self.cap, self.parallel, self.duration) == (30_000_000, 4, 600)
            )
        if self.name == V29:
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (
                    "21f9fe8fbec8526496fd38859d7c709ee33e9430f2ca6f249f8d4524f1a25f03",
                    90_000_000,
                    288,
                    4,
                    1200,
                )
            )
        if self.name == V30:
            check(
                self.count <= 768
                and (self.cap, self.parallel, self.duration) == (80_000_000, 4, 1200)
            )
        if self.name == "jev-joint-v28":
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (
                    "6cd9ee5a367461009eb00d275252719b248a154111b66fc07c5c8abbf96b156c",
                    150_000_000,
                    576,
                    4,
                    1800,
                )
            )
        if self.name == "jev-lifecycle-v27":
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (
                    "d7ac39bc08a5fd184727124f921f846baf576b40000bd162d7d005a94d0937f1",
                    50_000_000,
                    128,
                    4,
                    900,
                )
            )
        if self.name == V23:
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (
                    "ca9f339e445c62c6fc0c1d818671ef4f868b5f94e65e0aaf6030c02c19aa03eb",
                    70_000_000,
                    192,
                    4,
                    900,
                )
            )
        if self.name == V24:
            check((self.cap, self.count, self.parallel, self.duration) == (50_000_000, 128, 4, 900))
        if self.name == V25:
            check(
                self.count <= 448
                and (self.cap, self.parallel, self.duration) == (100_000_000, 4, 1800)
            )
        if self.name == V20:
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (
                    "4867f50fd4de7837cec2166c5733dd2e2e778687db9a29874aa19d145d52a5f5",
                    50_000_000,
                    128,
                    4,
                    900,
                )
            )
        if self.name == V21:
            check(
                self.count <= 768
                and (self.cap, self.parallel, self.duration) == (80_000_000, 4, 1200)
            )
        if self.name == V17:
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (V17_MANIFEST, 150_000_000, 512, 4, 1800)
            )
        if self.name == V15:
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (V15_MANIFEST, 10_000_000, 32, 1, 600)
            )
        if self.name == V14:
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (V14_MANIFEST, 3_000_000, 1, 1, 120)
            )
        if self.name == V8:
            check(
                (self.manifest, self.cap, self.count, self.parallel, self.duration)
                == (V8_MANIFEST, 50_000_000, 128, 1, 1800),
                "V8 protocol changed",
            )


def question_limit(name):
    if name in CHOICE_STUDIES:
        return 1
    return 16 if name in ("jev-joint-v28", V29, V37, V45, V57) else 8


def binding(req):
    check(type(req) is JevRequest and type(req.body) is bytes and 0 < len(req.body) <= MAX_BYTES)
    check(type(req.digest) is str and HEX.fullmatch(req.digest) and integer(req.count, 1, 16))
    return (sha(req.body), req.digest, req.count)


# Keep hard transport ceilings distinct from narrower protocol-specific assignments.
_QUESTION_SETS = {
    V8: (1, 8),
    V14: (8,),
    V15: (8,),
    "jev-decisions-v16": (1, 8),
    V17: (8,),
    "jev-scheduling-v19": (8,),
    V20: (8,),
    V24: (2,),
    "jev-lifecycle-v27": (1, 8),
    V29: (1, 8, 9),
    V37: (11, 12),
    "jev-wide-v44": (1,),
    V45: (3, 9),
    V56: (1,),
    V57: (3, 6, 12),
}


def validate_request(name, req, *, protocol_width=16):
    """One decoded contract at admission and immediately before transport."""
    identity = binding(req)
    check(integer(protocol_width, 1, 16))
    width = min(question_limit(name), protocol_width)
    check(req.count <= width, "study question width")
    check(
        name not in _QUESTION_SETS or req.count in _QUESTION_SETS[name], "protocol question width"
    )
    try:
        doc = load_object(req.body.decode("utf-8"))
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise Stop("invalid request JSON") from None
    check(dumps(doc).encode() == req.body, "noncanonical request bytes")
    check(
        set(doc) == {"model", "state", "questions"} and doc["model"] == MODEL, "model or envelope"
    )
    state, qs = doc["state"], doc["questions"]
    check(
        type(qs) is dict and len(qs) == req.count and type(state) is dict, "question count or state"
    )
    reader = name in CHOICE_STUDIES
    if reader:
        check(tuple(qs) == ("next_step",) and set(state) == {"stdin", "schema"})
        check(
            type(state["stdin"]) is str
            and state["stdin"].strip()
            and state["schema"] == SCHEMA.decode()
        )
        criteria = ROUTES if name == V25 else PATCHES if name == V53 else OPTIONS
    else:
        check(
            set(state) == {"task", "evidence"}
            and type(state["task"]) is str
            and state["task"].strip()
        )
        values = state["evidence"]
        check(type(values) is dict and all(type(v) is str and v for v in values.values()))
        check(
            tuple(qs) == tuple(values) == tuple(f"q{i}" for i in range(req.count)), "score coverage"
        )
        criteria = list(LEVELS)
    for q in qs.values():
        check(type(q) is dict and set(q) == {"type", "instructions", "criteria"})
        check(
            q["type"] == ("choice" if reader else "score")
            and dumps(q["criteria"]) == dumps(criteria)
        )
        check(type(q["instructions"]) is str and q["instructions"].strip())
    return identity


def preflight(spec, requests, *, protocol_width=16):
    """Bound and validate the entire cohort. No directory, pool or provider access."""
    check(type(spec) is Study and spec.name not in (V54, V55), "closed or ineligible study")
    seq = tuple(islice(requests, spec.count + 1))
    check(len(seq) == spec.count, "request count")
    bound = [validate_request(spec.name, r, protocol_width=protocol_width) for r in seq]
    check(len({b for b, _, _ in bound}) == spec.count, "duplicate physical body")
    check(len({d for _, d, _ in bound}) == spec.count, "duplicate scope digest")
    return seq, bound


def _sync(fd):
    os.fsync(fd)
    if hasattr(fcntl, "F_FULLFSYNC"):
        fcntl.fcntl(fd, fcntl.F_FULLFSYNC)


def _stamp(path, fd, directory=False):
    st = os.fstat(fd)
    link = path.lstat()
    check(
        os.path.samestat(st, link) and st.st_uid == os.getuid() and not st.st_mode & 0o077,
        "private storage identity or permissions changed",
    )
    if directory:
        check(stat.S_ISDIR(st.st_mode))
    else:
        check(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "unsafe journal file")
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


@contextmanager
def locked(directory: Path, grant: Grant, *, create=False):
    """Explicit, exclusive initialization. Reopening never grants continuation rights."""
    check(directory.is_absolute() and directory.resolve() == directory, "noncanonical directory")
    if create:
        directory.mkdir(mode=0o700)
        parent = os.open(directory.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    with ExitStack() as stack:

        def acquire(path, flags):
            fd = os.open(path, flags | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            stack.callback(os.close, fd)
            return fd

        d = acquire(directory, os.O_RDONLY | os.O_DIRECTORY)
        _stamp(directory, d, True)
        fcntl.flock(d, fcntl.LOCK_EX | fcntl.LOCK_NB)
        flags = os.O_RDWR | os.O_APPEND | (os.O_EXCL | os.O_CREAT if create else 0)
        files = [
            (directory / name, acquire(directory / name, flags)) for name in ("events", "witness")
        ]
        for path, fd in files:
            _stamp(path, fd)
        journal = Journal(directory, d, files, grant)
        if create:
            journal._write({"event": "grant", "config": asdict(grant)})
            os.fsync(d)
        else:
            journal._read()
        expected = {"events", "witness", *("started-" + k for k in journal.studies)}
        if journal.amended:
            expected.add(MARKER)
            marker = directory / MARKER
            fd = acquire(marker, os.O_RDONLY)
            _stamp(marker, fd)
            check(os.read(fd, 33) == bytes.fromhex(AMENDMENT), "invalid amendment marker")
            journal._marker = _stamp(marker, fd)
        check(
            set(os.listdir(d)) == expected,
            "missing journal history or unexpected files",
        )
        try:
            yield journal
        finally:
            journal._closed = True


class Journal:
    """Every committed event has a separate durable chain witness. Neither file is repaired."""

    def __init__(self, directory, descriptor, files, grant):
        self.directory = directory
        self._dir = descriptor
        self._files = files
        self.grant = grant
        self._pid = os.getpid()
        self._lock = threading.RLock()
        self._closed = False
        self._head = bytes(32)
        self._stamps = self._identity()
        self._events = 0
        self._active = None
        self._allowed = {}
        self._pending = {}
        self._seen = set()
        self._clock = 0
        self._expires = 0
        self.spent = 0
        self._withheld = 0
        self.halted = False
        self.studies = {}
        self._amended_at = 0
        self._marker = None
        self._checked_at = 0
        self._credit_limit = 0

    @property
    def amended(self):
        return self._amended_at > 0

    @property
    def attempt_limit(self):
        return AMENDED_LIMIT if self.amended else MAX_ATTEMPTS

    @property
    def remaining_attempts(self):
        return self.attempt_limit - len(self._seen)

    def _amendment_event(self, at):
        check(not self.amended and not self.halted and not self._active and not self._pending)
        check(integer(at, 1, self.grant.deadline - 1) and self.grant.deadline == GRANT_DEADLINE)
        check(
            (len(self._seen), self.spent, self.liability) == CHECKPOINT,
            "wrong amendment checkpoint",
        )
        check(self.grant.cap == HARD and self.grant.floor == FLOOR)
        check(self.grant.available == HARD + FLOOR)
        check(sha(dumps(sorted(self._seen)).encode()) == CONSUMED, "wrong consumed identities")
        check(all(s["start"] <= at for s in self.studies.values()), "authorization rollback")
        worst = self.spent + self.liability + (AMENDED_LIMIT - len(self._seen)) * self.grant.reserve
        check(
            worst <= min(self.grant.cap, self.grant.available - self.grant.floor),
            "amendment exposure",
        )
        return dict(
            event="amend",
            version=2,
            at=at,
            previous=self._head.hex(),
            sequence=self._events,
            terms=AMENDMENT,
            from_limit=MAX_ATTEMPTS,
            to_limit=AMENDED_LIMIT,
            consumed=len(self._seen),
            confirmed=self.spent,
            held=self.liability,
            worst=worst,
        )

    def amend(self, terms):
        """Single-use authorization. A torn marker or append prevents all future admissions."""
        with self._lock:
            self._check()
            check(sha(terms) == AMENDMENT and self._expires == 0)
            event = self._amendment_event(int(time.time()))
            try:
                fd = os.open(
                    self.directory / MARKER,
                    os.O_CREAT | os.O_RDWR | os.O_EXCL | os.O_NOFOLLOW,
                    0o600,
                )
                try:
                    check(os.write(fd, bytes.fromhex(AMENDMENT)) == 32)
                    _sync(fd)
                    check(os.pread(fd, 33, 0) == bytes.fromhex(AMENDMENT))
                    self._marker = _stamp(self.directory / MARKER, fd)
                finally:
                    os.close(fd)
                os.fsync(self._dir)
                stamps = self._identity()
                check(stamps[1:] == self._stamps[1:])
                self._stamps = stamps
                check(event["at"] <= time.time() < self.grant.deadline)
                self._write(event)
            except BaseException:
                self._closed = True
                raise

    def review_terms(self, *, at, price_nano, prepaid_remaining_nano, prepaid_only, exclusive):
        """Operator attestation. A lower balance tightens admission, never raises the grant."""
        with self._lock:
            self._check()
            self._checked_at = self._credit_limit = 0
            check(self.amended and not self._active and not self.halted)
            check(
                integer(at, self._amended_at, self.grant.deadline - 1)
                and at <= time.time() < min(at + REVIEW_WINDOW, self.grant.deadline)
            )
            check(integer(price_nano, RATE, RATE) and prepaid_only is True and exclusive is True)
            check(integer(prepaid_remaining_nano, 0, self.grant.available))
            self._credit_limit = min(
                self.grant.cap, self.spent + prepaid_remaining_nano - self.grant.floor
            )
            self._checked_at = at

    def _admission(self, *, additional=0, duration=0):
        if not self.amended:
            return
        now = time.time()
        check(
            self._checked_at >= self._amended_at > 0
            and self._clock <= now
            and self._checked_at <= now
            and now + duration
            < min(self._checked_at + REVIEW_WINDOW, self.grant.deadline, PRICE_END),
            "expired or missing terms",
        )
        check(
            additional <= self.remaining_attempts
            and self.spent + self.liability + additional * MAX_CHARGE
            <= min(self._credit_limit, self.grant.cap, self.grant.available - self.grant.floor),
            "cumulative or prepaid limit",
        )

    def _identity(self):
        return (_stamp(self.directory, self._dir, True), *(_stamp(p, fd) for p, fd in self._files))

    def _check(self):
        check(not self._closed and self._pid == os.getpid(), "inactive or inherited journal")
        if self._marker is not None:
            st = (self.directory / MARKER).lstat()
            if self._marker != (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns):
                self._closed = True
                raise Stop("amendment marker changed")
        if self._stamps != self._identity():
            self._closed = True
            raise Stop("journal changed since verification")

    @property
    def liability(self):
        return self._withheld + len(self._pending) * MAX_CHARGE

    def _read(self):
        (data_path, fd), (_, witness) = self._files
        n = os.fstat(witness).st_size
        check(32 <= n <= 32 * MAX_EVENTS and n % 32 == 0)
        check(data_path.stat().st_size <= MAX_EVENTS * MAX_LINE)
        with os.fdopen(os.dup(fd), "rb") as f:
            for _ in range(n // 32):
                line = f.readline(MAX_LINE + 1)
                check(1 < len(line) <= MAX_LINE and line.endswith(b"\n"))
                head = hashlib.sha256(self._head + line).digest()
                check(os.read(witness, 32) == head, "corrupt event or witness")
                event = load_object(line.decode())
                check(dumps(event).encode() + b"\n" == line)
                self._apply(event)
                self._head = head
            check(f.read(1) == b"", "partial journal append")
        self._check()
        # A crash or abandoned run is permanently inspection-only.
        if self._active is not None:
            self.halted = True

    def _write(self, event):
        self._check()
        try:
            line = dumps(event).encode() + b"\n"
            check(len(line) <= MAX_LINE and self._events < MAX_EVENTS)
            head = hashlib.sha256(self._head + line).digest()
            self._apply(event)
            for (_, fd), raw in zip(self._files, (line, head), strict=True):
                start = os.fstat(fd).st_size
                check(os.write(fd, raw) == len(raw), "short journal write")
                _sync(fd)
                check(os.pread(fd, len(raw), start) == raw, "journal readback failed")
            self._stamps = self._identity()
            self._head = head
        except BaseException:
            self._closed = True
            raise

    def _apply(self, e):
        action = e["event"]
        if not self._events:
            check(
                dumps(e) == dumps({"event": "grant", "config": asdict(self.grant)}),
                "authorization does not match",
            )
        elif action == "amend":
            check(dumps(e) == dumps(self._amendment_event(e["at"])), "invalid grant transition")
            self._amended_at = e["at"]
        elif action == "start":
            check(self._active is None and not self.halted and not self._pending)
            study = Study(**e["study"])
            check(study.name not in self.studies and len(self.studies) < 32)
            check(study.cap <= self.grant.cap and study.count <= self.remaining_attempts)
            check(integer(e["start"], max(self._amended_at, 1), self.grant.deadline - 1))
            self._active = study
            self.studies[study.name] = {
                "start": e["start"],
                "definition": asdict(study),
                "attempts": [],
                "spent": 0,
                "complete": False,
            }
        else:
            spec = self._active
            check(spec is not None)
            study = self.studies[spec.name]
            rows = study["attempts"]
            if action == "reserve":
                check(self.remaining_attempts > 0)
                check(not self.halted and len(self._pending) < spec.parallel)
                body, digest, count = e["binding"]
                check(
                    HEX.fullmatch(body)
                    and HEX.fullmatch(digest)
                    and integer(count, 1, question_limit(spec.name))
                )
                check(body not in self._seen and integer(e["index"], 0, spec.count - 1))
                check(len(rows) < spec.count and all(r["index"] != e["index"] for r in rows))
                check(
                    study["spent"] + (len(self._pending) + 1) * MAX_CHARGE <= spec.cap,
                    "study exposure ceiling",
                )
                check(
                    self.spent + self.liability + MAX_CHARGE <= self.grant.cap,
                    "cumulative exposure ceiling",
                )
                row = dict(index=e["index"], body=body, digest=digest, count=count, started=False)
                self._pending[body] = row
                rows.append(row)
                self._seen.add(body)
            elif action == "note":
                check(not self.halted and len(study.get("timings", [])) < 4 * spec.count)
                check(
                    0 < len(e["values"]) <= 20
                    and all(integer(v, 0, 2**63 - 1) for v in e["values"])
                )
                study.setdefault("timings", []).append(e["values"])
            elif action == "archive_empty_v54":
                check(e == {"event": "archive_empty_v54", "record": V54_STOP})
                check(spec == Study(V54, V54_MANIFEST, 120000000, 144, 4, 900))
                check(self.amended and not rows and not self._pending and not study["spent"])
                check(
                    not study["complete"]
                    and self.spent == 201873147
                    and self.liability == MAX_CHARGE
                )
                check(
                    len(self._seen) == 5238
                    and sha(dumps(sorted(self._seen)).encode()) == V54_HISTORY
                )
                study["terminated"] = True
                self._active = None
                self.halted = False
            elif action == "retire":
                # A fully billed but rejected answer can terminate a study.
                # No continuation, no debit release and no transport ambiguity.
                check(self.halted and not self._pending and len(rows) > 0 and not study["complete"])
                check(e["fingerprint"] == sha(dumps(rows).encode()))
                check(any("failure" in row for row in rows))
                check(
                    all(
                        "result" in row
                        or (
                            row.get("failure") == "invalid_reply"
                            and row.get("http") == 200
                            and "verified_usage" in row.get("observation", {})
                        )
                        for row in rows
                    )
                )
                study["terminated"] = True
                self._active = None
                self.halted = False
            elif action == "quarantine":
                # Retire the exact rejected study, never release its maximum.
                # No generic reopen, retry, failure forgiveness or balance override.
                check(
                    spec.name == V8
                    and self.halted
                    and self._withheld == 0
                    and e["record"] == V8_REJECTION
                )
                check(
                    len(rows) == len(self._pending) == 1
                    and rows[0]["started"]
                    and rows[0].get("http") == 200
                    and rows[0].get("failure") == "invalid_reply"
                    and rows[0]["body"]
                    == "346f6955bad7e0abea353cc74e06a1d7ec32e959cd9acc37fc9b0d503947c6d9"
                )
                self._withheld = MAX_CHARGE
                self._pending.clear()
                study["withheld"] = MAX_CHARGE
                self._active = None
                self.halted = False
            elif action == "finish":
                check(not self.halted and not self._pending and len(rows) == spec.count)
                check(integer(e["elapsed_ns"], 1, spec.duration * 10**9))
                study.update(complete=True, elapsed_ns=e["elapsed_ns"], peak_bytes=e["peak_bytes"])
                self._active = None
            elif action == "halt":
                self.halted = True
            else:
                check(action in ("dispatch", "settle", "failure"))
                key = e["body"]
                check(key in self._pending)
                row = self._pending[key]
                check("failure" not in row)
                if action == "dispatch":
                    check(not self.halted and not row["started"])
                    row["started"] = True
                elif action == "failure":
                    check(e["reason"] in FAILURES)
                    row.update(failure=e["reason"], http=e["http"])
                    if "observation" in e:
                        row["observation"] = e["observation"]
                        data = e["observation"]
                        if "verified_usage" in data:
                            usage = data["verified_usage"]
                            diag = data["diagnostic"]
                            check(
                                row["started"]
                                and e["http"] == 200
                                and diag["model_match"]
                                and diag["usage_valid"]
                                and e["reason"] == "invalid_reply"
                                and integer(usage["input_tokens"], 1, 65536)
                                and integer(usage["output_tokens"], 0, 2**63 - 1)
                            )
                            amount = usage["input_tokens"] * self.grant.rate
                            self.spent += amount
                            study["spent"] += amount
                            del self._pending[key]
                    self.halted = True
                else:
                    check(row["started"])
                    stats = e["result"]
                    inputs = stats["input_tokens"]
                    check(
                        integer(inputs, 1, 65_536) and integer(stats["output_tokens"], 0, 2**63 - 1)
                    )
                    if spec.name in (V14, V15, V17):
                        check(
                            set(stats)
                            == {
                                "diagnostic",
                                "input_tokens",
                                "output_tokens",
                                "attempt_ns",
                                "exchange_ns",
                                "wire_ns",
                                "connected",
                                "tls_ns",
                            }
                        )
                        check(
                            stats["diagnostic"]["model_match"]
                            and stats["diagnostic"]["usage_valid"]
                        )
                    elif spec.name in CHOICE_STUDIES:
                        check(row["count"] == 1 and len(stats["answers"]) == 1)
                        verify_choice(stats["answers"][0])
                    else:
                        measured_reply(row["digest"], row["count"], stats)
                    amount = inputs * self.grant.rate
                    check(0 < amount <= MAX_CHARGE)
                    row.update(result=stats)
                    self.spent += amount
                    study["spent"] += amount
                    del self._pending[key]
        self._events += 1

    def _live(self):
        self._check()
        check(self._active is not None and self._allowed and not self.halted, "study not active")
        now = time.time()
        check(
            self._clock <= now < self.grant.deadline and time.monotonic() < self._expires,
            "clock or price window changed",
        )
        self._clock = now

    def check_start(self, spec: Study, requests, *, protocol_width=16, transport=False):
        """Check the complete batch without writing, reserving or opening a pool.

        Ledger-only simulations may deliberately contend for the last reservation.
        The collector must also be able to cover the entire initial wave.
        """
        with self._lock:
            self._check()
            started = time.time()
            seq, bound = preflight(spec, requests, protocol_width=protocol_width)
            # Materializing an iterable can take time or re-enter the journal.
            self._check()
            now = time.time()
            check(spec.name not in self.studies and self._active is None and not self.halted)
            check(not self._pending and self._events < MAX_EVENTS)
            check(self._clock <= started <= now and now + spec.duration < self.grant.deadline)
            check(spec.cap <= self.grant.cap, "study exceeds grant")
            check(spec.count <= self.remaining_attempts and len(self.studies) < 32)
            self._admission(additional=spec.count, duration=spec.duration)
            check(all(b[0] not in self._seen for b in bound), "duplicate physical body")
            if transport:
                first = min(spec.count, spec.parallel) * MAX_CHARGE
                check(first <= spec.cap, "first wave exposure")
                check(self.spent + self.liability + first <= self.grant.cap, "cumulative exposure")
            return seq, bound

    def start(self, spec: Study, requests, *, protocol_width=16, transport=False):
        with self._lock:
            _, bound = self.check_start(
                spec, requests, protocol_width=protocol_width, transport=transport
            )
            # A second independent indication that this study was started.
            # Even truncating both journals to a prior complete study must fail closed.
            fd = os.open(
                self.directory / ("started-" + spec.name),
                os.O_CREAT | os.O_WRONLY | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
            )
            try:
                _sync(fd)
            finally:
                os.close(fd)
            os.fsync(self._dir)
            stamps = self._identity()
            check(stamps[1:] == self._stamps[1:], "journal changed during start")
            self._stamps = stamps
            self._expires = time.monotonic() + spec.duration
            self._clock = time.time()
            self._write(dict(event="start", study=asdict(spec), start=int(self._clock)))
            self._allowed = {item: i for i, item in enumerate(bound)}

    def archive_empty_v54(self, record):
        """Terminal only. Keep the original start, every body identity and all liabilities."""
        with self._lock:
            self._check()
            check(self._expires == 0 and self.halted and self._active and self._active.name == V54)
            check(sha(record) == V54_STOP and not self._pending)
            frozen = load_object(record.decode())
            study = self.studies[V54]
            check(frozen["definition"] == study["definition"] and not frozen["complete"])
            check(frozen["attempts"] == study["attempts"] == [])
            self._write(dict(event="archive_empty_v54", record=V54_STOP))

    def retire_settled(self, record, expected_sha):
        """Manual terminal event for a fully accounted, archived numerical refusal."""
        with self._lock:
            check(
                self._expires == 0 and sha(record) == expected_sha and self._active and self.halted
            )
            stored = self.studies[self._active.name]
            frozen = load_object(record.decode())
            check(frozen["definition"] == stored["definition"] and not frozen["complete"])
            check(frozen["attempts"] == stored["attempts"] and not self._pending)
            self._write(dict(event="retire", fingerprint=sha(dumps(stored["attempts"]).encode())))

    def quarantine_original_rejection(self, record):
        with self._lock:
            check(self._expires == 0 and sha(record) == V8_REJECTION, "wrong sealed evidence")
            frozen = load_object(record.decode())
            check(frozen["attempts"] == self.studies[V8]["attempts"] and not frozen["complete"])
            self._write(dict(event="quarantine", record=V8_REJECTION))

    @property
    def diagnostic(self):
        return self._active is not None and self._active.name in (V14, V15, V17)

    @property
    def choice(self):
        return self._active is not None and self._active.name in CHOICE_STUDIES

    @property
    def patch_reader(self):
        return self._active is not None and self._active.name == V53

    @property
    def routing(self):
        return self._active is not None and self._active.name == V25

    def validate_send(self, req):
        # The complete set has already passed the same verification under
        # the tighter protocol limit. The allowlist binds body, digest and width.
        check(self._active is not None and not self.halted)
        validate_request(self._active.name, req)

    def reserve(self, req):
        with self._lock:
            self._live()
            self._admission(additional=1)
            item = binding(req)
            check(item in self._allowed, "unapproved request")
            index = self._allowed.pop(item)
            self._write(dict(event="reserve", binding=item, index=index))

    def _pending_key(self, req):
        """Require the same body, scope digest and question count at every boundary."""
        key, digest, count = binding(req)
        row = self._pending.get(key)
        check(row and (row["digest"], row["count"]) == (digest, count))
        return key

    def dispatch(self, req):
        with self._lock:
            self._check()
            check(not self.halted and self._active and time.monotonic() < self._expires)
            check(self._clock <= time.time() < self.grant.deadline)
            self._admission()
            key = self._pending_key(req)
            self._write(dict(event="dispatch", body=key))
            self.check_dispatch(req)

    def check_dispatch(self, req):
        """Recheck immediately before headers and again before the body can leave."""
        with self._lock:
            self._check()
            check(not self.halted and self._active and time.monotonic() < self._expires)
            check(self._pending[self._pending_key(req)]["started"])
            self._admission()
            now = time.time()
            check(self._clock <= now < self.grant.deadline)
            self._clock = now

    def settle(self, req, result):
        with self._lock:
            check(self._expires > 0, "cannot settle a recovered attempt")
            self._write(dict(event="settle", body=self._pending_key(req), result=result))

    def fail(self, req, reason, http=None, observation=None):
        with self._lock:
            check(self._expires > 0, "cannot mutate a recovered attempt")
            data = dict(event="failure", body=self._pending_key(req), reason=reason, http=http)
            if observation is not None:
                data["observation"] = observation
            self._write(data)

    def note(self, *values):
        with self._lock:
            check(self._expires > 0 and time.monotonic() < self._expires)
            self._write(dict(event="note", values=values))

    def halt(self):
        with self._lock:
            if not self.halted:
                self._write({"event": "halt"})

    def finish(self, elapsed_ns, peak_bytes):
        with self._lock:
            self._check()
            check(
                not self._allowed
                and time.monotonic() < self._expires
                and time.time() < self.grant.deadline
            )
            self._write(dict(event="finish", elapsed_ns=elapsed_ns, peak_bytes=peak_bytes))
