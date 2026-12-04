"""Notes from using the program, a first round, named by the note's
number (1 to 14)."""

import pytest

from pixeldeck.editor.pickers.color import SAMPLE_X, SAMPLE_Y

from devtools.driver import Driver, menu_names

pytestmark = pytest.mark.commit

# Slide 4 of the sample: "LCD 5x7 The quick brown fox jumps" in LCD 5x7 at
# 1x, from (12, 102); every character is 6 pixels across.
LCD_Y = 104


def lcd_x(index: int) -> int:
    """A pixel inside the cell of character `index` of that text."""
    return 12 + 6 * index + 2


def typing(d):
    return d.app.editor.typing


# -- 1 (2.1): a text stays selected when typing ends ------------------------------------------
def test_1_esc_leaves_the_typed_text_selected_and_a_second_esc_clears_it():
    d = Driver().open_sample(3)
    d.key("t").click(250, 120).type("HI").key("Esc")
    new = d.session.deck.slides[3].objects[-1]
    assert typing(d) is None and new.text == "HI" and d.session.selection == {new.id}
    assert d.app.editor.next_props() == frozenset()      # the Object menu is about that text
    d.key("Esc")
    assert d.session.selection == set()


def test_1_a_text_with_nothing_typed_is_not_kept_so_nothing_is_selected():
    d = Driver().open_sample(3)
    n = len(d.session.deck.slides[3].objects)
    d.key("t").click(250, 120).key("Esc")
    assert len(d.session.deck.slides[3].objects) == n and d.session.selection == set()


def test_1_a_click_elsewhere_still_does_what_that_click_does():
    d = Driver().open_sample(3)
    d.key("t").click(250, 120).type("HI").key("s")        # `s` is typed, not the Select tool
    d.key("Esc", "Esc", "s")
    d.click(*d.pixel_of("wide"))
    assert d.session.selection == set(d.ids("wide"))
    d.at(1000).click(*d.pixel_of("big")).click(*d.pixel_of("big"))
    assert typing(d) is not None
    d.at(3000).click(300, 20)                             # nothing there
    assert typing(d) is None and d.session.selection == set()


# -- 10, 11 (2.8): clicks while typing --------------------------------------------------------------
def start_in_lcd(d, index: int = 8):
    """The Select tool's double-click on the LCD text starts typing at the character clicked."""
    d.click(lcd_x(index), LCD_Y).click(lcd_x(index), LCD_Y)
    assert typing(d) is not None and typing(d).caret == index
    return d


def test_11_a_click_in_the_text_being_typed_puts_the_cursor_there():
    d = start_in_lcd(Driver().open_sample(3))
    d.at(1000).click(lcd_x(12), LCD_Y)
    assert typing(d).caret == 12 and typing(d).selection() is None
    d.at(2000).click(lcd_x(4), LCD_Y, shift=True)         # Shift: from the cursor to there
    assert typing(d).selection() == (4, 12)
    d.at(3000).drag((lcd_x(8), LCD_Y), (lcd_x(10), LCD_Y))
    assert typing(d).selected_text() == "The"
    assert d.session.tool == "select" and d.session.selection == set()   # nothing was dragged
    d.type("A")
    assert typing(d).obj.text == "LCD 5x7 A quick brown fox jumps"


def test_11_the_text_tool_puts_the_cursor_where_a_text_is_clicked():
    d = Driver().open_sample(3).key("t")
    d.click(lcd_x(9), LCD_Y)
    assert typing(d).caret == 9
    d.at(1000).click(lcd_x(20), LCD_Y)                    # still the same text: the cursor moves
    assert typing(d).caret == 20 and typing(d).obj.id == d.ids("lcd")[0]


def test_10_a_double_click_selects_a_word_and_a_triple_click_the_whole_text():
    d = start_in_lcd(Driver().open_sample(3))
    d.at(1000).click(lcd_x(14), LCD_Y).click(lcd_x(14), LCD_Y)
    assert typing(d).selected_text() == "quick"
    d.click(lcd_x(14), LCD_Y)
    assert typing(d).selection() == (0, len(typing(d).obj.text))


def test_10_three_quick_clicks_with_the_select_tool_select_all_of_a_text_ready_to_type_over():
    d = Driver().open_sample(3)
    at = d.pixel_of("lcd")
    d.click(*at).click(*at).click(*at)
    assert typing(d).selection() == (0, len("LCD 5x7 The quick brown fox jumps"))
    d.type("NEW").key("Esc")
    assert d.obj("lcd").text == "NEW" and d.session.selection == set(d.ids("lcd"))


def test_10_a_triple_click_selects_every_line():
    d = Driver().open_sample(3)
    d.key("t").click(250, 120).type("AB").key("Enter").type("CD")
    t = typing(d).obj
    x, y = t.x + 2, t.y + 2
    d.at(1000).click(x, y).click(x, y).click(x, y)
    assert typing(d).selected_text() == "AB\nCD"


# -- 5 (2.3): arrow ends on every polygon --------------------------------------------------------
def draw_polygon(d, pts, closed=True):
    d.key("g")
    for n, p in enumerate(pts):
        d.at(1000 * (n + 1)).click(*p)
    d.key("Enter" if closed else "Shift+Enter")
    return d.session.slide.objects[-1]


def test_5_the_polygon_tool_sets_arrow_ends_beforehand_and_an_open_polygon_has_them_at_its_ends():
    from pixeldeck.pixels import shapes
    d = Driver()
    d.key("g", "Alt+o", "l", "a", "Right", "Enter")         # Line...: Arrows, None to End
    assert d.session.style.arrow_end and not d.session.style.arrow_start
    line = draw_polygon(d, [(40, 40), (100, 40), (100, 100)], closed=False)
    assert line.style.arrow_end and not line.closed
    head = shapes.arrow_head((100, 100), (100, 40), 1)
    assert head <= line.raster().pixels() and line.box()[2] > 61          # wider by the head at the last point
    shape = draw_polygon(d, [(150, 40), (210, 40), (210, 100)])
    assert shapes.arrow_head((150, 40), (210, 100), 1) <= shape.raster().pixels()


def test_5_an_open_polygon_is_a_line_without_fill_entries_and_a_closed_one_has_an_outline():
    from pixeldeck.editor import menus
    d = Driver()
    line = draw_polygon(d, [(40, 40), (100, 40), (100, 100)], closed=False)
    d.key("s").click(70, 40)
    assert d.session.selection == {line.id}
    d.right_click(70, 40)
    items = {i.name: i for i in d.app.stack.top.top.items if i}
    names = set(menu_names(d.app.stack.top.top.items))
    assert items["obj.outline"].plain == "Line..."
    assert not names & {"obj.fill_menu", "obj.fill", "obj.dither"}
    d.key("Esc")
    gray = {i.name for i in menus.bar_menu_items(d.app.editor, "Object") if i and i.disabled}
    assert "obj.fill_menu" in gray
    shape = draw_polygon(d, [(150, 40), (210, 40), (210, 100)])
    d.key("s").click(180, 40).right_click(180, 40)
    items = {i.name: i for i in d.app.stack.top.top.items if i}
    assert items["obj.outline"].plain == "Outline..." and "obj.fill_menu" in items
    assert d.session.selection == {shape.id}


def test_5_a_rotated_rectangle_shows_no_arrowheads_its_style_took_over_from_a_line():
    from pixeldeck.doc.objects import Rect
    from pixeldeck.doc.style import Style
    r = Rect(50, 50, 40, 30, Style(arrow_end=True, arrow_start=True))
    plain = Rect(50, 50, 40, 30, Style())
    for angle in (30, 45):
        a, b = r.rotated(angle, *r.pivot()), plain.rotated(angle, *plain.pivot())
        assert a.raster().pixels() == b.raster().pixels()


# -- 9 (2.7): one color chooser for a shape's outline and fill -----------------------------------
def test_9_outline_and_fill_colors_of_a_shape_open_one_chooser_set_to_the_one_chosen():
    from pixeldeck.editor.pickers.color import ColorPicker
    d = Driver().open_sample(4)
    rect = d.obj("rect")
    d.click(*d.pixel_of("rect")).key("Alt+o", "l", "c")       # Outline..., its color
    p = d.app.stack.top
    assert isinstance(p, ColorPicker) and p.form == "shape" and p.which == 0 and p.color == rect.style.ink
    d.key("i")                                                # I: the interior
    assert p.which == 1 and p.color == rect.style.fill and p.title == "INTERIOR COLOR"
    d.key("Tab", "Tab", "Tab", "Down")                        # the row of values: red one less, on the fill only
    d.key("o", "Up")                                          # O: the outline, red one more
    d.key("Enter", "Enter")                                   # the chooser, then the Outline box
    new = d.obj("rect").style
    assert new.fill[1:] == rect.style.fill[1:] and new.fill[0] == rect.style.fill[0] - 1
    assert new.ink[0] == min(255, rect.style.ink[0] + 1)
    d.key("Ctrl+z")
    assert d.obj("rect").style == rect.style                  # one undo step for both


def test_9_a_click_on_the_ring_or_the_inside_chooses_and_x_swaps_outline_and_fill():
    d = Driver().open_sample(4)
    rect = d.obj("rect")
    d.click(*d.pixel_of("rect")).key("Alt+o", "n", "c")       # Interior > Color
    p = d.app.stack.top
    d.app.frame()
    x, y = p.box[0] + SAMPLE_X + 1, p.box[1] + SAMPLE_Y + 1   # the sample's top-left corner
    d.click(x + 11, y)                                        # its ring
    assert p.which == 0
    d.click(x + 11, y + 11)                                   # its inside
    assert p.which == 1
    d.key("x", "Enter")
    st = d.obj("rect").style
    assert (st.ink, st.fill) == (rect.style.fill, rect.style.ink)


def test_9_only_what_was_changed_is_set_on_several_shapes():
    from pixeldeck.editor.pickers.color import ColorPicker
    d = Driver().open_sample(4)
    d.drag((183, 100), (312, 161))                            # three shapes
    objs = d.session.selected()
    assert len(objs) == 3 and len({o.style.fill for o in objs}) > 1
    d.key("Alt+o", "l", "c")
    assert isinstance(d.app.stack.top, ColorPicker) and d.app.stack.top.form == "shape"
    d.key("Right", "Enter", "Enter")                          # the outlines only
    after = {o.id: o.style for o in d.session.selected()}
    assert all(after[o.id].fill == o.style.fill for o in objs)
    assert len({st.ink for st in after.values()}) == 1


def test_9_a_line_a_text_and_a_mixed_selection_get_the_single_chooser():
    from pixeldeck.editor.pickers.color import ColorPicker
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("arrow")).key("Alt+o", "l", "c")
    p = d.app.stack.top
    assert type(p) is ColorPicker and p.title == "LINE COLOR"
    d.key("Esc", "Esc").key("Ctrl+a", "Alt+o", "l", "c")      # a line among the shapes
    assert type(d.app.stack.top) is ColorPicker
    d.key("Esc", "Esc").key("r", "Esc", "Alt+o", "n", "c")           # the next rectangle's: the shape chooser
    assert isinstance(d.app.stack.top, ColorPicker) and d.app.stack.top.form == "shape"


# -- 14 (2.11): a ↵ mark by a selected text or GIF ------------------------------------------------
def on_screen(box) -> bool:
    x, y, w, h = box
    return x >= 0 and y >= 0 and x + w <= 320 and y + h <= 180


def gaps(sel, mark):
    """(how far the mark's nearest pixel is from the selection box, whether
    it keeps at least as far from the rotation handle and its box off every
    pixel that grabs a wall)."""
    from pixeldeck.editor import marks
    from pixeldeck.pixels.geom import gap
    pts = [(mark[0] + i, mark[1] + j) for i, j in marks.ENTER_PIXELS]
    handle = (marks.rotation_handle_at(sel)[0] - 2, marks.rotation_handle_at(sel)[1] - 2, 5, 5)
    near = min(gap(sel, (x, y)) for x, y in pts)
    walls = any(marks.grab_at(sel, x, y) for x in range(mark[0], mark[0] + mark[2])
                for y in range(mark[1], mark[1] + mark[3]))
    return near, all(gap(handle, (x, y)) >= 2 for x, y in pts) and not walls


def test_14_one_rule_places_the_mark_2_px_from_the_selection_and_on_the_screen():
    """Wherever there is room, the mark's nearest pixel is
    2 px from the selection box and as far from every handle, by its lower
    right; wherever the selection is, the mark is on the screen."""
    import random
    from pixeldeck.editor import marks
    rng = random.Random(7)
    screen = (0, 0, 320, 180)
    for _ in range(80):
        w, h = rng.randint(1, 200), rng.randint(1, 100)
        sel = (rng.randint(14, 306 - w), rng.randint(14, 166 - h), w, h)     # room all round
        mark = marks.enter_mark_box(sel, screen)
        near, clear = gaps(sel, mark)
        assert clear, sel
        # Round a selection of a character or two (at most 10x12) the handles
        # leave no place 2 px out; the mark keeps clear of them, a little further.
        assert near == 2 or (w <= 10 and h <= 12 and near <= 4), sel
        x1, y1 = sel[0] + sel[2] - 1, sel[1] + sel[3] - 1
        assert abs(mark[0] + 4 - x1) <= 12 and abs(mark[1] + 4 - y1) <= 12, sel   # by the lower right
    for _ in range(80):
        w, h = rng.randint(1, 400), rng.randint(1, 250)
        sel = (rng.randint(-450, 450), rng.randint(-300, 300), w, h)          # anywhere at all
        assert on_screen(marks.enter_mark_box(sel, screen)), sel


def test_14_the_mark_shows_by_one_selected_text_gif_or_bitmap_only():
    d = Driver().open_sample(3)
    ed = d.app.editor
    assert ed.enter_mark() is None                            # nothing selected
    d.click(*d.pixel_of("wide"))
    sel = ed.view.box(d.obj("wide").box())
    assert gaps(sel, ed.enter_mark()) == (2, True)            # 2 px from the box, clear of the handles
    d.key("Ctrl+a")
    assert ed.enter_mark() is None                            # several
    d = Driver().open_sample(6)
    d.click(*d.pixel_of("slime1"))
    assert d.app.editor.enter_mark() is not None              # a GIF
    d = Driver().open_sample(4)
    x, y = d.pixel_of("pen0")
    d.click(x, y)
    assert d.app.editor.enter_mark() is not None              # a bitmap: its Enter draws in it
    d.key("p")
    assert d.app.editor.enter_mark() is None                  # not while it is drawn in
    d = Driver().open_sample(3)
    a = d.pixel_of("wide")
    d.click(*a).at(1000).down(*a).move(a[0] + 5, a[1])
    assert d.app.editor.enter_mark() is None                  # not while it is dragged
    d.up(a[0] + 5, a[1])
    assert d.app.editor.enter_mark() is not None


def test_14_a_click_on_the_mark_does_what_enter_does():
    d = Driver().open_sample(3)
    d.click(*d.pixel_of("wide"))
    x, y, w, h = d.app.editor.enter_mark()
    d.at(1000).click(x + w // 2, y + h // 2)
    t = d.app.editor.typing
    assert t is not None and t.obj.id == d.ids("wide")[0] and t.caret == len("WIDE")
    d = Driver().open_sample(6)
    d.click(*d.pixel_of("slime1"))
    x, y, w, h = d.app.editor.enter_mark()
    d.at(1000).click(x + w // 2, y + h // 2)
    assert d.app.editor.gif_editing is not None
    d = Driver().open_sample(4)
    d.click(*d.pixel_of("pen0"))
    x, y, w, h = d.app.editor.enter_mark()
    d.at(1000).click(x + w // 2, y + h // 2)
    assert d.session.tool == "pencil" and d.app.editor.gif_editing is None


def test_14_the_mark_is_always_on_the_screen_and_clear_of_the_handles():
    from pixeldeck.editor import marks
    d = Driver().open_sample(3)
    ed = d.app.editor
    d.click(*d.pixel_of("wide"))
    s = d.session
    text = d.obj("wide")
    for dx, dy in ((150, 0), (0, 40), (150, 40), (400, 300), (-400, -300)):
        s.commit_slide(s.current.replace_obj(text.moved(dx, dy)), {text.id})
        mark = ed.enter_mark()
        sel = marks.selection_box(d.obj("wide"), ed.view)
        assert on_screen(mark), (dx, dy)
        if on_screen(sel):
            assert gaps(sel, mark)[1], (dx, dy)                # clear of the handles
    s.commit_slide(s.current.replace_obj(text), {text.id})
    d.wheel(0, 0, -3)                                         # zoomed in at the top-left
    sel = marks.selection_box(d.obj("wide"), ed.view)
    assert not on_screen(sel) and on_screen(ed.enter_mark())  # its text scrolled out of view


# -- 12 (2.9): a playback demo that shows the difference --------------------------------------------
def test_12_the_showcase_ball_shows_loop_ping_pong_and_play_once_apart():
    import os
    from pixeldeck.doc import pdeck
    docs = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs").replace("\\", "/")
    deck = pdeck.loads(open(os.path.join(docs, "showcase.pdeck"), "rb").read(), docs)
    gifs = {o.mode + ("-hold" if o.hold else "") + (f"{o.speed:+d}" if o.speed else ""): o
            for o in next(s for s in deck.slides if s.title == "Animated GIFs").objects
            if o.KIND == "GIF" and o.w == 42}
    assert set(gifs) == {"loop", "once", "pingpong", "loop+2", "loop-2", "loop-hold"}
    loop, once, pong = gifs["loop"], gifs["once"], gifs["pingpong"]
    last = loop.frame_count() - 1
    one_pass = sum(loop.times())
    after = one_pass + loop.times()[0] * 2 + 1                # just into the second pass
    assert loop.frame_at(after) < 3                           # Loop has jumped back to the start
    step = loop.times()[0]
    assert pong.frame_at(after) > loop.frame_at(after)        # Ping-pong is rolling back from the end
    assert pong.frame_at(after + step) < pong.frame_at(after)
    assert once.frame_at(after) == last                       # Play once stopped at the right
    assert gifs["loop-hold"].frame_at(after) == 0
