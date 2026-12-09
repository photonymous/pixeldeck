"""Object > Transform > Distort: a picture's four corners, each dragged to a
new place (specification, section 5.5, Distort; sections 5, 5.4, 9 and 11).

Each test follows one piece of work from start to finish, so it passes only
if everything on the way works. The approved screens `distort` and
`menu_object_transform` hold what Distort looks like."""

import random
from dataclasses import replace

import pytest

from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Bitmap, Gif, Group, Photo, Rect, raster_of
from pixeldeck.doc.objects.frame import GifFrame
from pixeldeck.doc.objects.gif import Frames
from pixeldeck.doc.render import render_slide
from pixeldeck.doc.style import Style
from pixeldeck.editor import menus
from pixeldeck.editor.help import HelpBox
from pixeldeck.editor.outline import outline_of
from pixeldeck.pixels.rotate import mirrored, quarter_rotated
from pixeldeck.pixels.surface import Image
from pixeldeck.present import web
from pixeldeck.ui import pointers

from devtools.driver import Driver

pytestmark = pytest.mark.commit

W, H = 60, 40
AT = (100, 60)                    # the picture's top-left pixel
TL, TR, BR, BL = (100, 60), (159, 60), (159, 99), (100, 99)       # its four corner pixels
INSIDE = (130, 80)


def noisy(w, h, seed=3):
    rng = random.Random(seed)
    return Image(w, h, bytes(v for _ in range(w * h) for v in (
        rng.randrange(256), rng.randrange(256), rng.randrange(256), 255)))


def bitmap(**kw) -> Bitmap:
    return replace(Bitmap.from_image(noisy(W, H), *AT, 7), **kw)


def sel(d):
    return d.session.selected()[0]


def corners(d):
    return sel(d).vertices()[0]


def shown(d) -> Image:
    """The selected picture as the slide draws it, in its box."""
    return raster_of(sel(d), 0).to_image(sel(d).box())


def distorting(*objs) -> Driver:
    """The picture at INSIDE selected, and Distort chosen from the Object menu."""
    d = Driver().open(Deck((Slide(tuple(objs or (bitmap(),))),)))
    d.click(*INSIDE).key("Alt+o", "r", "d")
    assert d.app.editor.status.text() == "DISTORT"
    return d


def distorted(*objs) -> Driver:
    """That picture with two corners dragged and Distort ended: selected,
    with its walls around the box that holds its corners, (100, 60, 71, 49)."""
    d = distorting(*objs)
    d.drag(TL, (110, 70)).drag(BR, (170, 108)).key("Esc")
    assert sel(d).box() == (100, 60, 71, 49)
    return d


def test_distort_from_the_menu_through_every_drag_to_esc():
    shape = Rect(10, 10, 30, 20, Style(), 3)
    other = replace(bitmap(), id=8, x=200, y=120)
    d = Driver().open(Deck((Slide((bitmap(), shape, other)),)))
    ed = d.app.editor
    names = lambda items: [i.name for i in items if i]

    # Transform holds Distort for one picture: gray otherwise, and left out of the other right-click menus.
    assert not menus.fits(ed, "obj.distort")
    d.click(10, 20)
    assert not menus.fits(ed, "obj.distort") and "obj.distort" not in names(menus.context_submenu(ed, "transform", [shape]))
    d.click(*INSIDE).click(210, 130, shift=True)
    assert not menus.fits(ed, "obj.distort")
    assert "obj.distort" not in names(menus.context_submenu(ed, "transform", d.session.selected()))
    d.click(300, 20).click(*INSIDE)
    assert names(menus.submenu(ed, "transform"))[-1] == "obj.distort" and "obj.distort" not in names(menus.submenu(ed, "image"))
    d.right_click(*INSIDE).key("r", "d")
    assert ed.status.text() == "DISTORT" and d.session.tool == "select"

    # A ring on each corner, its sides between them, its rotation handle, and no walls.
    assert corners(d) == [TL, TR, BR, BL]
    assert [ed.pointer(*p) for p in (TL, BR, (130, 60), (100, 80), INSIDE, (130, 59))] == \
        ["point", "point", "side", "side", "move", "arrow"]
    handle = outline_of(sel(d), ed.view).handle_at()
    assert ed.pointer(*handle) == "rotate" and ed.enter_mark() is None
    assert ed.status.hint() == [("Esc", "done"), ("?", "help")]

    # A corner moves alone, a side with both of its corners, and the inside moves it all: one undo step each.
    undos = len(d.session.history.undo_stack)
    d.drag(TL, (110, 70))
    assert corners(d) == [(110, 70), TR, BR, BL] and sel(d).quad == pytest.approx((10 / 60, 10 / 40, 1, 0, 1, 1, 0, 1))
    d.drag((159, 80), (150, 76), shift=True)                      # Shift: across alone
    assert corners(d) == [(110, 70), (150, 60), (150, 99), BL]
    d.drag(INSIDE, (140, 85))
    assert corners(d) == [(120, 75), (160, 65), (160, 104), (110, 104)]
    assert len(d.session.history.undo_stack) == undos + 3 and ed.status.text() == "DISTORT"

    # A corner dragged past the line between its neighbors stays where the drag last left it.
    d.drag((120, 75), (130, 80), release=False).move(158, 102)
    assert corners(d)[0] == (130, 80)
    d.up(158, 102)
    assert corners(d) == [(130, 80), (160, 65), (160, 104), (110, 104)]
    d.key("Ctrl+z")
    assert corners(d)[0] == (120, 75) and ed.status.text() == "DISTORT"            # undo, and Distort is still on

    # The handle rotates it with Distort on, and a corner of the rotated picture goes where it is dragged.
    hx, hy = outline_of(sel(d), ed.view).handle_at()
    d.drag((hx, hy), (hx + 30, hy + 12))
    quad, rotated = sel(d).quad, corners(d)
    assert sel(d).angle % 90 and ed.status.text() == "DISTORT" and rotated != [(120, 75), (160, 65), (160, 104), (110, 104)]
    x, y = rotated[2]
    d.drag((x, y), (x + 6, y + 5))
    assert corners(d) == rotated[:2] + [(x + 6, y + 5)] + rotated[3:] and sel(d).quad[:4] == quad[:4]

    # Help explains Distort, and Esc ends it: the picture stays selected, with walls again.
    d.key("?").click(*corners(d)[0])
    assert isinstance(d.app.stack.top, HelpBox) and d.app.stack.top.title == "DISTORT"
    while d.app.stack.top is not ed:
        d.key("Esc")
    d.key("Esc")
    assert ed.status.text().startswith("BITMAP") and d.session.selection == {7} and ed.status.hint() is None
    assert ed.enter_mark() is not None and sel(d).quad is not None
    d.key("Esc")
    assert not d.session.selection


def test_a_corner_handle_and_the_rotation_handle_grab_on_their_3x3_rings_and_never_on_their_keylines():
    d = distorting()
    ed = d.app.editor
    ring = [(i, j) for j in (-1, 0, 1) for i in (-1, 0, 1)]
    x, y = TL
    assert {ed.pointer(x + i, y + j) for i, j in ring} == {"point"}
    assert ed.pointer(x - 2, y - 2) == "arrow" and ed.pointer(x + 2, y + 2) == "move"     # the keyline
    hx, hy = outline_of(sel(d), ed.view).handle_at()
    assert {ed.pointer(hx + i, hy + j) for i, j in ring} == {"rotate"}
    assert "rotate" not in {ed.pointer(hx + i, hy + j) for i, j in ((-2, 0), (2, 0), (0, -2), (0, 2), (2, 2))}
    d.drag((x - 1, y - 1), (x - 11, y - 1))          # from the ring's corner pixel
    assert corners(d)[0] == (x - 10, y)


def test_the_pointer_over_a_corner_handle_and_while_dragging_the_corner_is_the_move_pointer():
    d = distorting()
    app = d.app

    def shows_move_pointer(x: int, y: int) -> bool:
        app.pointer_visible = False
        expected = app.frame()
        pointers.draw(expected, x, y, "move")
        app.pointer_visible = True
        return app.frame().to_bytes() == expected.to_bytes()

    x, y = TR
    d.move(x + 1, y - 1)
    assert shows_move_pointer(x + 1, y - 1)
    d.down(x + 1, y - 1).move(x + 6, y + 4)
    assert shows_move_pointer(x + 6, y + 4)


def test_another_tool_another_selection_and_the_50_percent_view_end_distort():
    other = replace(bitmap(), id=8, x=10, y=10, w=20, h=20)
    d = distorting(bitmap(), other)
    ed = d.app.editor
    d.key("r", "s")                                               # another tool, and back
    assert d.session.selection == {7} and ed.status.text() == "BITMAP 60x40"
    d.key("Alt+o", "r", "d").click(15, 15).click(*INSIDE)         # another object, and back
    assert d.session.selection == {7} and ed.status.text() == "BITMAP 60x40"
    d.key("Alt+o", "r", "d").wheel(160, 90, 1, times=2)           # the 50% view
    assert ed.view.half and ed.tool.editing is None
    d.wheel(160, 90, -1, times=2)
    assert not ed.view.half and ed.status.text() == "BITMAP 60x40"


def test_a_distorted_picture_is_resized_rotated_mirrored_and_untransformed():
    d = distorted(bitmap(interp="linear"), Rect(10, 10, 30, 20, Style(), 3))
    ed = d.app.editor
    quad = sel(d).quad
    assert ed.status.text() == "BITMAP 71x49" and ed.pointer(135, 60) == "wall_n"

    # Its walls resize it freely, within a pixel of the pointer, and the opposite wall stays.
    d.drag((170, 85), (183, 85))
    x, y, w, h = sel(d).box()
    assert (x, y, h) == (100, 60, 49) and abs(w - 84) <= 1 and sel(d).quad == quad and ed.status.text() == f"BITMAP {w}x49"
    d.drag((x + w - 1, 85), (60, 85))                             # past the left wall: mirrored
    x, _y, w, _h = sel(d).box()
    assert sel(d).flip and sel(d).quad == quad and x + w == 100
    d.key("Ctrl+z", "Ctrl+z")

    # A quarter rotation and a mirroring move its pixels and change none, soft edge and all. A box whose
    # width plus height is odd rotates about a point half a pixel from its middle (section 5.5).
    for size in ((W, H), (61, 40)):
        d.session.commit_slide(d.session.slide.replace_obj(replace(sel(d), w=size[0], h=size[1])))
        before, first = sel(d), shown(d)
        assert any(0 < first.data[i] < 255 for i in range(3, len(first.data), 4))     # Linear: one pixel soft
        d.key("Ctrl+r")
        assert shown(d).data == quarter_rotated(first, 1).data and sel(d).quad == quad
        bx, by, bw, bh = sel(d).box()
        assert all(bx <= cx < bx + bw and by <= cy < by + bh for cx, cy in corners(d))
        d.key("Ctrl+r")
        assert shown(d).data == quarter_rotated(first, 2).data
        d.key("Ctrl+r", "Ctrl+r")
        assert sel(d) == before
        d.key("Alt+o", "r", "h")
        assert shown(d).data == mirrored(first, True).data
        d.key("Alt+o", "r", "h")
        assert sel(d) == before

    # In a group it keeps its corners. Untransform puts them back on its box.
    d.click(10, 20, shift=True).key("Ctrl+g")
    x, y, w, h = sel(d).box()
    d.drag((x + w - 1, y + h // 2), (x + w + 30, y + h // 2))
    member = next(m for m in sel(d).walk() if isinstance(m, Bitmap))
    assert isinstance(sel(d), Group) and member.quad == quad and member.w > W
    d.key("Ctrl+z", "Ctrl+g").click(300, 170).click(*INSIDE)
    assert menus.fits(ed, "obj.untransform")
    d.key("Alt+o", "u")
    assert sel(d).quad is None and (sel(d).w, sel(d).h) == (W, H) and not menus.fits(ed, "obj.untransform")


def test_a_stroke_that_grows_a_distorted_bitmap_leaves_every_pixel_where_it_was():
    d = distorted()
    quad, before, box = sel(d).quad, render_slide(d.session.slide, 0).to_bytes(), sel(d).box()
    d.key("Enter")
    ed = d.app.editor
    up = sel(d)
    assert d.session.tool == "pencil" and ed.status.note() == "EDITING 1:1" and up.quad is None and up.as_drawn
    d.drag((up.x + up.w - 3, up.y + up.h - 3), (up.x + up.w + 14, up.y + up.h + 9)).key("Esc")
    assert (sel(d).src_w, sel(d).src_h) != (W, H) and sel(d).quad not in (None, quad) and d.session.tool == "select"
    after = render_slide(d.session.slide, 0).to_bytes()
    x, y, w, h = box
    drawn = [3 * (j * 320 + i) for j in range(y + 1, y + h - 1) for i in range(x + 1, x + w - 1)]
    drawn = [o for o in drawn if before[o:o + 3] != b"\x00\x00\x00"]              # the picture's own pixels
    same = sum(before[o:o + 3] == after[o:o + 3] for o in drawn)
    assert len(drawn) > 1500 and same >= len(drawn) - 40                           # all but the stroke's


def test_a_gif_and_a_photo_are_distorted_as_a_bitmap_is():
    cels = tuple(noisy(W, H, seed).data for seed in (5, 6, 7))
    d = distorted(Gif(*AT, W, H, edited=Frames(W, H, cels, (100, 100, 100)), id=7))
    gif = sel(d)
    assert d.app.editor.status.text().startswith("GIF 71x49 FRAME")
    frames = [raster_of(gif, k) for k in range(3)]
    assert len({r.to_image(gif.box()).data for r in frames}) == 3                  # three pictures in one outline
    assert [[r.covers(*p) for p in ((101, 61), (112, 72), (168, 105))] for r in frames] == [[False, True, True]] * 3
    for ms in (0, 100, 250):                                      # the exported web page draws it as the slide does
        assert web.compose(web.slide_layers(d.session.slide), ms).to_bytes() == render_slide(d.session.slide, ms).to_bytes()
    d.key("Enter")                                                # its frames are edited upright
    assert isinstance(sel(d), GifFrame) and sel(d).quad is None and not menus.fits(d.app.editor, "obj.distort")
    d.key("p").drag((120, 75), (140, 85))
    while d.app.editor.gif_editing is not None:
        d.key("Esc")
    assert isinstance(sel(d), Gif) and sel(d).quad == gif.quad and sel(d).frame_count() == 3
    assert GifFrame.of(replace(bitmap(), quad=gif.quad), 0).kept().quad == gif.quad      # one frame: a bitmap again

    img = Image(W, H, bytes(v for y in range(H) for x in range(W) for v in (4 * x, 6 * y, (x * y) % 256, 255)))
    d = distorted(replace(Photo.from_image(img, *AT, 7), bits=3))
    first = shown(d)
    colors = {first.data[i:i + 3] for i in range(0, len(first.data), 4) if first.data[i + 3]}
    assert sel(d).quad is not None and 1 < len(colors) <= 8       # 3 bits: its palette, on the pixels shown
    d.key("Ctrl+r")
    assert shown(d).data == quarter_rotated(first, 1).data        # a quarter rotation: not dithered again
    d.key("Ctrl+l")
    box, drawn = sel(d).box(), render_slide(d.session.slide, 0).to_bytes()
    d.key("Alt+o", "i", "b")                                      # Convert to bitmap: the pixels it shows
    assert isinstance(sel(d), Bitmap) and sel(d).quad is None and sel(d).box() == box
    assert render_slide(d.session.slide, 0).to_bytes() == drawn
