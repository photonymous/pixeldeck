"""The menu bar's menus: View with its pan row, Help, the unsaved mark and
its menu, and the File menu's heading band (specification, section 11)."""

import pytest

from pixeldeck.editor import menus
from pixeldeck.editor.menus import heading_name
from pixeldeck.pixels.surface import W
from pixeldeck.ui.menu import cell_boxes

from devtools.driver import Driver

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
def test_the_bar_has_seven_menus_and_view_and_help_open_by_their_keys():
    assert menus.BAR_NAMES == ["File", "Edit", "View", "Slide", "Tools", "Object", "Help"]
    for key, name in (("Alt+v", "View"), ("Alt+h", "Help"), ("Alt+?", "Help")):
        d = Driver().open_sample(0).key(key)
        assert d.top.name == name, key


def test_the_bar_shows_help_with_its_question_mark_and_no_help_hint():
    places = menus.bar_places(Driver().open_sample(0).app.editor)
    x, w = places["Help"]
    assert w == 6 * len("Help:?") + 8                       # Help:? is one bar item
    assert "Unsaved" not in places


# -- the unsaved mark ---------------------------------------------------------------------
def test_the_unsaved_mark_shows_only_with_unsaved_changes_and_opens_its_menu():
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


def test_a_click_on_the_unsaved_mark_opens_its_menu_and_left_and_right_reach_it():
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


# -- the pan row --------------------------------------------------------------------------
def test_the_pan_row_is_gray_at_1x_and_its_letter_only_highlights_it():
    d = Driver().open_sample(0).key("Alt+v")
    level, n = pan_row(d)
    assert level.items[n].disabled
    d.key("p")
    assert level.selected == n and level.cell == 0 and not d.top.closed
    before = (d.app.editor.view.ox, d.app.editor.view.oy)
    d.key("Space", "Enter")
    assert (d.app.editor.view.ox, d.app.editor.view.oy) == before and not d.top.closed


def test_left_and_right_move_between_the_arrows_and_stop_at_the_ends():
    d = zoomed().key("Alt+v", "p")
    level, n = pan_row(d)
    d.key("Left")
    assert level.cell == 0 and d.top.name == "View"         # stops at the left arrow: no menu before
    d.key("Right", "Right", "Right", "Right")
    assert level.cell == 3 and d.top.name == "View"         # stops at the down arrow
    d.key("Up", "Right")                                    # off the row, Right goes along the bar again
    assert d.top.name == "Slide"


def test_space_and_enter_move_the_view_and_the_menu_stays_open():
    d = zoomed().key("Alt+v", "p")
    view = d.app.editor.view
    level, n = pan_row(d)
    level.cell = 2                                          # the right arrow
    x = view.ox
    d.key("Space")
    assert view.ox > x and not d.top.closed
    x = view.ox
    d.key("Enter")
    assert view.ox > x and not d.top.closed


def test_shift_with_an_arrow_moves_the_view_and_the_highlight():
    d = zoomed().key("Alt+v", "p")
    view = d.app.editor.view
    level, n = pan_row(d)
    y = view.oy
    d.key("Shift+Down")
    assert view.oy > y and level.cell == 3 and not d.top.closed


def test_an_arrow_is_gray_at_its_edge_and_its_help_says_why():
    d = zoomed()
    view = d.app.editor.view
    assert view.can_pan(-1, 0)                              # a fresh zoom: the view is not at the left edge
    while view.can_pan(-1, 0):
        d.key("Shift+Left")
    d.key("Alt+v", "p")
    level, n = pan_row(d)
    assert level.items[n].cells[0].disabled and not level.items[n].cells[2].disabled
    d.key("?")
    assert d.top.text.startswith("The view already shows this edge of the slide.")


def test_each_arrow_is_clicked_on_its_own_cell_and_nowhere_else():
    """What can be clicked is exactly what is drawn: an arrow's 6x8
    character cell, which its highlight fills."""
    d = zoomed().key("Alt+v")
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


def test_a_click_on_an_arrow_moves_the_view_and_a_click_on_the_label_does_not():
    d = zoomed().key("Alt+v")
    view = d.app.editor.view
    level, n = pan_row(d)
    bx, by, bw, bh = cell_boxes(level.rows[n], level.items[n])[3]
    y = view.oy
    d.click(bx + 2, by + 3)
    assert view.oy > y and not d.top.closed and level.cell == 3
    y = view.oy
    d.click(level.rows[n][0] + 12, by + 3)                  # on Pan:
    assert view.oy == y and not d.top.closed


# -- the Help menu ------------------------------------------------------------------------
def test_the_help_menus_entries_open_the_help_pointer_search_and_the_shortcuts():
    d = Driver().open_sample(0).key("Alt+h", "e")
    assert d.top_name == "HelpPointer"
    d = Driver().open_sample(0).key("Alt+h", "s")
    assert d.top_name == "HelpSearch"
    d = Driver().open_sample(0).key("Alt+h", "k")
    assert d.top_name == "HelpBox" and d.top.title == "KEYBOARD SHORTCUTS"
    d = Driver().open_sample(0).key("Alt+h", "b")
    assert d.top_name == "AboutBox"


def test_the_moved_entries_are_in_view_and_help():
    assert menus.BAR["View"] == ["view.zoom_in", "view.zoom_out", "view.actual", "view.pan", None,
                                 "slide.preview", "file.fullscreen", "draw.crosshairs", None, "file.title_menu"]
    assert menus.BAR["Help"] == ["help.explain", "help.search", "help.keys", None, "file.about"]
    for name in ("file.fullscreen", "file.about", "file.title_menu"):
        assert name not in menus.BAR["File"]
    assert "slide.preview" not in menus.BAR["Slide"] and "draw.crosshairs" not in menus.BAR["Tools"]
