"""The color chooser's two rows of swatches (MOST RECENT and CUSTOM,
both kept with the deck), its values typed in, the
eyedropper on `E`, and boxes dragged partly off the screen (specification,
sections 8.1 and 12.3)."""

from dataclasses import replace

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.objects import Bitmap
from pixeldeck.doc.objects.frame import as_gif
from pixeldeck.doc.render import render_slide
from pixeldeck.editor.pickers.color import (CUSTOM, PAIR_STEP, PAIR_X, PAIR_Y, SWATCHES, row_name, strip_box,
                                            swatch_spot, value_field)
from pixeldeck.editor.pickers.screen import PickFromScreen
from pixeldeck.pixels.surface import Image
from pixeldeck.ui import theme as T
from pixeldeck.ui.boxtext import GRAB_KEPT, HEAD_H

from devtools.driver import Driver

pytestmark = pytest.mark.commit


def plain(d, slide=4):
    """The sample deck without recent or custom colors (it has some, for the screens)."""
    d.open_sample(slide)
    return d.open(replace(d.session.deck, recent=(), custom=()), slide)


def fill_chooser(d, slide=4):
    """The fill color chooser of slide 5's rectangle, drawn once so that it has its place."""
    plain(d, slide)
    d.click(*d.pixel_of("rect")).key("Alt+o", "n", "c")
    d.app.frame()
    return d.app.stack.top


def rect_fill(d, deck=None):
    deck = deck or d.session.view
    return deck.slides[4].find(d.ids("rect")[0]).style.fill


# -- the rectangle and the strips -------------------------------------------------------------------
def test_a_drag_on_the_rectangle_reaches_both_ends_of_hue_and_saturation_however_far_it_goes():
    from pixeldeck.editor.pickers.color import hs_box
    d = Driver()
    p = fill_chooser(d)
    fx, fy, fw, fh = hs_box(*p.box[:2])
    d.down(fx + fw // 2, fy + fh // 2, button=3)                     # the right button: the interior
    assert p.dragging is p.field and p.focus == "field"
    d.move(fx - 40, fy - 40)                                         # far beyond the top left
    assert p.hsv()[:2] == (0, 255) and rect_fill(d)[:3] == (p.hsv()[2], 0, 0)    # red, full
    d.move(fx + fw + 40, fy + fh + 40)                               # far beyond the bottom right
    assert p.hsv()[:2] == (360, 0)
    d.move(fx + fw + 40, fy - 40)                                    # far beyond the top right: pure red
    assert p.hsv()[:2] == (360, 255) and rect_fill(d)[:3] == (p.hsv()[2], 0, 0)
    d.up(fx + fw + 40, fy + fh + 40, button=3)
    assert p.dragging is None


def test_the_strips_reach_0_and_255_and_the_arrows_step_between():
    from pixeldeck.editor.pickers.color import strip_box
    d = Driver()
    p = fill_chooser(d)
    sx, sy, sw, sh = strip_box(*p.box[:2], 0)
    d.down(sx + 2, sy + sh - 3).move(sx + 2, sy + sh + 30).up(sx + 2, sy + sh + 30)   # dragged below: black
    assert p.hsv()[2] == 0 and p.color[:3] == (0, 0, 0) and p.focus == "brightness"
    d.key("Up")
    assert p.hsv()[2] == 1                                           # one step, finer than a pixel
    ax, ay, aw, ah = strip_box(*p.box[:2], 1)
    d.down(ax + 2, ay + 3).move(ax + 2, ay - 30).up(ax + 2, ay - 30)  # dragged above alpha: solid
    assert p.color[3] == 255 and p.focus == "alpha"
    d.key("Shift+Down")
    assert p.color[3] == 255 - 16


def test_the_arrows_step_hue_and_saturation_and_the_ring_moves_where_red_green_and_blue_round_the_same():
    d = Driver()
    p = fill_chooser(d)
    p.set((250, 250, 251, 255))                                      # nearly gray: a hue step is lost in 8 bits
    h, s, v = p.hsv()
    d.key("Right")
    assert p.hsv() == (h + 1, s, v) and p.color[:3] == (250, 250, 251)    # the chooser keeps its hue
    d.key("Shift+Up")
    assert p.hsv() == (h + 1, s + 16, v)


def test_a_gray_and_black_keep_the_hue_there_was_so_brightening_black_brings_the_color_back():
    d = Driver()
    p = fill_chooser(d)
    p.set_hsv(120, 200, 200)
    green = p.color[:3]
    d.key("Tab")                                                     # the brightness strip
    d.key(*["Shift+Down"] * 13)                                      # down to black
    assert p.color[:3] == (0, 0, 0) and p.hsv() == (120, 200, 0)
    d.key(*["Shift+Up"] * 12, *["Up"] * 8)                           # 192 + 8: back to 200
    assert p.color[:3] == green
    p.set((128, 128, 128, 255))                                      # a gray, from elsewhere (a swatch)
    assert p.hsv() == (120, 0, 128)                                  # no hue of its own: the ring stays


def test_the_values_row_takes_tab_after_the_strips_its_arrows_choose_and_change_a_channel():
    d = Driver()
    p = fill_chooser(d)
    names = []
    for _ in range(6):
        names.append(p.focus)
        d.key("Tab")
    assert names == ["field", "brightness", "alpha", "values", "swatches", "field"]
    d.key("Shift+Tab", "Shift+Tab", "Shift+Tab")                     # back to the values
    before = p.color
    d.key("Right", "Right", "Up")                                    # B, one more
    assert p.channel == 2 and p.color[2] == min(255, before[2] + 1)


# -- typing a value ------------------------------------------------------------------------------
def test_a_click_on_a_value_types_it_shown_at_once_and_enter_keeps_it_with_the_chooser_open():
    d = Driver()
    p = fill_chooser(d)
    fx, fy, fw, fh = value_field(*p.box[:2], 1)                      # G
    d.click(fx + fw // 2, fy + 4)
    assert p.value == (1, "") and p.channel == 1 and p.focus == "values"
    d.type("128")
    assert p.color[1] == 128 and rect_fill(d)[1] == 128              # shown on the slide at once
    d.type("9")                                                      # no fourth digit
    assert p.value == (1, "128")
    d.key("Enter")
    assert p.value is None and d.app.stack.top is p                  # typing ends; the chooser stays
    d.key("Enter")
    assert d.app.stack.top is d.app.editor and rect_fill(d, d.session.deck)[1] == 128


def test_a_value_over_255_cannot_be_typed_esc_puts_the_color_back_and_tab_goes_on():
    d = Driver()
    p = fill_chooser(d)
    before = p.color
    assert p.focus == "field" and p.channel == 0
    d.type("2")                                     # a digit while the rectangle has the keys: R typed
    assert p.value == (0, "2")
    d.type("6")                                     # 26 ...
    d.type("0")                                     # ... 260 would be too much
    assert p.value == (0, "26") and p.color[0] == 26
    d.key("Esc")
    assert p.value is None and p.color == before and d.app.stack.top is p
    d.type("7").key("Tab")                          # R kept, and G is typed next
    assert p.color[0] == 7 and p.value == (1, "")
    d.type("0").key("Shift+Tab")
    assert p.color[1] == 0 and p.value == (0, "")
    d.click(p.box[0] + 40, p.box[1] + 46)          # a click elsewhere (between G's and B's boxes) keeps what was typed
    assert p.value is None and p.color[:2] == (7, 0)


# -- the eyedropper -------------------------------------------------------------------------------------
def test_e_is_the_eyedropper_and_p_is_not():
    d = Driver()
    p = fill_chooser(d)
    d.key("p")
    assert d.app.stack.top is p and not p.hidden
    d.key("e")
    assert isinstance(d.app.stack.top, PickFromScreen) and p.hidden
    d.key("Esc")
    assert d.app.stack.top is p and not p.hidden


def test_the_eyedropper_shows_the_slide_alone_and_takes_the_color_seen_there():
    """Every box, the selection's marks and the readout step aside: over
    where the Text style box was, the screen is the slide, and a click there
    takes the slide's color, as Ctrl+click would."""
    d = Driver().open_sample(0)
    d.key("Ctrl+a", "Alt+o", "s")
    d.app.frame()                                    # placed when first drawn
    bx, by, bw, bh = d.app.stack.top.box
    assert (bx, by) != (0, 0)
    x, y = bx + bw // 2, by + bh // 2
    d.key("c")
    chooser = d.app.stack.top
    d.key("e").move(x, y)
    assert isinstance(d.app.stack.top, PickFromScreen)
    shown = render_slide(d.session.slide)
    frame = d.frame()
    for px, py in ((bx + 2, by + 2), (x, y + 20), (bx + bw - 3, by + bh - 3)):     # the box is gone
        o = 3 * (py * 320 + px)
        assert tuple(frame[o:o + 3]) == shown.get(px, py)[:3], (px, py)
    assert d.app.stack.top.pointer == "dropper"
    d.click(x, y)
    assert d.app.stack.top is chooser and chooser.color[:3] == shown.get(x, y)[:3]


def tag_and_pipette_clear(tag, mx, my):
    """The tag covers neither the pointer's tip nor the pipette, which runs
    12 pixels up and to the right of the tip."""
    x, y, w, h = tag
    return x + w <= mx or x > mx + 11 or y + h <= my - 11 or y > my


@pytest.mark.parametrize("mx, my", [(160, 90), (319, 90), (160, 179), (319, 179), (0, 179), (0, 0), (319, 0)])
def test_the_eyedropper_tag_moves_to_the_side_of_the_pointer_with_room_for_it(mx, my):
    """Near an edge or corner, the tag goes to the other side of the
    pointer instead of being pushed back over it, so every pixel shows."""
    from pixeldeck.pixels.surface import H, W
    d = Driver().open_sample(0)
    fill_chooser(d)
    d.key("e").move(mx, my)
    tag = d.app.stack.top.tag_box()
    x, y, w, h = tag
    assert 0 <= x and x + w <= W and 0 <= y and y + h <= H
    assert tag_and_pipette_clear(tag, mx, my)


def test_the_eyedropper_tag_is_below_and_right_of_the_tip_where_there_is_room():
    d = Driver().open_sample(0)
    fill_chooser(d)
    d.key("e").move(100, 100)
    x, y, w, h = d.app.stack.top.tag_box()
    assert (x + 1, y + 1) == (106, 106)


def test_the_eyedropper_hint_line_moves_to_the_top_when_the_pointer_comes_near():
    from pixeldeck.ui.widgets import hint_line_box
    from pixeldeck.editor.pickers.screen import HINTS, HINT_GAP
    d = Driver().open_sample(0)
    fill_chooser(d)
    d.key("e").move(160, 60)
    pick = d.app.stack.top
    assert pick.hint_at == "sw"
    d.move(4, 178)                                   # the bottom-left corner, under the hint line
    assert pick.hint_at == "nw"
    shown = render_slide(d.session.slide)
    frame = d.frame()
    bx, by, bw, bh = hint_line_box(HINTS, HINT_GAP)
    for px, py in ((bx + 1, by + 1), (bx + bw - 2, by + bh - 2)):     # the slide shows where it was
        o = 3 * (py * 320 + px)
        assert tuple(frame[o:o + 3]) == shown.get(px, py)[:3], (px, py)
    d.move(160, 120)                                 # 24 pixels clear of home: back home
    assert pick.hint_at == "sw"
    d.move(160, 60)
    assert pick.hint_at == "sw"


def test_the_eyedropper_hint_line_keeps_clear_of_the_tag():
    from pixeldeck.ui.widgets import hint_line_box
    from pixeldeck.editor.pickers.screen import HINTS, HINT_GAP
    d = Driver().open_sample(0)
    fill_chooser(d)
    bx, by, bw, bh = hint_line_box(HINTS, HINT_GAP)
    d.key("e").move(20, by - 22)                     # the pointer clear of the hint line, the tag near it
    pick = d.app.stack.top
    assert pick.hint_at == "nw"


# -- MOST RECENT -------------------------------------------------------------------------------------
def test_a_color_chosen_with_enter_goes_first_in_most_recent_kept_with_the_deck_and_undone_with_its_change():
    d = Driver()
    p = fill_chooser(d)
    assert p.colors()[0] == ()
    d.key("#").type("123456").key("Enter", "Enter")
    assert d.session.deck.recent == ((0x12, 0x34, 0x56),)
    d.key("Alt+o", "n", "c")
    d.app.frame()
    d.key("#").type("ABCDEF").key("Enter", "Esc")             # canceled: not remembered
    assert d.session.deck.recent == ((0x12, 0x34, 0x56),)
    d.key("Alt+o", "n", "c")
    d.app.frame()
    d.key("#").type("ABCDEF").key("Enter", "Enter")
    d.key("Alt+o", "n", "c")
    d.app.frame()
    d.key("#").type("123456").key("Enter", "Enter")           # chosen again: first again, once
    assert d.session.deck.recent == ((0x12, 0x34, 0x56), (0xAB, 0xCD, 0xEF))
    again = pdeck.loads(pdeck.dumps(d.session.deck))
    assert again.recent == d.session.deck.recent
    d.key("Ctrl+z")
    assert d.session.deck.recent == ((0xAB, 0xCD, 0xEF), (0x12, 0x34, 0x56))    # undone with the fill
    d.key("Ctrl+z", "Ctrl+z")
    assert d.session.deck.recent == () and not d.session.modified


def test_most_recent_holds_a_row():
    d = Driver()
    fill_chooser(d)
    d.key("Esc")
    for n in range(SWATCHES + 3):
        d.key("Alt+o", "n", "c")
        d.app.frame()
        d.key("#").type("0000%02X" % (n + 1)).key("Enter", "Enter")
    recent = d.session.deck.recent
    assert len(recent) == SWATCHES and recent[0] == (0, 0, SWATCHES + 3)


def test_a_drawing_color_joins_most_recent_once_something_drawn_in_it_is_kept():
    d = plain(Driver(), 0)
    d.key("l", "c")                                     # the Line tool, then the drawing colors
    d.app.frame()
    d.key("#").type("12AB34").key("Enter", "Enter")
    assert d.session.deck.recent == () and not d.session.modified    # chosen, not used yet
    d.drag((40, 40), (90, 60))                           # a line in it
    assert d.session.deck.recent == ((0x12, 0xAB, 0x34),)
    d.key("Ctrl+z")
    assert d.session.deck.recent == () and not d.session.modified    # undone with the line



@pytest.mark.parametrize("how", ["bitmap", "frame"])
def test_a_color_drawn_with_the_pencil_joins_most_recent_in_a_bitmap_and_in_a_gifs_frame(how):
    d = plain(Driver(), 0)
    s = d.session
    pic = Bitmap.from_image(Image(8, 8, b"\x00\x00\x00\xff" * 64), 40, 40, s.new_id())
    if how == "frame":
        pic = as_gif(pic).with_frames([pic.rgba] * 2, [100, 100])     # a GIF of one frame is a bitmap
    s.commit_slide(s.current.add(pic), {pic.id})
    if how == "frame":
        d.key("Alt+o", "i", "e", "m")                    # Edit frames
        assert d.app.editor.gif_editing is not None
    d.key("p", "c")
    d.app.frame()
    d.key("#").type("12AB34").key("Enter", "Enter")
    recent = d.session.deck.recent
    d.drag((42, 42), (45, 42))                           # a stroke in it
    assert d.session.deck.recent == ((0x12, 0xAB, 0x34),) + recent
    assert type(d.session.deck.slides[0].find(pic.id)) is type(pic)
    d.key("Ctrl+z")
    assert d.session.deck.recent == recent               # undone with the stroke

# -- CUSTOM -------------------------------------------------------------------------------------------
def click_slot(d, p, row, n):
    """A click on a swatch, with the button that sets the color selected
    (the right button for an interior or a background)."""
    x, y = swatch_spot(*p.box[:2], row, n)
    d.click(x + 3, y + 3, button=3 if p.which == 1 else 1)


def test_a_click_on_an_empty_custom_slot_puts_the_color_there_and_edits_it():
    d = Driver()
    p = fill_chooser(d)
    start = p.color[:3]
    click_slot(d, p, CUSTOM, 5)                                      # any slot, not only the first
    assert d.session.deck.custom == (None,) * 5 + (start,) and p.editing == 5
    assert d.session.modified
    d.key("#").type("FF0000").key("Enter")                           # what is mixed next goes into it
    assert d.session.deck.custom[5] == (255, 0, 0)
    click_slot(d, p, CUSTOM, 5)                                      # a second click lets it go
    assert p.editing is None
    d.key("#").type("00FF00").key("Enter")
    assert d.session.deck.custom[5] == (255, 0, 0)                   # and it keeps its color
    assert rect_fill(d)[:3] == (0, 255, 0)
    d.key("Enter")
    assert d.session.deck.custom == (None,) * 5 + ((255, 0, 0),)     # kept with the deck
    assert pdeck.loads(pdeck.dumps(d.session.deck)).custom == d.session.deck.custom


def test_a_palette_is_built_slot_first_or_color_first():
    d = Driver()
    d.key("c")
    d.app.frame()
    p = d.app.stack.top
    for n, code in enumerate(("FF0000", "00FF00")):                  # choose the slot, then mix
        click_slot(d, p, CUSTOM, n)
        d.key("#").type(code).key("Enter")
    click_slot(d, p, CUSTOM, 1)                                      # let the last one go
    d.key("#").type("0000FF").key("Enter", "+")                      # mix, then + puts it in the first empty slot
    assert d.session.deck.custom == ((255, 0, 0), (0, 255, 0), (0, 0, 255)) and p.editing == 2


def test_a_click_on_a_filled_slot_takes_its_color_and_the_sliders_edit_it():
    d = Driver()
    plain(d).session.set_custom([(10, 20, 30), None, (200, 100, 50)])
    d.click(*d.pixel_of("rect")).key("Alt+o", "n", "c")
    d.app.frame()
    p = d.app.stack.top
    assert row_name(CUSTOM, p.editing) == "CUSTOM"
    click_slot(d, p, CUSTOM, 2)
    assert p.color[:3] == (200, 100, 50) and p.editing == 2
    assert row_name(CUSTOM, p.editing) == "EDITING SLOT 3"           # the row's name says so
    assert p.slot_keys() == [("Del", "delete")]
    fx, fy, fw, _fh = value_field(*p.box[:2], 0)
    d.click(fx + 4, fy + 4).type("7").key("Enter")                   # R typed
    assert d.session.deck.custom[2] == (7, 100, 50)
    click_slot(d, p, CUSTOM, 0)                                      # another slot: that one is edited
    assert p.editing == 0 and p.color[:3] == (10, 20, 30) and d.session.deck.custom[2] == (7, 100, 50)
    d.session.deck = replace(d.session.deck, recent=((1, 2, 3),))
    click_slot(d, p, 0, 0)                                           # a MOST RECENT swatch: editing ends
    assert p.editing is None and d.session.deck.custom[0] == (10, 20, 30)


def test_esc_leaves_the_custom_slots_as_they_are():
    d = Driver()
    p = fill_chooser(d)
    before = rect_fill(d)
    d.key("#").type("FF0000").key("Enter")
    click_slot(d, p, CUSTOM, 0)
    d.key("Esc")                                                     # the fill goes back; the slot stays
    assert rect_fill(d) == before and d.session.deck.custom == ((255, 0, 0),)
    assert d.session.modified


def test_an_empty_slot_reached_by_the_arrows_fills_as_the_color_is_mixed_with_the_keys_elsewhere():
    d = Driver()
    p = fill_chooser(d)
    d.session.set_custom([(10, 20, 30)])
    d.key(*["Tab"] * 4, "Down")                                      # the swatches, down to CUSTOM
    assert p.swatches.row == CUSTOM and p.color[:3] == (10, 20, 30) and p.editing == 0
    d.key("Right", "Right", "Right")                                 # across empty slots: none is filled
    assert p.editing == 3 and d.session.deck.custom == ((10, 20, 30),)
    assert p.slot_keys() == [("+", "assign")]
    d.key("Shift+Tab", "Up")                                         # the row of values: R up by one
    assert p.focus == "values" and d.session.deck.custom == ((10, 20, 30), None, None, (11, 20, 30))
    sx, sy = swatch_spot(*p.box[:2], CUSTOM, 3)
    assert d.app.frame().get(sx - 1, sy - 1) == T.HOT                # still ringed, the keys elsewhere
    d.key("Tab")                                                     # back on the swatches: on that slot
    assert p.swatches.row == CUSTOM and p.swatches.index == 3 and p.color[:3] == (11, 20, 30)
    d.key("Right")
    assert p.editing == 4 and d.session.deck.custom[3] == (11, 20, 30)


def test_plus_assigns_and_del_deletes_wherever_the_keys_are():
    d = Driver()
    p = fill_chooser(d)
    d.session.set_custom([(10, 20, 30)])
    d.key("#").type("123456").key("Enter", "+")                      # nothing edited: the first empty slot
    assert d.session.deck.custom == ((10, 20, 30), (0x12, 0x34, 0x56)) and p.editing == 1
    assert p.focus != "swatches"
    d.key("Del")
    assert d.session.deck.custom == ((10, 20, 30),) and p.editing is None
    d.key("#").type("ABCDEF").key("Enter")
    assert d.session.deck.custom == ((10, 20, 30),)                  # deleted, it edits nothing


def test_only_the_slot_being_edited_is_ringed():
    d = Driver()
    p = fill_chooser(d)
    d.session.set_custom([(10, 20, 30), (10, 20, 30)])
    click_slot(d, p, CUSTOM, 0)
    frame = d.app.frame()
    for n, ink in ((0, T.HOT), (1, T.EDGE)):                         # the same color twice, ringed once
        sx, sy = swatch_spot(*p.box[:2], CUSTOM, n)
        assert frame.get(sx + 1, sy - 1) == ink                         # the top of its ring
    assert p.slot_keys() == [("Del", "delete")]


def test_switching_outline_and_fill_ends_editing_a_slot():
    d = Driver()
    p = fill_chooser(d)
    d.session.set_custom([(10, 20, 30)])
    click_slot(d, p, CUSTOM, 0)
    assert p.editing == 0
    d.key("o")
    assert p.editing is None
    d.key("#").type("00FF00").key("Enter")
    assert d.session.deck.custom[0] == (10, 20, 30)


# -- the drawing colors ---------------------------------------------------------------------------
def test_a_value_typed_after_the_back_square_is_chosen_changes_the_background():
    d = plain(Driver())
    d.key("Alt+t", "c")
    d.app.frame()
    p = d.app.stack.top
    bx, by = p.box[:2]
    d.click(bx + PAIR_X + PAIR_STEP + 12, by + PAIR_Y + PAIR_STEP + 12)      # the square behind
    assert p.which == 1
    fore = p.held[0]
    fx, fy, fw, _fh = value_field(bx, by, 0)
    d.click(fx + fw // 2, fy + 4).type("9").key("Enter")             # a click on R's value, and a 9
    assert p.which == 1 and p.held[1][0] == 9 and p.held[0] == fore
    d.click(bx + 30, by + 46)                                        # between R's and G's boxes: no square chosen
    assert p.which == 1
    sx, sy, _sw, _sh = strip_box(bx, by, 0)
    d.click(sx + 2, sy)                                              # the left button: the color selected, the background
    assert p.which == 1 and max(p.held[1][:3]) == 255 and p.held[0] == fore


def test_a_drawing_color_undone_with_its_first_stroke_joins_most_recent_with_the_next():
    d = plain(Driver())
    d.key("Alt+t", "c", "#").type("12AB34").key("Enter", "Enter", "p")
    d.drag((40, 40), (90, 60))
    assert d.session.deck.recent[0] == (0x12, 0xAB, 0x34)
    d.key("Ctrl+z")
    assert (0x12, 0xAB, 0x34) not in d.session.deck.recent
    d.drag((40, 40), (90, 60))                                       # drawn with again: it joins again
    assert d.session.deck.recent[0] == (0x12, 0xAB, 0x34)
    d.key("Ctrl+z", "Ctrl+y")
    assert d.session.deck.recent[0] == (0x12, 0xAB, 0x34)


def test_esc_from_a_typed_value_leaves_a_hollow_fill_as_it_was():
    d = Driver()
    d.open_sample(4)
    d.click(*d.pixel_of("rect")).key("Alt+o", "n", "c")
    d.app.frame()
    p = d.app.stack.top
    p.held[p.which] = p.starts[p.which] = None                       # as for a fill that is not there
    d.key("5", "Esc")
    assert p.unset


def test_custom_colors_belong_to_the_deck_and_a_deck_without_them_reads_as_before():
    d = Driver()
    p = fill_chooser(d)
    click_slot(d, p, CUSTOM, 2)
    d.key("Enter")
    deck = d.session.deck
    saved = pdeck.to_json(deck)
    assert saved["custom"] == [None, None, "#%02X%02X%02X" % deck.custom[2]] and "recent" not in saved
    d.key("Ctrl+n")
    assert d.app.stack.top is not d.app.editor                       # unsaved changes: the custom color


# -- partly off the screen ------------------------------------------------------------------------
def test_a_box_is_dragged_partly_off_the_screen_keeping_enough_heading_to_take_hold_of():
    d = Driver()
    p = fill_chooser(d)
    x, y, w, h = p.box
    d.drag((x + 20, y + 5), (x + 20 - 400, y + 5 + 400))            # far down and to the left
    nx, ny = p.box[:2]
    assert nx == GRAB_KEPT - w and ny == 180 - HEAD_H - 2
    d.app.frame()
    assert p.box[:2] == (nx, ny)                                     # drawn there, not pulled back
    hx = nx + w - 5                                                   # the grip: still on the screen
    d.drag((hx, ny + 5), (hx + 100, ny + 5 - 400))                   # and back, up to the top
    assert p.box[:2] == (nx + 100, 0)


def test_a_dialog_dragged_partly_off_opens_wholly_on_the_screen_again():
    d = Driver().open_sample(2)
    d.key("Tab")
    p = d.app.stack.top
    d.app.frame()
    hx, hy, hw, _ = p.heading()
    d.drag((hx + 10, hy + 3), (hx + 10 + 300, hy + 3))
    spot = p.box[:2]
    assert spot[0] == 320 - GRAB_KEPT
    d.key("Esc", "Tab")
    d.app.frame()
    x, y, w, h = d.app.stack.top.box                                 # as near as it can be, all of it seen
    assert (x, y) == (320 - w - 1, spot[1])
    d.drag((x + 10, y + 3), (x + 40, y + 3))                         # and it is dragged off again
    assert d.app.stack.top.box[0] == x + 30


def test_a_question_left_in_a_corner_is_asked_in_full_the_next_time():
    d = Driver().open_sample(4, modified=True)
    d.key("Ctrl+n")
    d.app.frame()
    x, y, w, h = d.app.stack.top.box
    d.drag((x + 30, y + 3), (x + 430, y + 403))
    assert d.app.stack.top.box[:2] == (320 - GRAB_KEPT, 180 - HEAD_H - 2)
    d.key("Esc", "Ctrl+n")
    d.app.frame()
    x, y, w, h = d.app.stack.top.box
    assert 0 < x and x + w < 320 and 0 < y and y + h < 180
