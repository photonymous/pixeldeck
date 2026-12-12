"""The file boxes on Windows (specification, section 16): the top of the
tree holds the drives, and a name that differs from a file's only in its
capitals is that file. The headless platform is given drives, which makes
its files a Windows machine's."""

import pytest

from devtools.driver import Driver
from pixeldeck.doc import pdeck
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.editor.dialogs.files import FileDialog
from pixeldeck.editor.dialogs.message import MessageBox
from pixeldeck.editor.menus import recent_items

DECKS = "C:/Users/user/decks"


def deck_bytes(slides: int = 1) -> bytes:
    return pdeck.dumps(Deck([Slide() for _ in range(slides)]))


@pytest.fixture
def d():
    files = {DECKS + "/talk.pdeck": deck_bytes(2), DECKS + "/Notes.pdeck": deck_bytes(),
             "D:/shared/team.pdeck": deck_bytes(3)}
    return Driver(files=files, start=DECKS, home="C:/Users/user", drives=("C:", "D:"))


def names(box) -> list:
    return [name for name, _note in box.entries]


def test_backspace_climbs_to_the_drives_and_no_further(d):
    d.app.open_deck(pdeck.loads(d.platform.files[DECKS + "/talk.pdeck"]), DECKS + "/talk.pdeck", 0)
    d.key("Ctrl+o")
    box = d.app.stack.top
    assert isinstance(box, FileDialog) and box.folder == DECKS and box.display_path() == "~/decks/"
    d.key("Backspace")
    assert box.folder == "C:/Users/user" and box.current() == "decks/"
    d.key("Backspace", "Backspace")
    assert box.folder == "C:" and box.display_path() == "C:/" and names(box) == ["../", "Users/"]
    d.key("Backspace")
    assert box.folder == "/" and names(box) == ["C:/", "D:/"]         # the drives, and nothing above them
    assert box.current() == "C:/"                                     # the one just left is the one chosen
    d.key("Backspace")
    assert box.folder == "/"


def test_another_drive_is_reached_through_the_top_and_a_deck_on_it_opens(d):
    d.key("Ctrl+o", "Backspace", "Backspace", "Backspace", "Backspace")
    box = d.app.stack.top
    assert box.folder == "/"
    d.key("Down", "Enter")
    assert box.folder == "D:" and names(box) == ["../", "shared/"]
    d.key("Down", "Enter")
    assert box.folder == "D:/shared" and "team.pdeck" in names(box)
    d.type("team").key("Enter")
    assert d.session.path == "D:/shared/team.pdeck" and len(d.session.deck.slides) == 3
    assert d.platform.recent()[0] == "D:/shared/team.pdeck"


def test_save_as_asks_before_replacing_a_file_whose_name_differs_only_in_capitals(d):
    d.app.open_deck(pdeck.loads(d.platform.files[DECKS + "/talk.pdeck"]), DECKS + "/talk.pdeck", 0)
    d.key("Alt+f", "a")
    box = d.app.stack.top
    box.name_line.set("notes")                                        # there is a Notes.pdeck
    d.key("Enter")
    asked = d.app.stack.top
    assert isinstance(asked, MessageBox) and "already exists. Replace it?" in asked.text
    d.key("Enter")                                                    # Enter is Cancel
    assert isinstance(d.app.stack.top, FileDialog) and d.session.path == DECKS + "/talk.pdeck"


def test_open_recent_reveals_a_windows_path_with_forward_slashes_and_a_tilde_for_the_home_folder(d):
    for path in ("D:/shared/team.pdeck", DECKS + "/talk.pdeck", "C:\\Users\\user\\decks\\Notes.pdeck"):
        d.platform.add_recent(path)
    items = [i for i in recent_items(d.app.editor) if i is not None and i.path]
    assert [(i.plain, i.path) for i in items] == [("1 Notes.pdeck", "~/decks/Notes.pdeck"),
                                                  ("2 talk.pdeck", "~/decks/talk.pdeck"),
                                                  ("3 team.pdeck", "D:/shared/team.pdeck")]
