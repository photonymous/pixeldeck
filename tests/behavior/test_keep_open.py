"""The color chooser kept open while the user works on the slide: its Keep
open check box, the drawing colors taking effect at once, a click on it or
`C` giving it the keys and a click on the slide or Enter giving them back,
following what `C` would color, one undo step for each visit to selected
objects, and where it steps aside (specification, section 8.1)."""

from dataclasses import replace

import pytest

from pixeldeck.doc.render import render_slide
from pixeldeck.doc.style import Style
from pixeldeck.editor.pickers.color import (ColorPicker, level_at,
                                            strip_box, swatch_spot, value_field)
from pixeldeck.editor.pickers.screen import PickFromScreen
from pixeldeck.editor.title import TitleMenu
from pixeldeck.pixels.events import KeyUp
from pixeldeck.ui import theme as T
from pixeldeck.ui.boxtext import head_box

from devtools.driver import Driver

pytestmark = pytest.mark.commit

CORAL, SKY = (255, 124, 92, 255), (80, 170, 230, 255)
FULL_H, KEPT_H = 121, 100


def colors(d=None, keep=None, recent=()):
    """The drawing colors chooser over slide 5 of the sample deck, opened
    with `C` by the Pencil, coral over sky. `keep`: "key", ticked with `K`
    (the keys stay its); "slide", ticked with `K` and then Enter (the keys
    are the slide's). `recent`: the deck's MOST RECENT row."""
    d = d or Driver()
    d.open_sample(4)
    d.open(replace(d.session.deck, recent=recent, custom=()), 4)
    d.session.style = Style(ink=CORAL)
    d.session.bg_ink = SKY
    d.key("p").move(250, 30).key("c")
    d.app.frame()
    p = d.app.stack.top
    assert isinstance(p, ColorPicker) and p.form == "pair" and not p.kept
    if keep in ("key", "slide"):
        d.key("k")
    if keep == "slide":
        d.key("Enter")
        assert p.asleep
    d.app.frame()
    return d, p


def tick(d, p):
    x, y, _w, _h = p.keep_box()
    d.click(x + 3, y + 3)
    d.app.frame()


def swatch(p, row, n):
    x, y = swatch_spot(p.box[0], p.box[1], row, n)
    return x + 3, y + 3


def strip(p, n, row):
    """The point on row `row` of the brightness (0) or alpha (1) strip,
    and the level it sets (`level_at`): a drag reaches its pixels' levels."""
    sx, sy, sw, _sh = strip_box(*p.box[:2], n)
    return sx + sw // 2, sy + row


def fg(d):
    return tuple(d.session.style.ink)


def in_front(d):
    return type(d.app.stack.front).__name__


def stroke(d, *pts):
    d.down(*pts[0])
    for pt in pts[1:]:
        d.move(*pt)
    return d.up(*pts[-1])


# -- the check box ----------------------------------------------------------------------------------
def test_the_check_box_starts_the_first_line_of_keys_and_k_ticks_it_which_keeps_the_chooser_open():
    d, p = colors()
    assert p.box[3] == FULL_H and d.app.stack.front is p
    spot = p.keep_box()
    d.key(*["Tab"] * 4, "Up", "Up")                        # the row of values: red is at 255; green, then
    d.key("Right", "Up")
    mixed = p.held[0]
    assert mixed != CORAL and fg(d) == CORAL               # not ticked: nothing changes before Enter
    d.key("k")
    d.app.frame()
    assert p.kept and d.app.keeps_colors and p.box[3] == KEPT_H
    assert p.keep_box() == spot                   # ticked, the check box has not moved
    assert fg(d) == mixed                                  # what was chosen so far is in use at once
    assert p.awake and d.app.stack.front is p              # ticked with a key, the keys stay its
    d.key("Enter")
    assert not p.closed and in_front(d) == "Editor" and fg(d) == mixed


def test_a_click_ticks_the_check_box_the_keys_staying_the_choosers_and_a_second_click_brings_the_whole_chooser_back():
    d, p = colors()
    tick(d, p)
    assert p.kept and p.awake and d.app.stack.front is p and p.box[3] == KEPT_H
    d.key("l")
    assert d.session.tool == "pencil"                      # the keys are the chooser's
    x, y = p.box[:2]
    d.click(x - 30, y + 50)                                # a click on the slide: the slide's
    d.key("l")
    assert p.asleep and d.session.tool == "line"
    tick(d, p)                                             # in the same place; again
    assert not p.kept and not d.app.keeps_colors and p.box[3] == FULL_H and d.app.stack.front is p
    d.key("p")
    assert d.session.tool == "line"                        # in front again: the keys are its
    d.key("Enter")
    assert p.closed and in_front(d) == "Editor"


# -- the mouse on it ------------------------------------------------------------------------------
def test_a_click_on_a_swatch_gives_the_brush_its_color_and_the_chooser_the_keys():
    recent = ((240, 200, 40), (60, 200, 120), (150, 60, 170))
    d, p = colors(keep="slide", recent=recent)
    d.click(*swatch(p, 0, 1))
    assert fg(d)[:3] == recent[1] and p.awake and d.app.stack.front is p and not p.closed
    d.key("Right")                                         # the arrows go along the swatches
    assert fg(d)[:3] == recent[2]
    d.key("+")                                             # a custom slot, not the tip
    assert d.session.deck.custom[0] == recent[2]
    x, y = p.box[:2]
    d.click(x - 30, y + 50)                                # a click on the slide: the keys are its
    tip = d.session.tip
    d.key("+")
    assert p.asleep and d.session.tip == tip + 1
    other = tuple(p.colors()[0][1][:3])                    # (the dot drawn put recent[2] first)
    d.click(*swatch(p, 0, 1), button=3)                    # the right button: the background
    assert tuple(d.session.bg_ink[:3]) == other and fg(d)[:3] == recent[2]


def test_a_drag_on_a_strip_is_the_choosers_wherever_the_pointer_goes():
    d, p = colors(keep="slide")
    before = d.session.deck
    d.down(*strip(p, 0, 6))
    assert max(fg(d)[:3]) == level_at(6)                   # in use while it is dragged
    below = p.box[1] + strip_box(*p.box[:2], 0)[1] - p.box[1] + 80
    d.move(20, below)                                      # far off the chooser, over the slide
    assert fg(d)[:3] == (0, 0, 0) and d.app.pointer_kind() == "arrow"
    d.up(20, below)
    assert p.dragging is None and p.awake and d.session.deck is before     # nothing was drawn
    d.key("Up")
    assert fg(d)[:3] != (0, 0, 0)                          # the arrows are the strip's


def test_a_press_on_the_chooser_draws_nothing_and_a_stroke_on_the_slide_passes_under_it():
    d, p = colors(keep="slide")
    x, y, w, h = p.box
    before = d.session.view
    d.click(x + 60, y + 58)                                # on the chooser, where nothing is
    assert d.session.view is before and d.app.editor.sketching is None
    stroke(d, (x - 30, y + 50), (x + 20, y + 50), (x + 60, y + 50), (x + 20, y + 80))
    shown = render_slide(d.session.slide)
    assert shown.get(x + 60, y + 50)[:3] == CORAL[:3]      # drawn under the chooser
    assert shown.get(x + 20, y + 80)[:3] == CORAL[:3]      # and let go there: the stroke ended
    assert not d.app.editor.tool.busy and p.color == CORAL


def test_the_pointer_is_an_arrow_over_the_chooser_and_the_tools_round_it():
    d, p = colors(keep="slide")
    x, y, w, h = p.box
    d.move(x + 60, y + 99)
    assert d.app.pointer_kind() == "arrow"
    d.move(x + 20, y + 3)
    assert d.app.pointer_kind() == "grab"                  # its heading drags it
    d.move(x - 30, y + 50)
    assert d.app.pointer_kind() == "tip"
    d.key("c")                                             # with the keys, too: a click there draws
    assert d.app.pointer_kind() == "tip"


def test_its_heading_drags_it_and_gives_it_the_keys_as_any_click_on_it_does():
    d, p = colors(keep="slide")
    x, y, w, h = p.box
    d.drag((x + 20, y + 3), (x - 20, y + 23))
    d.app.frame()
    assert p.box[:2] == (x - 40, y + 20) and p.awake


# -- the keys ---------------------------------------------------------------------------------------
def test_c_gives_the_chooser_the_keys_enter_gives_them_back_and_the_chooser_stays():
    d, p = colors(keep="slide")
    d.wheel(40, 120, -1)                                   # zoomed in, the arrows move the pointer
    d.key("Right")
    at = d.app.pointer_pos
    assert fg(d) == CORAL
    d.key("c")
    assert d.app.stack.find(ColorPicker) is p and p.awake and d.app.stack.front is p
    d.key(*["Tab"] * 4, "Right", "Down")                   # the row of values: green, one less
    assert fg(d) == (255, 123, 92, 255) and d.app.pointer_pos == at   # the chooser's, and in use at once
    d.key("Enter")
    assert not p.closed and p.asleep and in_front(d) == "Editor"
    d.key("Right")
    assert d.app.pointer_pos == (at[0] + 2, at[1]) and fg(d) == (255, 123, 92, 255)


def test_esc_with_the_keys_closes_it_and_reverts_the_drawing_colors_or_the_visit_and_keep_open_is_remembered():
    d, p = colors(keep="slide", recent=((240, 200, 40),))
    d.click(*swatch(p, 0, 0))                              # a color, then a stroke: kept, whatever comes
    x, y = p.box[:2]
    stroke(d, (x - 60, y + 50), (x - 30, y + 60))
    dipped = fg(d)
    assert dipped != CORAL and p.asleep
    d.key("c")
    d.key("Down", "Left", "Left", "x")
    assert fg(d) != dipped
    d.key("Esc")
    assert p.closed and fg(d) == dipped and tuple(d.session.bg_ink) == SKY and d.app.keeps_colors
    assert in_front(d) == "Editor" and d.app.stack.find(TitleMenu) is None
    rect = d.obj("rect")
    d.key("s").click(*d.pixel_of("rect"))
    steps = len(d.session.history.undo_stack)
    d.key("c")                                             # Keep open is remembered: kept, with the keys
    q = d.app.stack.top
    assert q is not p and q.kept and q.awake and not q.modal and q.form == "shape"
    d.key("o", "#").type("102030").key("Enter")
    assert d.session.slide.find(rect.id).style.ink == (16, 32, 48, 255) and d.obj("rect") == rect
    d.key("Esc")
    assert q.closed and d.session.slide.find(rect.id) == rect and len(d.session.history.undo_stack) == steps


def test_esc_on_the_slide_is_the_slides_and_the_chooser_steps_aside_for_the_title_menu():
    d, p = colors(keep="slide")
    d.key("Esc")
    assert not p.closed and isinstance(d.app.stack.top, TitleMenu)
    assert p.aside and not p.beside and p.regions() == []
    d.key("Esc")
    assert not p.aside and p.beside and in_front(d) == "Editor"


def test_a_click_on_the_slide_takes_the_keys_back_and_draws():
    d, p = colors(keep="key")
    x, y = p.box[:2]
    d.click(x - 30, y + 50)
    assert p.asleep and render_slide(d.session.slide).get(x - 30, y + 50)[:3] == CORAL[:3]


def test_a_value_clicked_is_typed_and_the_keys_stay_the_choosers_until_enter_gives_them_back():
    d, p = colors(keep="slide")
    fx, fy, fw, _fh = value_field(*p.box[:2], 1)
    d.click(fx + fw // 2, fy + 4)
    assert p.value == (1, "") and p.awake and d.app.stack.front is p
    d.type("64")
    assert fg(d)[1] == 64 and d.session.tool == "pencil"
    d.key("Enter")                                         # typing ends; the chooser keeps the keys
    assert p.value is None and p.awake and not p.closed
    d.key("Enter")                                         # and gives them back
    assert p.asleep and not p.closed and in_front(d) == "Editor"
    d.key("l")
    assert d.session.tool == "line"


def test_the_eyedropper_from_the_chooser_leaves_it_the_keys():
    d, p = colors(keep="slide")
    d.key("c", "e")
    assert isinstance(d.app.stack.top, PickFromScreen) and not p.beside
    d.click(*d.pixel_of("rect"))
    assert fg(d) != CORAL and p.awake and p.beside and d.app.stack.front is p


def test_space_previews_while_the_keys_are_the_slides_and_not_while_they_are_the_choosers():
    d, p = colors(keep="slide")
    d.key("Space")
    assert d.app.previewing
    d.app.handle(KeyUp("Space"))
    d.key("c", "Space")
    assert not d.app.previewing


# -- the colors, whatever changes them ----------------------------------------------------------------
def test_a_color_chosen_with_the_mouse_joins_the_most_recent_once_it_is_drawn_with():
    d, p = colors(keep="slide")
    d.down(*strip(p, 0, 6)).up(*strip(p, 0, 6))
    mixed = fg(d)
    assert max(mixed[:3]) == level_at(6) and d.session.deck.recent == ()
    x, y = p.box[:2]
    stroke(d, (x - 60, y + 50), (x - 30, y + 60))
    assert d.session.deck.recent[0] == mixed[:3]


# -- stepping aside ---------------------------------------------------------------------------------
def test_it_steps_aside_for_a_chooser_opened_from_a_box_which_has_no_check_box():
    d, p = colors(keep="slide")
    box = p.box
    d.key("s").click(*d.pixel_of("rect"))
    d.key("Alt+o", "l", "c")                               # Object > Outline..., then its color
    other = d.app.stack.top
    assert isinstance(other, ColorPicker) and other is not p and not other.keeps and p.aside
    kept_frame = d.frame()
    d.key("Esc", "Esc")
    assert d.app.stack.top is p and not p.aside and p.box == box and d.frame() != kept_frame


def test_it_is_there_after_presenting():
    d, p = colors(keep="slide")
    d.key("F5")
    assert d.app.mode == "present" and not p.closed
    d.key("Esc")
    assert d.app.mode == "editor" and d.app.stack.top is p and p.beside


def test_menus_open_over_it_and_it_stays():
    d, p = colors(keep="slide")
    d.key("Alt+t")
    assert type(d.app.stack.top).__name__ == "BarMenu" and p.beside and not p.aside
    d.key("Esc")
    assert d.app.stack.top is p


# -- what shows who has the keys ----------------------------------------------------------------------
def test_asleep_its_heading_has_no_band_and_its_one_line_names_c_awake_enter_and_esc():
    d, p = colors(keep="slide")
    c = d.app.frame()
    hx, hy, hw, _hh = head_box(p.box)
    assert c.get(hx + hw // 2, hy) == T.BG and p.keep_keys() == [("C", "colors")]
    d.key("c")
    c = d.app.frame()
    assert c.get(hx + hw // 2, hy) == T.TITLE_BG and p.keep_keys() == [("Enter", "ok"), ("Esc", "close")]
    d.key("#")
    assert p.keep_keys() == [("Enter", "ok"), ("Esc", "stop")]


def test_the_readout_keeps_clear_of_the_chooser():
    d, p = colors(keep="slide")
    x, y, w, h = p.box
    d.drag((x + 20, y + 3), (200, 80))                     # over the readout's home, bottom right
    d.app.frame()
    d.key("Enter", "l")                                             # the tool changes: the readout shows
    assert d.app.editor.status_shown() and d.app.editor.status_at != "se"


# -- following what `C` colors, and visits ---------------------------------------------------------------
def test_it_follows_what_c_would_color_and_colors_the_next_shape_or_a_text_object_being_typed():
    d, p = colors(keep="slide")
    rect = d.obj("rect")

    def shown():
        d.app.frame()
        return p.form, p.title

    assert shown() == ("pair", "COLORS")
    d.key("x")                                             # Swap colors, on the slide
    d.app.frame()
    assert p.held == [SKY, CORAL] and p.color == SKY
    rx, ry = d.pixel_of("rect")
    d.down(rx, ry, ctrl=True).up(rx, ry)                   # Ctrl+click takes a color
    d.app.frame()
    assert p.held[0] == fg(d) != SKY and p.color == fg(d)
    d.key("s").click(*d.pixel_of("rect"))
    assert shown() == ("shape", "INTERIOR COLOR") and p.held == [rect.style.ink, rect.style.fill] and p.asleep
    d.click(*d.pixel_of("arrow"))
    assert shown() == ("one", "LINE COLOR")
    d.click(*d.pixel_of("pen0"))
    assert shown() == ("pair", "COLORS")                   # a bitmap: the drawing colors
    d.click(300, 172).key("r")                             # nothing selected, the Rectangle tool
    assert shown() == ("shape", "INTERIOR COLOR") and p.target.session   # the next rectangle: filled with the
    assert p.held == [fg(d), d.session.bg_ink]                         # drawing colors
    steps = len(d.session.history.undo_stack)
    d.key("c", "i", "#").type("00FF00").key("Enter", "Enter")
    assert d.session.style.fill == (0, 255, 0, 255) and p.asleep and len(d.session.history.undo_stack) == steps
    d.drag((20, 150), (60, 175))
    assert d.session.slide.objects[-1].style.fill == (0, 255, 0, 255)
    d.key("t").click(300, 172).type("hi")
    assert shown() == ("one", "TEXT COLOR") and d.app.editor.typing is not None
    x, y = p.box[:2]
    d.click(x + 60, y + 58)                                # on the chooser: typing ends
    typed = d.session.selected_one()
    assert d.app.editor.typing is None and typed.text == "hi" and p.awake and p.target.of[0] == "selection"
    d.key("#").type("102030").key("Enter", "Enter")
    assert d.session.slide.find(typed.id).style.ink == (16, 32, 48, 255) and p.asleep


def test_each_visit_to_selected_objects_is_one_undo_step_with_its_most_recent_colors():
    recent = ((240, 200, 40), (60, 200, 120), (150, 60, 170))
    d, p = colors(keep="slide", recent=recent)
    rect, arrow = d.obj("rect"), d.obj("arrow")
    d.key("s").click(*d.pixel_of("rect"))
    steps = len(d.session.history.undo_stack)
    d.click(*swatch(p, 0, 0), button=3)
    d.click(*swatch(p, 0, 1), button=3)                    # two interiors tried: a preview only
    assert d.session.slide.find(rect.id).style.fill[:3] == recent[1] and d.obj("rect") == rect
    d.click(*d.pixel_of("arrow"))                          # the slide: kept before the click selects the line
    assert d.obj("rect").style.fill[:3] == recent[1] and d.session.deck.recent[0] == recent[1]
    d.app.frame()
    assert p.title == "LINE COLOR" and p.asleep
    color = tuple(p.colors()[0][2][:3])
    d.click(*swatch(p, 0, 2))
    d.key("Enter")                                         # kept, and the chooser stays open
    assert d.obj("arrow").style.ink[:3] == color and p.asleep and not p.closed
    assert len(d.session.history.undo_stack) == steps + 2
    d.key("Ctrl+z")
    assert d.obj("arrow") == arrow and d.obj("rect").style.fill[:3] == recent[1]
    d.key("Ctrl+z")
    assert d.obj("rect") == rect and recent[1] not in d.session.deck.recent[:1]
    d.app.frame()
    assert p.held == [rect.style.ink, rect.style.fill]     # it follows undo, which selected the rectangle
    d.click(*swatch(p, 0, 0))
    d.right_click(*d.pixel_of("arrow"))                    # the slide's menu: the visit is kept first
    assert d.obj("rect").style.fill[:3] == recent[0] and p.asleep and len(d.session.history.undo_stack) == steps + 1
    assert type(d.app.stack.top).__name__ == "ContextMenu"
