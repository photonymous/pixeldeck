"""Saving to the real disk (platform/base.py, DiskFiles.write): whole or
not at all, through a symbolic link to the file it points to, nothing else
in the folder touched, and on Windows no name Windows cannot hold."""

import os
import sys

import pytest

from pixeldeck.platform.base import DiskFiles, windows_name_ok


def test_a_save_replaces_the_file_and_leaves_nothing_beside_it_but_never_replaces_a_read_only_file(tmp_path):
    (tmp_path / "talk.pdeck").write_bytes(b"old")
    (tmp_path / "talk.pdeck.part").write_bytes(b"someone else's")
    DiskFiles(str(tmp_path / "cfg")).write(str(tmp_path / "talk.pdeck"), b"new")
    assert (tmp_path / "talk.pdeck").read_bytes() == b"new"
    assert (tmp_path / "talk.pdeck.part").read_bytes() == b"someone else's"
    assert sorted(os.listdir(tmp_path)) == ["talk.pdeck", "talk.pdeck.part"]
    # Windows replaces a read-only file by itself, and root can write to any file.
    if sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0):
        return
    target = tmp_path / "ro.pdeck"
    target.write_bytes(b"old")
    target.chmod(0o444)
    try:
        with pytest.raises(PermissionError):
            DiskFiles(str(tmp_path / "cfg")).write(str(target), b"new")
        assert target.read_bytes() == b"old"
        assert sorted(os.listdir(tmp_path)) == ["ro.pdeck", "talk.pdeck", "talk.pdeck.part"]
    finally:
        target.chmod(0o644)


def test_a_save_puts_the_new_data_on_the_disk_before_the_new_file_replaces_the_old_file(tmp_path, monkeypatch):
    steps = []
    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(os, "fsync", lambda fd: (steps.append("fsync"), real_fsync(fd))[1])
    monkeypatch.setattr(os, "replace", lambda a, b: (steps.append("replace"), real_replace(a, b))[1])
    (tmp_path / "talk.pdeck").write_bytes(b"old")
    DiskFiles(str(tmp_path / "cfg")).write(str(tmp_path / "talk.pdeck"), b"new")
    assert steps == ["fsync", "replace"]
    assert (tmp_path / "talk.pdeck").read_bytes() == b"new"


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need rights on Windows")
def test_a_save_through_a_symbolic_link_replaces_the_file_it_points_to(tmp_path):
    real = tmp_path / "real" / "talk.pdeck"
    real.parent.mkdir()
    real.write_bytes(b"old")
    link = tmp_path / "talk.pdeck"
    link.symlink_to(real)
    DiskFiles(str(tmp_path / "cfg")).write(str(link), b"new")
    assert link.is_symlink() and real.read_bytes() == b"new"


def test_a_name_windows_cannot_hold_is_refused_there(tmp_path, monkeypatch):
    files = DiskFiles(str(tmp_path / "cfg"))
    monkeypatch.setattr(files, "on_windows", True)
    for name in ("a:b.pdeck", "con.pdeck", "nul", "what?.pdeck", "dots.", 'say"hi".pdeck'):
        with pytest.raises(OSError, match="not a name Windows can hold"):
            files.write(str(tmp_path / name).replace("\\", "/"), b"data")
        assert not windows_name_ok(name)
    assert windows_name_ok("console.pdeck") and windows_name_ok("talk 2.pdeck")

