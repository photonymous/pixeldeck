"""The installer (pixeldeck/installer.py; SPECIFICATION.md, 11.6):
installs into a made-up home folder, from a made-up release, and above all
an uninstall that removes what the install made and nothing else, however
the folders were changed in between."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile

import pytest

from pixeldeck import installer as I

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REAL_INSTALLER = os.path.join(REPO, "pixeldeck", "installer.py")
# These run what a Linux install makes (the launcher, uninstall.sh, the
# desktop's cache tools) or install.sh itself; on Windows, where none of that
# runs, update() would also install into the real user's folders and registry.
linux_only = pytest.mark.skipif(sys.platform == "win32", reason="runs the Linux install's shell scripts")
FAKE_MAIN = ('import sys\nfrom pixeldeck import __version__\n\n\ndef main():\n'
             '    print("fake", __version__, *sys.argv[1:])\n    return 0\n')


def tree(top):
    """Every path under a folder, links as links."""
    out = set()
    for d, dirs, files in os.walk(top):
        for n in dirs + files:
            out.add(os.path.relpath(os.path.join(d, n), top))
    return out


def fake_release(where, version="0.9.0"):
    """An unpacked release: a tiny program that prints its version, the
    real installer, a deck, README and LICENSE."""
    if os.path.isdir(where):
        return where
    pkg = os.path.join(where, "pixeldeck")
    os.makedirs(pkg)
    with open(os.path.join(pkg, "__init__.py"), "w") as fp:
        fp.write(f'__version__ = "{version}"\n')
    with open(os.path.join(pkg, "__main__.py"), "w") as fp:
        fp.write(FAKE_MAIN)
    shutil.copyfile(REAL_INSTALLER, os.path.join(pkg, "installer.py"))
    os.makedirs(os.path.join(where, "decks"))
    for name, text in (("decks/sample.pdeck", "deck"), ("README.md", "readme"), ("LICENSE", "MIT")):
        with open(os.path.join(where, name), "w") as fp:
            fp.write(text)
    return where


def served_release(where, version, damage=False, extra=None):
    """A release as GitHub serves it: pixeldeck.zip, VERSION, SHA256SUMS."""
    src = fake_release(os.path.join(where, "src-" + version), version)
    os.makedirs(where, exist_ok=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for d, _dirs, files in os.walk(src):
            for f in files:
                full = os.path.join(d, f)
                z.write(full, os.path.relpath(full, src))
        if extra:
            z.writestr(extra, "x")
    data = buf.getvalue()
    out = os.path.join(where, "release-" + version)
    os.makedirs(out)
    with open(os.path.join(out, "pixeldeck.zip"), "wb") as fp:
        fp.write(data + (b"!" if damage else b""))
    with open(os.path.join(out, "VERSION"), "w") as fp:
        fp.write(version + "\n")
    with open(os.path.join(out, "SHA256SUMS"), "w") as fp:
        fp.write(f"{hashlib.sha256(data).hexdigest()}  pixeldeck.zip\n")
    return out


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A made-up home folder, with something of the user's already in it."""
    h = tmp_path / "home"
    (h / ".local" / "share" / "other-app").mkdir(parents=True)
    (h / ".local" / "share" / "other-app" / "keep.txt").write_text("mine")
    (h / ".local" / "bin").mkdir()
    (h / ".local" / "bin" / "other-tool").write_text("mine")
    monkeypatch.setenv("HOME", str(h))
    for v in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "PIXELDECK_SOURCE"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("PATH", "/usr/bin:/bin")         # so the desktop's cache tools run, if installed
    return str(h)


def quiet(layout=None, answers=(), win=None, **kw):
    said = []
    answers = list(answers)
    inst = I.Installer(layout or I.Layout(windows=False), say=said.append,
                       ask=lambda q, d: answers.pop(0) if answers else d, win=win, **kw)
    inst.said = said
    return inst


def install(tmp_path, version="0.9.0", **kw):
    src = fake_release(str(tmp_path / ("unpacked-" + version)), version)
    inst = quiet(**kw)
    inst.install(src)
    return inst


# ---------------------------------------------------------------------------
# Linux
# ---------------------------------------------------------------------------
@linux_only
def test_an_install_puts_the_program_launcher_menu_entry_and_file_type_in_the_users_folders(home, tmp_path):
    inst = install(tmp_path)
    L = inst.layout
    assert L.root == os.path.join(home, ".local", "share", "pixeldeck")
    for p in (L.launcher, L.desktop, L.mime, L.record, os.path.join(L.app, "pixeldeck", "__main__.py"),
              os.path.join(L.app, "decks", "sample.pdeck"), os.path.join(L.root, "uninstall.sh")):
        assert os.path.isfile(p), p
    assert os.access(L.launcher, os.X_OK)
    out = subprocess.run([L.launcher, "a.pdeck"], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "fake 0.9.0 a.pdeck"
    rec = json.load(open(L.record))
    assert rec["version"] == "0.9.0" and set(rec["files"]) == {L.launcher, L.desktop, L.mime}
    assert "MimeType=application/x-pixeldeck;" in open(L.desktop).read()
    assert '<glob pattern="*.pdeck"/>' in open(L.mime).read()
    assert '<icon name="pixeldeck"/>' in open(L.mime).read()            # decks show Pixel Deck's icon
    import xml.dom.minidom                               # update-mime-database ignores a file it cannot parse
    xml.dom.minidom.parse(L.mime)


def test_an_uninstall_leaves_the_home_folder_exactly_as_it_was_before_the_install(home, tmp_path):
    before = tree(home)
    inst = install(tmp_path)
    assert quiet().uninstall(yes=True)
    assert tree(home) == before
    assert open(os.path.join(home, ".local", "share", "other-app", "keep.txt")).read() == "mine"


def test_installing_again_repairs_and_doubles_nothing(home, tmp_path):
    inst = install(tmp_path)
    os.remove(inst.layout.desktop)                       # broken by hand
    rec1 = json.load(open(inst.layout.record))
    inst2 = install(tmp_path)
    rec2 = json.load(open(inst2.layout.record))
    assert os.path.isfile(inst2.layout.desktop)
    assert rec1["files"].keys() == rec2["files"].keys() and rec1["made"] == rec2["made"]
    assert "installed again" in inst2.said[0]
    assert sorted(os.listdir(inst2.layout.root)) == ["app", "install.json", "uninstall.sh"]


@linux_only
def test_an_update_replaces_the_program_and_keeps_preferences(home, tmp_path):
    install(tmp_path, "0.9.0")
    prefs = os.path.join(home, ".config", "pixeldeck")
    os.makedirs(prefs)
    with open(os.path.join(prefs, "prefs.json"), "w") as fp:
        fp.write('{"mode": "light"}')
    inst = install(tmp_path, "0.9.1")
    assert "updated from 0.9.0 to 0.9.1" in inst.said[0]
    out = subprocess.run([inst.layout.launcher], capture_output=True, text=True).stdout
    assert out.strip() == "fake 0.9.1"
    assert open(os.path.join(prefs, "prefs.json")).read() == '{"mode": "light"}'
    assert not os.path.exists(inst.layout.app + ".old") and not os.path.exists(inst.layout.app + ".new")


def refusing(monkeypatch, refused):
    """Replace the `os.rename` that the installer calls with a function
    that fails for each (from, to) pair for which `refused(a, b)` is true.
    The result is a function that restores the real `os.rename`."""
    real = os.rename

    def rename(a, b):
        if refused(a, b):
            raise PermissionError(13, "in use")
        return real(a, b)
    monkeypatch.setattr(I.os, "rename", rename)
    return lambda: monkeypatch.setattr(I.os, "rename", real)


def record(layout=None):
    return json.load(open((layout or I.Layout(windows=False)).record))


def program(layout=None):
    return I.installed_version(layout or I.Layout(windows=False))


@pytest.mark.commit
def test_a_failed_swap_leaves_the_old_version_working_and_the_record_naming_it(home, tmp_path, monkeypatch):
    first = install(tmp_path, "0.9.0")
    L = first.layout
    restore = refusing(monkeypatch, lambda a, b: a == L.app)                  # app/ cannot be renamed
    with pytest.raises(I.Failed, match="in use.*The installed version was not changed"):
        install(tmp_path, "0.9.1")
    restore()
    assert program() == "0.9.0" and not os.path.exists(L.app + ".new")
    assert record()["version"] == "0.9.0" and record()["finished"] is True   # the record names what is installed
    again = install(tmp_path, "0.9.1")                                        # the same release is installed again
    assert program() == "0.9.1" and record()["version"] == "0.9.1" and "updated from 0.9.0 to 0.9.1" in again.said[0]


@pytest.mark.commit
def test_when_the_new_program_cannot_be_put_in_place_the_previous_program_is_restored(home, tmp_path, monkeypatch):
    first = install(tmp_path, "0.9.0")
    L = first.layout
    restore = refusing(monkeypatch, lambda a, b: a == L.app + ".new")         # the second rename of the swap
    with pytest.raises(I.Failed, match="could not be put in place.*The previous version is still installed"):
        install(tmp_path, "0.9.1")
    restore()
    assert program() == "0.9.0" and record()["version"] == "0.9.0"
    assert sorted(os.listdir(L.root)) == ["app", "install.json", "uninstall.sh"]     # no app.new, no app.old
    install(tmp_path, "0.9.1")
    assert program() == "0.9.1" and record()["version"] == "0.9.1"


@pytest.mark.commit
def test_a_swap_that_stopped_between_its_two_renames_is_repaired_by_the_next_install(home, tmp_path, monkeypatch):
    first = install(tmp_path, "0.9.0")
    L = first.layout
    restore = refusing(monkeypatch, lambda a, b: b == L.app)                  # no folder can be renamed to app/
    with pytest.raises(I.Failed, match="could not be restored.*app.old"):
        install(tmp_path, "0.9.1")
    restore()
    assert not os.path.exists(L.app) and I.version_of(os.path.join(L.app + ".old", "pixeldeck")) == "0.9.0"
    assert record()["version"] == "0.9.0" and record()["finished"] is False
    # The next install restores the previous program first. So if that
    # install fails too, a working program is still there.
    restore = refusing(monkeypatch, lambda a, b: a == L.app + ".new")
    with pytest.raises(I.Failed, match="The previous version is still installed"):
        install(tmp_path, "0.9.1")
    restore()
    assert program() == "0.9.0" and record()["version"] == "0.9.0"
    install(tmp_path, "0.9.1")
    assert program() == "0.9.1" and record()["version"] == "0.9.1" and record()["finished"] is True


def test_a_first_install_that_cannot_put_the_program_in_place_says_nothing_was_installed(home, tmp_path, monkeypatch):
    L = I.Layout(windows=False)
    refusing(monkeypatch, lambda a, b: b == L.app)
    with pytest.raises(I.Failed, match="Nothing was installed"):
        install(tmp_path, "0.9.0")
    assert program() is None and record()["version"] == ""


@pytest.mark.commit
@linux_only
def test_an_install_that_stops_after_the_swap_is_marked_unfinished_and_update_finishes_it(home, tmp_path, monkeypatch,
                                                                                          capsys):
    install(tmp_path, "0.9.0")
    src = fake_release(str(tmp_path / "unpacked-0.9.1"), "0.9.1")
    real = I.Installer.write_uninstall_script

    def full_disk(self):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(I.Installer, "write_uninstall_script", full_disk)
    assert I.main(["install", "--from", src]) == 1
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert "The installation stopped while writing the uninstall script: No space left on device." in err
    assert "run the installer again" in err
    monkeypatch.setattr(I.Installer, "write_uninstall_script", real)
    assert program() == "0.9.1"                                               # the swap had happened
    assert record()["version"] == "0.9.1" and record()["finished"] is False
    assert I.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "Pixel Deck 0.9.1 is installed" in out and "did not finish" in out
    rel = served_release(str(tmp_path / "web"), "0.9.1")                      # the same release again
    u = quiet()
    assert u.update(src=rel) and "did not finish. Installing Pixel Deck 0.9.1 again" in u.said[0]
    assert record()["version"] == "0.9.1" and record()["finished"] is True
    again = quiet()
    assert not again.update(src=rel) and "up to date" in again.said[0]


@pytest.mark.commit
@linux_only
def test_update_compares_with_the_program_that_is_installed_not_with_the_record(home, tmp_path):
    """A record can name a newer version than the program in app/: an
    older installer left the record in that state after a failed swap.
    Such a record does not stop the update."""
    install(tmp_path, "0.9.0")
    L = I.Layout(windows=False)
    I.write_record(L, dict(record(), version="0.9.1"))
    rel = served_release(str(tmp_path / "web"), "0.9.1")
    u = quiet()
    assert u.update(src=rel) and "you have 0.9.0" in u.said[0]
    assert program() == "0.9.1"


class Ran:
    def __init__(self, code, out=""):
        self.returncode, self.stdout, self.stderr = code, out, ""


@pytest.mark.commit
def test_a_failed_update_says_which_version_is_installed_now(home, tmp_path):
    install(tmp_path, "0.9.0")
    L = I.Layout(windows=False)
    rel = served_release(str(tmp_path / "web"), "0.9.1")
    with pytest.raises(I.Failed) as before_swap:
        quiet(run=lambda *a, **k: Ran(1, "The program's folder is in use.")).update(src=rel)
    assert str(before_swap.value) == "The new version could not be installed. Version 0.9.0 is still installed."

    def stops_after_the_swap(*_a, **_k):
        with open(os.path.join(L.app, "pixeldeck", "__init__.py"), "w") as fp:
            fp.write('__version__ = "0.9.1"\n')
        return Ran(1)
    with pytest.raises(I.Failed) as after_swap:
        quiet(run=stops_after_the_swap).update(src=rel)
    assert str(after_swap.value) == ("Version 0.9.1 is installed, but its installation did not finish. "
                                     "Run `pixeldeck --update` again to finish the installation.")

    def removes_the_program(*_a, **_k):
        shutil.rmtree(L.app)
        return Ran(1)
    with pytest.raises(I.Failed, match="no version is installed now"):
        quiet(run=removes_the_program).update(src=rel, force=True)


# -- files the installer does not own -----------------------------------------------------------
def write(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fp:
        fp.write(text)
    if mode is not None:
        os.chmod(path, mode)


@pytest.mark.commit
@linux_only
def test_a_launcher_of_another_program_is_kept_by_the_install_and_by_every_uninstall(home, tmp_path):
    L = I.Layout(windows=False)
    write(L.launcher, "#!/bin/sh\necho another program\n", 0o755)
    for remove in ("python", "script"):
        inst = install(tmp_path)
        assert open(L.launcher).read() == "#!/bin/sh\necho another program\n"
        assert L.launcher not in record()["files"] and L.desktop in record()["files"]
        said = "\n".join(inst.said)
        assert "because they were changed after it wrote them:\n  " + L.launcher in said
        assert "move or delete the kept file and run the installer again" in said
        assert "typing `pixeldeck` does not start this installation" in said
        # The menu entry starts the program itself, not the other program's launcher.
        entry = open(L.desktop).read()
        assert f'Exec="{sys.executable}" "{L.launch_script()}" %f' in entry and L.launcher not in entry
        out = subprocess.run([sys.executable, L.launch_script(), "a.pdeck"], capture_output=True, text=True).stdout
        assert out.strip() == "fake 0.9.0 a.pdeck"
        if remove == "python":
            assert quiet().uninstall(yes=True)
        else:
            r = subprocess.run(["sh", os.path.join(L.root, "uninstall.sh")], input="y\n", capture_output=True,
                               text=True)
            assert r.returncode == 0, r.stdout + r.stderr
        assert open(L.launcher).read() == "#!/bin/sh\necho another program\n"
        assert not os.path.exists(L.root) and not os.path.exists(L.desktop)


@pytest.mark.commit
def test_a_file_that_was_changed_after_the_installer_wrote_it_is_kept_by_the_next_install(home, tmp_path):
    inst = install(tmp_path)
    L = inst.layout
    digest = record()["files"][L.desktop]
    with open(L.desktop, "a") as fp:
        fp.write("NoDisplay=true\n")                     # the user's own change to the menu entry
    changed = open(L.desktop).read()
    again = install(tmp_path, "0.9.1")
    assert open(L.desktop).read() == changed and L.desktop in again.kept
    assert record()["files"][L.desktop] == digest        # the record still lists the file, so an uninstall keeps the file and names it
    assert any(L.desktop in line for line in again.said)
    u = quiet()
    u.uninstall(yes=True)
    assert open(L.desktop).read() == changed and any("pixeldeck.desktop (changed" in line for line in u.said)


def test_a_marked_file_that_no_record_lists_is_replaced(home, tmp_path):
    L = I.Layout(windows=False)
    write(L.desktop, f"[Desktop Entry]\n# {I.MARK}: an older entry\nExec=old\n")        # the file carries the mark, and no record lists it
    inst = install(tmp_path)
    assert "Exec=old" not in open(L.desktop).read() and not inst.kept
    assert L.desktop in record()["files"]


@pytest.mark.commit
def test_an_icon_is_never_written_through_a_link_or_over_another_programs_icon(home, tmp_path):
    L = I.Layout(windows=False)
    src = fake_release(str(tmp_path / "unpacked-0.9.0"))
    icons = os.path.join(src, "pixeldeck", "data", "icons")
    os.makedirs(icons)
    for n in (16, 32, 48):
        with open(os.path.join(icons, f"pixeldeck-{n}.png"), "wb") as fp:
            fp.write(b"\x89PNG our icon %d" % n)
    target = tmp_path / "precious.png"
    target.write_bytes(b"precious")
    os.makedirs(os.path.dirname(L.icons[16]))
    os.symlink(target, L.icons[16])                                           # a link at an icon's location
    write(L.icons[32], "another program's icon")
    inst = quiet()
    inst.install(src)
    assert target.read_bytes() == b"precious" and os.path.islink(L.icons[16])
    assert open(L.icons[32]).read() == "another program's icon"
    assert open(L.icons[48], "rb").read() == b"\x89PNG our icon 48"
    assert set(inst.kept) == {L.icons[16], L.icons[32]} and set(record()["files"]) >= {L.icons[48], L.launcher}
    assert L.icons[16] not in record()["files"] and L.icons[32] not in record()["files"]
    quiet().uninstall(yes=True)
    assert target.read_bytes() == b"precious" and os.path.islink(L.icons[16])
    assert open(L.icons[32]).read() == "another program's icon" and not os.path.exists(L.icons[48])


@pytest.mark.commit
@linux_only
def test_a_folder_that_cannot_be_written_stops_only_its_own_file_not_the_install(home, tmp_path):
    if os.geteuid() == 0:
        pytest.skip("the administrator writes anywhere")
    L = I.Layout(windows=False)
    apps = os.path.dirname(L.desktop)
    os.makedirs(apps)
    os.chmod(apps, 0o555)
    try:
        inst = install(tmp_path)
    finally:
        os.chmod(apps, 0o755)
    assert not os.path.exists(L.desktop) and os.listdir(apps) == []           # no partly written file is left behind
    assert os.path.isfile(L.launcher) and os.path.isfile(os.path.join(L.root, "uninstall.sh"))
    assert record()["finished"] is True and L.desktop not in record()["files"]
    said = "\n".join(inst.said)
    assert "Pixel Deck 0.9.0 is installed." in said and "The installer could not write these files." in said
    assert any(line.strip().startswith(L.desktop + " (") for line in inst.said)
    again = install(tmp_path)                            # after the cause is corrected, the next install adds the file
    assert os.path.isfile(L.desktop) and not again.unwritten


@pytest.mark.commit
@linux_only
def test_uninstall_sh_removes_only_files_that_are_still_what_the_install_wrote(home, tmp_path):
    inst = install(tmp_path)
    L = inst.layout
    with open(L.desktop, "a") as fp:
        fp.write("NoDisplay=true\n")
    r = subprocess.run(["sh", os.path.join(L.root, "uninstall.sh")], input="y\n", capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"Kept {L.desktop} (changed since it was installed)" in r.stdout
    assert "Pixel Deck is removed, except for the files listed above." in r.stdout
    assert os.path.isfile(L.desktop) and not os.path.exists(L.launcher) and not os.path.exists(L.root)


@pytest.mark.commit
@linux_only
def test_uninstall_sh_keeps_every_file_when_the_system_cannot_compute_a_checksum(home, tmp_path):
    inst = install(tmp_path)
    L = inst.layout
    tools = tmp_path / "few-tools"                        # a PATH with no sha256sum, shasum or openssl
    tools.mkdir()
    for tool in ("sh", "rm", "rmdir", "cut", "sed", "ls", "printf", "cat"):
        found = shutil.which(tool)
        if found:
            os.symlink(found, tools / tool)
    r = subprocess.run([shutil.which("sh"), os.path.join(L.root, "uninstall.sh")], input="y\n", capture_output=True,
                       text=True, env={"PATH": str(tools), "HOME": home})
    assert r.returncode == 0, r.stdout + r.stderr
    assert os.path.isfile(L.launcher) and os.path.isfile(L.desktop)           # both files are kept, because no checksum showed that they were unchanged
    assert f"Kept {L.launcher}" in r.stdout and not os.path.exists(L.app)


def test_uninstall_keeps_a_file_changed_since_the_install_and_says_so(home, tmp_path):
    inst = install(tmp_path)
    with open(inst.layout.desktop, "a") as fp:
        fp.write("NoDisplay=true\n")
    u = quiet()
    u.uninstall(yes=True)
    assert os.path.isfile(inst.layout.desktop)
    assert any("pixeldeck.desktop (changed" in s for s in u.said)
    assert not os.path.exists(inst.layout.launcher) and not os.path.exists(inst.layout.app)


def test_uninstall_keeps_what_someone_else_put_in_the_programs_folder(home, tmp_path):
    inst = install(tmp_path)
    mine = os.path.join(inst.layout.root, "my-notes.txt")
    with open(mine, "w") as fp:
        fp.write("mine")
    u = quiet()
    u.uninstall(yes=True)
    assert os.path.isfile(mine) and not os.path.exists(inst.layout.app)
    assert sorted(os.listdir(inst.layout.root)) == ["my-notes.txt"]
    assert any("did not put there" in s for s in u.said)


def test_uninstall_removes_a_link_inside_the_program_but_never_what_it_points_to(home, tmp_path):
    inst = install(tmp_path)
    victim = tmp_path / "precious"
    victim.mkdir()
    (victim / "work.pdeck").write_text("years of work")
    os.symlink(str(victim), os.path.join(inst.layout.app, "decks", "link"))
    os.symlink(str(victim), os.path.join(inst.layout.root, "lib"))       # a whole folder by name, a link
    quiet().uninstall(yes=True)
    assert (victim / "work.pdeck").read_text() == "years of work"
    assert not os.path.lexists(inst.layout.root)


def test_a_record_naming_other_places_removes_nothing_there(home, tmp_path):
    inst = install(tmp_path)
    victim = tmp_path / "victim.txt"
    victim.write_text("keep me")
    rec = json.load(open(inst.layout.record))
    rec["files"][str(victim)] = hashlib.sha256(b"keep me").hexdigest()     # even with the right checksum
    rec["files"][os.path.join(home, ".local", "bin", "other-tool")] = hashlib.sha256(b"mine").hexdigest()
    rec["made"].append(str(tmp_path))
    json.dump(rec, open(inst.layout.record, "w"))
    quiet().uninstall(yes=True)
    assert victim.read_text() == "keep me"
    assert open(os.path.join(home, ".local", "bin", "other-tool")).read() == "mine"


def test_a_record_for_another_folder_is_refused_whole(home, tmp_path):
    inst = install(tmp_path)
    rec = json.load(open(inst.layout.record))
    rec["root"] = str(tmp_path)
    json.dump(rec, open(inst.layout.record, "w"))
    with pytest.raises(I.Failed, match="nothing is removed"):
        quiet().uninstall(yes=True)
    assert os.path.isdir(inst.layout.app) and os.path.isfile(inst.layout.launcher)


def test_uninstall_runs_again_after_things_were_removed_by_hand_or_it_stopped_half_way(home, tmp_path):
    before = tree(home)
    inst = install(tmp_path)
    os.remove(inst.layout.launcher)
    shutil.rmtree(inst.layout.app)
    assert quiet().uninstall(yes=True)
    assert tree(home) == before
    u = quiet()
    assert not u.uninstall(yes=True)
    assert "not installed" in u.said[0]


def test_without_a_readable_record_nothing_is_removed(home, tmp_path):
    inst = install(tmp_path)
    with open(inst.layout.record, "w") as fp:
        fp.write("{broken")
    with pytest.raises(I.Failed, match="nothing is removed"):
        quiet().uninstall(yes=True)
    assert os.path.isdir(inst.layout.app)


def test_uninstall_asks_first_and_keeps_preferences_unless_told(home, tmp_path):
    inst = install(tmp_path)
    prefs = inst.layout.config
    os.makedirs(prefs)
    u = quiet(answers=[False])
    assert not u.uninstall()
    assert os.path.isdir(inst.layout.app)
    quiet(answers=[True, False]).uninstall()
    assert not os.path.exists(inst.layout.app) and os.path.isdir(prefs)
    install(tmp_path)
    quiet().uninstall(yes=True, remove_preferences=True)
    assert not os.path.exists(prefs)


@linux_only
def test_the_launcher_says_so_when_its_python_is_gone(home, tmp_path):
    link = tmp_path / "venv-python"
    os.symlink(sys.executable, link)
    inst = install(tmp_path, python=str(link))
    assert subprocess.run([inst.layout.launcher], capture_output=True, text=True).stdout.strip() == "fake 0.9.0"
    os.remove(link)                                     # the environment it came from, deleted
    r = subprocess.run([inst.layout.launcher], capture_output=True, text=True)
    assert r.returncode == 1
    assert r.stderr.strip() == f"Pixel Deck cannot find its Python ({link}). Run the installer again."


@linux_only
def test_the_menu_entry_quotes_a_home_folder_with_any_characters(tmp_path, monkeypatch):
    h = tmp_path / 'we%ird "$`\\ home'
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    for v in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "PIXELDECK_SOURCE"):
        monkeypatch.delenv(v, raising=False)
    inst = install(tmp_path)
    L = inst.layout
    entry = open(L.desktop).read()
    escaped = L.launcher.replace("%", "%%").replace("\\", "\\\\\\\\").replace('"', '\\\\"') \
        .replace("$", "\\\\$").replace("`", "\\\\`")
    assert f'Exec="{escaped}" %f\n' in entry
    assert "Categories=Office;Presentation;\n" in entry               # one main category
    assert I.desktop_arg('/a b/%"$`\\') == '"/a b/%%\\\\"\\\\$\\\\`\\\\\\\\"'
    out = subprocess.run([L.launcher, "x"], capture_output=True, text=True).stdout     # and the launcher runs
    assert out.strip() == "fake 0.9.0 x"


def test_an_app_folder_with_no_install_record_is_not_replaced_unless_forced(home, tmp_path):
    L = I.Layout(windows=False)
    os.makedirs(os.path.join(L.app, "something"))
    src = fake_release(str(tmp_path / "rel"))
    with pytest.raises(I.Failed, match="--force"):
        quiet().install(src)
    assert os.path.isdir(os.path.join(L.app, "something")) and not os.path.exists(L.record)
    quiet().install(src, force=True)
    assert not os.path.exists(os.path.join(L.app, "something")) and os.path.isfile(L.record)


def test_pillow_in_lib_is_brought_up_to_date_by_every_install(home, tmp_path):
    ran = []

    def run(cmd, **kw):
        ran.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")
    install(tmp_path, run=run)
    assert not any("pip" in c for c in ran)                           # not asked for, not there
    os.makedirs(I.Layout(windows=False).lib)
    ran.clear()
    install(tmp_path, "0.9.1", run=run)                               # an update, which never asks for it
    pip = [c for c in ran if "pip" in c]
    assert len(pip) == 1 and "--upgrade" in pip[0] and "--target" in pip[0]


def test_only_https_addresses_unless_named_in_pixeldeck_source(monkeypatch):
    monkeypatch.delenv("PIXELDECK_SOURCE", raising=False)
    with pytest.raises(I.Failed, match="not an https"):
        I.fetch("VERSION", "http://127.0.0.1:9/release")
    monkeypatch.setenv("PIXELDECK_SOURCE", "http://127.0.0.1:9/release")
    with pytest.raises(I.Failed, match="Could not fetch"):                # allowed, and tried
        I.fetch("VERSION", "http://127.0.0.1:9/release", timeout=2)


def test_the_installers_preferences_folder_is_the_programs():
    from pixeldeck.platform import base
    for windows in (False, True):
        env = {"HOME": "/h", "USERPROFILE": "/h", "APPDATA": "/h/AppData/Roaming"}
        old = dict(os.environ)
        try:
            os.environ.update(env)
            os.environ.pop("XDG_CONFIG_HOME", None)
            if not windows:
                assert I.Layout(windows=False, env=env).config == base.config_folder(False)
            else:
                assert I.Layout(windows=True, env=env).config == os.path.join("/h/AppData/Roaming", "pixeldeck")
        finally:
            os.environ.clear()
            os.environ.update(old)


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------
@pytest.mark.commit
@linux_only
def test_update_fetches_a_newer_release_checks_it_and_installs_it_with_its_own_installer(home, tmp_path):
    install(tmp_path, "0.9.0")
    rel = served_release(str(tmp_path / "web"), "0.9.1")
    u = quiet()
    assert u.update(src=rel)
    assert json.load(open(u.layout.record))["version"] == "0.9.1"
    assert subprocess.run([u.layout.launcher], capture_output=True, text=True).stdout.strip() == "fake 0.9.1"
    again = quiet()
    assert not again.update(src=rel) and "up to date" in again.said[0]


@pytest.mark.parametrize("how", ["damaged", "unsafe name", "missing"])
def test_a_bad_download_installs_nothing_and_leaves_the_old_version(home, tmp_path, how):
    install(tmp_path, "0.9.0")
    rel = served_release(str(tmp_path / "web"), "0.9.1", damage=how == "damaged",
                         extra="../../escape.txt" if how == "unsafe name" else None)
    if how == "missing":
        os.remove(os.path.join(rel, "pixeldeck.zip"))
    with pytest.raises(I.Failed, match="damaged|unsafe|Could not read"):
        quiet().update(src=rel)
    L = I.Layout(windows=False)
    assert I.version_of(os.path.join(L.app, "pixeldeck")) == "0.9.0"
    assert not os.path.exists(tmp_path / "escape.txt")


def test_a_copy_not_put_there_by_the_installer_says_how_it_is_updated(home):
    with pytest.raises(I.Failed, match="git pull"):
        quiet().update(src="/nowhere")


def test_versions_compare_as_numbers():
    assert I.version_key("0.10.0") > I.version_key("0.9.9") and I.version_key("1.0") == I.version_key("1.0")


# ---------------------------------------------------------------------------
# Windows, with the registry and the shortcut stood in for
# ---------------------------------------------------------------------------
class FakeWindows:
    expand_sz, sz = 2, 1

    def __init__(self, path=("C:\\Windows", 2)):
        self.keys = {"Environment": {"Path": path}} if path else {}
        self.shortcuts = []

    def get(self, key, name):
        return self.keys.get(key, {}).get(name)

    def set(self, key, name, value, kind=None):
        self.keys.setdefault(key, {})[name] = (value, kind if kind is not None else self.sz)

    def delete_value(self, key, name):
        self.keys.get(key, {}).pop(name, None)

    def exists(self, key):
        return key in self.keys

    def is_empty(self, key):
        return not self.keys.get(key) and not any(k.startswith(key + "\\") for k in self.keys)

    def delete_tree(self, key):
        for k in [k for k in self.keys if k == key or k.startswith(key + "\\")]:
            del self.keys[k]

    def shortcut(self, lnk, target, args, icon, folder):
        os.makedirs(os.path.dirname(lnk), exist_ok=True)
        with open(lnk, "w") as fp:
            fp.write(f"{target} {args}")
        self.shortcuts.append((lnk, target, args))

    def changed(self):
        pass


def windows_layout(tmp_path):
    h = str(tmp_path / "User")
    return I.Layout(windows=True, home=h, env={"USERPROFILE": h, "LOCALAPPDATA": h + "/AppData/Local",
                                               "APPDATA": h + "/AppData/Roaming"})


def test_on_windows_an_install_registers_the_file_type_the_apps_entry_and_the_path(tmp_path):
    w, L = FakeWindows(), windows_layout(tmp_path)
    src = fake_release(str(tmp_path / "rel"))
    inst = quiet(layout=L, win=w, python="C:/Py/python.exe")
    inst.install(src)
    assert L.root.endswith(os.path.join("Programs", "PixelDeck"))
    assert w.get("Software\\Classes\\.pdeck", "")[0] == "PixelDeck.Deck"
    prog = "Software\\Classes\\PixelDeck.Deck"                  # Open with names Pixel Deck, not Python
    assert w.get(prog + "\\shell\\open", "FriendlyAppName")[0] == "Pixel Deck"
    assert w.get(prog + "\\Application", "ApplicationName")[0] == "Pixel Deck"
    assert w.get(prog + "\\Application", "ApplicationIcon") == w.get(prog + "\\DefaultIcon", "")
    assert "--uninstall" in w.get(I.UNINSTALL_KEY, "UninstallString")[0]
    assert w.get(I.UNINSTALL_KEY, "DisplayVersion")[0] == "0.9.0"
    assert w.get("Environment", "Path") == ("C:\\Windows;" + L.bin_dir, 2)        # its type kept
    assert os.path.isfile(L.launcher) and os.path.isfile(L.shortcut)
    assert open(L.launcher, newline="").read().count("\r\n") == 7
    inst2 = quiet(layout=L, win=w, python="C:/Py/python.exe")
    inst2.install(src)
    assert w.get("Environment", "Path")[0].count(L.bin_dir) == 1               # a repair adds no second


def test_on_windows_an_uninstall_takes_back_only_what_it_set(tmp_path):
    w, L = FakeWindows(), windows_layout(tmp_path)
    w.set("Software\\Classes\\.txt", "", "txtfile")
    quiet(layout=L, win=w).install(fake_release(str(tmp_path / "rel")))
    w.set("Environment", "Path", w.get("Environment", "Path")[0] + ";C:\\Later", 2)    # added since
    w.set("Software\\Classes\\.pdeck\\OpenWithProgids", "Other.App", "")              # by Explorer
    quiet(layout=L, win=w).uninstall(yes=True)
    assert w.get("Environment", "Path") == ("C:\\Windows;C:\\Later", 2)
    assert not w.exists(I.UNINSTALL_KEY) and not w.exists("Software\\Classes\\PixelDeck.Deck")
    assert w.get("Software\\Classes\\.pdeck", "") is None                          # its value gone...
    assert w.exists("Software\\Classes\\.pdeck\\OpenWithProgids")                   # ...what others put, kept
    assert w.get("Software\\Classes\\.txt", "")[0] == "txtfile"
    assert not os.path.exists(L.root) and not os.path.exists(L.shortcut)


def test_on_windows_a_file_type_taken_over_since_is_left_to_its_new_owner(tmp_path):
    w, L = FakeWindows(path=None), windows_layout(tmp_path)
    quiet(layout=L, win=w).install(fake_release(str(tmp_path / "rel")))
    assert w.get("Environment", "Path") == (L.bin_dir, 2)                         # made when there was none
    w.set("Software\\Classes\\.pdeck", "", "Other.Deck")
    u = quiet(layout=L, win=w)
    u.uninstall(yes=True)
    assert w.get("Software\\Classes\\.pdeck", "")[0] == "Other.Deck"
    assert any(".pdeck" in s and "changed" in s for s in u.said)
    assert w.get("Environment", "Path") == ("", 2)


def test_on_windows_a_shortcut_that_cannot_be_made_does_not_stop_the_install(tmp_path):
    class NoShortcut(FakeWindows):
        def shortcut(self, *a):
            raise subprocess.CalledProcessError(1, "powershell")
    w, L = NoShortcut(), windows_layout(tmp_path)
    inst = quiet(layout=L, win=w, python="C:/Py/python.exe")
    inst.install(fake_release(str(tmp_path / "rel")))
    assert not os.path.exists(L.shortcut) and L.shortcut not in inst.rec["files"]
    assert os.path.isfile(os.path.join(L.root, "uninstall.cmd")) and inst.rec["finished"] is True
    assert any(line.strip().startswith(L.shortcut) for line in inst.said)
    assert "Pixel Deck 0.9.0 is installed." in inst.said[0]


def test_on_windows_an_existing_shortcut_that_the_installer_did_not_write_is_kept(tmp_path):
    w, L = FakeWindows(), windows_layout(tmp_path)
    os.makedirs(os.path.dirname(L.shortcut))
    with open(L.shortcut, "w") as fp:
        fp.write("another program's shortcut")
    inst = quiet(layout=L, win=w, python="C:/Py/python.exe")
    inst.install(fake_release(str(tmp_path / "rel")))
    assert open(L.shortcut).read() == "another program's shortcut" and inst.kept == [L.shortcut]
    assert not w.shortcuts and L.shortcut not in inst.rec["files"]
    uninstall = open(os.path.join(L.root, "uninstall.cmd")).read()
    assert "Pixel Deck.lnk" not in uninstall             # the script does not name a file that the install did not write
    quiet(layout=L, win=w).uninstall(yes=True)
    assert open(L.shortcut).read() == "another program's shortcut"


def test_on_windows_the_uninstall_script_removes_the_shortcut_only_if_its_checksum_matches_the_record(tmp_path):
    w, L = FakeWindows(), windows_layout(tmp_path)
    inst = quiet(layout=L, win=w, python="C:/Py/python.exe")
    inst.install(fake_release(str(tmp_path / "rel")))
    lines = open(os.path.join(L.root, "uninstall.cmd"), newline="").read().split("\r\n")
    at = lines.index('set "PD_SUM=' + inst.rec["files"][L.shortcut] + '"')
    assert lines[at - 1].startswith('set "PD_FILE=') and lines[at - 1].endswith('Pixel Deck.lnk"')
    check = lines[at + 1]
    assert "Get-FileHash -LiteralPath $f -Algorithm SHA256" in check and "$h -eq $env:PD_SUM" in check
    assert "Remove-Item -LiteralPath $f -Force" in check and "Kept" in check
    assert not any(line.startswith("if exist") and "del /f /q" in line and ".lnk" in line for line in lines)


def test_on_windows_a_locked_program_folder_is_tried_again_before_the_swap_fails(tmp_path, monkeypatch):
    w, L = FakeWindows(), windows_layout(tmp_path)
    src = fake_release(str(tmp_path / "rel"))
    quiet(layout=L, win=w).install(src)
    real, tries, waits = os.rename, [], []

    def locked_twice(a, b):
        if a == L.app:
            tries.append(a)
            if len(tries) < 3:
                raise PermissionError(13, "in use")
        return real(a, b)
    monkeypatch.setattr(I.os, "rename", locked_twice)
    monkeypatch.setattr(I.time, "sleep", waits.append)
    quiet(layout=L, win=w).install(src)
    assert len(tries) == 3 and waits == [0.2, 0.2]


def test_on_windows_the_batch_files_are_plain_ascii_whatever_the_user_is_called(tmp_path):
    """cmd.exe reads a batch file in the console's code page, never as UTF-8:
    the paths go in through variables, and a literal % is doubled."""
    w, L = FakeWindows(), windows_layout(tmp_path / "José & Co (100%)")
    py = L.env["LOCALAPPDATA"] + "/Programs/Python/Python314/python.exe"
    quiet(layout=L, win=w, python=py).install(fake_release(str(tmp_path / "rel")))
    launcher = open(L.launcher, "rb").read()
    uninstall = open(os.path.join(L.root, "uninstall.cmd"), "rb").read()
    for text in (launcher, uninstall):
        text.decode("ascii")                                         # raises if not plain ASCII
        assert b"Jos" not in text and b"chcp" not in text
    launcher, uninstall = launcher.decode(), uninstall.decode()
    assert '"%LOCALAPPDATA%/Programs/Python/Python314/python.exe" "%~dp0..\\app\\launch.py" %*' in launcher
    assert "cannot find its Python" in launcher
    assert 'set "PD_ROOT=%~dp0"' in uninstall and 'rmdir /s /q "%PD_ROOT%\\app"' in uninstall
    j = os.path.join                                                 # as the installer joins them, here
    assert 'set "PD_FILE=' + j("%APPDATA%", "Microsoft", "Windows", "Start Menu", "Programs", "Pixel Deck.lnk") + '"' \
        in uninstall
    assert 'set "PD_BIN=' + j("%PD_ROOT%", "bin") + '"' in uninstall and "DoNotExpandEnvironmentNames" in uninstall
    assert "SetEnvironmentVariable('PIXELDECK_UNINSTALL',$null,'User')" in uninstall   # the change announced
    assert '"%SystemRoot%\\System32\\reg.exe" delete' in uninstall
    assert '"%SystemRoot%\\System32\\choice.exe"' in uninstall
    assert "WindowsPowerShell\\v1.0\\powershell.exe" in uninstall
    # Values in the registry are Unicode, and keep the real path.
    assert "José & Co (100%)" in w.get(I.UNINSTALL_KEY, "InstallLocation")[0]


def test_a_batch_path_no_variable_names_has_its_percent_doubled_and_switches_to_utf8():
    env = {"LOCALAPPDATA": "C:\\Users\\Zoë\\AppData\\Local", "USERPROFILE": "C:\\Users\\Zoë"}
    assert I.cmd_path("C:\\Py 100%\\python.exe", env) == "C:\\Py 100%%\\python.exe"
    assert I.cmd_path("C:\\Users\\Zoë\\AppData\\Local\\x%", env) == "%LOCALAPPDATA%\\x%%"
    assert I.cmd_path("c:\\users\\zoë\\bin", env) == "%USERPROFILE%\\bin"             # case as Windows does
    assert I.cmd_path("C:\\Users\\Zoëy\\bin", env) == "C:\\Users\\Zoëy\\bin"           # a whole folder, not a prefix
    assert I.cmd_path("C:\\Root\\app", env, "C:\\Root", "%R%") == "%R%\\app"
    text = I.cmd_text(["@echo off", "\"C:\\Pÿthon\\python.exe\""])
    assert text.splitlines()[1] == '"%SystemRoot%\\System32\\chcp.com" 65001 >nul'
    assert "chcp" not in I.cmd_text(["@echo off", "echo plain"])


class FakeReg:
    HKEY_CURRENT_USER = 0

    def __init__(self, error):
        self.error = error

    def OpenKey(self, *_args):
        raise self.error


def test_a_registry_value_that_cannot_be_read_stops_the_install_and_is_never_taken_for_empty(tmp_path):
    w = I.Windows.__new__(I.Windows)
    w.reg = FakeReg(FileNotFoundError(2, "not there"))
    assert w.get("Environment", "Path") is None
    w.reg = FakeReg(PermissionError(5, "Access is denied"))
    with pytest.raises(I.Failed, match="could not be read"):
        w.get("Environment", "Path")

    class Unreadable(FakeWindows):
        def get(self, key, name):
            if key == "Environment":
                raise I.Failed("HKCU\\Environment Path could not be read")
            return super().get(key, name)
    u, L = Unreadable(path=("C:\\Mine;%USERPROFILE%\\bin", 2)), windows_layout(tmp_path)
    with pytest.raises(I.Failed):
        quiet(layout=L, win=u).install(fake_release(str(tmp_path / "rel")))
    assert u.keys["Environment"]["Path"] == ("C:\\Mine;%USERPROFILE%\\bin", 2)       # never rewritten


def test_a_relocated_run_removes_its_temporary_copy(tmp_path, monkeypatch):
    L = windows_layout(tmp_path)
    inside = os.path.join(L.app, "pixeldeck", "installer.py")
    os.makedirs(os.path.dirname(inside))
    shutil.copyfile(REAL_INSTALLER, inside)
    monkeypatch.setattr(I, "__file__", inside)
    ran = []
    monkeypatch.setattr(I.subprocess, "call", lambda cmd, cwd: ran.append((cmd, cwd)) or 0)
    assert I.relocated(["uninstall"], L) == 0
    cmd, cwd = ran[0]
    assert cmd[-1] == "--relocated" and cmd[2].startswith(cwd)
    assert not os.path.exists(cwd)


def test_the_no_python_uninstall_scripts_name_only_the_records_files(home, tmp_path):
    inst = install(tmp_path)
    text = open(os.path.join(inst.layout.root, "uninstall.sh")).read()
    removed = [line for line in text.splitlines() if line.startswith("rm ")]
    assert all(inst.layout.root in line or any(f in line for f in inst.rec["files"]) for line in removed)
    assert "rm -rf '" + inst.layout.root + "'" not in text


def fake_desktop_tools(tmp_path, monkeypatch):
    """The desktop's three cache tools, standing in: each notes it ran, and
    the menu's writes its cache, as the real one does."""
    tools = tmp_path / "tools"
    tools.mkdir()
    log = tmp_path / "ran.txt"
    log.write_text("")
    for name in ("gtk-update-icon-cache", "update-mime-database", "update-desktop-database"):
        cache = {"update-desktop-database": 'touch "$1/mimeinfo.cache"\n',
                 "update-mime-database": 'touch "$1/mime.cache"; mkdir -p "$1/application"\n'}.get(name, "")
        (tools / name).write_text(f"#!/bin/sh\necho {name} \"$@\" >> '{log}'\n{cache}")
        (tools / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:/usr/bin:/bin")
    return log


@linux_only
def test_uninstall_sh_leaves_the_home_folder_as_it_was_and_rebuilds_the_desktops_caches(home, tmp_path,
                                                                                       monkeypatch):
    log = fake_desktop_tools(tmp_path, monkeypatch)
    before = tree(home)
    inst = install(tmp_path)
    log.write_text("")
    r = subprocess.run(["sh", os.path.join(inst.layout.root, "uninstall.sh")], input="y\n",
                       capture_output=True, text=True)
    assert r.returncode == 0 and "removed" in r.stdout, r.stdout + r.stderr
    assert tree(home) == before
    ran = log.read_text()
    assert "update-mime-database" in ran and "update-desktop-database" in ran
    assert "gtk-update-icon-cache" not in ran                        # no cache there: none made


@pytest.mark.commit
def test_install_sh_prefers_the_systems_python_and_never_one_in_a_virtual_environment(tmp_path):
    """The installed program is started by the Python the script found, so
    one that goes with its environment is passed over, unless named."""
    script = open(os.path.join(REPO, "installers", "install.sh")).read()
    assert script.rstrip().splitlines()[-1] == 'main "$@"'             # nothing runs before the last line
    probe = script.rstrip()[:-len('main "$@"')] + 'find_python && echo "$PY"\n'
    venv = tmp_path / "venv"
    (venv / "bin").mkdir(parents=True)
    os.symlink(sys.executable, venv / "bin" / "python3")
    env = dict(os.environ, VIRTUAL_ENV=str(venv), PATH=f"{venv}/bin:/usr/bin:/bin")
    env.pop("PIXELDECK_PYTHON", None)
    env.pop("CONDA_PREFIX", None)
    r = subprocess.run(["sh", "-c", probe, "install.sh"], env=env, capture_output=True, text=True)
    assert str(venv) not in r.stdout
    env["PIXELDECK_PYTHON"] = str(venv / "bin" / "python3")
    r = subprocess.run(["sh", "-c", probe, "install.sh"], env=env, capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("this Python has no tkinter")
    assert r.stdout.strip() == str(venv / "bin" / "python3")


# ---------------------------------------------------------------------------
# The real thing: make release, install.sh, the program's own --uninstall
# ---------------------------------------------------------------------------
@pytest.mark.commit
@linux_only
def test_install_sh_installs_a_real_release_and_pixeldeck_uninstall_removes_it(home, tmp_path):
    from devtools import release
    out = str(tmp_path / "release")
    release.make(out)
    for name in ("pixeldeck.zip", "VERSION", "SHA256SUMS", "install.sh", "install.ps1", "install.cmd"):
        assert os.path.isfile(os.path.join(out, name))
    names = zipfile.ZipFile(os.path.join(out, "pixeldeck.zip")).namelist()
    assert "pixeldeck/installer.py" in names and "decks/showcase.pdeck" in names and "LICENSE" in names
    assert not any("__pycache__" in n or n.startswith("tests/") for n in names)
    before = tree(home)
    env = dict(os.environ, PIXELDECK_SOURCE=out, PIXELDECK_ANSWER="no", PIXELDECK_PYTHON=sys.executable)
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    r = subprocess.run(["sh", os.path.join(out, "install.sh")], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    L = I.Layout(windows=False)
    from pixeldeck import __version__
    assert subprocess.run([L.launcher, "--version"], capture_output=True, text=True).stdout.strip() == \
        f"Pixel Deck {__version__}"
    r = subprocess.run([L.launcher, "--uninstall"], input="y\n", capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "removed" in r.stdout, r.stdout + r.stderr
    assert tree(home) == before


def test_one_version_everywhere():
    from pixeldeck import __version__
    from pixeldeck.__main__ import main
    assert I.version_of(os.path.join(REPO, "pixeldeck")) == __version__
    with open(os.path.join(REPO, "pyproject.toml")) as fp:
        text = fp.read()
    assert 'dynamic = ["version"]' in text and 'attr = "pixeldeck.__version__"' in text
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--version"]) == 0
    assert buf.getvalue().strip() == f"Pixel Deck {__version__}"


@linux_only
def test_a_stale_icon_cache_is_rebuilt_and_none_is_made_where_there_was_none(home, tmp_path, monkeypatch):
    """Where the icons' folder already has a cache, the desktop looks
    nowhere else: Pixel Deck's icons would not be seen until it is rebuilt."""
    tools = tmp_path / "tools"
    tools.mkdir()
    log = tmp_path / "ran.txt"
    for name in ("gtk-update-icon-cache", "update-mime-database", "update-desktop-database"):
        (tools / name).write_text(f"#!/bin/sh\necho {name} \"$@\" >> '{log}'\n")
        (tools / name).chmod(0o755)
    monkeypatch.setenv("PATH", str(tools))
    install(tmp_path)
    assert "gtk-update-icon-cache" not in log.read_text()            # no cache there: none made
    hicolor = os.path.join(home, ".local", "share", "icons", "hicolor")
    os.makedirs(hicolor, exist_ok=True)
    open(os.path.join(hicolor, "icon-theme.cache"), "wb").close()  # another program's, stale
    log.write_text("")
    install(tmp_path)
    assert f"gtk-update-icon-cache --force --ignore-theme-index --quiet {hicolor}" in log.read_text()
    log.write_text("")
    quiet().uninstall(yes=True)
    assert "gtk-update-icon-cache" in log.read_text()                # rebuilt without them, too
    assert os.path.isfile(os.path.join(hicolor, "icon-theme.cache"))
