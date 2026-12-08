"""A picture drawn in four corners placed anywhere, in one sampling
(pixels/distort.py; specification, section 5.5, Distort)."""

import random

import pytest

from pixeldeck.pixels.distort import AVERAGE, box_of, convex, distorted
from pixeldeck.pixels.resample import LINEAR, NEAREST, resample
from pixeldeck.pixels.rotate import quarter_rotated
from pixeldeck.pixels.surface import Image

pytestmark = pytest.mark.commit

CLEAR = b"\x00\x00\x00\x00"
TILTED = [(3.0, 2.0), (41.0, 9.0), (36.0, 30.0), (0.0, 22.0)]         # a convex outline with no two sides parallel


def noisy(w, h, seed=3):
    rng = random.Random(seed)
    return Image(w, h, bytes(v for _ in range(w * h) for v in (
        rng.randrange(256), rng.randrange(256), rng.randrange(256), 255)))


def pixels(img):
    return [img.data[i:i + 4] for i in range(0, len(img.data), 4)]


def box_corners(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def inside(pts, x, y, by=0.0):
    """Is the point at least `by` pixels inside every side of the outline?"""
    for i in range(4):
        (ax, ay), (bx, by_) = pts[i], pts[(i + 1) % 4]
        length = ((bx - ax) ** 2 + (by_ - ay) ** 2) ** 0.5
        if ((bx - ax) * (y - ay) - (by_ - ay) * (x - ax)) / length < by:
            return False
    return True


def test_the_picture_goes_to_its_corners_and_each_way_of_sampling_keeps_its_rule():
    img = noisy(20, 14)

    # Corners on its own box: the picture itself. On a larger or smaller box: the picture resized. Taken
    # round by a quarter: every pixel moved exactly.
    for mode in (NEAREST, LINEAR, AVERAGE):
        out, x, y = distorted(img, box_corners(4, -2, 20, 14), mode)
        assert (x, y) == (4, -2) and out.data == img.data, mode
    for w, h in ((40, 28), (10, 7), (33, 9)):
        assert distorted(img, box_corners(0, 0, w, h), NEAREST)[0].data == resample(img, w, h, NEAREST).data
    tl, tr, br, bl = box_corners(0, 0, 14, 20)
    assert distorted(img, [tr, br, bl, tl], LINEAR)[0].data == quarter_rotated(img, 1).data

    # Nearest: only the picture's own colors, on exactly the pixels whose centers are inside the outline.
    out, x, y = distorted(img, TILTED, NEAREST)
    assert (x, y, out.w, out.h) == box_of(TILTED) == (0, 2, 41, 28)
    own = set(pixels(img))
    for n, p in enumerate(pixels(out)):
        cx, cy = x + n % out.w + 0.5, y + n // out.w + 0.5
        assert p in own if inside(TILTED, cx, cy, 1e-6) else p == CLEAR or inside(TILTED, cx, cy, -1e-6), n

    # Linear: a flat color stays that color, and only the edge is soft. Shown smaller, a checkerboard of
    # single pixels becomes gray: every pixel is the average of what it covers. A photo that is not Linear
    # (`AVERAGE`) is averaged the same way, and keeps its blocks where it is shown larger.
    color = (200, 90, 30, 255)
    out, x, y = distorted(Image(20, 14, bytes(color) * 280), TILTED, LINEAR)
    soft = 0
    for n, p in enumerate(pixels(out)):
        cx, cy = x + n % out.w + 0.5, y + n // out.w + 0.5
        if inside(TILTED, cx, cy, 0.5):
            assert tuple(p) == color, n
        soft += 0 < p[3] < 255
    assert soft > 40
    board = Image(90, 60, b"".join(b"\xff\xff\xff\xff" if (i + j) % 2 else b"\x00\x00\x00\xff"
                                   for j in range(60) for i in range(90)))
    small = [(1.0, 1.0), (31.0, 4.0), (28.0, 23.0), (0.0, 19.0)]
    for mode in (LINEAR, AVERAGE):
        out, x, y = distorted(board, small, mode)
        grays = [p[0] for n, p in enumerate(pixels(out)) if inside(small, x + n % out.w + 0.5, y + n // out.w + 0.5, 1.0)]
        assert len(grays) > 200 and all(64 <= g <= 192 for g in grays), mode
    assert set(pixels(distorted(board, small, NEAREST)[0])) == {CLEAR, b"\x00\x00\x00\xff", b"\xff\xff\xff\xff"}
    big = [(2 * px, 2 * py) for px, py in TILTED]
    assert distorted(img, big, AVERAGE)[0].data == distorted(img, big, NEAREST)[0].data


def test_corners_that_make_no_convex_outline_draw_nothing_and_never_fail():
    """Whatever a deck holds, drawing it gives pixels (section 5)."""
    square = box_corners(0, 0, 10, 10)
    assert convex(square) and convex(square[::-1]) and not convex(square[::-1], either=False)
    img = noisy(16, 16)
    bad = {"dented": [(0, 0), (10, 0), (4, 4), (0, 10)], "flat": [(0, 0), (10, 0), (5, 5), (0, 10)],
           "crossed": [(0, 0), (10, 10), (10, 0), (0, 10)], "a line": [(0, 0), (5, 0), (10, 0), (15, 0)],
           "a point": [(3, 3)] * 4}
    for name, pts in bad.items():
        assert not convex(pts), name
        for mode in (NEAREST, LINEAR, AVERAGE):
            out, x, y = distorted(img, pts, mode)
            assert (x, y, out.w, out.h) == box_of(pts) and set(pixels(out)) == {CLEAR}, (name, mode)
    rng = random.Random(11)
    for _ in range(120):                                 # a hair from flat, from one point, from each other
        e = rng.choice([1e-3, 1e-6, 1e-9, 1e-12])
        pts = rng.choice([
            [(0, 0), (40, 0), (40, 30), (20 - e, 15 + e)], [(0, 0), (40, e), (80, 3 * e), (40, 30)],
            [(0, 0), (30, 0), (30 + e, e), (0, e)], [(0, 0), (e, 0), (e, 30), (0, 30)],
            [(rng.uniform(0, 50), rng.uniform(0, 50)) for _ in range(4)]])
        out, _x, _y = distorted(img, pts, rng.choice([NEAREST, LINEAR, AVERAGE]))
        assert len(out.data) == 4 * out.w * out.h
