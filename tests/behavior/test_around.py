"""Around the slide (specification, section 5.7): nothing goes more
than half a slide past the slide, an object wholly off it shows as a
shadow on the screen's edge that blinks twice, and the 50% view shows all there is."""

from dataclasses import replace

import pytest

from pixeldeck.doc.style import Style
from pixeldeck.pixels.surface import AROUND

from devtools.driver import Driver

pytestmark = pytest.mark.commit


def rect(d, box=(100, 60, 40, 30)) -> Driver:
    """A rectangle drawn in `box` (x, y, w, h), left selected with the Select tool."""
    x, y, w, h = box
    d.key("r").drag((x, y), (x + w - 1, y + h - 1)).key("s")
    assert d.session.selected()[0].box() == box
    return d


def box(d, n=0):
    return d.session.slide.objects[n].box()


def steps(d):
    return len(d.session.history.undo_stack)


# -- the limit: half a slide past the slide -------------------------------------------------------
def test_the_arrow_keys_stop_half_a_slide_past_each_edge():
    d = rect(Driver(), (2, 60, 40, 30))
    d.key("Left", times=170)
    assert box(d) == (-160, 60, 40, 30)
    count = steps(d)
    d.key("Left", "Left")
    assert box(d) == (-160, 60, 40, 30) and steps(d) == count    # no step where nothing moved
    d.key("Right")
    assert box(d) == (-159, 60, 40, 30)                          # and back it comes
    d = rect(Driver(), (100, 2, 40, 30))
    d.key("Up", times=100)
    assert box(d) == (100, -90, 40, 30)
    d = rect(Driver(), (275, 145, 40, 30))
    d.key("Right", "Down", times=170)
    assert box(d) == (440, 240, 40, 30)                          # its far corner on 480, 270
    assert box(d)[0] + 40 == AROUND[0] + AROUND[2] and box(d)[1] + 30 == AROUND[1] + AROUND[3]


def test_a_drag_stops_there_too_and_comes_back_with_the_pointer():
    d = rect(Driver())
    d.at(1000).down(120, 75).move(-600, 75)
    assert box(d) == (-160, 60, 40, 30)
    d.move(-600, 400)
    assert box(d) == (-160, 240, 40, 30)
    d.move(110, 75)                                              # the pointer back: it follows as ever
    assert box(d) == (90, 60, 40, 30)
    d.move(900, -500).up(900, -500)
    assert box(d) == (440, -90, 40, 30)
    d.key("Ctrl+z")
    assert box(d) == (100, 60, 40, 30)                           # one step, as every drag


def test_several_objects_stop_together_and_keep_their_places():
    d = rect(Driver(), (20, 60, 40, 30))
    rect(d, (200, 60, 40, 30)).key("Ctrl+a")
    d.key("Left", times=200)
    assert [box(d, 0), box(d, 1)] == [(-160, 60, 40, 30), (20, 60, 40, 30)]
    d.at(1000).down(30, 70).move(900, 70).up(900, 70)            # dragged right: the right one stops them
    assert [box(d, 0), box(d, 1)] == [(260, 60, 40, 30), (440, 60, 40, 30)]


def test_a_copy_lands_no_further_out_than_the_limit():
    d = rect(Driver(), (275, 145, 40, 30))
    d.key("Right", "Down", times=170)
    d.key("Ctrl+d")                                              # Duplicate: it would be 4 px down and right
    assert [box(d, 0), box(d, 1)] == [(440, 240, 40, 30)] * 2
    d.key("Ctrl+c", "Ctrl+v")
    assert box(d, 2) == (440, 240, 40, 30)


def test_a_wall_dragged_to_resize_stops_at_the_limit():
    d = rect(Driver(), (270, 60, 40, 30))
    d.at(1000).down(309, 75).move(900, 75).up(900, 75)           # its right wall
    assert box(d) == (270, 60, 210, 30)                          # as far as 480
    d.at(3000).down(270, 75).move(-900, 75).up(-900, 75)         # its left wall, the other way
    assert box(d) == (-160, 60, 640, 30)


def test_a_sketchs_wall_stops_there_too():
    d = Driver()
    d.key("p").at(1000).drag((300, 60), (315, 75)).at(3000)
    pic = d.session.selected()[0]
    x, y, w, h = pic.box()
    d.down(x + w - 1, y + h // 2).move(900, y + h // 2).up(900, y + h // 2)
    assert d.session.selected()[0].box() == (x, y, 480 - x, h)


def test_a_deck_of_before_the_limit_has_what_was_out_of_reach_pulled_back_as_it_opens():
    made = rect(rect(Driver()), (10, 10, 20, 20))
    far, near = made.session.slide.objects
    slide = made.session.slide.replace_obj(far.moved(-2000, 700)).replace_obj(near.moved(-25, 0))
    deck = made.session.deck.with_slide(0, slide)
    d = Driver().open(deck)
    assert [o.box() for o in d.session.slide.objects] == [(-160, 240, 40, 30), (-15, 10, 20, 20)]
    assert not d.session.modified and steps(d) == 0              # the deck as opened: nothing to undo or save


# -- the shadow of what is wholly off the slide ------------------------------------------------------
from pixeldeck.editor import marks  # noqa: E402
from pixeldeck.editor.view import View  # noqa: E402
from pixeldeck.ui import theme as T  # noqa: E402

WHITE, BLACK = T.WHITE, T.BLACK


def column(f, x, ys):
    return [f.get(x, y) for y in ys]


def test_an_object_wholly_off_the_slide_shows_as_a_line_on_the_edge_on_its_side_as_long_as_it_is():
    d = rect(Driver(), (2, 60, 40, 30)).key("Left", times=41)      # one pixel of it still on the slide
    assert box(d) == (-39, 60, 40, 30) and d.app.editor.off_slide() == []
    d.key("Left", "Esc").at(1000)                                # wholly off, and nothing selected
    assert d.app.editor.off_slide() == [(-40, 60, 40, 30)]
    f = d.app.frame()
    assert column(f, 0, range(58, 92)) == [BLACK] * 2 + [WHITE] * 30 + [BLACK] * 2
    assert column(f, 1, range(58, 92)) == [BLACK] * 34           # one pixel thick


def blinking(d, at: int) -> bool:
    """Does the shadow of the rectangle off the left edge show at `at` ms?"""
    return d.at(at).app.editor.shadows() != [] and d.app.frame().get(0, 70) == WHITE


def test_the_shadow_blinks_twice_on_each_visit_and_when_an_object_goes_wholly_off():
    d = rect(Driver(), (2, 60, 40, 30)).key("Left", times=42).key("Esc")    # wholly off at 0 ms
    assert d.at(0).app.frame().get(0, 70) == WHITE and d.app.next_wake() == 500
    assert d.at(499).app.frame().get(0, 70) == WHITE and d.app.next_wake() == 1
    assert d.at(500).app.frame().get(0, 70) == BLACK             # on a black slide: gone, as good as
    assert d.at(1000).app.frame().get(0, 70) == WHITE            # the second blink
    assert d.at(1999).app.frame().get(0, 70) == BLACK and d.app.next_wake() == 1
    d.at(9000)                                                   # then gone, and nothing to wake for
    assert d.app.editor.off_slide() == [(-40, 60, 40, 30)] and not blinking(d, 9000)
    assert d.app.next_wake() is None                             # (the pointer at rest too)
    d.key("Ctrl+m")                                              # another slide, and back: two blinks again
    assert d.app.editor.off_slide() == [] and not blinking(d, 9000)
    d.at(10000).key("PgUp")
    assert blinking(d, 10000) and blinking(d, 11000) and not blinking(d, 12000)
    d.at(13000).key("F5").key("Esc")                             # back from presenting: a visit too
    assert blinking(d, 13000) and not blinking(d, 15000)
    rect(d.at(16000), (100, 20, 20, 10)).key("Up", times=30)     # another object, wholly off the top:
    assert blinking(d, 16000) and d.app.frame().get(105, 0) == WHITE        # every shadow blinks
    d.at(18000).key("Up")                                        # farther off: nothing new
    assert not blinking(d, 18000)
    d.key("Ctrl+z", "Ctrl+z")                                    # an undo is no visit
    assert box(d, 1) == (100, 20, 20, 10) and not blinking(d, 18000)
    d.key("Ctrl+y")                                              # wholly off again: two blinks
    assert box(d, 1)[1] < 0 and blinking(d, 18000)


def test_each_side_has_its_edge_and_a_corner_has_both_four_pixels_long():
    v = View()
    assert marks.shadow_lines((350, 20, 30, 10), v) == [(319, 20, 1, 10)]
    assert marks.shadow_lines((40, -50, 30, 10), v) == [(40, 0, 30, 1)]
    assert marks.shadow_lines((40, 200, 30, 10), v) == [(40, 179, 30, 1)]
    assert marks.shadow_lines((-50, -50, 30, 10), v) == [(0, 0, 4, 1), (0, 0, 1, 4)]           # beyond the top left
    assert marks.shadow_lines((350, 200, 30, 10), v) == [(316, 179, 4, 1), (319, 176, 1, 4)]
    assert marks.shadow_lines((-50, 170, 30, 30), v) == [(0, 170, 1, 10)]                      # cut to the edge
    assert marks.shadow_lines((300, 20, 30, 10), v) == []        # some of it is on the slide: it shows itself
    assert marks.off_slide((300, 20, 30, 10)) == "" and marks.off_slide((-50, -50, 30, 10)) == "nw"


def test_a_shadow_is_never_shorter_than_four_pixels():
    v = View()
    assert marks.shadow_lines((-10, 60, 1, 1), v) == [(0, 59, 1, 4)]         # a single pixel: about where it is
    assert marks.shadow_lines((-10, 0, 1, 2), v) == [(0, 0, 1, 4)]           # at an end: kept on the edge
    assert marks.shadow_lines((-10, 179, 1, 1), v) == [(0, 176, 1, 4)]
    assert marks.shadow_lines((100, -10, 3, 3), v) == [(100, 0, 4, 1)]


def test_zoomed_in_the_shadow_is_on_the_screens_edge_where_the_view_shows_the_object_to_be():
    v = View()
    v.zoom_at(0, 0, 4)                                           # the top left quarter of a quarter: 80x45 slide pixels
    assert marks.shadow_lines((-40, 10, 30, 10), v) == [(0, 40, 1, 40)]      # four times as long
    assert marks.shadow_lines((-40, 100, 30, 10), v) == [(0, 176, 1, 4)]     # below what the view shows
    assert marks.shadow_lines((350, 10, 30, 10), v) == [(319, 40, 1, 40)]    # off the far side: that edge all the same


def test_no_shadow_in_the_preview_or_while_presenting_and_a_click_on_one_takes_nothing():
    d = rect(Driver(), (2, 60, 40, 30)).key("Left", times=42).key("Esc").at(1000)
    assert d.app.frame().get(0, 70) == WHITE
    d.hold("Space")
    assert d.app.previewing and d.app.frame().get(0, 70) == BLACK
    d.release("Space").key("F5")
    assert d.app.mode == "present" and d.app.frame().get(0, 70) == BLACK
    d.key("Esc")
    assert d.app.frame().get(0, 70) == WHITE                     # and no click takes it: a sign only
    d.at(3000).click(0, 70)
    assert not d.session.selected()


# -- the wheel, and the 50% view -------------------------------------------------------------------
def half(d) -> bool:
    return d.app.editor.view.half


def out2(d, at=(150, 100)) -> Driver:
    """Two ticks out, after a rest: from 1x into the 50% view."""
    d.at(d.app.now + 1000).wheel(*at, 1).at(d.app.now + 100).wheel(*at, 1)
    assert half(d)
    return d


def in2(d, at=(150, 100)) -> Driver:
    """Two ticks in, after a rest: from the 50% view back to 1x."""
    d.at(d.app.now + 1000).wheel(*at, -1).at(d.app.now + 100).wheel(*at, -1)
    assert not half(d) and d.app.editor.view.k == 1
    return d


def hint(d):
    return d.app.editor.status.hint()


def test_one_tick_out_from_1x_only_says_what_a_second_does_and_the_second_shows_the_whole_area():
    d = rect(Driver()).at(5000)
    d.wheel(150, 100, 1)
    assert not half(d) and hint(d) == [("Wheel again", "whole area")]
    assert d.app.next_wake() <= 1501                             # the hint goes by itself
    d.at(5300).wheel(150, 100, 1)
    assert half(d) and d.app.editor.view.k == 1
    assert hint(d) == [("Drag", "move"), ("Wheel", "normal size"), ("?", "help")]
    assert d.app.editor.status.parts() == ("RECT 40x30 AT 100,60", "50%", "1/1")
    d.at(6000).wheel(150, 100, 1).wheel(150, 100, 1)             # nothing further out
    assert half(d)


def test_a_first_tick_left_alone_is_forgotten():
    d = rect(Driver()).at(5000).wheel(150, 100, 1)
    d.at(6501)
    assert hint(d) != [("Wheel again", "whole area")]
    d.wheel(150, 100, 1)                                         # too late: the first of two again
    assert not half(d) and hint(d) == [("Wheel again", "whole area")]
    d.at(6600).wheel(150, 100, -1)                               # the other way: zoomed in, and nothing owed
    assert d.app.editor.view.k == 2 and not half(d)


def test_a_roll_out_from_a_zoom_stops_at_1x_until_the_wheel_has_rested():
    d = rect(Driver()).at(5000)
    d.wheel(150, 100, -1, times=3)
    assert d.app.editor.view.k == 4
    d.at(6000)
    for n in range(12):                                          # one long roll out, a tick every 30 ms
        d.at(6000 + 30 * n).wheel(150, 100, 1)
    assert d.app.editor.view.k == 1 and not half(d) and hint(d) != [("Wheel again", "whole area")]
    d.at(6000 + 30 * 11 + 399).wheel(150, 100, 1)                # still the same roll: not rested yet
    assert not half(d)
    d.at(d.app.now + 400).wheel(150, 100, 1)                     # rested: the first of two
    assert not half(d) and hint(d) == [("Wheel again", "whole area")]
    d.at(d.app.now + 50).wheel(150, 100, 1)
    assert half(d)


def test_two_ticks_in_come_back_to_1x_and_that_roll_stops_there_too():
    d = out2(rect(Driver()))
    d.at(d.app.now + 1000).wheel(150, 100, -1)
    assert half(d) and hint(d) == [("Wheel again", "normal size")]
    for n in range(6):                                           # and on it rolls
        d.at(d.app.now + 30).wheel(150, 100, -1)
    assert not half(d) and d.app.editor.view.k == 1              # at 1x, not zoomed in
    d.at(d.app.now + 400).wheel(150, 100, -1)
    assert d.app.editor.view.k == 2


def test_the_wheel_does_not_leave_1x_in_the_middle_of_a_drag_and_zooms_behind_a_box_as_ever():
    d = rect(Driver()).at(5000).down(120, 75).move(130, 75)
    d.wheel(130, 75, 1).at(5100).wheel(130, 75, 1)
    assert not half(d)
    d.up(130, 75)
    assert box(d) == (110, 60, 40, 30)
    d.key("Alt+o", "l")                                          # Object > Outline..., over the slide
    d.app.frame()
    p, view = d.app.stack.top, d.app.editor.view
    bx, by, bw, bh = p.box
    out = (bx - 20, by + 10) if bx > 40 else (bx + bw + 20, by + 10)
    d.at(6000).wheel(*out, -1)                                   # the wheel over the slide: zoomed
    assert view.k == 2 and d.app.stack.top is p
    d.wheel(bx + 5, by + bh // 2, -1)                            # over the box: the box's, as ever
    assert view.k == 2
    d.key("Ctrl+=")
    assert view.k == 3
    d.key("Ctrl+-", "Ctrl+-", "Ctrl+-")                          # to 1x, then the 50% view
    assert half(d) and d.app.stack.top is p
    d.at(8000).wheel(*out, -1).at(8100).wheel(*out, -1)          # back to 1x
    assert view.k == 1 and not half(d) and d.app.stack.top is p
    style = d.session.slide.objects[0].style
    d.key("Right", "Enter")                                      # the box works on, and its change is kept
    assert p.closed and d.session.slide.objects[0].style != style


def test_the_50_percent_view_is_the_slide_at_half_size_in_the_middle_of_all_there_is():
    d = rect(Driver(), (100, 60, 40, 30))
    d.key("Left", times=250).key("Esc")
    assert box(d) == (-150, 60, 40, 30)
    out2(d).move(300, 170)
    f, v = d.app.frame(), d.app.editor.view
    assert v.box((0, 0, 320, 180)) == (80, 45, 160, 90) and v.to_slide(80, 45) == (0, 0)
    assert f.get(80, 45) == (0, 0, 0) and f.get(239, 134) == (0, 0, 0)       # the slide, black
    assert f.get(79, 44) == T.EDGE and f.get(240, 135) == T.EDGE             # its frame, just outside it
    assert f.get(40, 40) == (64, 64, 64)                                     # around it: the color of the bars
    assert v.box(box(d)) == (5, 75, 20, 15)
    assert f.get(5, 75) == WHITE and f.get(24, 89) == WHITE and f.get(25, 89) == (64, 64, 64)
    assert d.app.editor.off_slide() == []                        # no shadows: the thing itself is there


def test_the_surround_is_the_bars_color_whatever_it_is():
    d = Driver(prefs={"bars": [0, 128, 128]})
    out2(d).move(300, 170)
    assert d.app.frame().get(40, 40) == (0, 128, 128)


# -- looking changes nothing ---------------------------------------------------------------------------
from pixeldeck.pixels.region import Region  # noqa: E402


def state(d) -> tuple:
    """What is going on in the editor, as going to the 50% view and back
    must leave it."""
    ed, s = d.app.editor, d.session
    mq = ed.pixels
    return (s.tool, s.pixel_shape, s.selection, s.deck, s.working, ed.sketching, ed.typing,
            ed.typing.caret if ed.typing is not None else None, mq.sel,
            mq.lifted.box if mq.lifted is not None else None,
            len(s.history.undo_stack), len(s.history.redo_stack))


def sketch(d) -> Driver:
    """A sketch drawn with the Pencil, still being drawn in."""
    d.key("p").at(1000).drag((100, 60), (140, 80)).at(2000)
    assert d.app.editor.sketching is not None
    return d


@pytest.mark.parametrize("what", ["pencil", "pixels", "lifted", "typing", "gif", "several"])
def test_going_to_the_50_percent_view_and_back_changes_nothing_at_all(what):
    d = Driver()
    if what == "pencil":
        sketch(d)
    elif what == "pixels":
        sketch(d).key("q").at(3000).drag((105, 62), (120, 75)).at(4000)
        assert d.app.editor.marquee_region() == Region.rect((105, 62, 16, 14))
    elif what == "lifted":
        sketch(d).key("q").at(3000).drag((105, 62), (120, 75)).at(4000).key("Right", "Right")
        assert d.app.editor.lifted() is not None
    elif what == "typing":
        d.key("t").at(1000).click(60, 60).type("hello").key("Left", "Left")
        assert d.app.editor.typing.caret == 3
    elif what == "gif":
        d.open_sample(6).at(1000).click_on("slime2").key("Enter", ".")
        assert d.app.editor.gif_editing is not None and d.app.editor.gif_editing.working.frame > 0
    else:
        rect(rect(d), (10, 10, 20, 20)).key("Ctrl+a")
    before = state(d)
    out2(d)
    d.move(200, 100).move(30, 30)                                # looking about
    if what != "typing":                                         # (while a text is typed, a key goes back to it)
        d.key("z", "F7")                                         # keys of nothing
    assert d.app.editor.halfview.resume is None
    in2(d)
    assert state(d) == before
    out2(d).key("Esc")                                           # Esc comes back too
    assert not half(d) and state(d) == before


def test_while_a_text_is_typed_a_key_goes_back_to_it():
    d = Driver().key("t").at(1000).click(60, 60).type("hel")
    out2(d).key("l")
    assert not half(d) and d.app.editor.typing.obj.text == "hell"
    out2(d).key("Left")                                          # the cursor's key, not a nudge
    assert not half(d) and d.app.editor.typing.caret == 3


def test_a_tools_key_and_enter_go_back_to_1x_and_are_done_there():
    d = out2(rect(Driver())).key("r")                            # Rectangle
    assert not half(d) and d.session.tool == "rect"
    d = sketch(Driver())
    before = state(d)
    out2(d).key("Enter")                                         # drawn in already: back to it
    assert not half(d) and state(d) == before
    out2(d).key("f")                                             # Floodfill: at 1x, in the same bitmap
    assert not half(d) and d.session.tool == "fill" and d.app.editor.sketching is not None
    d = out2(rect(Driver()))
    d.at(d.app.now + 1000).click(60, 60)                         # something done there: the Select tool has the keys
    assert half(d) and not d.session.selection
    d.key("p")
    assert not half(d) and d.session.tool == "pencil"


# -- arranging in the 50% view -------------------------------------------------------------------------
def at_half(d, x, y):
    """The canvas pixel of slide pixel (x, y) in the 50% view."""
    return d.app.editor.view.block(x, y)


def on(d, n=0):
    """A canvas pixel of the nth rectangle's outline in the 50% view (it is
    hollow: only its outline is clicked): the middle of its top side."""
    x, y, w, _h = box(d, n)
    return at_half(d, x + w // 2, y)


def test_what_is_off_the_slide_is_selected_dragged_and_nudged_there_with_the_select_tool():
    d = rect(Driver(), (100, 60, 40, 30)).key("Left", times=250).key("Esc")
    out2(d)
    cx, cy = on(d)
    d.move(cx, cy)
    assert d.app.pointer_kind() == "move" and d.app.editor.hovered() is d.session.slide.objects[0]
    d.move(*at_half(d, -130, 75))                                # inside it: hollow, so nothing to take
    assert d.app.pointer_kind() == "arrow"
    d.move(cx, cy)
    assert d.app.editor.status.parts()[0] == "RECT 40x30 AT -150,60"
    d.at(d.app.now + 1000).click(cx, cy)
    assert d.session.selected() and d.session.tool == "select" and half(d)
    d.key("Right", "Down")                                       # the arrow keys: one slide pixel, as ever
    assert box(d) == (-149, 61, 40, 30)
    d.at(d.app.now + 1000).down(cx, cy).move(cx + 100, cy + 10).up(cx + 100, cy + 10)
    assert box(d) == (51, 81, 40, 30)                            # the mouse: two slide pixels to a screen pixel
    d.key("Ctrl+z")
    assert box(d) == (-149, 61, 40, 30) and half(d)
    d.key("Ctrl+d")
    assert len(d.session.slide.objects) == 2 and half(d)
    assert len(d.session.selected()) == 1
    d.key("Esc")                                                 # Esc: first what is selected goes
    assert half(d) and not d.session.selection and len(d.session.slide.objects) == 2
    d.key("Esc")                                                 # with nothing selected: back to 1x
    assert not half(d)


def test_a_box_dragged_there_selects_what_it_encloses_and_shift_click_adds():
    d = rect(Driver(), (100, 60, 40, 30)).key("Left", times=250)
    rect(d, (100, 110, 40, 30)).key("Left", times=250).key("Esc")
    out2(d)
    a, b = at_half(d, -158, 50), at_half(d, -100, 150)
    d.at(d.app.now + 1000).down(*a).move(*b).up(*b)
    assert len(d.session.selected()) == 2
    d.key("Esc").at(d.app.now + 1000).click(*on(d, 0))
    assert len(d.session.selected()) == 1
    d.at(d.app.now + 1000).click(*on(d, 1), shift=True)
    assert len(d.session.selected()) == 2


def test_nothing_is_resized_or_rotated_there_and_there_is_no_enter_mark():
    d = rect(Driver())
    out2(d)
    ed = d.app.editor
    assert ed.enter_mark() is None
    x, y, w, h = ed.view.box(box(d))
    d.at(d.app.now + 1000).click(*on(d))                         # selected, in the 50% view
    assert d.session.selected()
    for px, py in ((x, y), (x + w - 1, y + h // 2), (x + w // 2, y - 6)):    # a corner, a wall, the handle's place
        d.move(px, py)
        assert d.app.pointer_kind() in ("move", "arrow")
    d.at(d.app.now + 1000).down(x + w - 1, y + h // 2).move(x + w + 20, y + h // 2).up(x + w + 20, y + h // 2)
    assert box(d) == (142, 60, 40, 30)                           # its wall dragged 21 pixels: moved 42, never resized


def test_a_double_click_there_goes_in_at_1x():
    d = Driver().key("t").at(1000).click(60, 60).type("hello").key("Esc")
    out2(d)
    x, y, w, h = d.app.editor.view.box(box(d))
    d.at(d.app.now + 1000).click(x + w // 2, y + h // 2).at(d.app.now + 100).click(x + w // 2, y + h // 2)
    assert not half(d) and d.app.editor.typing is not None


def test_the_menus_work_there_and_another_slide_keeps_the_view():
    d = rect(Driver())
    d.key("Ctrl+m", "PgUp")
    out2(d)
    d.key("Alt+o")
    assert d.top_name == "BarMenu" and half(d)
    d.key("Esc", "Esc", "PgDn")
    assert half(d) and d.session.slide_no == 1
    d.right_click(40, 40)
    assert d.top_name == "ContextMenu" and half(d)
    d.key("Esc")
    d.hold("Space")                                              # the preview: the slide at normal size
    assert d.app.previewing and d.app.frame().get(40, 40) == (0, 0, 0)
    d.release("Space")
    assert half(d)


# -- back at 1x, what was going on comes back --------------------------------------------------------
def test_after_arranging_the_tool_comes_back_and_the_picture_is_drawn_in_again():
    d = sketch(Driver())
    pic = d.session.selected()[0].id
    out2(d)
    d.at(d.app.now + 1000).click(20, 20)                         # on the surround: deselected, with the Select tool
    assert d.session.tool == "select" and d.app.editor.sketching is None and not d.session.selection
    d.at(d.app.now + 1000).click(*at_half(d, 120, 70))           # the sketch again
    in2(d)
    assert d.session.tool == "pencil" and d.app.editor.sketching is not None
    assert d.app.editor.sketching.id == pic


def test_the_selected_pixels_come_back_with_the_picture_and_move_with_it():
    d = sketch(Driver()).key("q").at(3000).drag((105, 62), (120, 75)).at(4000)
    was = d.app.editor.marquee_region()
    out2(d)
    cx, cy = at_half(d, 120, 70)
    d.at(d.app.now + 1000).down(cx, cy).move(cx + 10, cy + 5).up(cx + 10, cy + 5)   # the sketch, moved 20 and 10
    assert d.app.editor.marquee_region() is None and d.session.tool == "select"
    in2(d)
    assert d.session.tool == "marquee" and d.app.editor.sketching is not None
    assert d.app.editor.marquee_region() == was.moved(20, 10)
    d.key("p")                                                   # and the Pencil draws only in them, as before
    assert d.app.editor.drawing_clip() == was.moved(20, 10)


def test_they_do_not_come_back_to_a_picture_that_is_no_longer_selected_or_no_longer_the_same():
    d = sketch(Driver()).key("q").at(3000).drag((105, 62), (120, 75)).at(4000)
    out2(d)
    d.at(d.app.now + 1000).click(20, 20)                         # nothing selected
    in2(d)
    assert d.session.tool == "select" and d.app.editor.marquee_region() is None   # Select pixels needs a bitmap
    d = sketch(Driver()).key("q").at(3000).drag((105, 62), (120, 75)).at(4000)
    out2(d).key("Ctrl+z")                                        # the stroke undone there: another picture, or none
    in2(d)
    assert d.app.editor.marquee_region() is None


def test_a_text_is_typed_in_again_with_its_cursor_and_a_gif_is_on_its_frame():
    d = Driver().key("t").at(1000).click(60, 60).type("hello").key("Left", "Left")
    out2(d)
    x, y, w, h = d.app.editor.view.box(d.app.editor.typing.obj.box())
    d.at(d.app.now + 1000).down(x + w // 2, y + h // 2).move(x + w // 2 + 20, y + h // 2).up(x + w // 2 + 20, y + h // 2)
    assert d.app.editor.typing is None and d.session.tool == "select" and len(d.session.selected()) == 1
    in2(d)
    t = d.app.editor.typing
    assert t is not None and t.obj.text == "hello" and t.caret == 3 and d.session.tool == "text"
    assert t.obj.box()[0] == 60 + 40
    d = Driver().open_sample(6).at(1000)
    d.click_on("slime2").key("Enter", ".")
    frame = d.app.editor.gif_editing.working.frame
    out2(d).key("Right")                                         # nudged there
    assert d.app.editor.gif_editing is None and half(d)
    in2(d)
    ge = d.app.editor.gif_editing
    assert ge is not None and ge.working.frame == frame > 0 and d.session.tool == "pencil"


# -- what would be missed has a mark, and the mark is clicked ---------------------------------------
from pixeldeck.doc.objects import Bitmap  # noqa: E402
from pixeldeck.pixels.surface import Image  # noqa: E402


def with_bitmap(d, rows, x, y) -> int:
    px = {"r": b"\xff\x00\x00\xff", ".": bytes(4)}
    img = Image(len(rows[0]), len(rows), b"".join(px[ch] for row in rows for ch in row))
    s = d.session
    bmp = Bitmap.from_image(img, x, y, s.new_id())
    s.commit_slide(s.current.add(bmp), ())
    return bmp.id


def test_a_see_through_object_and_a_single_pixel_off_the_slide_have_a_mark_in_the_50_percent_view():
    d = Driver().key("Ctrl+m")                                   # a new slide, with an empty title at (12, 8)
    clear = with_bitmap(d, ["...."] * 4, 40, 40)                 # on the slide, nothing to see
    dot = with_bitmap(d, ["r"], -100, 20)                        # one pixel, out on its own
    star = with_bitmap(d, ["r"], 200, 20)                        # one pixel on the slide: it shows, as stars do
    out2(d).move(300, 170)
    ed = d.app.editor
    assert ed.faint() == [clear, dot]
    f = d.app.frame()
    for oid in (clear, dot):
        x, y, w, h = marks.faint_box(ed.view.box(d.session.slide.find(oid).box()))
        assert w >= 7 and h >= 7
        assert f.get(x, y) == WHITE and f.get(x + 1, y) != WHITE and f.get(x + 2, y) == BLACK   # dotted
    x, y, w, h = marks.faint_box(ed.view.box(d.session.slide.find(star).box()))
    assert f.get(x, y) == (0, 0, 0)                              # no mark round the star
    s = d.session                                                # the empty title has none either (above), but
    unseen = replace(s.current.title_obj, text="Hidden", style=Style(ink=(0, 0, 0)))   # one with text has
    s.commit_slide(s.current.replace_obj(unseen), ())
    assert ed.faint() == [unseen.id, clear, dot]


def test_a_click_inside_the_mark_takes_the_object():
    d = Driver()
    clear = with_bitmap(d, ["...."] * 4, 40, 40)
    dot = with_bitmap(d, ["r"], -100, 20)
    d.at(1000).click(41, 41)
    assert not d.session.selection                               # at 1x: nothing of it to click
    out2(d)
    ed = d.app.editor
    for oid in (dot, clear):
        x, y, w, h = marks.faint_box(ed.view.box(d.session.slide.find(oid).box()))
        d.move(x + 1, y + 1)
        assert d.app.pointer_kind() == "move" and ed.hovered().id == oid
        d.at(d.app.now + 1000).click(x + 1, y + 1)
        assert d.session.selection == {oid}
    d.key("Right")
    assert d.session.slide.find(clear).box()[:2] == (41, 40)
