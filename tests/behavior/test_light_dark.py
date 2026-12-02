"""Light and dark modes (specification, sections 2 and 16): the Preferences box,
the preference kept for the next start, a new deck's paper and ink, the
decks that never change with the mode, and the bars beside the picture."""

import io
import json
import zipfile

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.background import ColorBg
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.editor.dialogs.prefs import PreferencesBox
from pixeldeck.platform.base import DiskFiles
from pixeldeck.ui import theme as T

from devtools.driver import DECKS, Driver

pytestmark = pytest.mark.commit

BLACK, WHITE = (0, 0, 0, 255), (255, 255, 255, 255)
RED = (230, 40, 40, 255)
LIGHT = {"mode": "light"}
DARK_BARS, LIGHT_BARS = (64, 64, 64), (192, 192, 192)     # the window beside the picture


def paper(d):
    """The plain color of the current slide."""
    bg = d.session.current.background
    assert isinstance(bg, ColorBg), bg
    return bg.color


def ink(d):
    return d.session.style.ink


def preferences(d) -> Driver:
    """File > Preferences..., by its keys."""
    d.key("Alt+f", "p")
    assert isinstance(d.app.stack.top, PreferencesBox)
    return d


# -- the box -------------------------------------------------------------------------------
def test_the_box_shows_the_choice_on_the_whole_screen_as_it_moves_without_keeping_it():
    d = preferences(Driver())
    d.key("l")
    assert T.mode == "light"
    assert paper(d) == WHITE and ink(d) == BLACK          # the untouched deck followed
    assert d.platform.backdrop == LIGHT_BARS
    assert d.platform.prefs() == {}                        # nothing kept yet
    d.key("Left")
    assert T.mode == "dark" and paper(d) == BLACK
    d.key("Right")
    assert T.mode == "light"
    d.key("d")
    assert T.mode == "dark"


def test_enter_keeps_the_choice_and_esc_puts_back_the_mode_it_opened_with():
    d = preferences(Driver()).key("l", "Enter")
    assert d.app.stack.top is d.app.editor
    assert T.mode == "light" and d.platform.prefs() == LIGHT
    preferences(d).key("d", "Esc")
    assert d.app.stack.top is d.app.editor
    assert T.mode == "light" and paper(d) == WHITE and d.platform.prefs() == LIGHT


def test_a_click_on_a_choice_chooses_it():
    d = preferences(Driver())
    d.app.frame()
    box = d.app.stack.top.radios.boxes[1]
    d.click(box[0] + 4, box[1] + 4)
    assert T.mode == "light"


def test_question_mark_explains_the_box_and_the_help_pointer_finds_it():
    from pixeldeck.editor.help import topic
    d = preferences(Driver())
    d.app.frame()
    box = d.app.stack.top.box
    assert d.app.thing_at(box[0] + 2, box[1] + 2)[0] == "box.heading"          # it moves by its heading
    assert d.app.thing_at(box[0] + 2, box[1] + 14)[0] == "dialog.preferences"
    d.key("?")
    shown = d.app.stack.top
    assert shown.is_help and shown.title == "PREFERENCES"
    assert shown.text == topic("dialog.preferences")["text"]


def test_preferences_is_in_the_file_menu_after_fullscreen():
    from pixeldeck.editor import menus
    names = menus.BAR["File"]
    assert names[names.index("file.fullscreen") + 1] == "file.preferences"


# -- the preference, at the next start ---------------------------------------------------------
def test_the_preference_is_read_at_the_next_start():
    first = preferences(Driver()).key("l", "Enter")
    kept = first.platform.prefs()
    T.use("dark")                                          # as if the program had quit
    d = Driver(prefs=kept)
    assert T.mode == "light"
    assert paper(d) == WHITE and ink(d) == BLACK
    assert d.platform.backdrop == LIGHT_BARS
    assert not d.session.have_deck and not d.session.modified


def test_a_mode_the_program_does_not_know_is_dark():
    for prefs in ({"mode": "purple"}, {"mode": ["light"]}, {"mode": None}, {}):
        d = Driver(prefs=prefs)
        assert T.mode == "dark", prefs
        assert paper(d) == BLACK and ink(d) == WHITE


def test_the_preferences_file_and_a_damaged_one(tmp_path):
    files = DiskFiles(config_dir=str(tmp_path / "pixeldeck"))
    assert files.prefs() == {}                             # missing
    files.set_pref("mode", "light")
    assert json.loads((tmp_path / "pixeldeck" / "prefs.json").read_text()) == LIGHT
    assert files.prefs() == LIGHT
    for damaged in ("{not json", "[1, 2]", "\"light\"", ""):
        (tmp_path / "pixeldeck" / "prefs.json").write_text(damaged)
        assert files.prefs() == {}, damaged
    files.set_pref("mode", "dark")                         # writing mends it
    assert files.prefs() == {"mode": "dark"}


def test_the_folder_the_program_was_started_from(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    files = DiskFiles(config_dir=str(tmp_path / "pixeldeck"))
    monkeypatch.chdir("/")                                 # where it was started, not where it is now
    assert files.start_folder() == str(tmp_path).replace("\\", "/")


def test_the_recent_list_is_kept_beside_the_preferences(tmp_path):
    files = DiskFiles(config_dir=str(tmp_path))
    files.set_pref("mode", "light")
    files.add_recent(str(tmp_path / "a.pdeck"))
    assert files.recent() == [str(tmp_path / "a.pdeck").replace("\\", "/")]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["prefs.json", "recent.json"]


# -- a new deck --------------------------------------------------------------------------------
@pytest.mark.parametrize("mode, sheet, pen", [("dark", BLACK, WHITE), ("light", WHITE, BLACK)])
def test_a_new_deck_has_the_paper_and_ink_of_the_mode(mode, sheet, pen):
    d = Driver(prefs={"mode": mode})
    assert paper(d) == sheet and ink(d) == pen
    d.open_sample(2).key("Ctrl+n")
    assert d.session.path is None and len(d.session.deck.slides) == 1
    assert paper(d) == sheet and ink(d) == pen


def test_a_drawing_color_the_new_slide_would_hide_becomes_the_ink_and_any_other_is_kept():
    d = Driver(prefs=LIGHT).open_sample(2)
    d.session.style = d.session.style.with_(ink=WHITE)
    d.key("Ctrl+n")
    assert ink(d) == BLACK                                 # white on a white slide: black
    d.session.style = d.session.style.with_(ink=RED)
    d.key("Ctrl+n")
    assert ink(d) == RED                                   # chosen: kept


def test_the_first_rectangle_drawn_in_light_mode_is_black_on_white():
    d = Driver(prefs=LIGHT)
    d.key("r").drag((60, 60), (120, 100))
    rect = d.session.deck.slides[0].objects[0]
    assert rect.style.ink == BLACK and paper(d) == WHITE


# -- decks that never change with the mode -----------------------------------------------------
def test_an_opened_deck_never_changes_with_the_mode():
    d = Driver().open_sample(3)
    before = d.session.deck
    preferences(d).key("l", "Enter")
    assert d.session.deck is before and not d.session.modified
    assert d.session.path == DECKS + "/pitch.pdeck"


def test_a_deck_with_work_in_it_never_changes_with_the_mode():
    d = Driver()
    d.key("r").drag((60, 60), (120, 100))
    before = d.session.deck
    preferences(d).key("l", "Enter")
    assert d.session.deck is before and paper(d) == BLACK
    d.key("Ctrl+z")                                        # undone: it is still the deck it was
    assert paper(d) == BLACK and d.session.have_deck
    preferences(d).key("d", "Enter")
    assert paper(d) == BLACK


def test_the_untouched_untitled_deck_follows_the_mode_back_and_forth():
    d = Driver()
    preferences(d).key("l", "Enter")
    assert paper(d) == WHITE and ink(d) == BLACK and not d.session.have_deck
    preferences(d).key("d", "Enter")
    assert paper(d) == BLACK and ink(d) == WHITE and not d.session.have_deck


def test_the_bare_slide_hint_shows_on_either_mode_s_paper():
    d = Driver(prefs=LIGHT)
    assert d.app.editor.slide_is_bare()
    T.use("dark")                                          # a white slide made in Light, in Dark
    assert d.app.editor.slide_is_bare()


def deck_without_backgrounds() -> bytes:
    """A deck file whose slide says nothing about its background."""
    raw = json.loads(zipfile.ZipFile(io.BytesIO(pdeck.dumps(Deck((Slide(),))))).read("deck.json"))
    for s in raw["slides"]:
        s.pop("background", None)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("deck.json", json.dumps(raw))
    return buf.getvalue()


def test_a_file_with_no_background_reads_as_black_in_light_mode():
    path = DECKS + "/plain.pdeck"
    d = Driver(files={path: deck_without_backgrounds()}, prefs=LIGHT)
    d.app.editor.files.open_path(path)
    assert d.session.path == path
    assert paper(d) == BLACK


# -- the bars beside the picture ---------------------------------------------------------------
def test_the_bars_are_gray_with_the_mode_while_editing_and_black_while_presenting():
    d = Driver(prefs=LIGHT).open_sample(0)
    assert d.platform.backdrop == LIGHT_BARS
    d.key("F5")
    assert d.app.mode == "present" and d.platform.backdrop == (0, 0, 0)
    d.key("Esc")
    assert d.app.mode == "editor" and d.platform.backdrop == LIGHT_BARS
    assert Driver().platform.backdrop == DARK_BARS


# -- the bars' own color -----------------------------------------------------------------------
TEAL = (0, 128, 128)


def bars_row(d):
    return d.app.stack.top.bars


def custom(d, hexcode="008080") -> Driver:
    """In the Preferences box: Custom..., and this color typed in its chooser and kept."""
    d.key("c")
    assert type(d.app.stack.top).__name__ == "BarsColorPicker"
    return d.key("#").type(hexcode).key("Enter", "Enter")


def test_a_color_chosen_for_the_bars_shows_at_once_and_is_kept_by_enter():
    d = preferences(Driver())
    assert bars_row(d).index == 0 and d.platform.backdrop == DARK_BARS       # Default: the mode's gray
    d.key("c", "#").type("008080")
    d.key("Enter")                                         # the hex code: the bars follow the chooser
    assert d.platform.backdrop == TEAL and d.platform.prefs() == {}
    d.key("Enter")                                         # the chooser's Enter: back in the box
    assert isinstance(d.app.stack.top, PreferencesBox) and bars_row(d).index == 1
    assert d.platform.backdrop == TEAL and d.platform.prefs() == {}          # nothing kept yet
    d.key("Enter")
    assert d.app.stack.top is d.app.editor
    assert d.platform.prefs() == {"mode": "dark", "bars": list(TEAL)} and d.platform.backdrop == TEAL
    assert not d.session.deck.recent and not d.session.unused_colors         # the program's color, no deck's
    assert not d.session.modified


def test_one_color_for_the_bars_in_every_mode_and_black_while_presenting():
    d = custom(preferences(Driver()))
    d.key("l")                                             # Light: the bars keep their color
    assert T.mode == "light" and d.platform.backdrop == TEAL
    d.key("Enter").open_sample(0).key("F5")
    assert d.app.mode == "present" and d.platform.backdrop == (0, 0, 0)
    d.key("Esc")
    assert d.platform.backdrop == TEAL
    T.use("dark")                                          # as if the program had quit
    again = Driver(prefs=d.platform.prefs())
    assert T.mode == "light" and again.platform.backdrop == TEAL
    preferences(again)
    assert bars_row(again).index == 1                      # it opens on Custom...


def test_default_gives_the_bars_back_to_the_mode_and_esc_puts_back_what_there_was():
    d = custom(preferences(Driver())).key("Enter")
    preferences(d).key("f")                                # Default
    assert bars_row(d).index == 0 and d.platform.backdrop == DARK_BARS
    d.key("l")
    assert d.platform.backdrop == LIGHT_BARS
    d.key("Esc")                                           # nothing of it kept
    assert T.mode == "dark" and d.platform.backdrop == TEAL and d.platform.prefs()["bars"] == list(TEAL)
    preferences(d).key("f", "Enter")
    assert d.platform.backdrop == DARK_BARS and d.platform.prefs() == {"mode": "dark", "bars": None}
    preferences(d).key("c", "#").type("FF0000")
    d.key("Enter", "Esc")                                  # the chooser's Esc: Default again, as it was
    assert isinstance(d.app.stack.top, PreferencesBox) and bars_row(d).index == 0
    assert d.platform.backdrop == DARK_BARS


def test_the_bars_row_by_tab_the_arrows_and_a_click_and_custom_again_changes_the_color():
    d = preferences(Driver())
    box = d.app.stack.top
    d.key("Tab")
    assert box.parts.focus is box.bars and T.mode == "dark"
    d.key("Right")                                         # onto Custom...: its chooser
    assert type(d.app.stack.top).__name__ == "BarsColorPicker"
    d.key("#").type("008080").key("Enter", "Enter")
    assert d.app.stack.top is box and d.platform.backdrop == TEAL
    d.key("Left")
    assert box.bars.index == 0 and d.platform.backdrop == DARK_BARS
    d.key("Tab", "Right")                                  # the mode's row: the arrows are its own again
    assert T.mode == "light" and box.bars.index == 0
    d.app.frame()
    x, y, _w, _h = box.bars.boxes[1]
    d.click(x + 4, y + 4)                                  # a click on Custom...: the chooser, on the color it had
    picker = d.app.stack.top
    assert type(picker).__name__ == "BarsColorPicker" and tuple(picker.color[:3]) == LIGHT_BARS
    d.key("Esc")
    assert box.bars.index == 0
    d.key("c", "Enter")                                    # kept as it is: the gray, now a color of its own
    assert box.bars.index == 1 and box.custom == LIGHT_BARS
    d.key("d")
    assert T.mode == "dark" and d.platform.backdrop == LIGHT_BARS
    d.key("c")                                             # Custom... again: to change it
    assert type(d.app.stack.top).__name__ == "BarsColorPicker"
    d.key("#").type("008080").key("Enter", "Enter", "Enter")
    assert d.platform.prefs() == {"mode": "dark", "bars": list(TEAL)}


def test_the_box_shows_the_bars_color_since_a_window_of_the_pictures_shape_has_none():
    d = custom(preferences(Driver()))
    box = d.app.stack.top
    shot = d.app.frame()
    x, y, w, h = box.box
    seen = {shot.get(px, py)[:3] for px in range(x, x + w) for py in range(y, y + h)}
    assert TEAL in seen


def test_a_bars_color_the_program_cannot_read_is_the_modes_gray():
    for bad in ("teal", [0, 128], [0, 128, 300], [0, 128, 12.5], [True, 0, 0], None, {"r": 1}):
        assert Driver(prefs={"bars": bad}).platform.backdrop == DARK_BARS, bad
    assert Driver(prefs={"mode": "light", "bars": [0, 128, 128]}).platform.backdrop == TEAL
