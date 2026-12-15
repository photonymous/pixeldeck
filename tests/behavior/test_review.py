"""A usability review, one or more tests per item, named by the item's
number (A1, B3...). Each failed before its change and passes after. The
findings decided against are in the specification, section 18."""

import io
import math
import zipfile
import zlib

import pytest

from pixeldeck.pixels import font as fonts
from pixeldeck.doc import pdeck
from pixeldeck.doc.objects import Rect
from pixeldeck.doc.render import render_slide
from pixeldeck.doc.style import Style
from pixeldeck.edit.clipboard import picture
from pixeldeck.editor import marks, menus
from pixeldeck.pixels import jpeg, png
from pixeldeck.pixels.flood import flood
from pixeldeck.pixels.surface import Image
from pixeldeck.editor.dialogs.files import FileDialog
from pixeldeck.editor.dialogs.message import MessageBox

from devtools import files as F
from devtools.driver import DECKS, Driver, sample_deck
from tests.decks import deck_json


# The Quick tier has little room left under its second; these run before a commit.
pytestmark = pytest.mark.commit


# -- A4. Save as asks before replacing a file ---------------------------------------------------
def test_a4_save_as_asks_before_replacing_another_file_and_cancel_is_what_enter_gives():
    d = F.driver().open_sample(4)
    other = DECKS + "/pitch-1.pdeck"
    before = d.platform.files[other]
    d.key("Alt+f", "a").type("-1").key("Enter")
    box = d.app.stack.top
    assert isinstance(box, MessageBox) and "pitch-1.pdeck already exists. Replace it?" in box.text
    d.key("Enter")                                   # Enter is Cancel: back at the file list
    assert d.platform.files[other] == before and isinstance(d.app.stack.top, FileDialog)
    assert d.session.path == DECKS + "/pitch.pdeck"
    d.key("Enter", "r")                              # asked again; R replaces
    assert pdeck.loads(d.platform.files[other]) == d.session.deck
    assert d.session.path == other and d.top_name == "Editor"


def test_a4_save_as_under_the_decks_own_name_or_a_new_name_does_not_ask():
    d = F.driver().open_sample(4)
    d.key("Alt+f", "a", "Enter")                     # its own file: what Save does
    assert d.top_name == "Editor"
    d.key("Alt+f", "a").type("-new").key("Enter")
    assert d.top_name == "Editor" and d.session.path == DECKS + "/pitch-new.pdeck"
    assert DECKS + "/pitch-new.pdeck" in d.platform.files


# -- A1. Del and Ctrl+X with a marquee ----------------------------------------------------------
def sketch_and_marquee(rect=((20, 20), (29, 29))):
    """A 21x1 stroke from (20, 25) to (40, 25), left selected by the pencil,
    and a marquee over its left end."""
    d = Driver()
    d.key("p").drag((20, 25), (40, 25))
    d.key("q").drag(*rect)
    return d


def test_a1_del_with_a_marquee_clears_its_pixels_in_the_selected_bitmap_and_deletes_nothing():
    d = sketch_and_marquee()
    pic = d.session.selected()[0]
    assert pic.KIND == "BITMAP" and (pic.w, pic.h) == (21, 1)
    d.key("Del")
    after = d.session.selected()[0]                  # still there, still selected
    assert after.id == pic.id and d.top_name == "Editor"
    assert [after.image().pixel(x, 0)[3] for x in (0, 9, 10, 20)] == [0, 0, 255, 255]
    d.key("Ctrl+z")                                  # one undo step
    assert d.session.selected()[0] == pic


def test_a1_ctrl_x_with_a_marquee_copies_the_pixels_and_clears_them():
    d = sketch_and_marquee()
    d.key("Ctrl+x")
    assert len(d.session.slide.objects) == 1         # the sketch was not deleted
    assert d.session.selected()[0].image().pixel(0, 0)[3] == 0
    copy = d.session.clipboard[0]                    # the bitmap's own pixels: the rectangle cut to it
    assert (copy.w, copy.h) == (10, 1) and copy.image().pixel(0, 0) == (255, 255, 255, 255)


def test_a1_with_no_bitmap_selected_there_is_no_marquee_for_del_to_meet():
    d = Driver().open_sample(4)
    deck = d.session.deck
    d.key("q").drag((10, 10), (30, 30)).key("Del")   # nothing selected: Select pixels is not in hand
    assert d.session.tool == "select" and d.app.editor.marquee() is None
    assert d.top_name == "Editor" and d.session.deck == deck


def test_a1_a_stretched_bitmap_is_cleared_in_its_own_pixels_shown_upright():
    d = Driver()
    d.key("p", "+", "+").drag((20, 25), (40, 25)).key("s")   # 3 pixels tall, so its walls can be grabbed
    d.drag((41, 25), (51, 25), ctrl=True)            # its right side, freely: stretched
    stretched = d.session.selected()[0]
    assert not stretched.as_drawn
    d.key("q")
    shown = d.session.slide.find(stretched.id)       # pixel for pixel, round the same middle
    assert (shown.w, shown.h) == (stretched.src_w, stretched.src_h)
    d.drag((shown.x - 2, shown.y - 2), (shown.x + 4, shown.y + 9)).key("Del")
    assert d.top_name == "Editor"                        # no message: cleared
    kept = d.session.deck.slides[0].find(stretched.id)
    assert (kept.w, kept.h) == (stretched.w, stretched.h) and kept.image().pixel(0, 1)[3] == 0
    assert kept.image().pixel(10, 1)[3] == 255


def test_a1_delete_and_cut_are_live_in_the_edit_menu_while_a_marquee_is_up():
    d = Driver().open_sample(4)
    gray = lambda: {i.name for i in menus.bar_menu_items(d.app.editor, "Edit") if i and i.disabled}
    assert {"edit.cut", "edit.delete"} <= gray()
    d.click_on("pen2")
    bx, by, _bw, _bh = d.obj("pen2").box()
    d.key("q").drag((bx, by), (bx + 20, by + 10))
    assert not {"edit.cut", "edit.copy", "edit.delete"} & gray()


# -- A2. Bitmaps are grabbed by their own pixels -----------------------------------------------
def two_scribbles_over_a_rectangle():
    """A rectangle in the middle, and over it one sketch of two scribbles in
    opposite corners: 300x160, nearly all of it see-through."""
    d = Driver()
    d.key("r").drag((100, 60), (160, 100))
    d.key("p").drag((10, 10), (20, 10)).drag((300, 169), (309, 169))
    d.key("s", "Esc")
    rect, sketch = d.session.slide.objects
    assert sketch.box() == (10, 10, 300, 160) and not d.session.selection
    return d, rect, sketch


def test_a2_a_sketch_does_not_swallow_clicks_meant_for_what_shows_through_it():
    d, rect, sketch = two_scribbles_over_a_rectangle()
    d.click(50, 50)                                  # see-through, and nothing under it
    assert not d.session.selection
    d.click(100, 80)                                 # the rectangle's outline, under the sketch
    assert d.session.selection == {rect.id}
    d.key("Esc").right_click(100, 80)                # the right button goes by the same rule
    assert d.session.selection == {rect.id}
    d.key("Esc", "Esc").click(15, 10)                # its own pixels still select it
    assert d.session.selection == {sketch.id}


def test_a2_a_selection_box_can_be_drawn_inside_a_sketch_and_a_selected_one_moves_by_its_box():
    d, rect, sketch = two_scribbles_over_a_rectangle()
    d.drag((90, 50), (170, 110))                     # round the rectangle
    assert d.session.selection == {rect.id} and d.session.slide.find(sketch.id) == sketch
    d.key("Esc").click(15, 10)
    d.drag((200, 50), (205, 52))                     # selected: grabbed anywhere in its box
    assert d.session.slide.find(sketch.id).box() == (15, 12, 300, 160)


# -- A3. A new object of another kind ends the sketch ---------------------------------------------
def test_a3_a_stroke_after_drawing_a_line_starts_a_new_sketch_on_top_of_it():
    d = Driver()
    d.key("p").drag((20, 20), (40, 20))
    first = d.session.selected()[0]
    d.key("l").drag((10, 10), (60, 40))
    line = d.session.slide.objects[-1]
    assert d.session.selection == {line.id}          # the new line, not the sketch
    d.key("p").drag((20, 30), (40, 30))
    kinds = [o.KIND for o in d.session.slide.objects]
    assert kinds == ["BITMAP", "LINE", "BITMAP"]   # the second scribble is its own, on top
    assert d.session.slide.objects[0] == first


@pytest.mark.parametrize("key", ["r", "i"])
def test_a3_a_rectangle_or_circle_is_selected_alone_with_the_select_tool(key):
    d = Driver()
    d.key("p").drag((20, 20), (40, 20)).key(key).drag((50, 50), (70, 70))
    new = d.session.slide.objects[-1]
    assert d.session.selection == {new.id} and len(d.session.slide.objects) == 2
    assert d.session.tool == "select"
    d.key(key).drag((60, 60), (90, 90))              # the tool again: a drag in the selected one draws another
    assert len(d.session.slide.objects) == 3 and d.session.selection == {d.session.slide.objects[-1].id}
    assert d.session.slide.find(new.id) == new and d.session.slide.objects[-1].style == new.style


def test_a3_a_polygon_is_selected_alone_too():
    d = Driver()
    d.key("p").drag((20, 20), (40, 20)).key("g")
    d.click(50, 50).click(70, 50).click(60, 70).key("Enter")
    assert d.session.selection == {d.session.slide.objects[-1].id} and len(d.session.slide.objects) == 2


def test_a3_a_right_click_inside_a_new_hollow_shape_offers_its_menu():
    d = Driver()
    d.key("i").drag((50, 50), (110, 110))
    d.right_click(80, 80)                            # inside, on no pixel of the ring
    assert d.app.stack.top.levels[0].title.startswith("CIRCLE")


# -- A10. The status readout keeps out of the way (shown only while it says something) ---
def readout_box(d):
    """Where the readout is drawn, found by its help region."""
    d.app.frame()
    return next(box for box, name in d.app.editor.regions() if name == "region.status")


def test_a10_the_readout_names_the_tool_without_alt_and_is_gone_under_dialogs_and_when_presenting():
    d = Driver().open_sample(4).hold("Alt").move(100, 60)
    ed = d.app.editor
    assert ed.status.shown() and ed.status.parts() == ("SELECT", "5/8")
    assert readout_box(d) == (320 - 69, 170, 69, 10)          # at home, bottom-right
    d.release("Alt").key("l")
    assert not d.app.overlay and ed.status.parts() == ("LINE", "5/8") and ed.status.shown()
    for keys in (("Esc",), ("Tab",), ("c",), ("Ctrl+o",)):    # title menu, slide list, chooser, dialog
        d.key(*keys)
        assert not ed.status.shown(), keys
        d.key("Esc").hold("Alt")
        assert ed.status.shown(), keys
        d.release("Alt").key("Esc")                           # a tap leaves the bar visible
    d.right_click(10, 100)
    assert not ed.status.shown()                              # nor under a right-click menu
    d.key("Esc", "F5")
    assert not ed.status.shown()                              # present mode has no interface at all


def test_a10_the_readout_shows_only_while_it_says_something():
    """While something is dragged, resized, rotated or
    drawn; for 1.5 seconds after the tool, the slide or the zoom changes;
    with the menu bar; while the editor is in a mode of its own; and while
    a zoomed view shows no part of the selection's outline."""
    d = Driver().open_sample(4).move(100, 60)
    ed = d.app.editor
    assert not ed.status.shown()                              # nothing to say
    d.key("l")
    assert ed.status.shown() and d.app.next_wake() <= 1500
    d.at(1499)
    assert ed.status.shown()
    d.at(1500)
    assert not ed.status.shown()
    d.down(40, 40).move(70, 50)
    assert ed.status.shown()                                  # a line being drawn
    d.up(70, 50)
    assert ed.status.shown() and d.session.tool == "select"   # the tool changed: the Select tool is active
    d.at(2999)
    assert ed.status.shown()
    d.at(3000)
    assert not ed.status.shown()
    d.at(1500).key("PgDn")
    assert ed.status.shown() and ed.status.parts()[-1] == "6/8"
    d.at(3100).wheel(160, 90, -1)
    assert ed.status.shown() and "2x" in ed.status.parts()
    d.at(4700)
    assert not ed.status.shown()
    d.hold("Alt")
    assert ed.status.shown()
    d.release("Alt")
    assert ed.status.shown()                                  # a tap leaves the bar visible
    d.key("Esc")
    assert not ed.status.shown()
    # Zoomed in away from the entire selection: the readout stays and names
    # the selection until part of the selection shows.
    d.at(6000).key("PgUp").click(290, 60)                    # the star, at the right
    d.at(8000).wheel(20, 170, -1).wheel(20, 170, -1)
    d.at(20000)
    star = d.session.selected()[0]
    assert ed.status.shown() and ed.status.parts()[0] == ed.described([star]) + " SELECTED"
    d.key("Shift+Right", times=20).key("Shift+Up", times=20).at(30000)
    assert ed.view.zoomed and not ed.status.shown()          # part of the star is on the screen


def test_a10_the_readout_names_the_selection_while_the_view_is_zoomed_in_entirely_inside_it():
    """Zoomed in inside a selected bitmap, no part of its twinkling outline
    is on the screen, so the readout names the bitmap: SELECTED, or EDITING
    while the bitmap is drawn in. Selected pixels count by their marching
    outline. The readout is hidden whenever part of the outline shows."""
    from pixeldeck.doc.objects import Bitmap
    from pixeldeck.editor.outline import box_outline_shows
    d = Driver()
    s, ed = d.session, d.app.editor
    pic = Bitmap.from_image(Image(200, 120, b"\xff\x00\x00\xff" * 24000), 60, 30, s.new_id())
    s.commit_slide(s.current.add(pic), {pic.id})
    d.move(160, 90).wheel(160, 90, -1).at(5000)
    assert ed.view.zoomed
    assert not box_outline_shows(ed.view.box(pic.box()))      # the screen lies inside the bitmap's walls
    assert ed.status.shown() and ed.status.parts()[0] == ed.described([pic]) + " SELECTED"
    t = 5000
    for _ in range(5):                                        # panned left, 16 slide pixels at a time, to the edge
        t += 10
        d.key("Shift+Left").at(t)
        assert ed.status.shown() == (not box_outline_shows(ed.view.box(pic.box())))
    assert not ed.status.shown()                              # the left wall shows
    d.key("Shift+Right", times=5).at(t + 100)
    assert ed.status.shown()
    d.key("Enter").at(t + 2000)                               # drawn in with the Pencil
    assert s.tool == "pencil" and ed.status.shown()
    assert ed.status.parts()[0] == "EDITING " + ed.described([pic])
    d.key("Esc", "q", "Ctrl+a").at(t + 4000)                  # every pixel of the bitmap selected
    assert ed.pixels.region is not None and ed.status.shown()
    assert ed.status.parts()[0] == ed.tool.status(ed)


def test_a10_a_rotated_box_and_a_line_count_by_their_own_outlines_when_zoomed_in():
    """A rotated box's outline steps with its pixels, and a line's runs
    along the line: the readout shows only while none of it is on the
    screen."""
    from pixeldeck.doc.objects.line import Line
    for obj, shown in ((Rect(-20, -40, 360, 260).rotated(10, 160, 90), True),     # the screen inside its walls
                       (Rect(100, 50, 120, 80).rotated(10, 160, 90), False),      # its walls on the screen
                       (Line(0, 90, 319, 90), False),                             # along the middle of the screen
                       (Line(0, 170, 319, 170), True)):                           # below the zoomed view
        d = Driver()
        s, ed = d.session, d.app.editor
        obj = obj.with_id(s.new_id())
        s.commit_slide(s.current.add(obj), {obj.id})
        d.move(160, 90).wheel(160, 90, -1).at(5000)
        assert ed.view.zoomed and ed.status.shown() == shown, obj


def test_a10_the_readout_leaves_its_corner_at_8_px_and_comes_home_at_24():
    d = Driver().open_sample(4).hold("Alt").move(100, 60)
    x, y, w, h = home = readout_box(d)
    d.move(x - 9, 175)
    assert readout_box(d) == home                             # 9 px away: stays
    d.move(x - 8, 175)
    assert readout_box(d) == (0, 170, w, h)                   # 8 px: off to the bottom-left
    d.move(x - 23, 175)
    assert readout_box(d) == (0, 170, w, h)                   # not home yet: no flicker at the edge
    d.move(x - 24, 175)
    assert readout_box(d) == home
    d.move(310, y - 8)                                        # from above, too
    assert readout_box(d)[0] == 0
    d.leave()
    assert readout_box(d) == home                             # the pointer has left the window


def test_a10_with_a_hint_line_in_the_bottom_left_the_readout_goes_to_the_top_right():
    d = Driver().open_sample(4).key("g").click(200, 100).click(240, 100).move(300, 174)
    x, y, w, h = readout_box(d)
    assert (x + w, y) == (320, 0)
    d.hold("Alt")                                             # below the menu bar when it shows
    assert readout_box(d)[1] == 12
    d.release("Alt").key("Esc", "Esc").move(150, 80)          # the bar hidden, the polygon dropped, the pointer away
    assert not d.app.editor.status.shown()                    # nothing to say now
    d.hold("Alt")
    assert readout_box(d)[1] == 170
    d = Driver().move(150, 80).key("l")                       # an empty slide: a short hint line
    assert d.app.editor.status.hint() and readout_box(d)[1] == 170   # room for both along the bottom
    d.move(300, 174)
    assert readout_box(d)[1] == 0                             # but out of the pointer's way it goes up


def test_a10_the_help_pointer_can_click_the_readout_which_does_not_flee_from_it():
    d = Driver().open_sample(4).move(100, 60)
    d.key("?").hold("Alt")                # the help pointer, then the menu bar (Alt+? opens the Help menu)
    here = readout_box(d)                 # (where the help pointer's longer hint line leaves it room)
    x, y = here[0] + here[2] // 2, here[1] + here[3] // 2
    d.move(x, y)
    assert readout_box(d) == here
    d.click(x, y)
    assert d.app.stack.top.title == "STATUS READOUT"


# -- D2. A hint on an empty slide ---------------------------------------------------------------
def hint_shown(d) -> bool:
    return d.app.frame().get(3, 174) == (255, 214, 64)       # the yellow A of Alt:menu bar


def test_d2_an_empty_black_slide_says_where_the_menu_bar_is_until_something_is_on_it():
    d = Driver().move(200, 60)
    assert d.app.editor.status.hint() == [("Alt", "menu bar"), ("/", "find command"), ("?", "help")] and hint_shown(d)
    d.hold("Alt")
    assert not hint_shown(d)                         # the bar is showing: found
    d.release("Alt").key("r").down(50, 50).move(60, 60)
    assert d.app.editor.status.hint() == [("Shift", "square"), ("?", "help")]   # a tool is at work: its own hint
    d.up(60, 60)
    assert not hint_shown(d)                         # something is on the slide
    d.key("Ctrl+z")
    assert hint_shown(d)
    d.right_click(10, 10).key("c", "Tab", "Tab", "Tab", "Up", "Enter")   # a background that is not plain black
    assert d.session.slide.background.color != (0, 0, 0, 255) and not hint_shown(d)


def test_d2_the_hint_is_never_part_of_the_slide():
    d = Driver().move(200, 60)
    assert hint_shown(d)                                     # (Select pixels copies a bitmap's own
    d.key("F5")                                              # pixels, never the screen: no hint there)
    assert set(d.app.frame().to_bytes()) == {0}              # nor in present mode


# -- B11. "EDITING 1:1" -------------------------------------------------------------------------
def test_b11_the_note_for_a_stretched_bitmap_under_the_pencil_reads_editing_1_to_1():
    d = Driver()
    d.key("p", "+", "+").drag((20, 25), (40, 25)).key("s")   # 3 pixels tall, so its walls can be grabbed
    d.drag((41, 25), (51, 25), ctrl=True).key("p").move(100, 60)     # stretched, then the pencil
    ed = d.app.editor
    assert ed.sketching.one_to_one and ed.status.note() == "EDITING 1:1"
    x, y, w, h = readout_box(d)
    nx, ny, nw, nh = ed.status.boxes()[1]
    assert ny + nh == y - 1 and nx + nw == 320               # just above the readout, in its corner
    d.key("Esc")
    assert ed.status.note() is None


# -- A9. The arrow keys move a zoomed view ------------------------------------------------------
def test_a9_shift_arrows_move_a_zoomed_view_by_32_canvas_pixels_and_stop_at_the_edges():
    d = Driver().open_sample(4).move(0, 0)
    view = d.app.editor.view
    d.wheel(0, 0, -1, times=3)                       # 4x, top-left corner
    assert (view.k, view.ox, view.oy) == (4, 0, 0)
    d.key("Right", "Down")                           # the plain arrows never pan
    assert (view.ox, view.oy) == (0, 0)
    d.key("Shift+Right", "Shift+Down")
    assert (view.ox, view.oy) == (8, 8)              # 32 canvas px is 8 slide px at 4x
    d.key("Shift+Left", "Shift+Left", "Shift+Up", "Shift+Up")
    assert (view.ox, view.oy) == (0, 0)              # stops at the slide's edge
    d.key(*["Shift+Right"] * 60, *["Shift+Down"] * 60)
    assert (view.ox, view.oy) == (320 - 80, 180 - 45)
    d.wheel(0, 0, 1, times=3)                        # scrolled back out: the whole slide again
    assert (view.k, view.ox, view.oy) == (1, 0, 0)


@pytest.mark.parametrize("tool", ["s", "l", "r", "i", "g", "t"])
def test_a9_with_any_tool_that_works_on_objects_the_arrows_nudge_zoomed_in_too(tool):
    d = Driver().open_sample(4).click_on("rect")
    box = d.obj("rect").box()
    d.key(tool).wheel(100, 60, -1, times=2)
    view = d.app.editor.view
    at = (view.ox, view.oy)
    d.key("Right")
    assert d.obj("rect").box()[0] == box[0] + 1 and (view.ox, view.oy) == at
    d.key("Esc", "s", "Esc", "Right")                # nothing selected: nothing moves, the view neither
    assert (view.ox, view.oy) == at and d.obj("rect").box()[0] == box[0] + 1


def test_a9_typing_the_arrows_move_the_cursor_and_once_esc_steps_out_they_move_the_text():
    d = Driver()
    d.key("t").click(100, 80).type("HI")
    typing = d.app.editor.typing
    d.key("Left")
    assert typing.caret == 1 and typing.obj.box()[:2] == (100, 80)
    d.key("Esc", "Right")                            # out to the Select tool, the text selected
    assert d.session.selected()[0].box()[:2] == (101, 80)


def test_a9_with_the_pencil_the_arrows_move_the_pointer_and_shift_arrows_the_view_not_the_sketch():
    """The Pencil's plain arrows move the pointer, not a zoomed view."""
    d = Driver()
    d.key("p").drag((20, 25), (40, 25))
    sketch = d.session.selected()[0]
    d.key("Shift+Right")
    assert d.app.editor.sketching is not None        # 1x: nothing happens, the drawing goes on
    d.wheel(0, 0, -1, times=3)
    d.key("Right", "Down")
    view = d.app.editor.view
    assert (view.ox, view.oy) == (0, 0) and d.app.pointer_pos == view.pt(1, 1)
    d.key("Shift+Right", "Shift+Down")
    assert (view.ox, view.oy) == (8, 8) and d.session.selected()[0] == sketch
    assert d.app.editor.sketching is not None        # the drawing goes on


def test_a9_shift_arrows_move_a_zoomed_view_even_with_a_selection_and_do_nothing_at_1x():
    d = Driver().open_sample(4).click_on("rect")
    box = d.obj("rect").box()
    d.key("Shift+Right")
    assert d.obj("rect").box() == box                # 1x: nothing to move, and nothing moves
    d.wheel(0, 0, -1, times=3)
    view = d.app.editor.view
    d.key("Shift+Right", "Shift+Down")
    assert (view.ox, view.oy) == (8, 8) and d.obj("rect").box() == box
    assert d.session.selected()                      # the selection is kept
    d.key("Right")
    assert d.obj("rect").box()[0] == box[0] + 1 and (view.ox, view.oy) == (8, 8)
    d.key("Esc", "Shift+Right")                      # nothing selected: the view moves all the same
    assert not d.session.selected() and (view.ox, view.oy) == (16, 8)


def test_a9_shift_arrows_move_the_view_and_not_the_chosen_pixels_or_their_bitmap():
    from .test_select_pixels import region, with_picture
    d = with_picture()
    d.key("q").drag((41, 41), (44, 44))
    chosen, pic = region(d), d.session.selected()[0].box()
    d.wheel(0, 0, -1, times=3)
    view = d.app.editor.view
    d.key("Shift+Right")
    assert (view.ox, view.oy) == (8, 0) and d.app.editor.lifted() is None
    assert region(d) == chosen and d.session.selected()[0].box() == pic


def test_a9_at_1x_nothing_changes_and_typing_keeps_its_arrows():
    d = Driver()
    d.key("r").drag((20, 25), (40, 35)).key("Right")
    assert d.session.selected()[0].x == 21           # 1x: the arrows nudge (the Pencil's move the pointer)
    d.wheel(0, 0, -1, times=3)
    d.key("t").click(10, 10).type("ab").key("Left")
    view = d.app.editor.view
    assert d.app.editor.typing.caret == 1 and (view.ox, view.oy) == (0, 0)


# -- D5. F11 is fullscreen, and F is given up ---------------------------------------------------
def test_d5_f11_switches_fullscreen_and_a_bare_f_does_not():
    d = Driver()
    d.key("f")
    assert d.platform.fullscreen                     # a stray F no longer switches the window
    d.key("F")
    assert d.platform.fullscreen
    d.key("F11")
    assert not d.platform.fullscreen and d.app.scale() == 3
    d.key("Alt+v", "f")                              # View > Fullscreen still does
    assert d.platform.fullscreen and d.app.scale() == 6


# -- A6. Text from other programs ---------------------------------------------------------------
def test_a6_text_another_program_copied_is_pasted_as_a_new_text_in_the_current_style():
    d = Driver()
    d.session.font, d.session.sx, d.session.sy = "micro", 2, 1
    d.platform.clipboard_text = "Hello\r\n\tworld\n\n"
    d.key("Ctrl+v")
    obj = d.session.selected()[0]
    assert obj.KIND == "TEXT" and obj.text == "Hello\n world"      # line breaks kept, a tab a space
    assert (obj.font, obj.sx, obj.sy, obj.style.ink) == ("micro", 2, 1, d.session.style.ink)
    x, y, w, h = obj.box()
    assert abs((x + w / 2) - 160) <= 1 and abs((y + h / 2) - 90) <= 1    # the middle of the slide
    d.key("Ctrl+z")
    assert not d.session.slide.objects                                  # one undo step


def test_a6_paste_here_puts_the_text_at_the_click():
    d = Driver()
    d.platform.clipboard_text = "here"
    d.right_click(40, 60).key("p")
    obj = d.session.selected()[0]
    assert obj.text == "here" and (obj.x, obj.y) == (40, 60)


def test_a6_a_bitmap_from_elsewhere_comes_first_then_text_then_what_was_copied_here():
    d = Driver().open_sample(4).click_on("rect").key("Ctrl+c")
    assert d.platform.clipboard_text is None         # copying here took the clipboard over
    d.key("Ctrl+v")
    assert d.session.selected()[0].KIND == "RECT"    # nothing from elsewhere: our own copy
    d.platform.clipboard_png, d.platform.clipboard_text = None, "words"   # another program copied text since
    d.key("Ctrl+v")
    assert d.session.selected()[0].KIND == "TEXT"
    d.platform.clipboard_png = png.write_rgba(Image(3, 2, bytes([255, 0, 0, 255] * 6)))
    d.key("Ctrl+v")                                  # a picture from elsewhere beats the text
    assert d.session.selected()[0].KIND == "BITMAP" and d.session.selected()[0].box()[2:] == (3, 2)
    d.platform.clipboard_png, d.platform.clipboard_text = None, "   \n"
    d.key("Ctrl+v")                                  # nothing that can be typed: our own copy again
    assert d.session.selected()[0].KIND == "RECT"


def test_a6_an_object_copied_entirely_off_the_slide_replaces_the_text_copied_earlier():
    d = Driver()
    rect = Rect(-60, 20, 30, 10, d.session.style, 1)
    d.session.commit_slide(d.session.slide.add(rect), {1})
    d.platform.put_clipboard_text("older")
    d.key("Ctrl+c")
    assert d.platform.clipboard_text is None
    copied = png.read(d.platform.clipboard_png)
    assert (copied.w, copied.h) == rect.box()[2:]                       # the entire object
    d.key("Ctrl+v")
    assert [o.KIND for o in d.session.slide.objects] == ["RECT", "RECT"]


# -- A8. A selection inside a text --------------------------------------------------------------
def typing(text="one two\nthree"):
    d = Driver()
    d.key("t").click(20, 20).type(text.split("\n")[0])
    for line in text.split("\n")[1:]:
        d.key("Enter").type(line)
    return d, d.app.editor.typing


def test_a8_shift_with_the_cursor_keys_selects_from_where_the_cursor_was():
    d, t = typing()
    assert t.selection() is None
    d.key("Shift+Left", "Shift+Left")
    assert t.selection() == (11, 13) and t.caret == 11
    d.key("Shift+Home")
    assert t.selection() == (8, 13)
    d.key("Shift+Up")
    assert t.selection() == (0, 13)                  # up from the start of line 2: the start of line 1
    d.key("Shift+End")
    assert t.selection() == (7, 13)
    d.key("Left")                                    # a plain cursor key drops the selection
    assert t.selection() is None and t.caret == 6


def test_a8_typing_replaces_the_selected_characters_and_backspace_and_del_remove_them():
    d, t = typing("one two")
    d.key("Shift+Left", "Shift+Left", "Shift+Left").type("2")
    assert t.obj.text == "one 2" and t.caret == 5 and t.selection() is None
    d.key("Shift+Home", "Backspace")
    assert t.obj.text == "" and t.caret == 0
    d.type("abc").key("Home", "Shift+Right", "Del")
    assert t.obj.text == "bc"
    d.key("Shift+End", "Enter")                      # Enter replaces too
    assert t.obj.text == "\n"


def test_a8_replacing_is_one_undo_step_and_the_selection_is_drawn_cell_by_cell_and_steady():
    d, t = typing("one two")
    d.key("Shift+Left", "Shift+Left", "Shift+Left")
    obj = t.obj
    font = obj.bitmap_font()
    x0, w, h = obj.x + font.line_width("one "), font.line_width("two"), font.line_h

    def lit(ms):                                     # are the cells of "two" filled in the text's color?
        frame = d.at(ms).app.frame()
        n = sum(frame.get(x0 + i, obj.y + j) == obj.color[:3] for i in range(w) for j in range(h))
        return n > w * h // 2

    assert lit(0) and lit(500) and lit(1000)         # does not blink away
    d.type("x")
    assert t.obj.text == "one x"
    d.key("Ctrl+z")
    assert t.obj.text == "one two"


# -- A5. The clipboard keys work on text while typing --------------------------------------------
def test_a5_ctrl_a_selects_the_whole_text_and_does_not_end_the_typing():
    d, t = typing("one two")
    d.key("Ctrl+a")
    assert d.app.editor.typing is t and t.selection() == (0, 7)
    assert not d.session.selection                   # no object was selected
    d.type("x")
    assert t.obj.text == "x"


def test_a5_ctrl_c_and_ctrl_x_copy_and_cut_the_selected_characters_as_text():
    d, t = typing("one two")
    d.key("Ctrl+c")                                  # nothing selected: nothing copied
    assert d.platform.clipboard_text is None and d.app.editor.typing is t
    d.key("Shift+Left", "Shift+Left", "Shift+Left", "Ctrl+c")
    assert d.platform.clipboard_text == "two" and t.obj.text == "one two"
    d.key("Ctrl+a", "Ctrl+x")
    assert d.platform.clipboard_text == "one two" and t.obj.text == "" and d.app.editor.typing is t


def test_a5_ctrl_v_types_the_clipboards_text_at_the_cursor_as_one_undo_step():
    d, t = typing("one two")
    d.platform.clipboard_text = "and a half\n"
    d.key("Left", "Left", "Left", "Ctrl+v")
    assert t.obj.text == "one and a halftwo" and t.caret == 14 and d.app.editor.typing is t
    assert len(d.session.slide.objects) == 1         # no object was pasted
    d.type("!")
    d.key("Ctrl+z", "Ctrl+z")                        # the ! and then the whole paste
    assert t.obj.text == "one two"
    d.key("End", "Shift+Left", "Shift+Left", "Shift+Left", "Ctrl+v")     # in place of "two"
    assert t.obj.text == "one and a half"
    d.platform.clipboard_text = None
    d.key("Ctrl+v")                                  # no text to paste: nothing, and typing goes on
    assert t.obj.text == "one and a half" and d.app.editor.typing is t


# -- A7. Ctrl+arrows jump a word; the text scale is on Ctrl+Shift+arrows --------------------------
def test_a7_ctrl_left_and_right_jump_a_word_while_typing_and_do_not_scale():
    d, t = typing("one  two\nthree")
    d.key("Ctrl+Left")
    assert t.caret == 9 and (t.obj.sx, t.obj.sy) == (1, 1)   # the start of "three"
    d.key("Ctrl+Left", "Ctrl+Left")
    assert t.caret == 0
    d.key("Ctrl+Right")
    assert t.caret == 5                              # the start of "two", past both spaces
    d.key("Ctrl+End")
    assert t.caret == 14
    d.key("Ctrl+Home", "Ctrl+Up")                    # Ctrl+Up and Down do nothing, and typing goes on
    assert t.caret == 0 and d.app.editor.typing is t


def test_a7_ctrl_shift_arrows_scale_the_text_while_typing_and_when_selected():
    d, t = typing("hi")
    d.key("Ctrl+Shift+Right", "Ctrl+Shift+Up", "Ctrl+Shift+Up")
    assert (t.obj.sx, t.obj.sy) == (2, 3) and d.app.editor.typing is t
    d.key("Esc", "s")
    d.session.select({d.session.slide.objects[0].id})
    d.key("Ctrl+Shift+Left", "Ctrl+Shift+Down", "Ctrl+Right")       # plain Ctrl+arrow: not the scale
    obj = d.session.slide.objects[0]
    assert (obj.sx, obj.sy) == (1, 2)
    d.key("Ctrl+Shift+Up", "Ctrl+Shift+Up")
    assert d.session.slide.objects[0].sy == 4


# -- C7. Double-click edits a text ----------------------------------------------------------------
def a_text(text="one two"):
    d, _t = typing(text)
    d.key("Esc", "s")
    return d, d.session.slide.objects[0]


def lit(obj, index=0):
    """A lit pixel of the character at `index` of an upright one-line text."""
    font = obj.bitmap_font()
    px, py = font.glyph(obj.text[index])[1][0]
    return obj.x + font.line_width(obj.text[:index]) + px, obj.y + py


def test_c7_a_second_click_on_a_text_starts_typing_at_the_character_clicked():
    d, obj = a_text()
    x, y = lit(obj, 5)                                       # the w of two
    d.at(1000).click(x, y)
    assert d.app.editor.typing is None and d.session.selection == {obj.id}
    d.at(1300).click(x + 1, y + 1)                           # near enough, on a lit pixel or not
    t = d.app.editor.typing
    assert t is not None and t.obj.id == obj.id and t.caret == 5
    d.type("X")
    assert t.obj.text == "one tXwo"


def test_c7_two_slow_clicks_or_two_clicks_apart_only_select():
    d, obj = a_text()
    x, y = lit(obj)
    d.at(1000).click(x, y).at(1401).click(x, y)              # 401 ms apart
    assert d.app.editor.typing is None
    d.at(3000).click(x, y).at(3100).click(x + 3, y)          # 3 px apart
    assert d.app.editor.typing is None and d.session.selection == {obj.id}


def test_c7_a_double_click_on_another_kind_only_selects_and_a_rotated_text_gets_the_cursor_at_its_end():
    d, obj = a_text()
    d.key("r").drag((100, 100), (140, 130)).key("s")
    d.at(1000).click(100, 110).at(1100).click(100, 110)      # the rectangle's outline
    assert d.app.editor.typing is None and len(d.session.selection) == 1
    d.click(*lit(obj)).key("Ctrl+r")
    rotated = d.session.selected()[0]
    px, py = next(iter(rotated.points()))
    d.at(5000).click(px, py).at(5100).click(px, py)
    assert d.app.editor.typing.caret == len(obj.text)


# -- C2. Text alignment -------------------------------------------------------------------------
def test_c2_justify_places_each_line_within_the_longest_and_does_not_move_the_block():
    d, obj = a_text("wide line\nab")
    font = obj.bitmap_font()
    full, short = font.line_width("wide line"), font.line_width("ab")
    d.click(*lit(obj)).key("Alt+o", "s", "j", "Right", "Enter")      # Text style: Justify, center
    centered = d.session.selected()[0]
    assert centered.align == "center" and (centered.x, centered.y) == (obj.x, obj.y)
    assert centered.line_starts() == [0, (full - short) // 2]      # an odd pixel goes to the right
    second = [x for x, y in centered.plain_points() if y >= obj.y + font.line_h]
    assert min(second) >= obj.x + (full - short) // 2
    d.key("Alt+o", "s", "j", "Right", "Enter")
    right = d.session.selected()[0]
    assert right.line_starts() == [0, full - short] and right.box()[0] == obj.box()[0]
    assert max(x for x, y in right.plain_points() if y >= obj.y + font.line_h) <= obj.x + full - 1
    d.key("Alt+o", "s", "j", "Left", "Left", "Enter")
    assert d.session.selected()[0] == obj


def test_c2_the_cursor_follows_the_alignment_and_a_double_click_finds_the_character():
    d, obj = a_text("wide line\nab")
    d.click(*lit(obj)).key("Alt+o", "s", "j", "Right", "Right", "Enter", "Enter")   # right-aligned, then edit
    t = d.app.editor.typing
    font = obj.bitmap_font()
    assert marks.caret_place(t.obj, len(obj.text))[0] == obj.x + font.line_width("wide line")
    bx = obj.x + font.line_width("wide line") - font.line_width("ab")   # where the a of "ab" is now
    assert marks.caret_at(t.obj, bx + 1, obj.y + font.line_h + 2) == 10
    d.key("Up")                                                  # straight up from the end of line 2
    assert t.caret == 9


def test_c2_alignment_is_saved_and_a_text_that_says_nothing_is_left_aligned():
    d, obj = a_text("wide line\nab")
    d.click(*lit(obj)).key("Alt+o", "s", "j", "Right", "Enter")
    data = pdeck.dumps(d.session.deck)
    assert pdeck.loads(data) == d.session.deck
    raw = deck_json(data)
    assert raw["slides"][0]["objects"][0]["align"] == "center"
    texts = [o for s in sample_deck()[0].slides for o in s.objects if o.KIND == "TEXT"]
    assert texts and all(o.align == "left" for o in texts)      # the sample deck's texts say nothing


def test_c2_a_new_slides_title_takes_the_alignment_of_the_one_before():
    d = Driver().open_sample(1)
    title = d.session.slide.title_obj
    d.session.select({title.id})
    d.key("Alt+o", "s", "j", "Right", "Right", "Enter", "Ctrl+m")
    assert d.session.slide.title_obj.align == "right"


# -- B3. The background color starts see-through -------------------------------------------------
def test_b3_the_right_button_erases_from_the_first_stroke():
    d = Driver()
    assert d.session.bg_ink[3] == 0
    d.key("p").drag((20, 25), (40, 25))
    d.down(25, 25, button=3).move(30, 25).up(30, 25, button=3)
    pic = d.session.selected()[0]
    assert [pic.image().pixel(x, 0)[3] for x in (4, 5, 10, 11)] == [255, 0, 0, 255]
    assert pic.box() == (20, 25, 21, 1) and d.top_name == "Editor"       # nothing grew; no menu opened
    d.key("Esc", "Esc", "p").down(60, 60, button=3).up(60, 60, button=3)
    assert len(d.session.slide.objects) == 1                         # erasing nothing makes nothing


def test_b3_the_pencil_pointer_for_a_see_through_color_is_a_checker_in_its_ring():
    """X swaps in the see-through background color, and
    the tip shows it as a small checker, so it never disappears."""
    from pixeldeck.ui.pointers import CHECKER, contrasting
    d = Driver().open_sample(4)
    d.session.tip = 2
    above = d.app.frame().get(150, 98)
    d.key("p", "x").move(150, 100)
    assert d.session.style.ink == (0, 0, 0, 0)
    frame = d.app.frame()
    assert {frame.get(150, 100), frame.get(151, 100)} == set(CHECKER)
    assert frame.get(150, 98) == contrasting(above)                   # inside its one-pixel ring


def test_b3_giving_a_see_through_color_a_swatch_makes_it_solid():
    d = Driver().open_sample(4)
    d.key("c")
    p = d.app.stack.top
    d.app.frame()
    bx, by = p.box[:2]
    from pixeldeck.editor.pickers.color import swatch_spot
    sx, sy = swatch_spot(bx, by, 0, 0)
    d.right_click(sx + 3, sy + 3)                                    # the first swatch of MOST RECENT
    d.key("Enter")
    assert d.session.bg_ink[3] == 255 and d.session.bg_ink[:3] == p.colors()[0][0][:3]
    d.key("c")
    p = d.app.stack.top
    d.app.frame()
    d.right_click(*p.box[:2]).key("Tab", "Tab")
    d.key(*["Shift+Down"] * 16, "Enter")                             # the alpha strip down to 0: see-through
    assert d.session.bg_ink[3] == 0


# -- B8. Shift constrains -------------------------------------------------------------------------
def test_b8_shift_gives_a_square_and_a_true_circle():
    d = Driver()
    d.key("r").drag((50, 50), (100, 70), shift=True)
    d.key("i").drag((200, 150), (180, 100), shift=True)      # up and to the left
    rect, circle = d.session.slide.objects
    assert rect.box() == (50, 50, 51, 51)
    assert circle.box() == (150, 100, 51, 51)


def test_b8_shift_keeps_a_line_and_a_polygons_next_point_to_the_eight_directions():
    d = Driver()
    d.key("l").drag((20, 20), (80, 26), shift=True)          # nearly level
    d.key("l").drag((20, 60), (50, 95), shift=True)          # nearly diagonal
    d.key("l").drag((120, 20), (123, 70), shift=True)        # nearly straight down
    lines = [(o.x0, o.y0, o.x1, o.y1) for o in d.session.slide.objects]
    assert lines == [(20, 20, 80, 20), (20, 60, 55, 95), (120, 20, 120, 70)]
    d.key("g").click(200, 100).move(250, 104, shift=True).down(250, 104, shift=True).up(250, 104)
    assert d.app.editor.tools["polygon"].points == [(200, 100), (250, 100)]


def test_b8_shift_keeps_a_move_to_one_axis():
    d = Driver()
    d.key("r").drag((50, 50), (90, 80)).key("s")
    d.drag((60, 60), (90, 66), shift=True)                   # inside (a side of the selected one resizes)
    assert d.session.selected()[0].box() == (80, 50, 41, 31)
    d.drag((100, 60), (104, 100), shift=True)                # grabbed inside its box, not by a side
    assert d.session.selected()[0].box() == (80, 90, 41, 31)


def test_b8_shift_on_a_corner_handle_keeps_the_proportions_and_starts_a_resize():
    d = Driver()
    d.key("r").drag((50, 50), (89, 69)).key("s").click(50, 60)        # 40x20, selected
    d.down(89, 69, shift=True).move(109, 71, shift=True).up(109, 71)  # Shift held from the press
    assert d.session.selected()[0].box() == (50, 50, 60, 30)
    d.drag((109, 79), (99, 60), shift=True)                           # and back, by the larger of the two
    assert d.session.selected()[0].box() == (50, 50, 50, 25)


# -- B9. Bitmaps resize by whole numbers ---------------------------------------------------------
def a_bitmap(w=16, h=16):
    """A w x h bitmap at (100, 60), selected, with the Select tool."""
    d = Driver()
    d.platform.clipboard_png = png.write_rgba(Image(w, h, bytes([255, 0, 0, 255]) * (w * h)))
    d.key("Ctrl+v")
    pic = d.session.selected()[0]
    d.session.commit_slide(d.session.current.replace_obj(pic.moved(100 - pic.x, 60 - pic.y)))
    return d


def test_b9_a_corner_gives_a_whole_multiple_the_same_across_and_down():
    d = a_bitmap()
    d.drag((115, 75), (122, 78))                     # 23x19 asked for
    assert d.session.selected()[0].box() == (100, 60, 16, 16)
    d.drag((115, 75), (126, 78))                     # 27 across: nearer two times than one
    assert d.session.selected()[0].box() == (100, 60, 32, 32)
    d = a_bitmap()
    d.drag((115, 75), (126, 78))                     # 32x32 again
    d.drag((100, 60), (124, 84))                     # the top-left corner, in to half the size: 1/2
    assert d.session.selected()[0].box() == (124, 84, 8, 8)
    d = a_bitmap()
    d.drag((115, 75), (126, 78))
    d.drag((100, 60), (140, 100))                    # dragged past the far corner: on past it, mirrored both ways
    pic = d.session.selected()[0]
    assert pic.box() == (132, 92, 8, 8) and (pic.angle, pic.flip) == (180, False)


def test_b9_a_side_gives_a_whole_multiple_on_its_own_axis_alone():
    d = a_bitmap()
    d.drag((115, 68), (140, 70))                     # the right side, by 25: 41 wide asked for
    assert d.session.selected()[0].box() == (100, 60, 48, 16)
    d.drag((120, 75), (120, 95))                     # the bottom side
    assert d.session.selected()[0].box() == (100, 60, 48, 32)


def test_b9_ctrl_frees_it_and_a_bitmap_at_an_odd_size_stays_so_until_resized():
    d = a_bitmap()
    d.drag((115, 75), (122, 78), ctrl=True)
    odd = d.session.selected()[0]
    assert odd.box() == (100, 60, 23, 19)
    d.key("Right", "Left")                           # moving it does not snap it
    assert d.session.selected()[0].box() == odd.box()
    d.drag((122, 78), (124, 80))                     # the next plain resize does
    assert d.session.selected()[0].box() == (100, 60, 32, 32)


def test_b9_a_rotated_bitmap_keeps_to_whole_multiples_too_and_a_group_resizes_freely():
    d = a_bitmap(16, 8)
    d.key("Ctrl+r")                                  # a quarter rotation: 8 across, 16 down
    x, y, w, h = d.session.selected()[0].box()
    assert (w, h) == (8, 16)
    d.drag((x + w - 1, y + h - 1), (x + w + 6, y + h + 13))
    pic = d.session.selected()[0]
    assert pic.box()[2:] == (16, 32) and (pic.w, pic.h) == (32, 16)
    d.key("r").drag((200, 100), (220, 120)).key("Ctrl+a", "Ctrl+g", "s")
    gx, gy, gw, gh = d.session.selected()[0].box()
    d.drag((gx + gw - 1, gy + gh - 1), (gx + gw + 2, gy + gh + 4))
    assert d.session.selected()[0].box() == (gx, gy, gw + 3, gh + 5)


# -- B4. Straight lines with the pencil, and Fuse into bitmap -------------------------------------
def test_b4_shift_click_with_the_pencil_draws_a_straight_line_from_the_last_strokes_end():
    d = Driver()
    d.key("p").drag((20, 20), (30, 20))
    d.down(50, 40, shift=True).up(50, 40)
    pic = d.session.selected()[0]
    assert pic.box() == (20, 20, 31, 21) and len(d.session.slide.objects) == 1
    covered = pic.raster().covers
    assert covered(40, 30) and covered(50, 40) and not covered(40, 20)       # the diagonal, not a dot
    d.down(50, 20, button=3, shift=True).up(50, 20, button=3)                # the right button: its color
    assert not d.session.selected()[0].raster().covers(50, 30)               # erased, straight up
    d.key("Ctrl+z", "Ctrl+z")                                                # each is one undo step
    assert d.session.selected()[0].box() == (20, 20, 11, 1)


def test_b4_with_no_stroke_before_it_in_this_sketch_shift_click_is_a_dot():
    d = Driver()
    d.key("p").drag((20, 20), (30, 20)).key("Esc", "Esc", "p")
    d.down(60, 60, shift=True).up(60, 60)
    assert d.session.selected()[0].box() == (60, 60, 1, 1)


def test_b4_fuse_into_bitmap_replaces_the_selection_with_one_bitmap_in_place_of_the_topmost():
    d = Driver().open_sample(4)
    before = render_slide(d.session.slide)
    d.click_on("circle").click_on("star", shift=True)
    ids = set(d.session.selection)
    order = [o.id for o in d.session.slide.objects]
    top_at = max(order.index(i) for i in ids)
    below = len([i for i in order[:top_at] if i not in ids])
    d.key("Alt+o", "f")
    pic = d.session.selected()[0]
    assert pic.KIND == "BITMAP" and len(d.session.slide.objects) == len(order) - 1
    assert d.session.slide.index(pic.id) == below
    assert render_slide(d.session.slide).to_bytes() == before.to_bytes()     # not a pixel changed
    d.key("Ctrl+z")
    assert set(d.session.selection) == ids


def test_b4_a_fused_bitmap_keeps_what_is_off_the_slide_and_the_title_stays_out():
    d = Driver()
    d.key("r").drag((300, 100), (319, 120)).key("s").click(300, 110)
    d.drag((310, 110), (330, 110))                   # half off the slide
    box = d.session.selected()[0].box()
    d.key("Alt+o", "f")
    assert d.session.selected()[0].box() == box and d.session.selected()[0].KIND == "BITMAP"
    d = Driver().open_sample(1)
    title = d.session.slide.title_obj
    d.key("Ctrl+a", "Alt+o", "f")
    assert d.session.slide.title_obj == title and len(d.session.slide.objects) == 2


# -- B1. A Floodfill tool --------------------------------------------------------------------------------
def a_ring():
    """A sketch of a 3 px ring, 21x21 at (40, 40), selected, with the Floodfill tool."""
    d = Driver()
    d.session.style = Style(ink=(255, 0, 0))
    d.session.tip = 2
    d.key("p")
    for a, b in (((41, 41), (59, 41)), ((59, 41), (59, 59)), ((59, 59), (41, 59)), ((41, 59), (41, 41))):
        d.drag(a, b)
    d.key("f")
    assert d.session.tool == "fill" and d.session.selected()[0].box() == (40, 40, 21, 21)
    return d


def test_b1_a_click_floods_the_touching_pixels_of_one_color_and_stops_at_the_walls():
    d = a_ring()
    d.session.style = Style(ink=(0, 0, 255))
    d.click(50, 50)                                  # the see-through middle
    pic = d.session.selected()[0]
    px = lambda x, y: pic.image().pixel(x - pic.x, y - pic.y)
    assert px(50, 50) == (0, 0, 255, 255) and px(43, 57) == (0, 0, 255, 255)
    assert px(41, 41) == (255, 0, 0, 255)            # the ring is another color
    assert pic.box() == (40, 40, 21, 21) and len(d.session.slide.objects) == 1
    d.click(41, 41)                                  # the ring itself
    assert d.session.selected()[0].image().pixel(19, 1) == (0, 0, 255, 255)
    d.key("Ctrl+z", "Ctrl+z")                        # each click is one undo step
    assert d.session.selected()[0].image().pixel(10, 10)[3] == 0


def test_b1_the_right_button_floods_with_the_background_which_clears_and_opens_no_menu():
    d = a_ring()
    d.click(50, 50)                                  # red, like the ring: now one solid square
    d.click(50, 50, button=3)                        # the background color is see-through
    pic = d.session.selected()[0]
    assert set(pic.rgba) == {0} and d.top_name == "Editor"


def test_b1_fill_works_in_bitmaps_alone():
    d = Driver().open_sample(4)
    d.session.style = Style(ink=(1, 2, 3))
    d.click_on("pen0").key("f")                       # a bitmap selected: the Floodfill tool is active
    pen = d.session.selection
    assert d.session.tool == "fill"
    before = d.session.deck
    for tag in ("rect", "circle", "star", "arrow"):   # shapes keep their fill; a line, nothing
        d.click_on(tag).click_on(tag, button=3)
    d.click(4, 4)                                     # empty slide
    assert d.session.deck == before and d.top_name == "Editor"
    assert d.session.tool == "fill" and d.session.selection == pen


def test_b1_fill_is_gray_and_f_does_nothing_without_a_bitmap():
    d = Driver().open_sample(4)
    fill = lambda: next(i for i in menus.bar_menu_items(d.app.editor, "Tools") if i and i.name == "tool.fill")
    assert fill().disabled
    d.key("f")
    assert d.session.tool == "select"
    d.click_on("rect").key("f")                # a shape is no bitmap
    assert d.session.tool == "select" and fill().disabled
    d = a_ring()                                         # a bitmap selected: it can be chosen
    assert not fill().disabled


def test_b1_fill_keeps_to_bitmaps_and_gives_way_to_select_when_none_is_left():
    d = a_ring()
    d.key("Esc", "Esc", "p").drag((100, 100), (110, 100))   # a second sketch, selected
    d.key("f").click(41, 41)                             # another bitmap: it is selected, and Floodfill stays
    assert d.session.tool == "fill" and d.session.selected()[0].box() == (40, 40, 21, 21)
    d.click(4, 4)                                        # empty slide: nothing
    assert d.session.tool == "fill" and d.session.selected()
    d.key("Del")                                         # from inside a bitmap, never the bitmap
    assert d.session.tool == "fill" and d.session.selected()[0].box() == (40, 40, 21, 21)
    d.key("Ctrl+Z")                                      # nothing left to fill
    assert d.session.tool == "select" and not d.session.selected()


def test_b1_a_double_click_on_a_bitmap_draws_in_it_with_the_tool_that_drew_last():
    d = a_ring()                                         # the Pencil, then Floodfill
    d.key("s").click(4, 4)
    assert not d.session.selected()
    d.click(41, 41).click(41, 41)
    assert d.session.tool == "fill" and d.session.selected()[0].box() == (40, 40, 21, 21)
    d.key("p", "Esc")                                    # out, the Pencil remembered
    assert d.session.tool == "select" and d.session.selected()
    d.click(41, 41).click(41, 41)
    assert d.session.tool == "pencil"


def test_b1_a_stretched_bitmap_is_shown_1_to_1_for_the_fill_as_for_the_pencil():
    d = a_ring()
    d.key("s").drag((60, 60), (80, 80)).key("f")     # twice the size, then the Floodfill tool again
    assert d.app.editor.sketching.one_to_one and d.app.editor.status.note() == "EDITING 1:1"
    shown = d.session.selected()[0]
    assert (shown.w, shown.h) == (21, 21)
    d.click(shown.x + 10, shown.y + 10).key("Esc")
    assert d.session.tool == "select" and d.session.selected()   # out to the object, still selected
    kept = d.session.slide.objects[0]
    assert (kept.w, kept.h) == (42, 42) and kept.image().pixel(10, 10) == (255, 0, 0, 255)


def test_b1_the_flood_itself():
    r, g, clear, odd = [255, 0, 0, 255], [0, 255, 0, 255], [0, 0, 0, 0], [9, 9, 9, 0]
    rows = [[clear, r, odd], [odd, r, clear], [r, r, clear]]          # a red wall between two clear areas
    data = bytes(v for row in rows for px in row for v in px)
    out = flood(3, 3, data, 0, 0, (0, 255, 0))
    px = lambda x, y: list(out[4 * (3 * y + x):4 * (3 * y + x) + 4])
    assert px(0, 0) == g and px(0, 1) == g            # see-through is one color whatever is hidden in it
    assert px(2, 0)[3] == 0 and px(1, 1) == r         # not through the wall, nor across a corner
    assert flood(3, 3, data, 1, 1, (255, 0, 0)) is data and flood(3, 3, data, 0, 0, (5, 5, 5, 0)) is data
    assert flood(3, 3, data, 9, 9, (0, 255, 0)) is data


# -- C12. "None" in the color chooser ------------------------------------------------------------
def a_hollow_rectangle():
    d = Driver()
    d.key("r").drag((50, 50), (90, 80)).key("s").click(50, 60)
    assert d.session.selected()[0].style.fill is None
    return d


def test_c12_enter_with_nothing_changed_leaves_a_hollow_shape_hollow():
    d = a_hollow_rectangle()
    before = d.session.deck
    d.key("Alt+o", "n", "c")
    assert d.app.stack.top.color[3] == 0             # no fill: shown fully see-through
    d.key("Enter")
    assert d.session.deck == before                  # it used to come out filled white
    d.key("Alt+o", "n", "c", "Left", "Right", "Enter")    # touching a slider gives it the color shown
    assert d.session.selected()[0].style.fill == (255, 255, 255, 255)


# -- C11. Styling the next object -----------------------------------------------------------------
def live(d):
    """What is live in the Object menu and in its submenus."""
    out = set()
    for i in menus.bar_menu_items(d.app.editor, "Object"):
        if i and not i.disabled:
            out.add(i.name)
            if i.submenu is not None:
                out |= {j.name for j in i.submenu() if j and not j.disabled}
    return out


def test_c11_with_a_drawing_tool_and_nothing_selected_the_object_menu_styles_the_next_object():
    d = Driver()
    assert live(d) == set()                          # the Select tool makes nothing
    d.key("r")
    assert live(d) == {"obj.outline", "obj.fill_menu", "obj.fill", "obj.dither", "obj.gradient"}
    d.key("Alt+o", "l", *["Right"] * 3, "d", "Right", "Right", "Enter")   # Outline...: 4 px wide, dashed
    d.key("Alt+o", "n", "c", "Tab", "Tab", "Tab", "Down", "Enter")   # a fill
    assert not d.session.slide.objects               # nothing was drawn or changed yet
    d.drag((50, 50), (90, 80))
    st = d.session.slide.objects[0].style
    assert (st.width, st.dash, st.fill) == (4, (4, 3), (254, 255, 255, 255))


def test_c11_what_is_live_follows_what_the_tool_makes():
    d = Driver().key("l")
    assert live(d) == {"obj.outline"}
    assert menus.item(d.app.editor, "obj.outline").plain == "Line..."
    d.key("Alt+o", "l", "a", "Left", "Enter").drag((10, 10), (60, 40))   # Arrows: None back round to Both
    assert d.session.slide.objects[0].style.arrows_name() == "both"
    d.key("Esc", "t")                                 # the new line is selected: Esc lets it go
    assert live(d) == {"obj.text"}
    d.key("p")
    assert live(d) == set()                          # the pencil's colors are in the Tools menu


def test_c11_the_next_texts_font_and_scale_can_be_chosen_first():
    d = Driver().key("t")
    d.key("Alt+o", "s", "f", fonts.picker_key("micro"), "Enter", "Enter")   # Micro, by its picker key
    d.key("Ctrl+Shift+Right", "Alt+o", "s", "h", "Right", "Enter")      # wider by the key, taller in the box (Height)
    assert (d.session.font, d.session.sx, d.session.sy) == ("micro", 2, 2)
    d.click(30, 30).type("hi").key("Esc")
    text = d.session.slide.objects[0]
    assert (text.font, text.sx, text.sy) == ("micro", 2, 2)


# -- C13. Closing a polygon, and leaving one open ---------------------------------------------------
def three_points():
    d = Driver().key("g")
    d.at(0).click(50, 50).at(1000).click(90, 50).at(2000).click(70, 80)
    return d


def test_c13_a_click_on_the_first_point_closes_the_polygon():
    d = three_points()
    d.at(3000).click(51, 49)                         # within reach of the first point
    poly = d.session.slide.objects[0]
    assert poly.closed and poly.points == ((50, 50), (90, 50), (70, 80))
    assert not d.app.editor.tool.busy


def test_c13_zoomed_far_in_only_the_first_points_handle_closes_it():
    """At 8x a slide pixel is 8 canvas pixels. The corner of the first slide
    pixel is outside the 3x3 handle at its middle, so the pointer there does
    not close the polygon. The handle does."""
    d = Driver().key("g")
    d.app.editor.view.zoom_at(0, 0, 8)
    d.at(0).click(80, 80).at(1000).click(160, 80).at(2000).click(120, 140)
    tool = d.app.editor.tool
    first = tool.points[0]
    d.move(80, 80)                                   # the corner of the first slide pixel
    assert not tool.closing
    d.at(3000).click(83, 85)                         # on the handle's ring
    poly = d.session.slide.objects[0]
    assert poly.closed and len(poly.points) == 3 and poly.points[0] == first
    assert not d.app.editor.tool.busy


def test_c13_on_the_first_point_it_shows_that_a_click_closes():
    d = three_points()
    tool = d.app.editor.tool
    d.move(30, 30)
    assert not tool.closing and d.app.editor.status.hint()[0] == ("Enter", "close")
    away = d.app.frame()
    d.move(52, 50)                                   # the first point's keyline
    assert not tool.closing
    d.move(51, 49)                                   # the first point's handle
    assert tool.closing and d.app.editor.status.hint()[0] == ("Click", "close")
    assert d.app.frame().to_bytes() != away.to_bytes()   # the side goes to the first point
    d.move(30, 30)
    assert not tool.closing


def test_c13_a_double_click_closes_it_without_adding_a_point():
    d = Driver().key("g")
    d.at(0).click(50, 50).at(1000).click(90, 50).at(2000).click(70, 80).at(2200).click(70, 80)
    poly = d.session.slide.objects[0]
    assert poly.closed and poly.points == ((50, 50), (90, 50), (70, 80))


def test_c13_shift_enter_ends_it_open_as_a_line_of_several_segments_with_no_fill():
    d = three_points()
    d.session.style = Style(ink=(255, 255, 255), fill=(255, 0, 0))
    d.key("Shift+Enter")
    line = d.session.slide.objects[0]
    assert not line.closed and line.style.fill is None and line.points == ((50, 50), (90, 50), (70, 80))
    covers = line.raster().covers
    assert covers(70, 50) and covers(80, 65) and not covers(60, 65)   # no side back to the start
    d.key("g").click(10, 10).click(30, 10).click(20, 30).key("Enter")  # plain Enter still closes
    assert d.session.slide.objects[1].closed and d.session.slide.objects[1].style.fill == (255, 0, 0, 255)


def test_c13_a_long_hint_line_sends_the_readout_above_wherever_the_pointer_is():
    d = three_points().move(160, 60)
    assert d.app.editor.status.hint()[1] == ("Shift+Enter", "open")
    x, y, w, h = readout_box(d)
    assert (x + w, y) == (320, 0)


# -- D6. A rotated rectangle stays a rectangle -------------------------------------------------------
def pixels_inside(shape, angle):
    """Every pixel whose middle is inside the rectangle or circle rotated by
    `angle` about its middle, found one by one; and those of them with a
    side on a pixel outside (its outline, 1 pixel wide)."""
    cx, cy = shape.x + shape.w / 2, shape.y + shape.h / 2
    rx, ry = shape.w / 2, shape.h / 2
    a = math.radians(angle)

    def inside(i, j):
        dx, dy = i + 0.5 - cx, j + 0.5 - cy
        u, v = dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)
        if shape.TYPE == "rect":
            return abs(u) <= rx + 1e-9 and abs(v) <= ry + 1e-9
        return (u / rx) ** 2 + (v / ry) ** 2 <= 1 + 1e-9
    r = int(math.hypot(rx, ry)) + 2
    got = {(i, j) for i in range(int(cx) - r, int(cx) + r) for j in range(int(cy) - r, int(cy) + r) if inside(i, j)}
    edge = {(i, j) for i, j in got if not {(i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)} <= got}
    return got, edge


@pytest.mark.parametrize("tag", ["rect", "circle"])
def test_d6_a_shape_rotated_by_the_round_handle_keeps_its_kind_and_is_every_pixel_inside_it(tag):
    d = Driver().open_sample(4)
    before = d.obj(tag)
    d.click_on(tag)
    x, y, w, h = before.box()
    hx, hy = x + (w - 1) // 2, y - 8                 # the round handle, above the middle
    d.down(hx, hy).move(hx + 40, hy + 12)
    angle = d.app.editor.tool.angle
    d.up(hx + 40, hy + 12)
    rotated = d.obj(tag)
    assert angle % 90 and rotated.KIND == before.KIND and rotated.angle == angle
    assert (rotated.x, rotated.y, rotated.w, rotated.h, rotated.style) == (x, y, w, h, before.style)
    inside, edge = pixels_inside(before, angle)      # worked out from the shape itself, never rounded twice
    drawn = rotated.raster().pixels()
    assert set(drawn) == (inside if before.style.fill is not None else edge)
    assert d.app.editor.status.text() == before.describe() + " SELECTED"      # still RECT 64x44, its own size
    d.key("Ctrl+z")
    assert d.obj(tag) == before


def test_d6_rotating_adds_up_and_back_at_a_quarter_it_is_upright_again():
    r = Rect(40, 40, 30, 20)
    a = r.rotated(30, *r.pivot())
    assert a.angle == 30 and (a.w, a.h) == (30, 20)
    b = a.rotated(60, *a.pivot())
    assert (b.angle, b.w, b.h) == (0, 20, 30) and b.pivot() == r.pivot()
    assert a.rotated(-30, *a.pivot()) == r
    assert a.flipped(a.pivot()[0]).angle == 330      # mirrored: the other way round its middle


def test_d6_a_rotated_shape_resizes_and_restyles_as_what_it_is_and_is_saved():
    d = Driver()
    d.key("r").drag((100, 60), (159, 99)).key("s").click(100, 70)
    rect = d.session.selected()[0]
    d.session.commit_slide(d.session.current.replace_obj(rect.rotated(45, *rect.pivot())))
    rotated = d.session.selected()[0]
    ed = d.app.editor
    before = ed.tool.selected_outline(ed).corners
    sx, sy = before["se"]
    d.drag((sx, sy), (sx + 14, sy + 14))                       # its own bottom-right corner, along its own across
    bigger = d.session.selected()[0]
    assert bigger.KIND == "RECT" and bigger.angle == 45 and (bigger.w, bigger.h) == (80, 40)
    after = ed.tool.selected_outline(ed).corners
    assert all(abs(a - b) <= 1 for a, b in zip(before["nw"], after["nw"]))     # the opposite corner stays
    d.key("Alt+o", "l", "w", "Right", "Right")
    assert d.session.selected()[0].style.width == 3
    data = pdeck.dumps(d.session.deck)
    assert pdeck.loads(data) == d.session.deck
    raw = deck_json(data)
    assert raw["slides"][0]["objects"][0]["type"] == "rect" and raw["slides"][0]["objects"][0]["angle"] == 45


# -- C4. Export as PDF ------------------------------------------------------------------------------
def test_c4_export_pdf_writes_one_page_per_slide_each_a_bitmap_of_the_slide_at_the_chosen_scale():
    d = F.driver(export=True).open_sample(4)
    d.key("Alt+f", "e", "d").type("e").key("Enter", "Tab", *["Down"] * 4, "Enter")   # into export/, at 2x
    data = d.platform.files[DECKS + "/export/pitch.pdf"]
    assert data.startswith(b"%PDF-1.4") and data.rstrip().endswith(b"%%EOF") and d.top_name == "Editor"
    assert data.count(b"/Type /Page ") == 8 and b"/Count 8" in data
    assert data.count(b"/Width 640 /Height 360") == 8 and data.count(b"/Interpolate false") == 8
    start = data.index(b"stream\n", data.index(b"/Subtype /Image")) + 7      # the first page's picture
    first = zlib.decompress(data[start:data.index(b"\nendstream", start)])
    assert first == png.scale_rgb(320, 180, render_slide(d.session.deck.slides[0]).to_bytes(), 2)
    xref = int(data[data.rindex(b"startxref") + 9:data.rindex(b"%%EOF")])
    assert data[xref:xref + 4] == b"xref"            # the table is where the file says it is


def test_c4_export_pdf_asks_before_replacing_a_file():
    files, dirs = F.everything(export=True)
    files[DECKS + "/export/pitch.pdf"] = b"an older one"
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.key("Alt+f", "e", "d").type("e").key("Enter", "Tab", *["Down"] * 5, "Enter")     # at 1x, to be quick
    assert isinstance(d.app.stack.top, MessageBox) and "pitch.pdf already exists. Replace it?" in d.app.stack.top.text
    d.key("c")
    assert d.platform.files[DECKS + "/export/pitch.pdf"] == b"an older one"
    assert isinstance(d.app.stack.top, FileDialog)   # back at the folder list
    d.key("Enter", "r")
    assert d.platform.files[DECKS + "/export/pitch.pdf"].startswith(b"%PDF") and d.top_name == "Editor"


def test_c4_a_folder_that_cannot_be_written_gives_an_error_and_writes_nothing():
    d = F.driver(export=True).open_sample(4)
    d.platform.read_only.add(DECKS + "/export")
    d.key("Alt+f", "e", "d").type("e").key("Enter", "Tab", *["Down"] * 5, "Enter")
    assert d.app.stack.top.title == "CANNOT EXPORT" and DECKS + "/export/pitch.pdf" not in d.platform.files


# -- Export image -----------------------------------------------------------------------------------
def star_and_circle():
    """Slide 5 with its star and circle selected, and the export folder."""
    d = F.driver(export=True).open_sample(4)
    d.click_on("star").click_on("circle", shift=True)
    assert len(d.session.selected()) == 2
    return d


def test_export_image_is_gray_until_something_is_selected():
    d = Driver().open_sample(4)
    gray = lambda: {i.plain: i.disabled for i in menus.submenu(d.app.editor, "export") if i}
    assert gray()["Selection as image..."] and not gray()["All slides as PNGs..."] and not gray()["Deck as PDF..."]
    d.click_on("arrow")                    # a line will do: anything selected
    assert not gray()["Selection as image..."]


def test_export_image_writes_the_selection_as_a_png_see_through_around_it():
    d = star_and_circle()
    objs = d.session.selected()
    d.key("Alt+f", "e", "i", "Tab").type("e").key("Enter", "Tab", "Enter")   # into export/, at 1x
    data = d.platform.files[DECKS + "/export/pitch-image.png"]
    img = png.read(data)
    x0 = min(o.box()[0] for o in objs)
    x1 = max(o.box()[0] + o.box()[2] for o in objs)
    assert img.w == x1 - x0                           # the box around the two
    alphas = {img.data[i + 3] for i in range(0, len(img.data), 4)}
    assert 0 in alphas and 255 in alphas              # see-through between and around them
    assert img.data == picture(objs).data and d.top_name == "Editor"


def test_export_image_as_a_jpeg_lies_on_the_slide_background_at_the_scale():
    pytest.importorskip("PIL.Image")
    d = star_and_circle()
    w, h = picture(d.session.selected()).size
    d.key("Alt+f", "e", "i", "Tab").type("e").key("Enter")                  # the list: into export/
    d.key("Tab", "Right", "Tab", "Down", "Enter")                             # scale 2x; format JPEG
    data = d.platform.files[DECKS + "/export/pitch-image.jpg"]
    assert jpeg.is_jpeg(data) and jpeg.size(data) == (2 * w, 2 * h)


def test_export_image_as_a_jpeg_without_pillow_says_so_and_writes_nothing(monkeypatch):
    d = star_and_circle()

    def missing(name):
        raise ImportError(name)

    monkeypatch.setattr(jpeg.importlib, "import_module", missing)
    before = dict(d.platform.files)
    d.key("Alt+f", "e", "i", "Tab", "Tab", "Tab", "Down", "Enter")           # name, list, scale, format
    box = d.app.stack.top
    assert isinstance(box, MessageBox) and "needs Pillow" in box.text
    assert d.platform.files == before


# -- C5. JPEG import ----------------------------------------------------------------------------------
def a_jpeg(w=64, h=48, color=(200, 40, 40), shaded=False):
    """A JPEG of one color, or (`shaded`) of many near it, as a photograph has."""
    pil = pytest.importorskip("PIL.Image")           # these tests make their JPEGs with Pillow
    out = io.BytesIO()
    img = pil.new("RGB", (w, h), color)
    if shaded:
        img.putdata([(color[0] + (3 * x) % 40 - 20, color[1] + (5 * y) % 40 - 20, color[2] + (7 * (x + y)) % 40 - 20)
                     for y in range(h) for x in range(w)])
    img.save(out, "JPEG", quality=95)
    return out.getvalue()


def test_c5_a_jpeg_is_listed_and_imports_as_a_photo_that_is_saved_as_a_png():
    d = F.with_a_file(a_jpeg(shaded=True))
    n = len(d.session.slide.objects)
    d.key("Ctrl+i")
    assert ("photo.jpg", "64x48") in d.app.stack.top.entries
    d.type("photo").key("Enter")
    assert d.top_name == "PhotoBox"                      # its colors are chosen first (test_photo.py)
    d.key("Enter")
    pic = d.session.selected()[0]
    assert d.top_name == "Editor" and len(d.session.slide.objects) == n + 1
    assert pic.KIND == "PHOTO" and (pic.w, pic.h) == (64, 48)
    px = [pic.shown_pixels().pixel(x, y) for x in range(25, 35) for y in range(15, 25)]
    r, g = (sum(c[i] for c in px) / len(px) for i in (0, 1))
    assert abs(r - 200) < 30 and abs(g - 40) < 30 and all(c[3] == 255 for c in px)  # all its colors: near it
    names = zipfile.ZipFile(io.BytesIO(pdeck.dumps(d.session.deck))).namelist()
    assert not [x for x in names if x.lower().endswith((".jpg", ".jpeg"))]    # a deck never needs Pillow
    assert pdeck.loads(pdeck.dumps(d.session.deck)) == d.session.deck


def test_c5_without_pillow_a_jpeg_says_what_is_missing_and_nothing_is_added(monkeypatch):
    d = F.with_a_file(a_jpeg())
    deck = d.session.deck

    def missing(name):
        raise ImportError(name)

    monkeypatch.setattr(jpeg.importlib, "import_module", missing)
    d.key("Ctrl+i")
    assert ("photo.jpg", "64x48") in d.app.stack.top.entries          # still listed, with its size
    d.type("photo")
    assert d.app.stack.top.preview() == (None, "needs Pillow")
    d.key("Enter")
    box = d.app.stack.top
    assert box.title == "CANNOT IMPORT"
    assert box.text == (f"photo.jpg is a JPEG, and Pixel Deck needs Pillow to read JPEG files. {jpeg.get_pillow()}, "
                        "then start Pixel Deck again, or convert the picture to PNG. Nothing was added.")
    assert "pip install" not in box.text
    d.key("Enter")
    assert d.session.deck == deck


def test_c5_a_jpeg_larger_than_the_slide_is_made_to_fit_and_can_be_a_background():
    d = F.with_a_file(a_jpeg(w=1280, h=720))
    d.right_click(4, 4).key("i")
    d.app.stack.top.cd(F.SPRITES)
    d.type("photo").key("Enter", "Enter")            # the file, then its colors
    bg = d.session.deck.slides[d.session.slide_no].background
    assert bg.asset.kind == "png" and bg.asset.size == (320, 180)     # 1/4 of its size: it fills the slide
    assert bg.file == F.SPRITES + "/photo.jpg"


def test_c5_a_damaged_jpeg_gives_the_usual_error():
    d = F.with_a_file(b"\xff\xd8\xff\xe0 not really")
    pytest.importorskip("PIL.Image")
    d.key("Ctrl+i").type("photo").key("Enter")
    assert "is not a PNG, GIF or JPEG file that Pixel Deck can read" in d.app.stack.top.text


# -- C14. A preview in the slide list -----------------------------------------------------------------
def test_c14_the_slide_list_previews_the_highlighted_slide_at_a_quarter_averaged():
    d = Driver().open_sample(2).key("Tab")
    box = d.app.stack.top
    frame = d.app.frame()
    pic, info = box.preview(d.session.deck.slides[2])
    assert (pic.w, pic.h) == (80, 45) and info == "1/4 averaged"
    slide = render_slide(d.session.deck.slides[2])

    def average(i, j):                                # of the 4x4 slide pixels it stands for
        block = [slide.get(4 * i + u, 4 * j + v) for v in range(4) for u in range(4)]
        return tuple(round(sum(p[c] for p in block) / 16) for c in range(3))
    blended = 0
    for j in range(45):
        for i in range(80):
            assert pic.pixel(i, j)[:3] == average(i, j), (i, j)
            blended += pic.pixel(i, j)[:3] not in [slide.get(4 * i + u, 4 * j + v)
                                                   for v in range(4) for u in range(4)]
    assert blended > 100                              # the dithered background, and every edge
    x, y, w, h = box.box
    from pixeldeck.editor.dialogs.slides import LIST_W, TOP
    px, py = x + LIST_W + (w - LIST_W - 80) // 2, y + TOP + 3
    shown = [(i, j) for j in range(45) for i in range(80)]
    assert all(frame.get(px + i, py + j) == pic.pixel(i, j)[:3] for i, j in shown)   # drawn beside the list
    d.key("Down")
    pic, _info = box.preview(d.session.deck.slides[3])
    frame = d.app.frame()
    assert all(frame.get(px + i, py + j) == pic.pixel(i, j)[:3] for i, j in shown)   # and follows the highlight


def block_average(img: Image, n: int, x0: int, y0: int, i: int, j: int):
    """The plain average of the n x n pixels of an opaque `img` that preview
    pixel (i, j) stands for, the blocks starting at (x0, y0)."""
    block = [img.pixel(x0 + n * i + u, y0 + n * j + v) for v in range(n) for u in range(n)]
    return tuple(round(sum(p[c] for p in block) / (n * n)) for c in range(3))


def test_c14_a_preview_made_smaller_is_whole_blocks_whatever_the_size():
    # 251 wide is no multiple of 3: each preview pixel is still exactly a 3x3
    # block, and the 2 columns left over are dropped, one at each side.
    from pixeldeck.editor.dialogs.files import preview_image
    w, h = 251, 150
    data = bytearray()
    for y in range(h):
        for x in range(w):
            data += bytes(((x * 37 + y * 11) % 256, (x * y) % 256, 255 * ((x + y) % 2), 255))
    img = Image(w, h, bytes(data))
    pic, k, n = preview_image(img, 87, 69)
    assert (pic.w, pic.h, k, n) == (83, 50, 1, 3)
    assert all(pic.pixel(i, j)[:3] == block_average(img, 3, 1, 0, i, j) for j in range(50) for i in range(83))


def test_c14_a_jpeg_preview_is_averaged_in_whole_blocks_too():
    # It was one pixel in every N, though its note said averaged.
    pil = pytest.importorskip("PIL.Image")
    w, h = 400, 300
    im = pil.new("RGB", (w, h))
    im.putdata([((x * 7) % 256, (y * 5) % 256, 255 * ((x + y) % 2)) for y in range(h) for x in range(w)])
    out = io.BytesIO()
    im.save(out, "JPEG", quality=95)
    data = out.getvalue()
    whole = jpeg.read(data)                            # the pixels as decoded
    pic = jpeg.read_preview(data, (87, 69))
    assert (pic.w, pic.h) == (80, 60)                  # 1/5
    assert all(abs(a - b) <= 1 for j in range(60) for i in range(80)
               for a, b in zip(pic.pixel(i, j)[:3], block_average(whole, 5, 0, 0, i, j)))
    d = Driver(files={f"{DECKS}/photo.jpg": data}).open_sample(0).key("Ctrl+i").type("photo")
    assert d.app.stack.top.preview()[1] == "400x300  1/5 averaged"


def test_c14_a_side_shorter_than_n_is_one_block_of_all_of_it():
    from pixeldeck.pixels.resample import reduced, whole_blocks
    assert whole_blocks(250, 3) == (83, 0, 3) and whole_blocks(251, 3) == (83, 1, 3)
    assert whole_blocks(2, 23) == (1, 0, 2)
    line = Image(2000, 2, bytes((200, 100, 0, 255)) * 2000 * 2)
    assert reduced(line, 23).size == (86, 1)


def test_c14_a_deck_of_one_slide_still_has_room_for_the_preview():
    d = Driver().key("r").drag((0, 0), (319, 179)).key("Tab")
    d.app.frame()
    x, y, w, h = d.app.stack.top.box
    assert h >= 18 + 45 + 22 and y >= 0
