"""What can be clicked is exactly what is drawn (specification, section 5.4).

Each test draws a mark the way the editor draws it, on a blank surface, and
then asks the editor what the pointer is aimed at on every canvas pixel
around the mark, at 1x and zoomed in. The pointer grabs the mark on the
mark's own pixels and on no other pixel: no reach, no margin and no snapping
radius. A handle is grabbed on its 3x3 white ring and its open center, and
never on its black keyline.
"""

from __future__ import annotations

import random

import pytest

from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Bitmap, Rect
from pixeldeck.doc.style import Style
from pixeldeck.editor import marks
from pixeldeck.editor.outline import outline_of
from pixeldeck.pixels.surface import H, W, Image, Surface
from pixeldeck.ui import theme as T

from devtools.driver import Driver

pytestmark = pytest.mark.commit

BLANK = (255, 0, 255)            # a color that no mark is drawn in
ZOOMS = (1, 3)
ST = Style(ink=(255, 255, 255), fill=(200, 60, 60), width=1)


def drawn(paint) -> dict:
    """{canvas pixel: color} of what `paint` draws on a blank surface."""
    c = Surface(color=BLANK)
    paint(c)
    return {(x, y): c.get(x, y) for y in range(c.h) for x in range(c.w) if c.get(x, y) != BLANK}


def handle_target(paint, x: int, y: int) -> set:
    """The pixels that grab a handle drawn by `paint` at (x, y): the box
    around its white ring, which holds the ring and its open center."""
    white = [p for p, color in drawn(lambda c: paint(c, x, y)).items() if color == T.WHITE]
    xs, ys = [p[0] for p in white], [p[1] for p in white]
    return {(i, j) for j in range(min(ys), max(ys) + 1) for i in range(min(xs), max(xs) + 1)}


def around(pixels, r: int) -> set:
    """Every canvas pixel within `r` of a pixel of `pixels`."""
    return {(x + i, y + j) for x, y in pixels for j in range(-r, r + 1) for i in range(-r, r + 1)}


def assert_grabs_exactly(ed, target: set, grabs, r: int = 3) -> None:
    """Around `target`, the pointer grabs (`grabs` says so of its kind) on
    the pixels of `target` and on no other."""
    assert target, "no pixel to grab: the mark is not drawn"
    wrong =[(p, ed.pointer(*p)) for p in around(target, r) if grabs(ed.pointer(*p)) != (p in target)]
    assert not wrong, wrong[:8]


def on_canvas(ed, x: int, y: int) -> bool:
    """Is canvas pixel (x, y) clear of the screen's edges and the menu bar,
    so that a mark there can be swept around?"""
    return 3 <= x < W - 3 and 3 <= y < H - 3 and not ed.on_bar_row(y - 3)


def zoomed(d, k: int, slide_pixel) -> None:
    """Zoom the view to `k`, keeping `slide_pixel` where it was."""
    if k > 1:
        ed = d.app.editor
        ed.view.zoom_at(*ed.view.pt(*slide_pixel), k)


def opened(*objs) -> Driver:
    return Driver().open(Deck((Slide(objs),)))


def test_the_rotation_handle_grabs_on_its_ring_alone():
    for k in ZOOMS:
        for angle in (0, 30):
            d = opened(Rect(60, 50, 70, 40, ST, 1, angle=angle))
            zoomed(d, k, (95, 70))
            d.session.select({1})
            ed = d.app.editor
            x, y = outline_of(d.session.selected()[0], ed.view).handle_at()
            assert_grabs_exactly(ed, handle_target(marks.round_handle, x, y), lambda kind: kind == "rotate")


def test_a_distorted_pictures_corner_handles_grab_on_their_rings_alone():
    rng = random.Random(3)
    data = bytes(v for _ in range(60 * 40) for v in (rng.randrange(256), rng.randrange(256), 90, 255))
    image = Image(60, 40, data)
    for k in ZOOMS:
        d = opened(Bitmap.from_image(image, 100, 60, 7))
        zoomed(d, k, (110, 70))
        ed = d.app.editor
        d.click(*ed.view.pt(110, 70)).key("Alt+o", "r", "d")
        assert ed.status.text() == "DISTORT"
        for corner in d.session.selected()[0].vertices()[0]:
            x, y = ed.view.pt(*corner)
            if on_canvas(ed, x, y):
                assert_grabs_exactly(ed, handle_target(marks.handle, x, y), lambda kind: kind == "point")


def test_a_polygons_point_handles_grab_on_their_rings_alone():
    for k in ZOOMS:
        d = Driver().open_sample(4).click_on("star")
        star = d.obj("star")
        zoomed(d, k, star.vertices()[0][0])
        d.key("Enter")
        ed = d.app.editor
        assert ed.tool.editing_points(ed) is not None
        for point in star.vertices()[0]:
            x, y = ed.view.pt(*point)
            if on_canvas(ed, x, y):
                assert_grabs_exactly(ed, handle_target(marks.handle, x, y), lambda kind: kind == "point")


def test_a_click_closes_a_polygon_on_its_first_points_ring_alone():
    for k in ZOOMS:
        d = Driver().key("g")
        zoomed(d, k, (20, 30))
        ed = d.app.editor
        first = ed.view.pt(20, 30)
        d.at(0).click(*first).at(1000).click(first[0] + 40, first[1]).at(2000).click(first[0] + 20, first[1] + 30)
        target = handle_target(marks.handle, *first)
        wrong = [p for p in around(target, 3) if d.move(*p).app.editor.tool.closing != (p in target)]
        assert not wrong, wrong[:8]


def test_a_boxs_walls_grab_on_the_twinkling_outline_alone():
    for k in ZOOMS:
        for angle in (0, 30):
            d = opened(Rect(60, 50, 24, 16, ST, 1, angle=angle))
            zoomed(d, k, (60, 50))
            d.session.select({1})
            ed = d.app.editor
            outline = ed.tool.selected_outline(ed)
            if angle:                    # the pixels its twinkling outline is drawn on, some left as they are
                target = set(outline.pixels)
            else:
                target = set(marks.outline_pixels(outline.box, (0, 0, W, H)))
            target = {(x, y) for x, y in target if on_canvas(ed, x, y)}
            assert_grabs_exactly(ed, target, lambda kind: kind.startswith(("wall_", "corner_")), r=2)
        # The Select pixels rectangle grabs on its marching outline alone.
        d = opened(Bitmap.from_image(Image(60, 40, b"\xff\x00\x00\xff" * 2400), 100, 60, 7))
        d.session.select({7})
        zoomed(d, k, (110, 70))
        ed = d.app.editor
        d.key("q").drag(ed.view.pt(110, 70), ed.view.pt(121, 79))
        cells = marks.box_cells(ed.view.box(ed.marquee()), (0, 0, W, H))
        target = set(drawn(lambda c: marks.march(c, cells, 0, Surface(color=(128, 128, 128)))))
        assert target == {cell[:2] for cell in cells}                  # where the marching outline is drawn
        target = {(x, y) for x, y in target if on_canvas(ed, x, y)}
        assert_grabs_exactly(ed, target, lambda kind: kind.startswith(("wall_", "corner_")), r=2)


def test_a_mirror_line_grabs_on_its_own_pixels_on_the_twinkling_outline_alone():
    for k in ZOOMS:
        d = Driver()
        zoomed(d, k, (100, 50))
        ed = d.app.editor
        d.session.style = Style(ink=(255, 0, 0))
        d.key("p").drag(ed.view.pt(100, 50), ed.view.pt(109, 59))
        d.key("Alt+t", "m", "h", "Alt")
        box, folds, across, down = ed.mirror_lines()
        x, y, w, h = ed.view.box(box)
        columns = {p[0] for p in drawn(lambda c: marks.mirror_folds(c, ed.view, box, folds, across, down, lit="x"))}
        target = {(cx, cy) for cx in columns for cy in (y, y + h - 1)}
        assert_grabs_exactly(ed, target, lambda kind: kind == "fold_v")
