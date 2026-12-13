"""Grabbing a box by its ants, with no handles (specification, sections 5.4,
6 and 6.2): the walls and corners of a selected object, of a sketch under
the Pencil and of the Marquee's rectangle; and Mirror's lines, dragged where
they cross the walls and drawn as a zipper or a dotted line."""

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.style import Style
from pixeldeck.edit import folds
from pixeldeck.pixels import shapes
from pixeldeck.editor import marks
from pixeldeck.ui import theme as T

from devtools.driver import DECKS, Driver, noise_over

pytestmark = pytest.mark.commit

RED, BLUE = (255, 0, 0), (0, 0, 255)


def light(color) -> bool:
    r, g, b = color[:3]
    return 299 * r + 587 * g + 114 * b >= 128000


def px(d, x, y):
    pic = d.session.slide.objects[-1]
    i = 4 * ((y - pic.y) * pic.src_w + (x - pic.x))
    return tuple(pic.rgba[i:i + 4])


# -- the Select tool ------------------------------------------------------------------------------
def test_the_pointer_says_which_way_the_ants_under_it_resize():
    d = Driver().open_sample(4).click_on("rect")
    ed = d.app.editor
    x, y, w, h = ed.view.box(d.obj("rect").box())
    x1, y1 = x + w - 1, y + h - 1
    cy = y + h // 2
    assert [ed.pointer(*p) for p in ((x, y), (x1, y1), (x1, y), (x, y1))] == \
        ["corner_nw", "corner_se", "corner_ne", "corner_sw"]
    assert ed.pointer(x, cy) == "wall_w" and ed.pointer(x1, cy) == "wall_e"
    assert [ed.pointer(*p) for p in ((x - 1, cy), (x1 + 1, cy), (x - 1, y - 1))] == ["arrow"] * 3   # just outside: nothing grabs
    assert ed.pointer(x + w // 2, y) == "wall_n" and ed.pointer(x + w // 2, y1) == "wall_s"
    assert ed.pointer(x + 3, y + 3) == "move"                      # inside: a drag moves it
    tx, ty = __import__("pixeldeck.editor.marks", fromlist=["x"]).rotation_handle_at((x, y, w, h))
    assert ed.pointer(tx, ty) == "rotate"
    assert ed.pointer(5, 175) == "arrow"                           # off it


def test_a_wall_dragged_by_its_ants_moves_that_side_only():
    d = Driver().open_sample(4).click_on("rect")
    x, y, w, h = d.obj("rect").box()
    d.drag((x + w - 1, y + h // 2), (x + w + 5, y + h // 2 + 4))  # the right side, by its ants
    assert d.obj("rect").box() == (x, y, w + 6, h)
    d.drag((x + w // 2, y), (x + w // 2, y - 5))                  # the top side, by its ants
    assert d.obj("rect").box() == (x, y - 5, w + 6, h + 5)


# -- a sketch under the Pencil ---------------------------------------------------------------------
def test_zoomed_in_the_edge_pixels_of_a_sketch_are_drawn_on_and_only_the_ants_grab():
    d = Driver()
    d.key("p").drag((100, 60), (140, 90))
    ed = d.app.editor
    d.wheel(120, 75, -1, times=3)                                  # 4x
    assert ed.view.k == 4
    x, y, w, h = ed.view.box(d.session.selected()[0].box())
    mid = y + h // 2
    assert ed.pointer(x, mid) == "wall_w" and ed.pointer(x - 1, mid) != "wall_w"    # only the ants grab
    assert ed.pointer(x + 1, mid) == "tip"                         # still the outermost pixel, inside the ants


# -- the Marquee -----------------------------------------------------------------------------------
def test_the_marquees_ants_resize_it_within_the_bitmap_and_ctrl_shift_drag_moves_it():
    from pixeldeck.doc.objects import Bitmap
    from pixeldeck.pixels.surface import Image
    d = Driver()
    s = d.session
    bmp = Bitmap.from_image(Image(80, 40, b"\xff\x00\x00\xff" * 3200), 30, 30, s.new_id())
    s.commit_slide(s.current.add(bmp), {bmp.id})                   # (30, 30, 80, 40)
    d.key("q").drag((40, 40), (59, 49))                            # (40, 40, 20, 10)
    ed = d.app.editor
    assert ed.pointer(59, 45) == "wall_e" and ed.pointer(40, 40) == "corner_nw"
    d.drag((59, 45), (69, 45))
    assert ed.marquee() == (40, 40, 30, 10)
    d.drag((40, 40), (35, 38))                                     # the top-left corner
    assert ed.marquee() == (35, 38, 35, 12)
    d.drag((35, 38), (20, 20))                                     # past the bitmap: cut to it
    assert ed.marquee() == (30, 30, 40, 20)
    d.down(50, 40, shift=True, ctrl=True).move(55, 42, shift=True, ctrl=True).up(55, 42)
    assert ed.marquee() == (35, 32, 40, 20) and ed.lifted() is None
    d.drag((50, 40), (52, 40))                                     # a plain drag still lifts the pixels
    assert ed.lifted() is not None


# -- Mirror's lines ---------------------------------------------------------------------------------
def square(d):
    """A 10x10 sketch at (100, 50) under the Pencil, Mirror left to right on."""
    d.session.style = Style(ink=RED)
    d.key("p").drag((100, 50), (109, 59))
    d.key("Alt+t", "m", "h", "Alt")
    return d.session.selected()[0]


def now(d, obj):
    """`obj` as it is on the slide now: Mirror is the picture's own, and
    each change to it gives a new object."""
    return d.session.slide.find(obj.id)


def half(ink, under):
    """A mirror line's pixel at rest: `ink` half see-through over `under`."""
    a = marks.FOLD_ALPHA
    return tuple((ink[k] * a + under[k] * (255 - a) + 127) // 255 for k in range(3))


HALF_WHITE = half(T.WHITE, T.PALETTES["dark"]["PAPER"])            # over a new deck's black slide
ROWS = (51, 52, 53, 56)         # rows of the square's columns 104-106 inside the ants, clear of its red stroke


def test_a_fold_between_two_pixels_is_a_zipper_and_one_through_a_pixel_a_dotted_line():
    d = Driver()
    pic = square(d)
    assert folds.at(now(d, pic))[0] == 210                          # between 104 and 105
    d.move(200, 150)                                               # the pointer off the line: at rest
    f = d.app.frame()                                              # inside the ants, on dark pixels
    assert [f.get(104, row) == HALF_WHITE for row in ROWS] == [False, True, False, True]
    assert [f.get(105, row) == HALF_WHITE for row in ROWS] == [True, False, True, False]
    d.move(104, 50)                                                # on its grabber, where it crosses the top wall
    f = d.app.frame()
    assert [f.get(104, row) == T.WHITE for row in ROWS] == [False, True, False, True]    # solid now
    d.drag((104, 50), (105, 50))                                   # grabbed where it crosses the top wall
    assert folds.at(d.session.selected()[0])[0] == 211      # through the middle of 105
    d.move(200, 150)                                               # the pointer off the line
    f = d.app.frame()
    assert [f.get(105, row) == HALF_WHITE for row in ROWS] == [False, True, False, True]
    assert not any(f.get(104, row) in (T.WHITE, HALF_WHITE) or f.get(106, row) in (T.WHITE, HALF_WHITE)
                   for row in ROWS)


def test_a_line_is_solid_only_while_it_can_be_grabbed_or_is_dragged_never_for_the_walls_grabber():
    d = Driver()
    square(d)
    ed = d.app.editor
    for spot in ((100, 55), (101, 50)):                            # the west wall's grabber, a corner's (on the top ants)
        d.move(*spot)
        assert ed.pointer(*spot) != "fold_v"
        assert d.app.frame().get(104, 52) == HALF_WHITE            # the line stays half see-through
    d.down(104, 50).move(104, 120)                                 # dragging it, the pointer off its end
    assert d.app.frame().get(104, 52) == T.WHITE
    d.up(104, 120).move(200, 150)
    assert d.app.frame().get(104, 52) == HALF_WHITE


def test_a_fold_shows_on_a_drawing_of_any_color_even_the_keys_own():
    """Each of its pixels black on a light one, white on a dark one."""
    d = Driver()
    d.session.style = Style(ink=T.HOT)
    d.key("p", "+", "+", "+", "+", "+")                          # a 9x9 tip
    for y in range(52, 100, 6):
        d.drag((52, y), (100, y))                                  # a solid yellow block
    d.key("Alt+t", "m", "h", "Alt")
    pic = d.session.selected()[0]
    x, y, w, h = pic.box()
    a, b = marks.fold_lines(folds.at(now(d, pic))[0], 0, 1)     # the columns it is drawn in
    d.move(300, 170)                                               # the pointer off the line: at rest
    f = d.app.frame()
    seen = {f.get(cx, y + h // 2 + j) for cx in (a, b) for j in (0, 1)}
    assert seen == {T.HOT[:3], half(T.BLACK, T.HOT)}               # half black on the yellow, every other pixel
    d.move(a, y)                                                   # on its grabber: the line solid
    f = d.app.frame()
    seen = {f.get(cx, y + h // 2 + j) for cx in (a, b) for j in (0, 1)}
    assert seen == {T.HOT[:3], T.BLACK}


def test_a_moved_fold_mirrors_about_where_it_is_and_the_pointer_shows_it():
    d = Driver()
    square(d)
    ed = d.app.editor
    assert ed.pointer(104, 59) == "fold_v" and ed.pointer(104, 55) == "tip"
    d.drag((104, 50), (105, 50))                                   # through the middle of 105
    d.session.style = Style(ink=BLUE)
    d.click(101, 52)
    assert px(d, 101, 52) == BLUE + (255,) and px(d, 109, 52) == BLUE + (255,)
    d.key("f").click(102, 57)                                      # Floodfill mirrors about it too
    assert px(d, 108, 57) == BLUE + (255,)


def test_a_double_click_on_a_line_or_center_puts_it_back_in_the_middle():
    d = Driver()
    square(d)
    d.drag((104, 50), (107, 50))
    assert folds.moved(d.session.selected()[0])
    d.at(1000).click(106, 50).at(1100).click(106, 50)                # 213: a dotted line through the middle of 106
    assert not folds.moved(d.session.selected()[0])
    assert folds.at(d.session.selected()[0])[0] == 210
    d.at(3000).drag((104, 50), (107, 50))
    d.key("Alt+t", "m", "c")
    assert not folds.moved(d.session.selected()[0])


def test_a_moved_fold_stays_put_while_a_wall_moves_and_goes_with_the_bitmap():
    d = Driver()
    square(d)
    d.drag((104, 50), (106, 50))                                   # 212: between 105 and 106
    d.drag((100, 55), (95, 55))                                    # the left wall, 5 further out
    pic = d.session.selected()[0]
    assert pic.box()[0] == 95 and folds.at(now(d, pic))[0] == 212
    moved = pic.moved(10, 0)
    assert folds.at(moved)[0] == 232


def test_the_lines_follow_a_wall_while_it_is_dragged():
    # While a wall is dragged, the lines run across the bitmap as shown and
    # through its middle, as they will once the button is released. (Until
    # then they kept the bitmap's old box until the release.)
    d = Driver()
    pic = square(d)
    ed = d.app.editor
    assert ed.mirror_lines()[:2] == (pic.box(), (210, 110))
    d.down(109, 55).move(119, 55)                                  # the right wall, 10 further out
    assert ed.mirror_lines()[:2] == ((100, 50, 20, 10), (220, 110))
    d.up(119, 55)
    assert ed.mirror_lines()[:2] == ((100, 50, 20, 10), (220, 110))


def test_a_moved_line_stays_put_while_a_wall_is_dragged():
    d = Driver()
    square(d)
    ed = d.app.editor
    d.drag((104, 50), (106, 50))                                   # 212: between 105 and 106
    d.down(109, 55).move(119, 55)
    assert ed.mirror_lines()[:2] == ((100, 50, 20, 10), (212, 110))
    d.up(119, 55)
    assert ed.mirror_lines()[:2] == ((100, 50, 20, 10), (212, 110))


# -- the grabbers: drawn on the ants --------------------------------------------------------------
def inks_on(color):
    """A grabber's own color and the one round it, on an outline of `color`:
    black in white on a light one, white in black on a dark one."""
    return (T.BLACK, T.WHITE) if light(color) else (T.WHITE, T.BLACK)


def test_over_a_wall_a_bar_lies_on_the_ants_in_the_ink_that_shows_on_them():
    d = Driver().open_sample(4).click_on("rect")
    x, y, w, h = d.app.editor.view.box(d.obj("rect").box())
    mx = x + w // 2
    d.move(mx, y)                                                  # on the top ants
    f = d.app.frame()
    ink, edge = inks_on(d.obj("rect").style.ink)                  # the top wall lies on its outline
    assert all(f.get(mx + i, y) == ink for i in range(-7, 8))
    assert f.get(mx, y - 1) == edge and f.get(mx, y + 1) == edge
    assert f.get(mx - 9, y) != ink or f.get(mx - 10, y) != ink    # the ants again beyond it


@pytest.mark.parametrize("outline", [(255, 255, 255), (20, 16, 36)])
def test_a_grabber_on_a_white_outline_is_black_and_on_a_dark_one_white(outline):
    d = Driver()
    d.session.style = Style(ink=outline, fill=(214, 72, 104))
    d.key("r").drag((40, 40), (120, 90)).key("s")
    d.move(80, 40)
    f = d.app.frame()
    ink, edge = inks_on(outline)
    assert d.app.pointer_kind() == "wall_n" and f.get(80, 40) == ink and f.get(80, 39) == edge


def test_over_a_corner_its_two_arms_lie_on_the_ants():
    d = Driver().open_sample(4).click_on("rect")
    x, y, w, h = d.app.editor.view.box(d.obj("rect").box())
    x1, y1 = x + w - 1, y + h - 1
    d.move(x1, y1)
    f = d.app.frame()
    ink, edge = inks_on(d.obj("rect").style.ink)
    assert all(f.get(x1 - i, y1) == ink and f.get(x1, y1 - i) == ink for i in range(9))
    assert f.get(x1 + 1, y1 + 1) == edge


def test_against_the_corner_of_the_screen_the_grabber_is_still_there():
    d = Driver()
    d.key("p", "+", "+", "+").drag((2, 2), (40, 30))                    # a sketch from the very corner
    pic = d.session.selected()[0]
    assert pic.box()[:2] == (0, 0)
    d.move(0, 0)
    assert d.app.pointer_kind() == "corner_nw"
    f = d.app.frame()
    ink = f.get(0, 0)
    assert ink in (T.WHITE, T.BLACK)
    assert all(f.get(i, 0) == ink and f.get(0, i) == ink for i in range(9))     # both arms, solid


def test_over_a_mirror_line_a_short_bar_lies_across_it_on_the_ants():
    d = Driver()
    square(d)                                                      # fold between 104 and 105
    d.move(104, 50)
    assert d.app.pointer_kind() == "fold_v"
    f = d.app.frame()
    assert [f.get(i, 50) == T.WHITE for i in range(100, 110)] == [False] + [True] * 8 + [False]


# -- hovering with the Select tool: the hover strobe on the object a click would select (tests/behavior/test_ants.py) ----
def edge(f, box):
    x, y, w, h = box
    return [f.get(x + i, y + h - 1) for i in range(w)]             # its bottom line


def test_hovering_a_grabbable_pixel_shows_its_box_in_the_strobe_and_in_ants_once_grabbed(marching_ants):
    d = Driver().open_sample(4)
    ed = d.app.editor
    star = d.obj("star")
    box = ed.view.box(star.box())
    bare = edge(d.at(1200).app.frame(), box)                       # nothing round it yet
    d.move(284, 40)                                                # on the star's top point
    assert d.app.pointer_kind() == "move" and ed.hovered() == star
    strobed = edge(d.app.frame(), box)
    assert strobed != bare and T.WHITE not in strobed              # semi-transparent white, all along
    assert len(set(strobed)) == len(set(bare))
    d.move(200, 170)                                               # off it: gone
    assert ed.hovered() is None and edge(d.app.frame(), box) == bare
    d.at(2000).click(284, 40).at(2100)
    one = edge(d.app.frame(), box)
    assert set(one) == {T.WHITE, T.BLACK}                          # selected: its ants
    d.at(2200)
    assert edge(d.app.frame(), box) != one                         # marching


def test_no_strobe_with_other_tools_or_on_what_is_selected():
    d = Driver().open_sample(4)
    d.move(284, 40)
    assert d.app.editor.hovered() is not None
    d.key("r").move(284, 41)
    assert d.app.editor.hovered() is None
    d.key("s").click(284, 40).move(284, 41)
    assert d.app.editor.hovered() is None                          # it is selected: its ants march


# -- a polygon's points and sides, a line's ends ------------------------------------------------------
def test_a_point_of_a_polygon_gone_into_is_grabbed_and_dragged_alone():
    d = Driver().open_sample(4).click_on("star")
    star = d.obj("star")
    ed = d.app.editor
    assert ed.pointer(290, 52) == "move"                           # the object: its points are a level in
    d.key("Enter")
    assert d.session.tool == "polygon" and ed.tool.editing_points(ed) is not None
    ring = [(290 + i, 52 + j) for j in (-1, 0, 1) for i in (-1, 0, 1)]
    assert {ed.pointer(*p) for p in ring} == {"point"}              # its 3x3 handle
    away = d.move(250, 100).app.frame()
    on = d.move(290, 52).app.frame()
    assert [on.get(*p) for p in ring] == [away.get(*p) for p in ring]   # the handle stays as it is
    d.drag((290, 52), (293, 50))
    moved = d.obj("star")
    assert moved.points[1] == (293, 50)
    assert [p for i, p in enumerate(moved.points) if i != 1] == [p for i, p in enumerate(star.points) if i != 1]
    d.key("Ctrl+z")
    assert d.obj("star").points == star.points                     # one undo step


def test_a_side_of_a_polygon_gone_into_follows_the_pointer_in_any_direction():
    d = Driver().open_sample(4).click_on("star")
    d.key("Enter")
    star = d.obj("star")
    ed = d.app.editor
    assert ed.pointer(299, 52) == "side" and ed.pointer(299, 53) == "polygon"   # on the outline only
    d.drag((299, 52), (303, 55))                                   # along it and across it, both count
    moved = d.obj("star")
    assert moved.points[1] == (294, 55) and moved.points[2] == (312, 55)
    assert [p for i, p in enumerate(moved.points) if i not in (1, 2)] == \
        [p for i, p in enumerate(star.points) if i not in (1, 2)]


def test_a_polygons_walls_are_the_object_and_its_points_and_sides_the_level_in():
    d = Driver().open_sample(4).click_on("star")
    ed = d.app.editor
    assert ed.pointer(284, 35) == "wall_n" and ed.pointer(284, 36) == "move"
    assert ed.enter_mark() is not None
    d.key("Enter")                                                 # in: no walls, every point, on the box's edge too
    assert ed.pointer(284, 35) == "point" and ed.pointer(284, 36) == "point"
    assert ed.pointer(291, 52) == "point" and ed.pointer(292, 52) == "side"
    assert ed.enter_mark() is None
    f = d.app.frame()
    px, py = ed.view.pt(*d.obj("star").points[0])
    assert f.get(px - 1, py) == T.WHITE and f.get(px, py - 2) == T.BLACK      # each point marked by a ring
    d.key("Esc")                                                   # out: the polygon, with the Select tool
    assert d.session.tool == "select" and d.session.selection == {d.obj("star").id}
    assert ed.pointer(284, 35) == "wall_n"


def test_a_lines_ends_are_grabbed_and_dragged():
    d = Driver().open_sample(4).click_on("arrow")
    ed = d.app.editor
    a = d.obj("arrow")
    x, y, w, h = a.box()
    assert ed.pointer(x + w - 1, y) == "arrow"                     # the corner of its box is no wall
    outline = ed.tool.selected_outline(ed)                         # its outline runs along it
    assert outline.pixels[0] == (a.x0, a.y0) and outline.pixels[-1] == (a.x1, a.y1)
    assert ed.pointer(20, 40) == "point"
    d.drag((20, 40), (24, 44))
    a = d.obj("arrow")
    assert (a.x0, a.y0, a.x1, a.y1) == (24, 44, 92, 58)
    mid = shapes.line_points(a.x0, a.y0, a.x1, a.y1)[len(shapes.line_points(a.x0, a.y0, a.x1, a.y1)) // 2]
    assert ed.pointer(*mid) == "move"                              # its middle still moves it
    assert ed.pointer(mid[0], mid[1] - 2) == "arrow"               # by its own pixels only
    assert ed.pointer(24, 44) == ed.pointer(25, 44) == ed.pointer(26, 44) == "point"   # its end: 3 pixels
    assert ed.pointer(27, 45) == "move"


def test_a_side_dragged_says_how_far_and_with_shift_keeps_to_one_axis():
    d = Driver().open_sample(4).click_on("star")
    d.key("Enter")
    d.drag((299, 52), (303, 45), release=False)                    # the right arm's top side
    assert d.app.editor.tool.drag.side_moved == (4, -7)
    d.move(303, 50, shift=True)                                    # mostly across: across only
    assert d.app.editor.tool.drag.side_moved == (4, 0)
    d.up(303, 50)
    assert d.obj("star").points[1] == (294, 52)


# -- the grabber shows on any outline --------------------------------------------------------------
@pytest.mark.parametrize("ink", [T.WHITE, BLUE])
def test_a_grabber_is_black_in_white_on_a_light_outline_and_white_in_black_on_a_dark_one(ink):
    """A grabber takes its color from the object's outline, so it is the
    same on every pixel of a side, at any angle, dashed or not. On the
    default style, a white outline on the black slide, a white grabber
    would not show."""
    own, around = inks_on(ink)
    d = Driver()
    d.session.style = Style(ink=ink)
    d.key("g").click(130, 40).click(190, 50).click(170, 90).key("Enter")
    d.key("Enter").move(160, 45)                                   # gone into; on the top side
    assert d.app.pointer_kind() == "side"
    f = d.app.frame()
    assert f.get(160, 45) == own and around in (f.get(160, 44), f.get(160, 46))


# -- a shape just drawn is selected, with the Select tool active ------------------------------------
@pytest.mark.parametrize("tool", ["r", "i"])
def test_the_shape_just_drawn_is_selected_with_the_select_tool_and_every_handle(tool):
    d = Driver().key(tool).drag((40, 40), (100, 80))
    obj = d.session.selected()[0]
    assert d.session.tool == "select" and d.session.selection == {obj.id}
    x, y, w, h = obj.box()
    ed = d.app.editor
    vx, vy, vw, vh = ed.view.box((x, y, w, h))
    assert ed.pointer(vx + vw - 1, vy + vh - 1) == "corner_se"
    assert ed.pointer(vx + vw // 2, vy + vh // 2) == "move"        # inside: a drag moves it
    assert ed.pointer(*marks.rotation_handle_at((vx, vy, vw, vh))) == "rotate"
    d.drag((x + w - 1, y + h - 1), (x + w + 9, y + h + 4))
    assert len(d.session.slide.objects) == 1                       # nothing new drawn
    assert d.session.slide.objects[0].box() == (x, y, w + 10, h + 5)
    d.key("Ctrl+z")
    assert d.session.slide.objects[0].box() == (x, y, w, h)        # one undo step


@pytest.mark.parametrize("tool", ["r", "i"])
def test_the_state_after_drawing_is_the_state_after_clicking_the_shape_with_select(tool):
    d = Driver().key(tool).drag((40, 40), (100, 80))
    drawn = (d.session.tool, d.session.selection, d.app.editor.pointer(60, 60))
    d.click(250, 150)                                              # off it: deselected
    assert d.session.selection == set()
    d.click(40, 60)                                                # its outline, with the Select tool
    assert (d.session.tool, d.session.selection, d.app.editor.pointer(60, 60)) == drawn


@pytest.mark.parametrize("tool", ["l", "r", "i"])
def test_starting_the_next_shape_deselects_the_one_just_drawn(tool):
    d = Driver().key(tool).drag((40, 40), (100, 80))
    first = d.session.selected()[0]
    d.key(tool)                                                    # the tool again: the shape stays selected
    assert d.session.selection == {first.id}
    d.drag((150, 100), (170, 120), release=False)                  # the next one, still being dragged
    assert d.session.selection == set()
    d.up(170, 120)
    second = d.session.selected()[0]
    assert second.id != first.id and d.session.selection == {second.id}
    d.key(tool).click(200, 150)                                    # a click that draws nothing
    assert d.session.selection == set() and len(d.session.slide.objects) == 2


@pytest.mark.parametrize("tool", ["r", "i"])
def test_a_drawing_tool_never_grabs_the_selected_shape(tool):
    """A press on the walls of the selected shape, with a drawing tool
    active, starts a new shape there."""
    d = Driver().key(tool).drag((40, 40), (100, 80))
    obj = d.session.selected()[0]
    x, y, w, h = obj.box()
    d.key(tool)
    ed = d.app.editor
    assert ed.pointer(*ed.view.pt(x + w - 1, y + h - 1)) == ed.tool.pointer_kind
    d.drag((x + w - 1, y + h - 1), (x + w + 20, y + h + 20))
    assert len(d.session.slide.objects) == 2 and d.session.slide.objects[0].box() == (x, y, w, h)


def test_the_first_point_of_the_next_polygon_deselects_the_one_just_drawn():
    d = Driver().key("g").click(40, 40).click(100, 40).click(70, 90).key("Enter")
    first = d.session.selected()[0]
    assert d.session.tool == "select"
    d.key("g").click(150, 100)                                     # the next polygon's first point
    assert d.session.selection == set()
    d.click(200, 100).click(170, 150).key("Enter")
    second = d.session.selected()[0]
    assert second.id != first.id and d.session.selection == {second.id}


def test_the_line_just_drawn_is_adjusted_by_its_ends_with_the_select_tool():
    d = Driver().key("l").drag((40, 40), (100, 80))
    ed = d.app.editor
    assert d.session.tool == "select"
    assert ed.pointer(100, 80) == "point" and ed.pointer(100, 40) == "arrow"   # no walls: its ends
    d.drag((100, 80), (110, 60))
    line = d.session.slide.objects[0]
    assert len(d.session.slide.objects) == 1 and (line.x0, line.y0, line.x1, line.y1) == (40, 40, 110, 60)


def test_a_polygon_just_drawn_is_resized_by_its_walls_and_gone_into_for_its_points_and_sides():
    d = Driver().key("g")
    d.click(130, 40).click(190, 50).click(170, 90).key("Enter")
    poly = d.session.selected()[0]
    ed = d.app.editor
    x, y, w, h = poly.box()
    assert d.session.tool == "select"
    assert ed.pointer(x + w - 1, y + h // 2) == "wall_e"
    d.key("Enter")                                                 # in, with the Polygon tool
    assert d.session.tool == "polygon"
    assert ed.pointer(160, 45) == "side" and ed.pointer(150, 60) == "polygon"
    d.drag((160, 45), (160, 41))                                   # the top side, outward
    moved = d.session.slide.objects[0]
    assert len(d.session.slide.objects) == 1 and moved.points[2] == poly.points[2]
    assert moved.points[:2] != poly.points[:2] and ed.status.parts()[0].startswith("EDITING POLYGON")
    d.key("Ctrl+z")
    assert d.session.slide.objects[0].points == poly.points
    d.click(160, 45)                                               # a click there without moving: nothing
    assert d.app.editor.tool.points == [] and ed.tool.editing_points(ed) is not None
    d.click(60, 150)                                               # anywhere else: out, and a new polygon starts
    assert d.app.editor.tool.points == [(60, 150)] and ed.tool.editing_points(ed) is None
    d.key("Esc")
    assert d.session.slide.objects[0].points == poly.points


def test_the_polygon_tool_grabs_nothing_at_the_object_level():
    """With a polygon selected but not gone into, a press on its walls
    with the Polygon tool places the first point of a new polygon."""
    d = Driver().key("g")
    d.click(130, 40).click(190, 50).click(170, 90).key("Enter")
    x, y, w, h = d.session.selected()[0].box()
    d.key("g")
    ed = d.app.editor
    assert ed.pointer(x + w - 1, y + h // 2) == "polygon"
    d.click(x + w - 1, y + h // 2)
    assert ed.tool.points == [(x + w - 1, y + h // 2)] and d.session.selection == set()


def test_esc_while_a_shape_just_drawn_is_resized_puts_it_back():
    d = Driver().key("r").drag((40, 40), (100, 80))
    box = d.session.selected()[0].box()
    d.drag((100, 80), (120, 90), release=False)
    d.key("Esc").up(120, 90)
    assert d.session.slide.objects[0].box() == box and len(d.session.slide.objects) == 1


@pytest.mark.parametrize("wall", ["n", "w"])
def test_a_grabber_on_the_ants_is_white_in_black_and_holds_still_while_they_march(wall):
    """On the ants, which are white and black themselves, a grabber does
    not choose a color: nothing about it changes as they march."""
    d = Driver().key("g")
    d.click(130, 40).click(190, 50).click(170, 90).key("Enter")
    x, y, w, h = d.session.selected()[0].box()
    p = (x + w // 2, y) if wall == "n" else (x, y + h // 2)
    d.key("s").move(*p)
    assert d.app.pointer_kind() == f"wall_{wall}"
    assert {d.at(t).app.frame().get(*p) for t in range(0, 400, 100)} == {T.WHITE}


def test_mirror_lines_lie_under_the_ants_so_where_they_cross_them_the_ants_march_as_ever(marching_ants):
    """Drawn before the ants, a line takes its black or white from the
    drawing only, and the walls stay the ants' own."""
    d = Driver()
    pic = square(d)
    x, y, w, h = pic.box()
    on = d.at(300).app.frame()
    d.key("Alt+t", "m", "h", "Alt")                                       # Mirror off
    off = d.app.frame()
    assert all(on.get(i, y) == off.get(i, y) and on.get(i, y + h - 1) == off.get(i, y + h - 1)
               for i in range(x, x + w))


def test_with_noise_ants_a_mirror_line_shows_through_a_wall():
    """Noise leaves half the ants' pixels as they are, and a line shows
    there; its white and black are half see-through, and the line shows
    through them too, halfway. (Marching ants cover it.)"""
    d = Driver()
    pic = square(d)
    x, y, w, h = pic.box()
    walls = [(i, j) for i in range(x, x + w) for j in (y, y + h - 1)]

    def bare(start):
        """Each wall pixel with no noise on it: read at a step that leaves it alone."""
        out = {}
        for ms in range(start, start + 3000, 100):
            f, step = d.at(ms).app.frame(), marks.ants_phase(ms)
            out.update((p, f.get(*p)) for p in walls if p not in out and marks._toss(*p, step) == 2)
        assert len(out) == len(walls)
        return out

    on = d.move(200, 150).at(300).app.frame()                      # the pointer off the walls
    tosses = {p: marks._toss(*p, marks.ants_phase(300)) for p in walls}
    assert {0, 1, 2} <= set(tosses.values())
    lined = bare(400)
    assert all(on.get(*p) == noise_over(lined[p], t) for p, t in tosses.items())
    d.key("Alt+t", "m", "h", "Alt")                                       # Mirror off
    plain = bare(4000)
    line = [p for p in walls if lined[p] != plain[p]]
    assert any(tosses[p] == 2 for p in line)                       # the line, where the noise leaves it alone
    drawn = [p for p in line if tosses[p] < 2]
    assert drawn and all(on.get(*p) != noise_over(plain[p], tosses[p]) for p in drawn)   # and through it


@pytest.mark.parametrize("tool", ["p", "s"])
def test_the_grabber_moves_with_the_wall_as_it_is_dragged(tool):
    """With the Pencil (a sketch's canvas) and the Select tool (the shape
    just drawn), the bar lies on the wall where it is now, not where it
    was when the drag began."""
    d = Driver()
    if tool == "p":
        d.key("p").drag((100, 60), (140, 90))
    else:
        d.key("r").drag((100, 60), (140, 90))
    x, y, w, h = d.session.selected()[0].box()
    mid = y + h // 2
    d.down(x + w - 1, mid).move(x + w + 19, mid)
    assert d.session.slide.objects[-1].box()[2] == w + 20
    f = d.app.frame()
    bar = [f.get(x + w + 19, j) for j in range(mid - 7, mid + 8)]
    ink = T.WHITE if tool == "p" else T.BLACK                      # over the empty slide; over the white outline
    assert bar == [ink] * 15                                       # on the wall where it is now
    if tool == "p":                                                # a sketch's old wall is empty
        assert f.get(x + w - 1, mid) != ink                        # and the bar is not left behind


# -- a picture that snaps to whole multiples, dragged -----------------------------------------------
def sketch_under_select():
    d = Driver().key("p").drag((100, 60), (140, 90)).key("s")
    return d, d.session.selected()[0]


def tag_shows(d) -> bool:
    """Is anything drawn in the scale tag's gray? Asked with marching ants
    (the `marching_ants` fixture): over black, the half-white of a
    twinkling outline is that gray too."""
    f = d.app.frame()
    return any(f.get(x, y) == marks.SCALE_INK for x in range(320) for y in range(180))


def test_a_short_drag_of_a_snapping_picture_moves_its_walls_and_shows_the_scale(marching_ants):
    d, pic = sketch_under_select()
    x, y, w, h = pic.box()
    d.down(x + w - 1, y + h // 2).move(x + w + 11, y + h // 2)     # 1.3x across
    assert d.session.slide.find(pic.id).box() == pic.box()        # the picture: not yet a whole multiple
    ed = d.app.editor
    assert ed.tool.walls_box(ed) == (x, y, w + 12, h)             # the walls: where the pointer is
    assert d.app.pointer_kind() == "wall_e"
    assert d.app.editor.status.parts()[0] == "INTEGER SCALING MODE"
    assert tag_shows(d)
    d.up(x + w + 11, y + h // 2)
    assert d.session.slide.find(pic.id).box() == pic.box()
    assert d.app.editor.status.parts()[0] != "INTEGER SCALING MODE"


def test_past_a_whole_multiple_letting_go_snaps_to_it(marching_ants):
    d, pic = sketch_under_select()
    x, y, w, h = pic.box()
    d.down(x + w - 1, y + h // 2).move(x + 2 * w + 3, y + h // 2)  # past 2x
    assert tag_shows(d)
    d.up(x + 2 * w + 3, y + h // 2)
    assert d.session.slide.find(pic.id).box() == (x, y, 2 * w, h)


def test_with_ctrl_a_snapping_picture_follows_the_walls_and_no_scale_shows(marching_ants):
    d, pic = sketch_under_select()
    x, y, w, h = pic.box()
    d.down(x + w - 1, y + h // 2).move(x + w + 11, y + h // 2, ctrl=True)
    assert d.session.slide.find(pic.id).box() == (x, y, w + 12, h)
    assert not tag_shows(d) and d.app.editor.status.parts()[0] != "INTEGER SCALING MODE"


# -- a polygon's points, each a step ----------------------------------------------------------------
def test_each_point_of_a_polygon_being_placed_is_undone_and_redone_on_its_own():
    d = Driver().key("r").drag((10, 10), (30, 30)).key("Esc")     # something in the deck before it
    d.key("g").click(130, 40).click(190, 50).click(170, 90)
    tool = d.app.editor.tool
    d.key("Ctrl+z")
    assert tool.points == [(130, 40), (190, 50)] and len(d.session.slide.objects) == 1
    d.key("Ctrl+y")
    assert tool.points == [(130, 40), (190, 50), (170, 90)]
    d.key("Ctrl+z", "Ctrl+z", "Backspace")
    assert tool.points == [] and not tool.busy and len(d.session.slide.objects) == 1
    d.key("Ctrl+Shift+z")                                          # just after: the first point comes back
    assert tool.points == [(130, 40)] and tool.busy
    d.key("Ctrl+z", "Ctrl+z")                                      # no points left: the deck's own undo
    assert len(d.session.slide.objects) == 0


def test_an_unfinished_polygon_is_left_out_of_a_save_kept_open_when_the_tool_ends_and_dropped_with_one_point():
    d = Driver(dirs=[DECKS]).open_sample(2)
    n = len(d.session.slide.objects)
    d.key("g").click(20, 120).click(60, 150).click(20, 160).key("Ctrl+s")
    assert d.top_name == "Editor" and not d.session.modified     # saved without it
    assert len(pdeck.loads(d.platform.read(DECKS + "/pitch.pdeck")).slides[2].objects) == n
    d.click(5, 140).key("Enter")                                   # and it takes more points
    poly = d.session.slide.objects[-1]
    assert len(d.session.slide.objects) == n + 1 and poly.closed and len(poly.points) == 4
    for how in ("tool key", "PgDn", "PgUp", "right-click"):        # each of these keeps it as an open polygon
        d = Driver().open_sample(2)
        d.key("g").click(20, 120).click(60, 150)
        if how == "right-click":
            d.right_click(100, 100)
            assert d.top_name == "ContextMenu"
            d.key("Esc")
        else:
            d.key("p" if how == "tool key" else how)
            assert (d.session.tool, d.session.slide_no) == {"tool key": ("pencil", 2), "PgDn": ("select", 3),
                                                            "PgUp": ("select", 1)}[how]
        poly = d.session.deck.slides[2].objects[n:]
        assert len(poly) == 1 and not poly[0].closed and poly[0].points == ((20, 120), (60, 150)), how
        d.key("Ctrl+z")
        assert len(d.session.deck.slides[2].objects) == n, how
    d = Driver().open_sample(2)                                    # a single point is dropped
    deck = d.session.deck
    d.key("g").click(20, 120).key("p")
    assert d.session.deck is deck and d.session.tool == "pencil"


def test_quitting_finishes_a_polygon_in_progress_so_the_question_about_unsaved_changes_sees_the_polygon():
    from pixeldeck.pixels.events import CloseRequested
    d = Driver(dirs=[DECKS]).open_sample(2)
    n = len(d.session.slide.objects)
    d.key("g").click(20, 120).click(60, 150).click(20, 160).key("Ctrl+s")
    assert not d.session.modified
    d.app.handle(CloseRequested())                                 # the deck had no other changes
    assert not d.platform.quit_requested and d.top.title == "UNSAVED CHANGES"
    d.key("c")                                                     # Cancel keeps the polygon
    poly = d.session.slide.objects[n:]
    assert len(poly) == 1 and not poly[0].closed and len(poly[0].points) == 3
    assert d.top_name == "Editor" and d.session.tool == "select" and d.session.modified
    d = Driver().open_sample(2)                                    # Ctrl+Q does the same
    d.key("g").click(20, 120).click(60, 150).key("Ctrl+q")
    assert not d.platform.quit_requested and d.top.title == "UNSAVED CHANGES"
    d = Driver().open_sample(2)                                    # a single point is discarded
    d.key("g").click(20, 120)
    d.app.handle(CloseRequested())
    assert d.platform.quit_requested


def test_a_new_point_ends_redo_and_the_finished_polygon_is_one_step():
    d = Driver().key("g").click(130, 40).click(190, 50).click(170, 90)
    d.key("Ctrl+z").click(160, 95)                                 # a new point instead
    d.key("Ctrl+y")                                                # nothing to put back: nothing happens
    assert d.app.editor.tool.points == [(130, 40), (190, 50), (160, 95)]
    d.key("Enter")
    assert len(d.session.slide.objects) == 1
    d.key("Ctrl+z")
    assert len(d.session.slide.objects) == 0
