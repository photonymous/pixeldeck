"""Regions of slide pixels, as Select pixels chooses them (pixels/region.py)."""

from pixeldeck.pixels.region import Region
from pixeldeck.pixels.rotate import quarter_rotated
from pixeldeck.pixels.surface import Image

RED, BLUE, CLEAR = b"\xff\x00\x00\xff", b"\x00\x00\xff\xff", bytes(4)


def picture(rows):
    """An Image from rows of 'r', 'b' and '.' (see-through)."""
    px = {"r": RED, "b": BLUE, ".": CLEAR}
    return Image(len(rows[0]), len(rows), b"".join(px[ch] for row in rows for ch in row))


def test_a_rectangle_keeps_no_bits_and_an_empty_one_is_none():
    r = Region.rect((2, 3, 4, 5))
    assert r.is_rect and r.box == (2, 3, 4, 5) and len(list(r.points())) == 20
    assert Region.rect((0, 0, 0, 4)) is None


def test_every_way_of_making_one_trims_it_to_what_is_in():
    r = Region.of_points({(5, 5), (7, 6)})
    assert r.box == (5, 5, 3, 2) and not r.is_rect and sorted(r.points()) == [(5, 5), (7, 6)]
    assert Region.of_points({(1, 1), (2, 1)}).is_rect          # a full box is a rectangle again


def test_the_lasso_takes_what_it_runs_over_and_what_it_encloses():
    square = Region.lasso([(0, 0), (6, 0), (6, 6), (0, 6)])
    assert square == Region.rect((0, 0, 7, 7))
    triangle = Region.lasso([(0, 0), (8, 0), (0, 8)])
    assert triangle.has(1, 1) and triangle.has(0, 8) and not triangle.has(7, 7)
    assert Region.lasso([(3, 3)]) == Region.rect((3, 3, 1, 1))


def test_by_color_floods_edge_to_edge_or_takes_every_pixel_of_the_color():
    img = picture(["rrb",
                   "bbr",
                   "r.."])
    touching = Region.by_color(img, 10, 20, 10, 20, contiguous=True)
    assert sorted(touching.points()) == [(10, 20), (11, 20)]    # the corner red does not touch them
    everywhere = Region.by_color(img, 10, 20, 10, 20, contiguous=False)
    assert sorted(everywhere.points()) == [(10, 20), (10, 22), (11, 20), (12, 21)]
    clear = Region.by_color(img, 10, 20, 11, 22, contiguous=True)
    assert sorted(clear.points()) == [(11, 22), (12, 22)]       # see-through counts as a color
    assert Region.by_color(img, 10, 20, 0, 0, contiguous=True) is None


def test_shift_adds_and_ctrl_takes_away():
    a, b = Region.rect((0, 0, 4, 4)), Region.rect((6, 0, 2, 2))
    both = a.union(b)
    assert both.box == (0, 0, 8, 4) and len(list(both.points())) == 20 and not both.has(5, 0)
    ring = a.minus(Region.rect((1, 1, 2, 2)))
    assert len(list(ring.points())) == 12 and not ring.has(1, 1)
    assert a.minus(a) is None and a.minus(b) == a and a.union(None) == a


def test_clipped_moved_and_masked():
    tri = Region.lasso([(0, 0), (3, 0), (0, 3)])
    assert tri.clipped((0, 0, 2, 2)) == Region.rect((0, 0, 2, 2))
    assert tri.clipped((10, 10, 2, 2)) is None
    assert tri.moved(5, 5).has(5, 5) and not tri.moved(5, 5).has(0, 0)
    img = picture(["rr", "rr"])
    one = Region.of_points({(1, 1)})
    assert one.masked(img, 0, 0).data == CLEAR * 3 + RED
    assert Region.rect((0, 0, 2, 2)).masked(img, 0, 0) is img


def test_a_region_rotates_with_the_pixels_it_was_lifted_with():
    ell = Region.of_points({(0, 0), (0, 1), (1, 1)})
    rotated = Region.of_image(quarter_rotated(ell.image(), 1), 0, 0)
    assert sorted(rotated.points()) == [(0, 0), (0, 1), (1, 0)]


def test_its_ants_run_on_the_outermost_canvas_pixels_of_what_is_in():
    dot = Region.of_points({(2, 2), (4, 2)})
    assert dot.edge(1, 0, 0) == [(2, 2), (4, 2)]
    assert len(Region.rect((0, 0, 1, 1)).edge(3, 0, 0)) == 8            # a 3x3 block's ring at 3x
    assert Region.of_points({(1, 0), (0, 1)}).edge(1, 1, 0) == [(-1, 1), (0, 0)]
    # The marching outline counts the same pixels in order: clockwise, and the other way around a hole.
    ring = Region.of_points({(i, j) for i in range(5) for j in range(5) if not (j == 2 and 1 <= i <= 3)} | {(5, 5)})
    for k in (1, 3):
        cells = ring.marching(k, 0, 0)
        assert sorted(cell[:2] for cell in cells) == ring.edge(k, 0, 0)
        n = {cell[:2]: cell[2] for cell in cells}
        top = [n[(x, 0)] for x in range(5 * k)]
        assert top == sorted(top) and len(set(top)) == len(top)                 # left to right along the top
        above_hole = [n[(x, 2 * k - 1)] for x in range(k, 4 * k)]
        leftward = [a - b for a, b in zip(above_hole, above_hole[1:])]
        assert leftward.count(1) >= len(leftward) - 1                           # right to left, but for where
                                                                                # the count starts over
        assert sorted(ring.marching(k, 2, 1)) == sorted((x - 2 * k, y - k, m) for x, y, m in cells)   # scrolled


def test_zoomed_in_its_ants_are_worked_out_only_for_what_the_view_shows():
    # A checkerboard 40x40, zoomed to 4x with a 10x10 view at (5, 5): the
    # ants on the screen are the same, and none are worked out off it.
    board = Region.of_points({(i, j) for i in range(40) for j in range(40) if (i + j) % 2})
    view = (5, 5, 10, 10)
    shown = board.edge(4, 5, 5, view)
    on = [p for p in board.edge(4, 5, 5) if 0 <= p[0] < 40 and 0 <= p[1] < 40]
    assert shown == on
    assert sorted(cell[:2] for cell in board.marching(4, 5, 5, view)) == shown  # the marching outline too


def test_combining_and_trimming_keep_every_pixel():
    a = Region.of_points({(0, 0), (1, 0), (2, 1), (5, 5)})
    b = Region.of_points({(1, 0), (3, 3)})
    assert sorted(a.union(b).points()) == [(0, 0), (1, 0), (2, 1), (3, 3), (5, 5)]
    assert sorted(a.minus(b).points()) == [(0, 0), (2, 1), (5, 5)]
    assert a.clipped((0, 0, 9, 9)) is a                                 # nothing cut: the same region
    assert sorted(a.clipped((1, 0, 2, 2)).points()) == [(1, 0), (2, 1)]
    assert Region.of_bits(3, 4, 3, 2, bytes([0, 0, 0, 0, 7, 0])) == Region.of_points({(4, 5)})


def test_flipped_mirrors_every_pixel_about_a_fold_in_half_pixels():
    a = Region.of_points({(0, 0), (1, 0), (2, 1)})
    assert sorted(a.flipped("x", 10).points()) == [(7, 1), (8, 0), (9, 0)]      # x goes to 9 - x
    assert sorted(a.flipped("x", 3).points()) == [(0, 1), (1, 0), (2, 0)]       # through the middle of pixel 1
    assert sorted(a.flipped("y", 4).points()) == [(0, 3), (1, 3), (2, 2)]
    assert Region.rect((2, 3, 4, 5)).flipped("x", 10) == Region.rect((4, 3, 4, 5))
    assert a.flipped("x", 10).flipped("x", 10) == a
