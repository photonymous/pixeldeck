"""Boxes that keep out of the way of what they change: a
chooser opens clear of what it changes, its heading drags it (the dialogs'
too), the Outline box holds a line's or a shape's outline in one place,
and the Text style box a text's color, font, scale and alignment."""

from dataclasses import replace

import pytest

from pixeldeck.doc.objects.base import FILL
from pixeldeck.doc.style import NO_COLOR
from pixeldeck.editor.pickers.color import CUSTOM, PAIR_STEP, PAIR_X, PAIR_Y, ColorPicker, hs_box, hsv_rgb, none_swatch
from pixeldeck.editor.menus import ContextMenu
from pixeldeck.editor.pickers.outline import OutlineBox
from pixeldeck.editor.pickers.text import TextBox
from pixeldeck.pixels import font as fonts
from pixeldeck.editor.placing import box_spot, covered
from pixeldeck.ui import theme as T
from pixeldeck.ui.boxtext import head_box

from devtools.driver import Driver

pytestmark = pytest.mark.commit


def center(box):
    x, y, w, h = box
    return x + w // 2, y + h // 2


def screen_box(d, tag):
    return d.app.editor.view.box(d.obj(tag).box())


# -- 1. opening clear of what it changes ---------------------------------------------------
@pytest.mark.parametrize("tag, keys, pointer", [("circle", "nc", (210, 50)), ("arrow", "lc", (60, 40)),
                                                ("circle", "l", (210, 50)), ("star", "nd", (280, 60))])
def test_a_box_opens_near_the_pointer_but_covers_none_of_what_it_changes(tag, keys, pointer):
    d = Driver().open_sample(4).click_on(tag).move(*pointer)
    d.key("Alt+o", *keys)
    p = d.opened()
    assert covered(p.box, screen_box(d, tag)) == 0


def test_with_no_clear_place_it_takes_the_one_that_covers_least():
    # The rectangle, made large, is too big for the color chooser to miss
    # anywhere: it covers a corner of it, less than it would at the pointer.
    d = Driver().open_sample(4)
    r = d.obj("rect")
    d.session.commit_slide(d.session.current.replace_obj(replace(r, x=40, y=35, w=240, h=110)))
    d.click(45, 40).move(130, 50).key("Alt+o", "n", "c")
    p = d.opened()
    rect = screen_box(d, "rect")
    at_pointer = (130, 180 - 1 - p.box[3], p.box[2], p.box[3])
    assert 0 < covered(p.box, rect) < covered(at_pointer, rect)
    assert box_spot(100, 50, (40, 40), [(0, 0, 320, 180)]) == (40, 40)   # all covered alike: stays put


def test_nothing_to_keep_clear_leaves_it_at_the_pointer():
    assert box_spot(100, 50, (40, 30), []) == (40, 30)
    assert box_spot(100, 50, (300, 170), []) == (219, 129)         # moved onto the screen


# -- 2. the heading drags it -------------------------------------------------------------------
def test_the_heading_drags_the_box_and_it_opens_there_again_until_the_program_quits():
    d = Driver().open_sample(4).click_on("circle").move(250, 60)
    d.key("Alt+o", "l")
    p = d.opened()
    x, y = p.box[:2]
    d.move(x + 100, y + 5)
    assert d.app.pointer_kind() == "grab"                 # four arrows over the heading
    d.drag((x + 100, y + 5), (101, 86))
    assert p.box[:2] == (1, 81)
    assert d.app.pointer_kind() == "grab"                 # still on it
    d.move(1 + 60, 81 + 40)
    assert d.app.pointer_kind() == "arrow"                # off it
    d.key("Esc", "Esc").click_on("arrow").move(250, 20).key("Alt+o", "l")
    again = d.opened()
    assert isinstance(again, OutlineBox) and again is not p
    assert again.box[:2] == (1, 81)                       # where it was put, the arrow being clear of it


def test_dragging_the_heading_changes_nothing_in_the_box():
    d = Driver().open_sample(4)
    d.session.style = d.session.style.with_(ink=(255, 214, 64))
    d.session.color_last = 1
    d.key("Alt+t", "c")
    p = d.opened()
    assert p.which == 1                                 # the background is being changed
    before = list(p.held)
    x, y = p.box[:2]
    d.drag((x + 30, y + 5), (x + 10, y + 5))            # a left press elsewhere would set the background
    assert (p.which, p.held) == (1, before)
    assert p.box[:2] == (x - 20, y)


def test_the_dithers_color_keys_in_its_heading_are_still_clicked():
    d = Driver().open_sample(2).click_on("bar2").move(8, 30).key("Alt+o", "n", "d")
    p = d.opened()
    x, y = p.box[:2]
    d.click(x + 50 + 15, y + 5)                         # G's swatch
    assert isinstance(d.app.stack.top, ColorPicker)


def test_the_help_pointer_explains_the_heading():
    d = Driver().open_sample(4).click_on("rect").key("Alt+o", "n", "c")
    p = d.opened()
    hx, hy, _w, _h = head_box(p.box)
    assert d.app.thing_at(hx + 50, hy + 3)[0] == "box.heading"
    assert d.app.thing_at(hx + 50, hy + 40)[0] == "picker.color"
    d = Driver().open_sample(4).key("?")
    d.right_click(*d.pixel_of("rect"))                  # the right-click menu opens beneath the help pointer
    menu = d.app.stack.find(ContextMenu)
    assert d.top_name == "HelpPointer" and d.app.pointer_kind() == "help"
    d.app.frame()
    x, y = menu.box[:2]
    hx, hy, _w, _h = menu.heading()
    d.click(hx + 20, hy + 3)                            # its heading is explained, not dragged
    assert d.top_name == "HelpBox"
    assert menu.box[:2] == (x, y) and not menu.closed


# -- 6. the dialogs move by their headings too ----------------------------------------------
DIALOGS = {                     # how each opens, on slide 3 of a sample deck with changes
    "FileDialog": ("Ctrl+o",),
    "SlideList": ("Tab",),
    "MessageBox": ("Ctrl+n",),  # Save, Discard or Cancel
    "PreferencesBox": ("Alt+f", "p"),
}


@pytest.mark.parametrize("kind", list(DIALOGS))
def test_a_dialog_opens_in_the_middle_its_heading_drags_it_and_it_opens_there_again(kind):
    d = Driver().open_sample(2, modified=True)
    d.key(*DIALOGS[kind])
    p = d.opened()
    assert type(p).__name__ == kind
    x, y, w, h = p.box
    assert abs(x + w // 2 - 160) <= 1 and abs(y + h // 2 - 90) <= 5      # the middle, as before
    hx, hy, hw, _hh = p.heading()
    d.move(hx + hw // 2, hy + 3)
    assert d.app.pointer_kind() == "grab"
    assert d.app.thing_at(hx + hw // 2, hy + 3)[0] == "box.heading"
    d.drag((hx + hw // 2, hy + 3), (hx + hw // 2 - 3, hy + 3 + 20))
    assert p.box[:2] == (x - 3, y + 20) and d.app.stack.top is p          # moved, and nothing chosen
    d.key("Esc")
    assert d.app.stack.top is d.app.editor
    d.key(*DIALOGS[kind])
    again = d.opened()
    assert again is not p and again.box[:2] == (x - 3, y + 20)


def test_the_file_dialogs_share_one_place_and_a_drag_never_picks_a_file():
    d = Driver().open_sample(2)
    d.key("Ctrl+o")
    p = d.opened()
    chosen = p.selected
    hx, hy = p.heading()[:2]
    d.drag((hx + 40, hy + 3), (hx + 10, hy + 3 + 30))
    assert p.selected == chosen and d.app.stack.top is p
    spot = p.box[:2]
    d.key("Esc").key("Alt+f", "i")                       # Import: the same file list
    assert d.opened().box[:2] == spot


def test_a_question_dragged_out_of_the_way_still_answers_by_its_keys():
    d = Driver().open_sample(2, modified=True)
    d.key("Ctrl+n")
    p = d.opened()
    hx, hy = p.heading()[:2]
    d.drag((hx + 30, hy + 3), (hx + 30, hy + 3 - 40))
    d.key("d")                                            # Discard
    assert d.app.stack.top is d.app.editor and d.session.path is None


# -- 3. the Outline box -------------------------------------------------------------------------
def test_the_outline_box_sets_width_dashes_and_arrows_as_one_step_shown_at_once():
    d = Driver().open_sample(4)
    line = d.obj("arrow")
    d.click_on("arrow").key("Alt+o", "l")
    p = d.opened()
    assert isinstance(p, OutlineBox) and p.title == "LINE"
    assert p.rows == ["color", "width", "dashes", "arrows"] and line.style.arrows_name() == "end"
    d.key("Right", "Right", "d", "Right", "Right", "a", "Right", "Right")   # 2 to 4 px, dashed, End to Start to Both
    shown = d.session.slide.find(line.id).style
    assert (shown.width, shown.dash, shown.arrow_start, shown.arrow_end) == (4, (4, 3), True, True)
    assert d.obj("arrow") == line                        # not kept yet
    d.key("Enter")
    kept = d.obj("arrow").style
    assert (kept.width, kept.dash, kept.arrow_start, kept.arrow_end) == (4, (4, 3), True, True)
    d.key("Ctrl+z")
    assert d.obj("arrow") == line                        # one undo step


def test_esc_puts_back_everything_the_outline_box_changed():
    d = Driver().open_sample(4)
    before = d.session.deck
    d.click_on("circle").key("Alt+o", "l", *["Right"] * 4, "d", "Right")
    assert d.opened().rows == ["color", "width", "dashes"]        # a circle has no arrow ends
    d.key("Esc")
    assert d.session.view == before and d.session.deck == before


def test_on_several_objects_only_what_was_changed_is_set():
    d = Driver().open_sample(4)
    d.drag((183, 100), (312, 161))                      # three shapes
    objs = d.session.selected()
    widths = {o.id: o.style.width for o in objs}
    d.key("Alt+o", "l", "d", "Right", "Enter")          # dotted, nothing else
    after = {o.id: o.style for o in d.session.selected()}
    assert all(st.dash == (1, 2) for st in after.values())
    assert {i: st.width for i, st in after.items()} == widths


def test_its_color_is_the_shape_chooser_for_a_shape_and_esc_there_puts_the_color_back():
    d = Driver().open_sample(4)
    rect = d.obj("rect")
    d.click_on("rect").key("Alt+o", "l", "c")
    assert isinstance(d.app.stack.top, ColorPicker) and d.app.stack.top.form == "shape" and d.app.stack.top.which == 0
    d.key("Right", "Esc")
    box = d.app.stack.top
    assert isinstance(box, OutlineBox) and box.values["ink"] == rect.style.ink and not box.touched
    d.key("Down", "Space")                                     # on the Width row: nothing to open
    assert d.app.stack.top is box
    d.key("Up", "Space")                                       # on the Color row: its chooser
    assert isinstance(d.app.stack.top, ColorPicker) and d.app.stack.top.form == "shape"
    d.key("Esc", "Enter")
    assert d.obj("rect") == rect


def test_a_click_chooses_in_a_row_and_on_the_color_or_its_hex_code_opens_its_chooser():
    d = Driver().open_sample(4).click_on("arrow").key("Alt+o", "l")
    p = d.opened()
    x, y, w, h = p.cells[("width", 5)]
    d.click(x + w // 2, y + h // 2)
    assert p.values["width"] == 6 and p.rows[p.row] == "width"
    x, y, w, h = p.cells[("color", 0)]
    d.click(x + 3, y + 3)
    q = d.app.stack.top
    assert type(q) is ColorPicker and q.title == "LINE COLOR" and q.typed is None
    d.key("Esc")
    d.click(*center(p.cells[("color", "hex")]))               # the hex code: typed at once
    q = d.app.stack.top
    assert type(q) is ColorPicker and q.typed == ""
    d.type("102030").key("Enter", "Enter")
    assert d.app.stack.top is p and p.values["ink"] == (16, 32, 48, 255)


def test_in_the_gradient_box_clicks_act_on_colors_and_buttons():
    d = Driver().open_sample(0)
    d.key("Alt+s", "b", "g")
    p = d.opened()
    colors = len(p.colors)
    d.click(*center(p.cells[("stop0", 0)]))                   # a color's swatch: its color chooser
    assert p.row == 0 and d.app.stack.top.title == "COLOR 1" and d.app.stack.top.typed is None
    d.key("Esc")
    d.click(*center(p.cells[("stop1", "hex")]))               # its hex code: typed at once
    assert d.app.stack.top.title == "COLOR 2" and d.app.stack.top.typed == ""
    d.type("102030").key("Enter", "Enter")
    assert d.app.stack.top is p and p.colors[1][:3] == (16, 32, 48)

    def button(n):                                            # Color, Add or Remove: they move as colors come and go
        d.app.frame()
        return center(p.buttons(*p.box[:2])[n])

    d.click(*button(1))
    assert len(p.colors) == colors + 1 and p.row == 2 and p.colors[2] == p.colors[1]
    d.click(*button(2))
    assert len(p.colors) == colors
    d.click(*button(0))
    assert d.app.stack.top.title == f"COLOR {p.row + 1}"
    d.key("Esc")
    d.click(*center(p.cells[("checks", 1)]))                  # Smooth checked: Bands is gray
    assert p.values["smooth"] and p.is_gray("bands")
    d.click(*center(p.cells[("checks", 0)]))                  # Dither unchecked
    assert not p.values["dither"] and p.values["smooth"]
    d.click(*center(p.cells[("angle", -1)]))
    assert p.values["angle"] == 255


def test_the_gradient_box_keys_step_colors_bands_and_angle_and_add_and_remove_colors():
    d = Driver().open_sample(0)
    red, green = (200, 0, 0), (0, 200, 0)
    d.session.deck = replace(d.session.deck, recent=(red, green), custom=())
    d.key("Alt+s", "b", "g")
    p = d.opened()
    colors = len(p.colors)
    assert p.rows == [f"stop{n}" for n in range(colors)] + ["bands", "angle", "checks"] and p.values["angle"] == 270
    d.key("Right")                                            # the first color: the first swatch color
    assert p.colors[0] == red + (255,)
    d.key("a", "Right")                                       # a second red, stepped to green
    assert p.colors[:2] == [red + (255,), green + (255,)] and p.row == 1
    d.key("End")                                              # the last row: Dither and Smooth
    assert p.rows[p.row] == "checks" and p.check == 0
    d.key("Up", "Right", "Right")                             # Angle: 270 to 300
    assert p.values["angle"] == 300
    d.key("Up", "Left", "Left", "Left", "Left", "Left")       # Bands: 5 to 1, and no fewer
    assert p.values["bands"] == 1
    d.key("+", "+")
    assert p.values["bands"] == 3
    d.key("Home", "Del")                                      # the first color removed
    assert len(p.colors) == colors and p.colors[0] == green + (255,)
    d.key("Enter")
    ramp = d.session.slide.background.ramp
    assert (ramp.colors[0], ramp.bands, ramp.angle, ramp.smooth, ramp.dither) == (green + (255,), 3, 300, False, True)


def test_the_gradient_box_checks_dither_and_smooth_with_the_keys():
    d = Driver().open_sample(0)
    d.key("Alt+s", "b", "g")
    p = d.opened()
    d.key("End", "Space")                                     # Dither unchecked
    assert (p.values["dither"], p.values["smooth"]) == (False, False)
    d.key("Right", "Space")                                   # Smooth checked
    assert (p.values["dither"], p.values["smooth"], p.check) == (False, True, 1)
    d.key("Home", "d")                                        # D goes to Dither's check box
    assert p.rows[p.row] == "checks" and p.check == 0
    d.key("Space", "Enter")
    ramp = d.session.slide.background.ramp
    assert ramp.dither and ramp.smooth


def test_the_gradient_angle_steps_by_15_degrees_wrapping_around():
    from pixeldeck.editor.pickers.gradient import stepped_angle
    assert [stepped_angle(a, 1) for a in (0, 100, 345, 359)] == [15, 105, 0, 0]
    assert [stepped_angle(a, -1) for a in (0, 100, 105, 15)] == [345, 90, 90, 0]


def test_an_old_gradient_is_drawn_as_saved_until_the_box_changes_it():
    from pixeldeck.doc.background import GradientBg
    d = Driver().open_sample(0)
    old = GradientBg(((0, (9, 9, 9)), (40, (200, 0, 0)), (179, (0, 0, 200))), 5)
    d.session.commit(d.session.base.with_slide(0, replace(d.session.slide, background=old)))
    d.key("Alt+s", "b", "g")
    p = d.opened()
    assert [c[:3] for c in p.colors] == [(9, 9, 9), (200, 0, 0), (0, 0, 200)]
    d.key("Enter")                                            # nothing changed: kept as it was
    assert d.session.slide.background == old
    d.key("Alt+s", "b", "g", "End", "Space", "Esc")             # changed, then put back
    assert d.session.slide.background == old
    d.key("Alt+s", "b", "g", "c").key("Esc", "Enter")         # the color chooser canceled: nothing changed
    assert d.session.slide.background == old
    d.key("Alt+s", "b", "g", "End", "Space", "Space", "Enter")  # changed: evenly spaced, the new form
    bg = d.session.slide.background
    assert bg.ramp is not None and bg.ramp.colors == tuple(c for _, c in old.stops) and bg.ramp.angle == 270


def test_with_a_drawing_tool_the_outline_box_styles_the_next_object():
    d = Driver().key("l", "Alt+o", "l", "Right", "Right", "a", "Right", "Enter")
    assert not d.session.slide.objects
    d.drag((10, 10), (60, 40))
    st = d.session.slide.objects[0].style
    assert (st.width, st.arrow_end, st.arrow_start) == (3, True, False)


# -- 4. submenus open when clicked, not when the pointer passes -----------------------------------
def test_the_pointer_only_highlights_a_submenu_entry_and_a_click_opens_and_closes_it():
    d = Driver().open_sample(4)
    # The circle: Order opens beside the menu, clear of it (with the arrow it
    # would open below its entry, over Transform, to keep clear of the arrow).
    d.click_on("circle").key("Alt+o")
    chain = d.app.stack.top
    d.point_at("Order")
    assert len(chain.levels) == 1 and chain.top.items[chain.top.selected].plain == "Order"
    d.point_at("Transform")
    assert len(chain.levels) == 1                         # passing over opens nothing
    d.open_at("Order")
    assert len(chain.levels) == 2 and chain.levels[1].parent_index == 0
    d.point_at("Transform")
    assert len(chain.levels) == 2                         # it stays open while the pointer moves on
    d.open_at("Transform")
    assert len(chain.levels) == 2 and chain.levels[1].parent_index == 1   # another one instead
    d.open_at("Transform")
    assert len(chain.levels) == 1                         # a second click closes it
    d.key("Right")
    assert len(chain.levels) == 2                         # the keys open it as before


# -- 5. C colors the selection; new objects are selected -------------------------------------------
def test_c_on_several_objects_opens_one_color_or_with_a_shape_the_outline_and_interior_which_become_the_drawing_colors():
    d = Driver().open_sample(4)
    objs = d.session.slide.objects
    line, text = (next(o for o in objs if type(o).__name__ == kind) for kind in ("Line", "Text"))
    shapes = [o for o in objs if FILL in o.props()]
    bitmaps = [o for o in objs if type(o).__name__ == "Bitmap"]

    def chooser(*ids):
        d.session.select({o.id for o in ids})
        d.key("c")
        p = d.opened()
        return p.form, p.title

    assert chooser(line) == ("one", "LINE COLOR")
    d.key("Esc")
    assert chooser(text) == ("one", "TEXT COLOR")
    d.key("Esc")
    assert chooser(line, text) == ("one", "OUTLINE COLOR")
    d.key("#").type("102030").key("Enter", "Enter")
    assert d.session.slide.find(line.id).style.ink == d.session.slide.find(text.id).style.ink == (16, 32, 48, 255)
    assert chooser(*objs) == ("shape", "OUTLINE COLOR") and d.opened().kind == "rect"    # three kinds of shape
    assert d.opened().held == [(16, 32, 48, 255), None]      # their colors differ: the drawing colors, which are
    d.key("i", "#").type("405060").key("Enter", "o", "#").type("708090").key("Enter", "Enter")    # the last used
    for o in objs:
        st = d.session.slide.find(o.id).style
        if o in bitmaps:
            assert d.session.slide.find(o.id) == o                  # bitmaps keep their colors
        else:
            assert st.ink == (112, 128, 144, 255)
            assert st.fill == ((64, 80, 96, 255) if o in shapes else o.style.fill)
    assert (d.session.style.ink, d.session.bg_ink) == ((112, 128, 144, 255), (64, 80, 96, 255))
    d.session.select(())
    d.key("c", "x", "Enter")                                 # the drawing colors, swapped
    assert (d.session.style.ink, d.session.bg_ink) == ((64, 80, 96, 255), (112, 128, 144, 255))
    chooser(*objs)
    assert d.opened().held == [(112, 128, 144, 255), (64, 80, 96, 255)]     # their colors agree: theirs


def test_c_opens_the_drawing_colors_with_nothing_colorable_selected_or_with_the_pencil():
    d = Driver().open_sample(4)
    d.key("c")
    assert isinstance(d.app.stack.top, ColorPicker) and d.app.stack.top.form == "pair"       # nothing selected
    d.key("Esc", "i").drag((20, 20), (60, 60))
    d.key("c")
    assert isinstance(d.app.stack.top, ColorPicker) and d.app.stack.top.form == "shape"          # the new circle, selected
    d.key("Esc", "p", "c")
    assert isinstance(d.app.stack.top, ColorPicker) and d.app.stack.top.form == "pair"       # the pencil draws in the drawing colors
    d.key("Esc", "Alt+o", "n", "c")                    # Interior > Color...: the circle, still selected
    assert d.app.stack.top.form == "shape" and d.app.stack.top.which == 1


def test_after_drawing_c_and_the_object_menu_restyle_the_new_object_and_the_next_follows():
    d = Driver().key("r").drag((20, 20), (60, 50))
    first = d.session.slide.objects[-1]
    d.key("c", "Tab", "Tab", "Tab", "Down", "Enter")    # hollow: its outline, red one less
    restyled = d.session.slide.find(first.id).style
    assert restyled.ink == (254, 255, 255, 255)
    d.key("r").drag((100, 100), (140, 130))
    second = d.session.slide.objects[-1]
    assert second.style.ink == restyled.ink and d.session.selection == {second.id}


# -- 6. the shape chooser: selecting the outline or the interior ------------------------------------------
def test_o_i_the_sample_and_the_right_button_select_the_outline_or_the_interior_which_the_next_chooser_selects():
    from pixeldeck.editor.pickers.color import SAMPLE_X, SAMPLE_Y, swatch_spot
    from pixeldeck.editor.pickers.screen import PickFromScreen
    d = Driver().open_sample(4)
    rect = d.obj("rect")
    d.click_on("rect").key("c")
    p = d.opened()
    assert p.which == 1 and p.title == "INTERIOR COLOR"        # filled: on the interior
    d.key("o")
    assert p.which == 0 and p.title == "OUTLINE COLOR" and p.color == rect.style.ink
    d.key("i")
    assert p.which == 1 and p.parts.parts == [p.field, *p.strips, p.values, p.swatches]   # no Tab stop for them
    sx, sy = p.box[0] + SAMPLE_X + 1, p.box[1] + SAMPLE_Y + 1   # the sample's top-left pixel
    for (i, j), which in (((1, 11), 0), ((3, 11), 1), ((11, 11), 1)):    # the outline, the thin line, inside
        d.click(sx + i, sy + j)
        assert p.which == which
    wx, wy = swatch_spot(*p.box[:2], 0, 0)
    first = tuple(p.colors()[0][0][:3])
    d.key("o")
    d.click(wx + 3, wy + 3)                                    # the left button: the color selected, the outline
    assert p.which == 0 and p.held[0][:3] == first
    nx, ny, _nw, _nh = none_swatch(*p.box[:2])
    d.click(nx + 2, ny + 2, button=3)                          # the right button: the interior, which it selects
    assert p.which == 1 and p.held[1] == NO_COLOR and p.held[0][:3] == first
    d.key("o", "e")
    assert isinstance(d.app.stack.top, PickFromScreen)
    d.click_on("arrow", button=3)                    # the eyedropper, the right button: the interior
    assert d.app.stack.top is p and p.which == 1 and p.held[1] != NO_COLOR
    d.key("o", "Esc", "c")                                     # the next chooser selects the outline, selected last,
    assert d.opened().which == 0                                # though the rectangle is filled


def test_at_alpha_0_the_rectangle_and_the_brightness_strip_show_the_checkerboard():
    """No color is not white: while A is 0 the rectangle and the brightness
    strip show the checkerboard, and they take their colors back once A is raised."""
    from pixeldeck.editor.pickers.color import HS_W, strip_box
    d = Driver().key("g")
    d.click(200, 40).click(260, 50).click(240, 90).key("Enter")
    d.key("c", "i")                                            # the interior: none, #FFFFFF 00
    p = d.opened()
    fx, fy, _fw, _fh = hs_box(*p.box[:2])
    sx, sy, _sw, _sh = strip_box(*p.box[:2], 0)

    def colors():
        f = d.app.frame()
        return [f.get(fx + i, fy) for i in (0, HS_W // 3, 2 * HS_W // 3)] + [f.get(sx + 2, sy)]

    f = d.app.frame()
    assert colors()[0][:3] != (255, 0, 0) and f.get(fx, fy) != f.get(fx, fy + 2)   # red, half over the checkerboard
    d.key("Tab", "Tab", "Up")                                  # to alpha, raised to 1
    assert p.color[3] == 1
    assert colors()[0][:3] == (255, 0, 0)                      # the rectangle's top left, red again


def test_at_brightness_0_the_rectangle_sets_the_brightness_to_the_maximum():
    """Black shows no hue or saturation, so a change in the rectangle also
    brightens the color fully. Any other brightness stays as it is."""
    d = Driver().open_sample(4).click_on("rect").key("c")
    p = d.opened()
    fx, fy, _fw, _fh = hs_box(*p.box[:2])
    p.set_hsv(120, 255, 0)
    d.click(fx + 2, fy)                                        # near red, at full saturation
    assert p.hsv()[2] == 255 and max(p.color[:3]) == 255
    p.set_hsv(120, 255, 0)
    d.key("Right")                                             # the keys are on the rectangle
    assert p.hsv() == (121, 255, 255)
    p.set_hsv(120, 255, 40)
    d.click(fx + 2, fy)
    assert p.hsv()[2] == 40                                    # dark, not black: it stays dark


def test_alpha_0_takes_a_color_away_and_clicks_go_through_it():
    d = Driver().open_sample(4)
    rect = d.obj("rect")
    d.click_on("rect").key("c")                      # its fill
    p = d.opened()
    d.key("Tab", "Tab")                                        # the alpha strip
    d.key(*["Shift+Down"] * 16, "Enter")
    st = d.obj("rect").style
    assert st.fill[3] == 0 and st.ink == rect.style.ink
    x, y, w, h = rect.box()
    d.key("Esc").click(x + w // 2, y + h // 2)                 # its middle: nothing there to click now
    assert rect.id not in d.session.selection


def none_spot(p):
    """The middle of the chooser's no color swatch."""
    sx, sy, sw, sh = none_swatch(*p.box[:2])
    return sx + sw // 2, sy + sh // 2


def test_n_gives_no_color_which_is_0_0_0_0_and_clicks_go_through_it():
    d = Driver().open_sample(4)
    rect = d.obj("rect")
    d.click_on("rect").key("c")                      # its fill
    p = d.opened()
    d.key("n")
    assert p.held[1] == NO_COLOR == (0, 0, 0, 0)
    d.key("Enter")
    st = d.obj("rect").style
    assert st.fill == NO_COLOR and st.ink == rect.style.ink
    x, y, w, h = rect.box()
    d.key("Esc").click(x + w // 2, y + h // 2)                 # its middle: nothing there to click now
    assert rect.id not in d.session.selection


def test_the_no_color_swatch_left_click_sets_the_selected_color_and_right_click_the_background():
    d = Driver().open_sample(4)
    d.session.bg_ink = (0, 0, 255, 255)
    d.key("c")
    p = d.opened()
    assert isinstance(p, ColorPicker) and p.form == "pair"
    fg = p.held[0]
    d.right_click(*none_spot(p))
    assert p.held == [fg, NO_COLOR] and p.which == 1
    d.key("x")                                                 # no color in front, the old foreground behind
    d.key("Esc", "c")
    p = d.opened()
    assert p.which == 1                                        # the background, selected last
    d.click(p.box[0] + PAIR_X + 4, p.box[1] + PAIR_Y + 4)      # the square in front: the foreground
    d.click(*none_spot(p))
    assert p.held[0] == NO_COLOR and p.which == 0 and p.on_none()
    d.key("Enter")
    assert d.session.style.ink == NO_COLOR


def test_tab_reaches_the_two_squares_after_alpha_and_left_and_right_ring_one_for_n():
    d = Driver().open_sample(4)
    d.session.bg_ink = (0, 0, 255, 255)
    d.key("c")
    p = d.opened()
    assert p.which == 0
    d.key("Tab", "Tab", "Tab")
    assert p.focus == "pair" and p.parts.focus.hints == (("←→", "fore/back"),)
    d.key("Right")
    assert p.which == 1
    d.key("n")
    assert p.held[1] == NO_COLOR and p.held[0] != NO_COLOR
    d.key("Left")
    assert p.which == 0
    d.key("Tab")
    assert p.focus == "values"
    d.key("Esc", "c")
    p = d.opened()
    bx, by = p.box[:2]
    d.click(bx + PAIR_X + PAIR_STEP + 12, by + PAIR_Y + PAIR_STEP + 12)    # the square behind: its keys too
    assert p.which == 1 and p.focus == "pair"


def test_right_from_a_reaches_the_no_color_swatch_space_sets_it_and_question_mark_explains_it():
    d = Driver().open_sample(4).click_on("rect").key("c")
    p = d.opened()
    d.key("Tab", "Tab", "Tab", "Right", "Right", "Right")     # the row of values, on A
    assert not p.on_none()
    d.key("Right")
    assert p.on_none() and ("Space", "none") in p.values.hints
    d.key("Up", "5")                                           # nothing to step or type on it
    assert p.held[1] != NO_COLOR and p.value is None
    d.key("Space")
    assert p.held[1] == NO_COLOR
    d.key("?")
    box = d.app.stack.top
    assert type(box).__name__ == "HelpBox" and box.title == "NO COLOR" and "eraser" in box.text
    d.key("Esc", "Right")                                      # round to R again
    assert p.channel == 0


def test_the_help_pointer_on_the_no_color_swatch_explains_it():
    d = Driver().open_sample(4)
    d.key("c")
    p = d.opened()
    assert d.app.thing_at(*none_spot(p)) == ("picker.no_color", None)
    d.key("k", "Enter")                                        # kept open, the keys the slide's
    d.app.frame()
    d.key("?").click(*none_spot(p))
    box = d.app.stack.top
    assert type(box).__name__ == "HelpBox" and "eraser" in box.text


def test_no_color_keeps_the_ring_and_raising_alpha_brings_back_the_color_it_shows():
    d = Driver().open_sample(4).click_on("rect").key("c")
    p = d.opened()
    hsv = p.hsv()
    d.key("n")
    assert p.color == NO_COLOR and p.hsv() == hsv              # the ring and strips stay, grayed out
    d.key("Tab", "Tab", "Up")                                  # the alpha strip, one up
    assert p.color == hsv_rgb(*hsv) + (1,)


def test_a_chooser_opened_on_no_color_starts_at_white_for_the_rectangle_and_strips():
    d = Driver().key("r").drag((40, 40), (100, 90))           # hollow
    d.key("c", "i")
    p = d.opened()
    assert p.color == NO_COLOR and p.hsv() == (0, 0, 255)
    d.key("Tab", "Tab", "Tab", "Down")                         # R, one down, from the white shown
    assert p.color == (254, 255, 255, 255)


def test_no_color_ends_editing_a_custom_slot_which_keeps_its_color():
    d = Driver().open_sample(4).click_on("rect").key("c")
    p = d.opened()
    slot = p.custom_slots()[0]
    assert slot is not None
    p.take_slot(CUSTOM, 0, click=True)
    assert p.editing == 0
    d.key("n")
    assert p.editing is None and p.custom_slots()[0] == slot and p.held[1] == NO_COLOR


def test_a_hollow_shapes_outline_can_go_see_through_too():
    d = Driver().key("r").drag((40, 40), (100, 90))           # hollow, just drawn and selected
    d.key("c")
    p = d.opened()
    assert p.which == 0 and p.color[3] == 255 and p.held[1] is None
    d.key("Tab", "Tab", *["Shift+Down"] * 16, "Enter")
    st = d.session.selected()[0].style
    assert st.ink[3] == 0 and st.fill is None                  # nothing of it shows; Ctrl+A still finds it


# -- 5. the Text style box -------------------------------------------------------------------------
def text_style(d) -> "TextBox":
    d.key("Alt+o", "s")
    p = d.opened()
    assert isinstance(p, TextBox)
    return p


def test_the_text_style_box_sets_color_font_scale_and_justify_as_one_step_shown_at_once():
    d = Driver().open_sample(1)
    before = d.obj("line1")
    d.click_on("line1")
    p = text_style(d)
    assert p.rows == ["color", "font", "wide", "tall", "spacing", "pixels", "justify"]
    d.key("w", "Right", "h", "Right", "Right", "j", "Right", "s", "Right", "Right", "Right")
    shown = d.session.slide.find(before.id)                  # on the slide while the box is open
    assert (shown.sx, shown.sy, shown.align, shown.line_gap) == (2, 3, "center", 3)
    assert d.session.deck.slides[1].find(before.id) == before    # not kept yet
    d.key("f", fonts.picker_key("micro"), "Enter")         # the font picker, over the box
    assert d.app.stack.top is p
    d.key("Enter")
    kept = d.obj("line1")
    assert (kept.font, kept.sx, kept.sy, kept.align, kept.line_gap) == ("micro", 2, 3, "center", 3)
    assert (d.session.font, d.session.sx, d.session.sy, d.session.line_gap) == ("micro", 2, 3, 3)   # the next text follows
    d.key("Ctrl+z")
    assert d.obj("line1") == before                           # one undo step


def test_esc_puts_back_everything_and_esc_in_the_font_picker_puts_back_its_font():
    d = Driver().open_sample(1)
    before = d.obj("line1")
    d.click_on("line1")
    p = text_style(d)
    d.key("Tab", "Space", fonts.picker_key("micro"))          # Space on the Font row opens the font picker
    assert d.session.slide.find(before.id).font == "micro"
    d.key("Esc")
    assert d.app.stack.top is p and p.values["font"] == before.font
    d.key("Up", "Space")                                       # and on the Color row, the color chooser
    assert type(d.app.stack.top) is ColorPicker and d.app.stack.top.title == "TEXT COLOR"
    d.key("Esc")
    assert d.app.stack.top is p
    assert d.session.slide.find(before.id).font == before.font
    d.key("Ctrl+Shift+Right", "j", "Right", "Esc")
    assert d.obj("line1") == before and d.session.slide.find(before.id) == before


def test_left_and_right_on_the_font_row_step_through_the_fonts_stopping_at_the_ends():
    d = Driver().open_sample(1)
    before = d.obj("line1")
    d.click_on("line1")
    p = text_style(d)
    keys = fonts.keys()
    n = keys.index(before.font)
    d.key("f", "Esc", "Right")                                 # F gives the Font row the keys
    assert p.values["font"] == keys[n + 1] and d.session.slide.find(before.id).font == keys[n + 1]
    d.key(*["Left"] * (n + 3))
    assert p.values["font"] == keys[0]
    d.key("Enter")
    assert d.obj("line1").font == keys[0]


def test_left_and_right_on_the_color_row_step_through_the_recent_then_the_custom_colors():
    d = Driver().open_sample(1)
    red, green, blue = (200, 0, 0), (0, 200, 0), (0, 0, 200)
    d.session.deck = replace(d.session.deck, recent=(red, green), custom=(green, None, blue))
    d.session.commit_slide(d.session.current.replace_obj(
        replace(d.obj("line1"), style=d.obj("line1").style.with_(ink=(9, 9, 9, 128)))))
    d.click_on("line1")
    p = text_style(d)
    assert p.swatch_colors() == [red, green, blue]             # each color once, empty slots left out
    d.key("Right")                                             # not a swatch color: the first one
    assert p.values["ink"] == red + (128,)                     # the alpha stays as it is
    d.key("Right", "Right", "Right")                           # stopping at the end
    assert p.values["ink"] == blue + (128,)
    d.key("Left", "Enter")
    assert d.obj("line1").style.ink == green + (128,)
    d.click_on("line1")
    p = text_style(d)
    p.values["ink"] = NO_COLOR
    d.key("Left")                                              # no color: the last one, solid
    assert p.values["ink"] == blue + (255,)


def test_on_several_texts_only_what_was_changed_is_set():
    d = Driver().open_sample(1)
    d.session.commit_slide(d.session.current.replace_obj(replace(d.obj("line2"), font="micro")))
    d.click_on("line1").click_on("line2", shift=True)
    text_style(d)
    d.key("h", "Right", "Enter")
    one, two = d.obj("line1"), d.obj("line2")
    assert (one.sy, two.sy) == (2, 2) and (one.font, two.font) == ("console16", "micro")


def test_a_group_of_texts_has_only_a_color_row():
    d = Driver().open_sample(1).click_on("line1").click_on("line2", shift=True).key("Ctrl+g")
    p = text_style(d)
    assert p.rows == ["color"]
    d.key("f", "w")                                           # no Font or Width row: nothing to open or change
    assert d.app.stack.top is p and not p.touched and p.row == 0


def test_clicks_choose_in_the_text_style_box():
    d = Driver().open_sample(1).click_on("line1")
    p = text_style(d)
    d.click(*center(p.cells[("justify", 2)]))
    d.click(*center(p.cells[("wide", 1)]))
    d.click(*center(p.cells[("spacing", -1)]))
    assert (p.values["align"], p.values["sx"], p.values["line_gap"]) == ("right", 2, -1)
    d.click(*center(p.cells[("color", 0)]))
    assert isinstance(d.app.stack.top, ColorPicker)
    d.key("Esc")
    d.click(*center(p.cells[("font", 0)]))
    assert d.app.stack.top.help_name == "picker.font"


def test_with_the_text_tool_the_text_style_box_styles_the_next_text():
    d = Driver().open_sample(4).key("t")
    p = text_style(d)
    assert p.rows == ["color", "font", "wide", "tall", "spacing", "pixels"]   # no justify for a text not typed yet
    d.key("w", "Right", "Right", "s", "Left", "Left", "Enter")
    assert (d.session.sx, d.session.line_gap) == (3, -2)
    d.click(120, 140).type("HI").key("Enter").type("HO").key("Esc")
    assert (d.session.deck.slides[4].objects[-1].sx, d.session.deck.slides[4].objects[-1].line_gap) == (3, -2)


def test_edit_text_and_the_character_map_are_in_the_object_menu():
    d = Driver().open_sample(1).click_on("line1").key("Alt+o", "x")            # Edit te&xt
    assert d.app.editor.typing is not None
    d.key("Alt+o", "m")                                       # Character map, while typing
    assert d.top_name == "CharMap"


# -- 7. menus about the selection open clear of it --------------------------------------------------
def context_menu(d):
    top = d.opened()
    assert type(top).__name__ == "ContextMenu"
    return top


@pytest.mark.parametrize("slide, tag", [(4, "circle"), (4, "star"), (4, "arrow"), (6, "slime1")])
def test_a_right_click_menu_on_an_object_covers_none_of_it(slide, tag):
    d = Driver().open_sample(slide)
    d.right_click(*center(screen_box(d, tag)))           # in the middle of it, where the menu used to open
    menu = context_menu(d)
    assert covered(menu.box, screen_box(d, tag)) == 0


def test_its_submenus_and_the_object_menus_keep_clear_of_the_object_too():
    d = Driver().open_sample(6)
    gif = screen_box(d, "slime1")
    d.right_click(*center(gif))
    menu = context_menu(d)
    d.open_at("Image").open_at("Interpolation")
    assert len(menu.levels) == 3
    assert all(covered(level.box(), gif) == 0 for level in menu.levels)
    d.key("Esc", "Esc", "Esc")
    d.key("Alt+o")
    d.open_at("Image")
    chain = d.app.stack.top
    assert covered(chain.levels[1].box(), gif) == 0


def test_a_menu_too_big_to_miss_the_object_covers_least_of_it():
    d = Driver().open_sample(4)
    rect = screen_box(d, "rect")
    d.right_click(*center(rect))
    assert 0 < covered(context_menu(d).box, rect) <= rect[2] * rect[3] // 3


def test_on_empty_slide_the_menu_still_opens_at_the_pointer():
    d = Driver().open_sample(4)
    ed = d.app.editor
    spot = next((x, y) for y in range(20, 60, 4) for x in range(2, 100, 4) if ed.hit(*ed.view.to_slide(x, y)) is None)
    d.right_click(*spot)
    assert context_menu(d).box[:2] == spot


def test_the_file_menus_submenus_do_not_move_aside_for_the_selection():
    # Only a menu about the selection keeps clear of it: Export opens beside File, as before.
    d = Driver().open_sample(4).click_on("circle").key("Alt+f")
    d.open_at("Export")
    chain = d.app.stack.top
    assert chain.levels[1].x == chain.levels[0].box()[0] + chain.levels[0].box()[2] - 1


# Entries of the bitmap's right-click menu, the Object menu and the Image
# submenu, and a selected bitmap.
BITMAP_ITEMS = ["Cut", "Copy", "Copy as bitmap", "Duplicate", "Delete", None,
                "Order>", "Transform>", "Fuse into bitmap", None, "Image>"]
IMAGE_ITEMS = ["Interpolation>", "Replace color...", None, "Add frame", "Frames>"]
GIF_IMAGE_ITEMS = ["Photo colors...|Enter", "Convert to bitmap", "Interpolation>", "Replace color...", None,
                   "Add frame", "Frames>", "GIF playback...", "Export GIF..."]
OBJECT_ITEMS = ["Order>", "Transform>", "Untransform", "Fuse into bitmap", None, "Outline...",
                "Interior>", "Edit text", "Text style...", "Edit points", "Check spelling...",
                "Edit frames", None, "Image>"]
SELECTED_BITMAP = (114, 56, 114, 63)


def menu_items(names):
    """Menu entries: a name ending in `>` has a submenu, and the text after
    `|` is the shortcut."""
    from pixeldeck.ui.menu import Item
    out = []
    for n in names:
        text, _, key = (n or "").partition("|")
        out.append(None if n is None else Item(text.rstrip(">"), key=key, sub=text.endswith(">")))
    return out


@pytest.mark.parametrize("about", [(), [SELECTED_BITMAP], [(0, 0, 320, 180)]])
def test_every_submenu_touches_its_parent_menu_and_never_lines_up_with_it(about):
    # Wherever the parent menu is, and whatever it is about, its submenu
    # either shares the parent's left or right border or overlaps the
    # parent with its left edge 8 pixels or more from the parent's.
    from pixeldeck.ui.menu import SUB_OFFSET, MenuChain, MenuLevel, menu_size
    for names, sub in ((BITMAP_ITEMS, IMAGE_ITEMS), (OBJECT_ITEMS, IMAGE_ITEMS), (IMAGE_ITEMS, OBJECT_ITEMS),
                       (OBJECT_ITEMS, GIF_IMAGE_ITEMS)):
        for x in range(1, 320, 5):
            for y in range(1, 180, 9):
                parent = MenuLevel(menu_items(names), x, y)
                chain = MenuChain(parent, keep_clear=lambda: list(about))
                px, py, pw, ph = parent.box()
                if px + pw > 320 or py + ph > 180:
                    continue
                for index in (0, len(names) - 1):
                    items = menu_items(sub)
                    sx, sy = chain.place_sub(parent, index, items)
                    sw, sh = menu_size(items)
                    beside = sx in (px + pw - 1, px - sw + 1)
                    over = px <= sx < px + pw - 1 and abs(sx - px) >= SUB_OFFSET
                    hangs_left = sx < px and sx + sw > px and px - sx >= SUB_OFFSET
                    assert beside or over or hangs_left, (names[0], x, y, index, (sx, sy, sw, sh))
                    assert 1 <= sx and sx + sw <= 320


# -- 8. a right-click menu's heading drags it --------------------------------------------------------
def test_a_right_click_menus_heading_drags_it_with_its_submenu_and_it_still_works():
    d = Driver().open_sample(4)
    d.right_click(*center(screen_box(d, "circle")))
    menu = context_menu(d)
    d.open_at("Order")
    x, y, w, h = menu.box
    hx, hy = menu.heading()[:2]
    d.move(hx + 20, hy + 3)
    assert d.app.pointer_kind() == "grab"
    assert d.app.thing_at(hx + 20, hy + 3)[0] == "box.heading"
    dx, dy = (30 if x < 120 else -30), (-12 if y > 20 else 12)
    d.drag((hx + 20, hy + 3), (hx + 20 + dx, hy + 3 + dy))
    assert menu.box[:2] == (x + dx, y + dy)
    assert d.app.stack.top is menu and len(menu.levels) == 2       # still open, its submenu too
    d.app.frame()
    order_row = menu.levels[0].rows[menu.levels[1].parent_index]
    assert menu.levels[1].box()[1] <= order_row[1] + 2              # beside or above its entry, moved along
    before = [o.id for o in d.session.slide.objects]
    d.open_at("Raise")
    assert d.app.stack.top is d.app.editor
    assert [o.id for o in d.session.slide.objects] != before        # the entry ran


def test_a_dragged_right_click_menu_is_not_remembered():
    d = Driver().open_sample(4)
    d.right_click(*center(screen_box(d, "circle")))
    menu = context_menu(d)
    spot = menu.box[:2]
    hx, hy = menu.heading()[:2]
    d.drag((hx + 20, hy + 3), (hx + 20, hy + 3 + 25))
    d.key("Esc")
    d.right_click(*center(screen_box(d, "circle")))
    assert context_menu(d).box[:2] == spot                          # by the circle again
    assert not any("menu" in k for k in d.app.box_spots)


def help_on(d, tag):
    """The help pointer clicked on this object: its help box."""
    d.key("?").click(*center(screen_box(d, tag)))
    box = d.app.stack.top
    assert type(box).__name__ == "HelpBox"
    d.app.frame()
    return box


def test_a_help_boxs_heading_drags_it_off_what_it_covers_and_it_stays_open():
    d = Driver().open_sample(4)
    box = help_on(d, "circle")
    x, y, w, h = box.box
    hx, hy, hw, _hh = box.heading()
    d.move(hx + hw // 2, hy + 3)
    assert d.app.pointer_kind() == "grab"                       # four arrows over the heading
    d.move(hx + hw // 2, y + h // 2)
    assert d.app.pointer_kind() == "help"                       # the help pointer elsewhere in it, as before
    dx, dy = (-40 if x > 100 else 40), (-20 if y > 60 else 20)
    d.drag((hx + hw // 2, hy + 3), (hx + hw // 2 + dx, hy + 3 + dy))
    assert box.box[:2] == (x + dx, y + dy) and d.app.stack.top is box      # moved, still open
    d.app.frame()
    assert box.box[:2] == (x + dx, y + dy)                      # and drawn there
    d.click(x + dx + w // 2, y + dy + h // 2)
    assert d.app.stack.top is box                               # a click in it is still a click on it
    d.key("Esc", "Esc")                                         # the box, then the help pointer
    box2 = help_on(d, "circle")
    assert box2.box[:2] == (x, y)                               # opens by what it explains again
    assert "help" not in "".join(d.app.box_spots)


def test_search_helps_heading_drags_it_and_it_opens_there_again():
    d = Driver().open_sample(4)
    d.key("?", "/")
    s = d.app.stack.top
    assert type(s).__name__ == "HelpSearch"
    x, y = s.box[:2]
    hx, hy, hw, _hh = s.heading()
    d.move(hx + 30, hy + 3)
    assert d.app.pointer_kind() == "grab"
    d.drag((hx + 30, hy + 3), (hx + 30 - 20, hy + 3 - 5))      # nearly as tall as the screen: up a little
    assert s.box[:2] == (x - 20, y - 5) and d.app.stack.top is s and s.query == ""
    d.key("Esc")
    assert d.app.stack.top is not s
    d.key("/")
    again = d.app.stack.top
    assert type(again).__name__ == "HelpSearch" and again is not s
    assert again.box[:2] == (x - 20, y - 5)

# -- 9. the Playback box ----------------------------------------------------------------------------
def gif_box(d, tag="slime2"):
    d.click_on(tag).move(150, 60).key("Alt+o", "i", "p")
    p = d.opened()
    assert type(p).__name__ == "PlaybackBox"
    return p


def play(d, tag):
    """How the GIF plays as the slide shows it (a box's choice before Enter too)."""
    g = d.session.slide.find(d.ids(tag)[0])
    return (g.mode, g.speed, g.hold)


def test_the_playback_box_sets_mode_speed_and_hold_as_one_step_shown_at_once():
    d = Driver().open_sample(6)
    mode, speed, hold = start = play(d, "slime2")
    p = gif_box(d)
    assert covered(p.box, screen_box(d, "slime2")) == 0
    d.key("+", "+")                                       # the speed, from any row
    assert play(d, "slime2")[1] == speed + 2              # shown on the slide at once
    assert d.obj("slime2").speed == speed                 # not kept yet
    d.key("p", "Right", "h", "Right")
    assert mode == "loop" and play(d, "slime2") == ("once", speed + 2, not hold)
    changed = play(d, "slime2")
    d.key("Enter")
    assert d.app.stack.top is d.app.editor and play(d, "slime2") == changed
    d.key("Ctrl+z")                                       # one step
    assert play(d, "slime2") == start


def test_esc_puts_back_everything_the_playback_box_changed():
    d = Driver().open_sample(6)
    start = play(d, "slime2")
    gif_box(d)
    d.key("+", "p", "Left", "h", "Right")
    assert play(d, "slime2") != start
    d.key("Esc")
    assert play(d, "slime2") == start


def test_the_speed_stops_at_its_ends_and_clicks_choose():
    d = Driver().open_sample(6)
    p = gif_box(d)
    d.key(*["+"] * 9)
    assert play(d, "slime2")[1] == 4
    d.key(*["-"] * 9)
    assert play(d, "slime2")[1] == -4
    d.app.frame()
    d.click(*center(p.cells[("mode", "pingpong")]))
    d.click(*center(p.cells[("speed", 1)]))
    assert play(d, "slime2")[:2] == ("pingpong", 1)


def test_on_several_gifs_only_what_was_changed_is_set():
    d = Driver().open_sample(6)
    a, b = play(d, "slime2"), play(d, "slime4")
    d.session.select(set(d.ids("slime2") + d.ids("slime4")))
    d.move(150, 60).key("Alt+o", "i", "p", "h", "Right", "Enter")
    assert play(d, "slime2") == (a[0], a[1], not a[2])     # the hold of the first, rotated
    assert play(d, "slime4")[:2] == b[:2]                  # its own mode and speed kept


def test_every_boxs_key_lines_fit_inside_it_ending_with_enter_esc_and_help():
    """The keys at a box's foot, as drawn (capitalized), fit in it; a box
    with several lines of them ends with Enter:OK Esc:Cancel ?:Help."""
    from pixeldeck.editor.pickers import gradient, outline, photo, playback, recolor, text
    from pixeldeck.ui.boxtext import OK_LINE, hints_w
    boxes = [(c.width, c.keys) for c in (outline.OutlineBox, text.TextBox, recolor.ReplaceColorBox,
                                           photo.PhotoBox, playback.PlaybackBox, gradient.GradientPicker)]
    for width, keys in boxes:
        assert all(hints_w(line) <= width - 8 for line in keys), (width, keys)
        assert keys[-1] == OK_LINE


def test_a_submenu_too_wide_for_either_side_hangs_below_its_entry_at_the_right_edge():
    d = Driver().open_sample(4).click_on("pen2")                           # (gray, and closed, with no bitmap selected)
    d.key("Alt+t").open_at("Select pixels")
    chain = d.opened()
    parent, sub = chain.levels
    sx, sy, sw, sh = sub.box()
    row = parent.rows[sub.parent_index]
    assert sx + sw == 319                                  # against the right edge of the screen
    assert sy >= row[1] + row[3] - 2                       # below its own entry, which stays whole
    from pixeldeck.ui.menu import names_w
    px = parent.box()[0]
    covered = [i for n, i in enumerate(parent.items) if i is not None and n in parent.rows
               and sy <= parent.rows[n][1] < sy + sh and px + 12 + i_width(i) > sx]
    # The submenu may cover the ends of the longer names (the owner accepted Sh.+C there, 2026-12-08,
    # and the screen with the View menu on the bar, 2026-12-09).
    assert len(covered) <= 9, [i.plain for i in covered]
    assert names_w(parent.items) > sx - px                 # (it does not fit beside the names, or it would)


def i_width(item) -> int:
    return T.uifont().line_width(item.plain)


def test_three_periods_are_calculators_one_ellipsis_glyph_in_menus_and_three_in_boxes():
    from pixeldeck.ui import boxtext, widgets as W
    ui, nano = T.uifont(), boxtext.font()
    assert W.spelled("Save as...", ui) == "Save as…" and W.text_w("Save as...") == ui.line_width("Save as…")
    assert W.spelled("Save as...", nano) == "Save as..."              # Nano has no such glyph: 4 pixels do not hold three dots
    assert boxtext.text_w("a...") == nano.line_width("a...")
    Driver().open_sample(4).key("Alt+f").frame()                        # the File menu is drawn without an error


# -- keys shared by the boxes: color stepping, Up and Down, Home and End -----------------------------
SWATCH_RED, SWATCH_GREEN = (200, 0, 0), (0, 200, 0)


def with_swatches(d):
    d.session.deck = replace(d.session.deck, recent=(SWATCH_RED, SWATCH_GREEN), custom=())
    return d


def test_left_and_right_on_the_outline_color_row_step_through_the_swatch_colors():
    d = with_swatches(Driver().open_sample(4))
    d.click_on("arrow").key("Alt+o", "l")
    p = d.opened()
    assert p.rows[p.row] == "width"
    d.key("c", "Esc", "Right")                                 # C opened the chooser, which left the keys on Color
    assert p.rows[p.row] == "color" and p.values["ink"][:3] == SWATCH_RED
    d.key("Right", "Enter")
    assert d.obj("arrow").style.ink[:3] == SWATCH_GREEN


def test_the_outline_box_no_longer_takes_digits_for_the_width():
    d = Driver().open_sample(4).click_on("arrow").key("Alt+o", "l")
    p = d.opened()
    d.key("5")
    assert not p.touched


def test_left_and_right_in_the_replace_color_box_step_the_rows_color():
    d = with_swatches(Driver().open_sample(6))
    d.click_on("slime2").key("Alt+o", "i", "l")
    p = d.opened()
    d.key("Down", "Left")                                      # To: the last swatch color
    assert p.values["to"][:3] == SWATCH_GREEN
    d.key("Left")
    assert p.values["to"][:3] == SWATCH_RED


def test_home_and_end_go_to_the_first_and_last_row_of_a_box_and_change_no_value():
    d = Driver().open_sample(1).click_on("line1").key("Alt+o", "s")
    p = d.opened()
    d.key("End")
    assert p.rows[p.row] == "justify" and not p.touched
    d.key("Home")
    assert p.row == 0 and not p.touched


def test_up_and_down_move_between_the_rows_of_preferences():
    from pixeldeck.editor.dialogs.prefs import PreferencesBox
    d = Driver().key("Alt+f", "p")
    p = d.app.stack.top
    assert isinstance(p, PreferencesBox) and p.parts.focus is p.radios
    d.key("Down")
    assert p.parts.focus is p.bars and p.bars.index == 0 and d.app.stack.top is p   # no color chooser
    d.key("Up")
    assert p.parts.focus is p.radios
    d.key("Esc")


def test_home_and_end_in_a_menu_highlight_its_first_and_last_entry():
    d = Driver().key("Alt+o")
    level = d.app.stack.top.top
    d.key("End")
    last = level.selected
    assert last == max(n for n, item in enumerate(level.items) if item is not None)
    d.key("Home")
    assert level.selected == min(n for n, item in enumerate(level.items) if item is not None)


def test_home_and_end_in_the_title_menu_highlight_its_first_and_last_entry_that_can_be_chosen():
    d = Driver().key("Esc")
    menu = d.app.stack.top
    assert type(menu).__name__ == "TitleMenu"
    d.key("End")
    assert menu.selected == max(n for n in range(6) if menu.enabled(n))
    d.key("Home")
    assert menu.selected == min(n for n in range(6) if menu.enabled(n))


def test_home_and_end_on_the_swatches_take_the_first_and_last_swatch_of_the_row():
    d = with_swatches(Driver().open_sample(4))
    d.click_on("arrow").key("c")
    p = d.app.stack.top
    assert type(p) is ColorPicker
    p.parts.give(p.swatches, 0)
    d.key("End")
    assert p.swatches.index == 1 and p.color[:3] == SWATCH_GREEN
    d.key("Home")
    assert p.swatches.index == 0 and p.color[:3] == SWATCH_RED


def test_tab_in_the_dither_box_moves_from_the_patterns_to_each_color():
    from pixeldeck.editor.pickers.dither import DitherPicker
    d = with_swatches(Driver().open_sample(4))
    d.click_on("rect").key("Alt+o", "n", "d")
    p = d.opened()
    assert isinstance(p, DitherPicker) and p.focus == 0
    d.key("End")
    assert p.pattern == "weave"
    d.key("Home")
    assert p.pattern == "solid"
    d.key("Tab", "Right")                                      # color 1: the first swatch color
    assert p.focus == 1 and p.a[:3] == SWATCH_RED and p.pattern == "solid"
    d.key("Tab", "Left")                                       # color 2: the last swatch color
    assert p.focus == 2 and p.b[:3] == SWATCH_GREEN
    d.key("Space")
    assert d.app.stack.top.title == "COLOR 2"
    d.key("Esc", "Shift+Tab", "Shift+Tab", "Right")            # back to the patterns
    assert p.focus == 0 and p.pattern == "d14"
