import os

import pytest

from pilot import handoff


@pytest.fixture
def directory(tmp_path):
    path = tmp_path / "scratch"
    path.mkdir()
    handle = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        yield path, handle
    finally:
        os.close(handle)


def test_exact_restore_and_bounded_read(directory):
    _, fd = directory
    data = {"log.txt": b"sample\n", "table.csv": b"\xff"}
    handoff.restore(fd, frozenset(data), data)
    assert handoff.snapshot(fd, frozenset(data)) == data
    with pytest.raises(ValueError):
        handoff.restore(fd, frozenset(data), data)


@pytest.mark.parametrize("kind", ["soft", "hard", "fifo", "directory", "oversized"])
def test_no_links_or_special_files_on_export(directory, kind):
    root, fd = directory
    outside = root.parent / "outside"
    outside.write_text("inert marker")
    target = root / "file"
    if kind == "soft":
        target.symlink_to(outside)
    elif kind == "hard":
        target.hardlink_to(outside)
    elif kind == "fifo":
        os.mkfifo(target)
    elif kind == "directory":
        target.mkdir()
    else:
        target.write_bytes(b"x" * (handoff.MAX_BYTES + 1))
    with pytest.raises(ValueError):
        handoff.snapshot(fd, frozenset(["file"]))
    assert outside.read_text() == "inert marker"


@pytest.mark.parametrize("name", ["../x", "/tmp/x", "sub/x", "a\\b", ".", "..", "foo\x00", ""])
def test_no_path_escape_in_either_direction(directory, name):
    _, fd = directory
    names = frozenset([name])
    with pytest.raises(ValueError):
        handoff.restore(fd, names, {name: b"test"})
    with pytest.raises(ValueError):
        handoff.snapshot(fd, names)


def test_aggregate_limits_and_extra_data(directory):
    _, fd = directory
    with pytest.raises(ValueError):
        handoff.restore(fd, frozenset(["a"]), {"a": b"ok", "b": b"no"})
    with pytest.raises(ValueError):
        handoff.restore(fd, frozenset(["a", "b"]), {"a": b"0" * handoff.MAX_BYTES, "b": b"."})
    assert not os.listdir(fd)


def test_unstable_file_rejected(directory, monkeypatch):
    root, fd = directory
    target = root / "item"
    target.write_text("abc")
    fstat = os.fstat

    def mutate(handle):
        info = fstat(handle)
        if handle != fd:
            target.write_bytes(b"replaced")
        return info

    monkeypatch.setattr(os, "fstat", mutate)
    with pytest.raises(ValueError):
        handoff.snapshot(fd, frozenset(["item"]))
