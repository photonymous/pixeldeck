"""The menu bar's menus: View with its pan row, Help, the unsaved mark and
its menu, the File menu's heading band, and the full paths that the heading
band and Open recent reveal (specification, section 11)."""

import pytest

from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.editor import menus
from pixeldeck.editor.menus import heading_name
from pixeldeck.pixels.geom import inside
from pixeldeck.pixels.surface import W, Surface
from pixeldeck.ui import theme as T
from pixeldeck.ui.menu import REVEAL_HOLD_MS, REVEAL_STEP_MS, cell_boxes, reveal_offset, reveal_wait
from pixeldeck.ui.widgets import text_w

from devtools import files as F
from devtools.driver import DECKS, HOME, Driver, sample_bytes

pytestmark = pytest.mark.commit


def pan_row(d):
    """(the View menu's first level, the pan row's index), the menu open."""
    level = d.opened().levels[0]
    n = next(k for k, i in enumerate(level.items) if i is not None and i.name == "view.pan")
    return level, n


def zoomed(slide: int = 0, notches: int = 3) -> Driver:
    """The sample deck, zoomed in around the middle of the screen."""
    return Driver().open_sample(slide).wheel(160, 90, -1, notches)


# -- the bar ------------------------------------------------------------------------------
def test_the_bar_has_seven_menus_with_the_moved_entries_and_help_is_one_item_with_its_question_mark():
    assert menus.BAR_NAMES == ["File", "Edit", "View", "Slide", "Tools", "Object", "Help"]
    assert menus.BAR["View"] == ["view.zoom_in", "view.zoom_out", "view.actual", "view.pan", None,
                                 "slide.preview", "slide.present", "slide.present_here", None,
                                 "file.fullscreen", "draw.crosshairs", None, "file.title_menu"]
    assert menus.BAR["Help"] == ["help.explain", "help.search", "help.find", "help.keys", "help.examples", None,
                                 "file.about"]
    for name in ("file.fullscreen", "file.about", "file.title_menu"):
        assert name not in menus.BAR["File"]
    assert not {"slide.preview", "slide.present", "slide.present_here"} & set(menus.BAR["Slide"])
    assert "draw.crosshairs" not in menus.BAR["Tools"]
    x, w = menus.bar_places(Driver().open_sample(0).app.editor)["Help"]
    assert w == 6 * len("Help:?") + 8                       # Help:? is one bar item
    for key, name in (("Alt+v", "View"), ("Alt+h", "Help"), ("Alt+?", "Help")):
        d = Driver().open_sample(0).key(key)
        assert d.top.name == name, key


# -- the unsaved mark ---------------------------------------------------------------------
def test_the_unsaved_mark_shows_only_with_unsaved_changes_and_its_keys_and_a_click_open_its_menu():
    saved = Driver().open_sample(0)
    assert menus.UNSAVED not in menus.bar_places(saved.app.editor)
    saved.key("Alt+8")
    assert saved.top_name == "Editor"                       # nothing to save: Alt+8 does nothing
    for keys in (("Alt+*",), ("Alt+8",)):
        d = Driver().open_sample(0, modified=True).key(*keys)
        chain = d.opened()
        assert chain.name == menus.UNSAVED, keys
        assert [i.name for i in chain.levels[0].items] == ["file.save", "file.save_as"]
        assert chain.levels[0].title == "pitch.pdeck"
        x, y, w, h = chain.levels[0].box()
        assert x + w == W - 1                               # against the right edge, under the mark
    d = Driver().open_sample(0, modified=True)
    x, w = menus.bar_places(d.app.editor)[menus.UNSAVED]
    assert x + w == W
    d.hold("Alt").click(x + w // 2, 4)
    assert d.top.name == menus.UNSAVED
    d.key("Right")                                          # around the end of the bar
    assert d.top.name == "File"
    d.key("Left")
    assert d.top.name == menus.UNSAVED


def test_the_file_menus_heading_band_shows_the_filename_shortened_in_its_middle():
    assert heading_name("pitch.pdeck") == "pitch.pdeck"
    assert heading_name("quarterly-business-review-2026-final.pdeck") == "quarterly-bu…-2026-final.pdeck"
    assert len(heading_name("x" * 80 + ".pdeck")) == 30
    chain = Driver().open_sample(0).key("Alt+f").opened()
    assert chain.levels[0].title == "pitch.pdeck" and not chain.levels[0].grip


# -- the heading band and the full paths --------------------------------------------------
LONG = DECKS + "/quarterly-business-review-2026-final.pdeck"
HOLD, STEP = REVEAL_HOLD_MS, REVEAL_STEP_MS


def file_menu(path=DECKS + "/pitch.pdeck", **kw):
    """(the driver, the File menu's first level), the menu open."""
    d = Driver(**kw).open_sample(0, path=path).key("Alt+f")
    return d, d.opened().levels[0]


def lit_heading(path=LONG, start: int = 1000):
    """(the driver, the File menu, its first level), with the highlight
    on the heading band since `start`."""
    d, level = file_menu(path)
    d.key("Down", "Up").at(start)
    return d, d.opened(), level


def cut(frame: bytes, box) -> list:
    """The pixels of a frame inside an (x, y, w, h) box, row by row."""
    x, y, w, h = box
    return [frame[((y + r) * W + x) * 3:((y + r) * W + x + w) * 3] for r in range(h)]


def outside(frame: bytes, box, area) -> list:
    """The pixels inside `box` and outside `area`, both (x, y, w, h)."""
    x, y, w, h = box
    return [frame[((y + r) * W + x + c) * 3:((y + r) * W + x + c) * 3 + 3]
            for r in range(h) for c in range(w) if not inside(area, x + c, y + r)]


def test_reveal_offset_waits_moves_right_waits_and_moves_back():
    distance = 4
    move = distance * STEP
    assert [reveal_offset(t, distance) for t in (0, HOLD - 1, HOLD, HOLD + STEP - 1, HOLD + STEP)] == [0, 0, 0, 0, 1]
    assert reveal_offset(HOLD + move - 1, distance) == distance - 1
    assert [reveal_offset(t, distance) for t in (HOLD + move, 2 * HOLD + move - 1)] == [distance, distance]
    assert reveal_offset(2 * HOLD + move + STEP, distance) == distance - 1
    assert reveal_offset(2 * HOLD + 2 * move - 1, distance) == 1
    assert reveal_offset(2 * HOLD + 2 * move, distance) == 0                       # and again
    assert [reveal_offset(t, 0) for t in (0, HOLD, 99999)] == [0, 0, 0]
    assert reveal_wait(0, distance) == HOLD and reveal_wait(HOLD + 5, distance) == STEP - 5
    assert reveal_wait(HOLD + move, distance) == HOLD and reveal_wait(0, 0) is None


def test_the_arrow_keys_reach_the_file_menus_heading_band_before_the_first_entry():
    d, level = file_menu()
    last = len(level.items) - 1
    d.key("Down")
    assert level.selected == 0 and not level.heading_lit                # New deck
    d.key("Up")
    assert level.selected is None and level.heading_lit
    d.key("Up")
    assert level.selected == last and not level.heading_lit            # Quit: the arrow keys wrap around
    d.key("Down")
    assert level.heading_lit
    d.key("Down")
    assert level.selected == 0 and not level.heading_lit
    d.key("Up", "End")
    assert level.selected == last and not level.heading_lit            # Home and End skip the heading band
    d.key("Up", "Home")
    assert level.selected == 0
    d.key("Home")
    assert level.selected == 0 and not level.heading_lit
    d.key("Up", "Right")                                               # Right goes along the bar
    assert d.top.name == "Edit"
    d.key("Left")
    assert d.top.name == "File"


def test_the_pointer_highlights_the_heading_band_and_picking_the_heading_band_does_nothing():
    d, level = file_menu()
    band = level.heading_box()
    assert band == (level.x, level.y, level.size()[0], T.TITLE_H + 1)
    row = level.rows[0]
    x, y, w, h = band
    for py in range(y, row[1] + 2):
        for px in (x, x + 1, x + w // 2, x + w - 2, x + w - 1):
            d.move(row[0] + 20, row[1] + 4)
            assert level.selected == 0
            d.move(px, py)
            assert level.heading_lit == inside(band, px, py), (px, py)
    d.move(x + w // 2, y + 3)
    chain = d.opened()
    d.click(x + w // 2, y + 3).key("Enter", "Space")
    assert d.top is chain and not chain.closed and level.heading_lit
    assert d.top_name != "FileDialog" and not d.session.modified
    d.key("?")
    assert d.top.title == "DECK NAME"


def test_the_unsaved_marks_menu_has_the_same_heading_band_and_a_right_click_menus_never_takes_the_highlight():
    d = Driver().open_sample(0, modified=True).key("Alt+*")
    level = d.opened().levels[0]
    assert level.lands_on_heading and level.title_path == "~/decks/pitch.pdeck"
    d.key("Down", "Up")
    assert level.heading_lit
    d.key("Up")
    assert level.selected == 1                                         # Save as

    d = Driver()
    d.open(Deck([Slide()]))
    d.right_click(160, 100)
    level = d.opened().levels[0]
    assert level.title and not level.lands_on_heading
    for _ in range(len(level.items) + 2):
        d.key("Up")
        assert not level.heading_lit
    x, y, w, h = level.heading_box()
    d.move(x + w // 3, y + h // 2)
    assert not level.heading_lit


def test_the_heading_band_of_an_untitled_deck_shows_its_name_and_never_moves():
    d, chain, level = lit_heading(path=None)
    assert level.heading_lit and level.title == "untitled.pdeck" and level.title_path == ""
    assert chain.next_wake(1000) is None
    box = level.box()
    still = cut(d.frame(), box)
    d.at(1000 + HOLD + 500)
    assert cut(d.frame(), box) == still and chain.next_wake(d.now) is None


def test_the_highlighted_heading_band_waits_moves_right_to_the_left_end_of_the_path_waits_and_moves_back():
    d, chain, level = lit_heading()
    full = "~/decks/quarterly-business-review-2026-final.pdeck"
    assert level.title_path == full
    distance = text_w(full) - text_w(level.title)
    move = distance * STEP
    box = level.box()
    x, y, w, _h = box
    shortened = cut(d.frame(), box)
    assert chain.next_wake(1000) == HOLD
    d.at(1000 + HOLD - 1)
    assert cut(d.frame(), box) == shortened and chain.next_wake(d.now) == 1
    d.at(1000 + HOLD)
    started = cut(d.frame(), box)
    assert started != shortened                                        # the full path, at the file name
    assert chain.next_wake(d.now) == STEP

    # At the end of the motion, the left end of the path touches the left edge of the area.
    d.at(1000 + HOLD + move)
    band = (x + 5, y + 1, w - 10, T.TITLE_H)
    want = Surface()
    want.fill_rect(*band, T.SEL)
    want.clip = (band[0], band[1], band[0] + band[2], band[1] + band[3])
    want.text(x + 5, y + 2, full, T.uifont(), T.SEL_TEXT)
    assert cut(d.frame(), band) == cut(want.to_bytes(), band)
    end = cut(d.frame(), box)
    assert chain.next_wake(d.now) == HOLD
    d.at(1000 + 2 * HOLD + move - 1)
    assert cut(d.frame(), box) == end
    d.at(1000 + 2 * HOLD + move + STEP)
    assert cut(d.frame(), box) != end and chain.next_wake(d.now) == STEP          # moving back

    # After the motion back, the full path waits at the file name again. It is not shortened again.
    d.at(1000 + 2 * (HOLD + move) + 500)
    assert cut(d.frame(), box) == started

    # The highlight moved off and back: the wait of one second starts again.
    d.key("Down").at(9000).key("Up").at(9100)
    assert cut(d.frame(), box) == shortened and chain.next_wake(d.now) == HOLD
    # The pointer on an entry moves the highlight off the heading band at once.
    row = level.rows[0]
    d.move(row[0] + 20, row[1] + 4)
    assert chain.next_wake(d.now) is None


def test_a_highlighted_open_recent_entry_reveals_its_path_and_its_key_stays_in_place():
    d, level = file_menu(recent=F.RECENT_PATHS)
    d.key("Down", "Down", "Down", "Right", "Down").at(1000)             # Open recent, entry 2
    chain = d.opened()
    sub = chain.levels[-1]
    item = sub.items[sub.selected]
    assert item.plain == "2 roadmap-2027.pdeck" and item.path == "~/decks/roadmap-2027.pdeck"
    box = sub.box()
    x, y, w, h = sub.rows[sub.selected]
    left = x + 10 + text_w("2 ")
    area = (left, y, x + w - 5 - left, h)
    d.at(1500)
    before = d.frame()
    d.at(1000 + HOLD + 20 * STEP)                                      # 20 screen pixels along
    after = d.frame()
    assert outside(after, box, area) == outside(before, box, area)     # the key and the rest of the menu
    assert cut(after, area) != cut(before, area)
    assert 0 < chain.next_wake(d.now) <= STEP
    d.key("Down")
    assert chain.next_wake(d.now) == 1                                 # the next tick starts the new clock
    d.at(d.now)
    assert chain.next_wake(d.now) == HOLD


# -- the pan row --------------------------------------------------------------------------
def test_the_pan_rows_keys_move_the_view_and_the_highlight_and_the_menu_stays_open():
    # At 1x, the row is gray. Its letter only highlights the row, and Space and Enter do nothing.
    d = Driver().open_sample(0).key("Alt+v")
    level, n = pan_row(d)
    assert level.items[n].disabled
    d.key("n")
    assert level.selected == n and level.cell == 0 and not d.top.closed
    before = (d.app.editor.view.ox, d.app.editor.view.oy)
    d.key("Space", "Enter")
    assert (d.app.editor.view.ox, d.app.editor.view.oy) == before and not d.top.closed

    # Zoomed in, Left and Right move between the arrows and stop at the ends. Space, Enter and
    # Shift with an arrow move the view.
    d = zoomed().key("Alt+v", "n")
    view = d.app.editor.view
    level, n = pan_row(d)
    d.key("Left")
    assert level.cell == 0 and d.top.name == "View"         # stops at the left arrow: no menu before
    d.key("Right", "Right")                                 # the right arrow
    x = view.ox
    d.key("Space")
    assert level.cell == 2 and view.ox > x and not d.top.closed
    x = view.ox
    d.key("Enter")
    assert view.ox > x and not d.top.closed
    y = view.oy
    d.key("Shift+Down")
    assert view.oy > y and level.cell == 3 and not d.top.closed
    d.key("Right")
    assert level.cell == 3 and d.top.name == "View"         # stops at the down arrow
    d.key("Up", "Right")                                    # off the row, Right goes along the bar again
    assert d.top.name == "Slide"

    # At the edge of the slide, that arrow is gray, and its help says why.
    d = zoomed()
    view = d.app.editor.view
    assert view.can_pan(-1, 0)                              # a fresh zoom: the view is not at the left edge
    while view.can_pan(-1, 0):
        d.key("Shift+Left")
    d.key("Alt+v", "n")
    level, n = pan_row(d)
    assert level.items[n].cells[0].disabled and not level.items[n].cells[2].disabled
    d.key("?")
    assert d.top.text.startswith("The view already shows this edge of the slide.")


def test_each_arrow_is_clicked_on_its_own_cell_alone_and_a_click_on_it_moves_the_view():
    """What can be clicked is exactly what is drawn: an arrow's 6x8
    character cell, which its highlight fills. A click on the label Pan:
    does nothing."""
    d = zoomed().key("Alt+v")
    view = d.app.editor.view
    level, n = pan_row(d)
    row = level.rows[n]
    boxes = cell_boxes(row, level.items[n])
    assert [b[2:] for b in boxes] == [(6, 8)] * 4
    for y in range(row[1] - 1, row[1] + row[3] + 1):
        for x in range(row[0], row[0] + row[2]):
            hit = level.cell_at(n, x, y)
            want = next((k for k, (bx, by, bw, bh) in enumerate(boxes)
                         if bx <= x < bx + bw and by <= y < by + bh), None)
            assert hit == want, (x, y)
    bx, by, bw, bh = boxes[3]
    y = view.oy
    d.click(bx + 2, by + 3)
    assert view.oy > y and not d.top.closed and level.cell == 3
    y = view.oy
    d.click(row[0] + 12, by + 3)                            # on Pan:
    assert view.oy == y and not d.top.closed


# -- the Help menu ------------------------------------------------------------------------
def test_the_help_menus_entries_open_the_help_pointer_search_the_shortcuts_and_the_examples():
    d = Driver().open_sample(0).key("Alt+h", "e")
    assert d.top_name == "HelpPointer"
    d = Driver().open_sample(0).key("Alt+h", "s")
    assert d.top_name == "HelpSearch"
    d = Driver().open_sample(0).key("Alt+h", "k")
    assert d.top_name == "HelpBox" and d.top.title == "KEYBOARD SHORTCUTS"
    d = Driver().open_sample(0).key("Alt+h", "b")
    assert d.top_name == "AboutBox"

    # Examples lists each sample deck under its own letter, and the letter opens that sample deck.
    # A missing sample deck is left out, and with no sample decks Examples is gray.
    folder = HOME + "/.local/share/pixeldeck/app/decks/"
    tutorial, showcase = folder + "tutorial.pdeck", folder + "showcase.pdeck"
    d = Driver(files={tutorial: sample_bytes(), showcase: sample_bytes()})
    d.platform.samples = [tutorial, showcase]
    assert [i.text for i in menus.example_items(d.app.editor)] == ["&Tutorial", "&Showcase"]
    d.key("Alt+h", "x", "s")
    assert d.session.path == showcase and not d.session.modified
    del d.platform.files[tutorial]
    assert [i.text for i in menus.example_items(d.app.editor)] == ["&Showcase"]
    level = Driver().key("Alt+h").opened().levels[0]
    assert level.items[menus.BAR["Help"].index("help.examples")].disabled


# -- the gray letters ---------------------------------------------------------------------
def hot_pixels(d, box) -> int:
    """How many pixels in `box` (x, y, w, h) are in the key color."""
    frame = d.app.frame()
    x0, y0, w, h = box
    return sum(frame.get(x, y) == T.HOT for x in range(x0, x0 + w) for y in range(y0, y0 + h))


def file_rows(d) -> tuple:
    """The open File menu's row boxes: (an enabled entry whose letter a
    menu bar menu also uses, an enabled entry whose letter no menu uses)."""
    level = d.opened().levels[0]
    keys = menus.bar_keys(d.session.modified)
    rows = [(item, level.rows[n]) for n, item in enumerate(level.items)
            if item is not None and not item.disabled and not item.cells and item.letter]
    shared = next(box for item, box in rows if item.letter in keys)
    own = next(box for item, box in rows if item.letter not in keys)
    return shared, own


def test_while_a_menu_is_open_the_bars_letters_are_gray_unless_alt_is_held():
    bar = (0, 0, W, T.BAR_H)
    d = Driver().open_sample(0, modified=True).key("Alt")
    assert hot_pixels(d, bar) > 0                       # only the bar: its letters are yellow
    d.key("Down")
    assert d.top.name == "File"
    shared, own = file_rows(d)
    assert hot_pixels(d, bar) == 0                      # a bare letter goes to the menu
    assert hot_pixels(d, shared) > 0 and hot_pixels(d, own) > 0

    d.hold("Alt")
    assert hot_pixels(d, bar) > 0                       # Alt with a letter goes to the bar
    assert hot_pixels(d, shared) == 0                   # so the menu's letter that the bar also uses is gray
    assert hot_pixels(d, own) > 0
    d.key("f").release("Alt")                           # Alt+F with File open changes nothing, and Alt was no tap
    assert d.top.name == "File"
    assert hot_pixels(d, bar) == 0 and hot_pixels(d, shared) > 0

    d.key("Esc")                                        # back to the bar alone
    assert d.top_name == "Editor" and d.app.bar.visible
    assert hot_pixels(d, bar) > 0
