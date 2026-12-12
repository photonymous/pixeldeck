"""Nothing is saved in the folder of the installed program (SPECIFICATION.md,
section 11.6). An update replaces that folder and an uninstall removes it,
and the sample decks are in it. A deck opened from that folder is a
template: Save opens Save as, which starts in the home folder. Save as and
every export refuse a location inside that folder."""

import os

from devtools.driver import HOME, Driver, sample_bytes
from pixeldeck.doc import pdeck
from pixeldeck.editor.dialogs.files import FileDialog
from pixeldeck.editor.dialogs.message import MessageBox
from pixeldeck.editor.files import PROGRAM_FOLDER
from pixeldeck.platform import base
from pixeldeck.platform.base import SAMPLE_DECKS, DiskFiles

PROGRAM = HOME + "/.local/share/pixeldeck"
SAMPLES = PROGRAM + "/app/decks"
TUTORIAL = SAMPLES + "/tutorial.pdeck"


def installed() -> Driver:
    """The installed program with its sample deck open and unchanged."""
    d = Driver(files={TUTORIAL: sample_bytes()}, start=HOME)
    d.platform.program = PROGRAM
    d.app.editor.files.open_path(TUTORIAL)
    assert d.session.path == TUTORIAL and not d.session.modified
    return d


def draw_a_rectangle(d) -> None:
    d.key("r").drag((10, 10), (30, 30))
    assert d.session.modified


def refusal(d, title: str) -> MessageBox:
    top = d.app.stack.top
    assert isinstance(top, MessageBox) and (top.title, top.text) == (title, PROGRAM_FOLDER)
    return top


def test_save_on_a_sample_deck_opens_save_as_in_the_home_folder_and_leaves_the_sample_deck_unchanged():
    d = installed()
    draw_a_rectangle(d)
    d.key("Ctrl+s")
    dialog = d.app.stack.top
    assert isinstance(dialog, FileDialog) and dialog.kind == "save"
    assert dialog.folder == HOME and dialog.name == "tutorial"
    d.key("Enter")
    mine = HOME + "/tutorial.pdeck"
    assert d.session.path == mine and not d.session.modified
    assert d.platform.files[TUTORIAL] == sample_bytes()            # the sample deck is as it was installed
    assert pdeck.loads(d.platform.files[mine]) == d.session.deck
    draw_a_rectangle(d)
    d.key("Ctrl+s")                                                # the deck has a file of its own now
    assert d.app.stack.top is d.app.editor and not d.session.modified
    assert pdeck.loads(d.platform.files[mine]) == d.session.deck


def test_save_as_refuses_the_program_folder_and_stays_open_for_another_folder():
    d = installed()
    draw_a_rectangle(d)
    d.key("Alt+f", "a")
    dialog = d.app.stack.top
    dialog.cd(SAMPLES)
    d.type("2").key("Enter")
    refusal(d, "CANNOT SAVE")
    assert set(d.platform.files) == {TUTORIAL} and d.session.modified
    d.key("Enter")                                                 # OK: the file list is still open
    assert d.app.stack.top is dialog and not dialog.closed
    dialog.cd(HOME)
    d.key("Enter")
    assert d.session.path == HOME + "/tutorial2.pdeck" and not d.session.modified


def test_quitting_a_changed_sample_deck_saves_through_save_as_and_never_overwrites_the_sample_deck():
    d = installed()
    draw_a_rectangle(d)
    d.key("Ctrl+q", "Enter")                                       # UNSAVED CHANGES: Save
    dialog = d.app.stack.top
    assert isinstance(dialog, FileDialog) and dialog.folder == HOME
    assert d.platform.files[TUTORIAL] == sample_bytes() and not d.platform.quit_requested
    d.key("Enter")
    assert d.platform.quit_requested and HOME + "/tutorial.pdeck" in d.platform.files


def test_the_exports_start_in_the_home_folder_and_refuse_the_program_folder():
    for keys, kind in ((("Alt+f", "e", "p"), "export"), (("Alt+f", "e", "d"), "export_pdf"),
                       (("Alt+f", "e", "h"), "export_html")):
        d = installed()
        d.key(*keys)
        dialog = d.app.stack.top
        assert isinstance(dialog, FileDialog) and dialog.kind == kind, (keys, getattr(dialog, "kind", dialog))
        assert dialog.folder == HOME
        dialog.cd(SAMPLES)
        dialog.pick(SAMPLES)
        refusal(d, "CANNOT EXPORT")
        assert set(d.platform.files) == {TUTORIAL}


def test_a_copy_that_was_not_installed_saves_a_deck_where_the_deck_was_opened():
    d = Driver(files={TUTORIAL: sample_bytes()}, start=HOME)       # no program folder: a git checkout
    d.app.editor.files.open_path(TUTORIAL)
    draw_a_rectangle(d)
    d.key("Ctrl+s")
    assert d.app.stack.top is d.app.editor and not d.session.modified
    assert pdeck.loads(d.platform.files[TUTORIAL]) == d.session.deck


def test_on_windows_the_program_folder_is_the_same_folder_however_it_is_capitalized():
    home = "C:/Users/ada"
    d = Driver(files={home + "/AppData/Local/Programs/PixelDeck/app/decks/tutorial.pdeck": sample_bytes()},
               home=home, start=home, drives=["C:"])
    d.platform.program = home + "/AppData/Local/Programs/PixelDeck"
    assert d.platform.in_program_folder("c:/users/ADA/appdata/local/programs/pixeldeck/app/decks/tutorial.pdeck")
    assert d.platform.in_program_folder(d.platform.program)
    assert not d.platform.in_program_folder(home + "/AppData/Local/Programs/PixelDeck2/talk.pdeck")
    assert not d.platform.in_program_folder(home + "/talk.pdeck")


# -- the real disk --------------------------------------------------------------------------------
def laid_out(tmp_path, monkeypatch, record: bool = True) -> str:
    """Lay out this package under `tmp_path` as the installer does: a root
    folder that holds `install.json` and `app/pixeldeck`. The result is the
    root folder's path."""
    root = tmp_path / "share" / "pixeldeck"
    (root / "app" / "pixeldeck").mkdir(parents=True)
    (root / "app" / "decks").mkdir()
    if record:
        (root / "install.json").write_text("{}")
    monkeypatch.setattr(base, "PACKAGE", str(root / "app" / "pixeldeck"))
    return str(root).replace("\\", "/")


def test_the_program_folder_is_the_folder_that_holds_the_install_record_and_app(tmp_path, monkeypatch):
    root = laid_out(tmp_path, monkeypatch)
    for name in reversed(SAMPLE_DECKS):
        (tmp_path / "share" / "pixeldeck" / "app" / "decks" / name).write_bytes(sample_bytes())
    fs = DiskFiles(str(tmp_path / "config"))
    assert fs.program_folder() == os.path.realpath(root).replace("\\", "/")
    assert fs.sample_decks() == [root + "/app/decks/" + n for n in SAMPLE_DECKS]      # in the order of Help > Examples
    assert fs.in_program_folder(root + "/app/decks/tutorial.pdeck")
    assert fs.in_program_folder(root + "/talk.pdeck") and fs.in_program_folder(root)
    assert not fs.in_program_folder(str(tmp_path / "talk.pdeck").replace("\\", "/"))
    assert not fs.in_program_folder(root + "2/talk.pdeck")


def test_a_copy_with_no_install_record_has_no_program_folder_and_a_git_checkout_has_its_sample_decks_in_docs(
        tmp_path, monkeypatch):
    root = laid_out(tmp_path, monkeypatch, record=False)
    fs = DiskFiles(str(tmp_path / "config"))
    assert fs.program_folder() is None and not fs.in_program_folder(root + "/app/decks/tutorial.pdeck")
    assert fs.sample_decks() == []                                    # an empty decks/ and no docs/, as in a pip install
    (tmp_path / "share" / "pixeldeck" / "app" / "docs").mkdir()
    (tmp_path / "share" / "pixeldeck" / "app" / "docs" / SAMPLE_DECKS[0]).write_bytes(sample_bytes())
    assert DiskFiles(str(tmp_path / "config")).sample_decks() == [root + "/app/docs/" + SAMPLE_DECKS[0]]


def test_a_link_into_the_program_folder_counts_as_inside_the_program_folder(tmp_path, monkeypatch):
    root = laid_out(tmp_path, monkeypatch)
    link = tmp_path / "my-decks"
    try:
        os.symlink(root + "/app/decks", link)
    except (OSError, NotImplementedError):
        return                                       # no links on this system (Windows without the right)
    fs = DiskFiles(str(tmp_path / "config"))
    assert fs.in_program_folder(str(link).replace("\\", "/") + "/talk.pdeck")
