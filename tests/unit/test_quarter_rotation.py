"""A quarter rotation is exact (SPECIFICATION.md, section 5.5). The
object's box becomes as wide as it was high and as high as it was wide,
every pixel lands on a pixel, Rotate right followed by Rotate left returns
the original object, and the members of a group keep their positions
relative to each other. This holds for every size, including a size whose
width plus height is odd, where the middle of the box lies on a half
pixel."""

import random

import pytest

from pixeldeck.doc.deck import Slide
from pixeldeck.doc.objects import Bitmap, Group, Line, Text, raster_of
from pixeldeck.doc.objects.ellipse import Ellipse
from pixeldeck.doc.objects.polygon import Polygon
from pixeldeck.doc.objects.rect import Rect
from pixeldeck.doc.style import Style
from pixeldeck.edit import clipboard, rotation
from pixeldeck.pixels.rotate import quarter_box, quarter_pivot

PLAIN = Style(ink=(255, 255, 255, 255), fill=(255, 0, 0, 255))
AT = (20, 30)
SIZES = [(w, h) for w in range(1, 13) for h in range(1, 13)]


def speckled(w: int, h: int, seed: int = 7) -> bytes:
    """w x h pixels that all differ from each other, some of them transparent."""
    rng = random.Random(seed * 1000 + w * 31 + h)
    return b"".join(bytes((rng.randrange(256), rng.randrange(256), n % 251, 0 if rng.random() < 0.2 else 255))
                    for n in range(w * h))


KINDS = {
    "rectangle": lambda w, h: Rect(*AT, w, h, PLAIN, 1),
    "circle": lambda w, h: Ellipse(*AT, w, h, PLAIN, 1),
    "bitmap": lambda w, h: Bitmap(*AT, w, h, w, h, speckled(w, h), 1),
    "stretched bitmap": lambda w, h: Bitmap(*AT, 2 * w, 3 * h, w, h, speckled(w, h), 1),
    "line": lambda w, h: Line(AT[0], AT[1], AT[0] + w - 1, AT[1] + h - 1, PLAIN, 1),
    "polygon": lambda w, h: Polygon((AT, (AT[0] + w - 1, AT[1]), (AT[0] + w - 1, AT[1] + h - 1)), PLAIN, True, 1),
}


def rotated(obj, angle: int):
    """The object after Object > Rotate by `angle`, as a first rotation."""
    slide, _rotations = rotation.rotate(Slide((obj,)), 0, [obj], None, angle)
    return slide.objects[0]


def drawn(*objs) -> dict:
    """Return {(x, y): the pixel's four bytes} for every pixel that these
    objects draw and that is not fully transparent."""
    img, x0, y0 = clipboard.flatten(objs, whole=True)
    out = {}
    for n in range(img.w * img.h):
        px = img.data[4 * n:4 * n + 4]
        if px[3]:
            out[(x0 + n % img.w, y0 + n // img.w)] = bytes(px)
    return out


def rotated_right(pixels: dict, cx: float, cy: float) -> dict:
    """Return those pixels after a quarter rotation clockwise about
    (cx, cy). The center of each pixel must land exactly on the center of
    a pixel."""
    out = {}
    for (x, y), px in pixels.items():
        dx, dy = x + 0.5 - cx, y + 0.5 - cy
        nx, ny = cx - dy - 0.5, cy + dx - 0.5
        assert nx == int(nx) and ny == int(ny), (cx, cy)
        out[(int(nx), int(ny))] = px
    return out


def pivot(obj):
    x, y, w, h = obj.box()
    return quarter_pivot(x + w / 2, y + h / 2)


# -- the point that a box rotates about ----------------------------------------------------------------
@pytest.mark.commit
def test_the_pivot_maps_the_pixel_grid_onto_itself_and_is_within_half_a_pixel_of_the_middle():
    for x in range(-3, 4):
        for y in range(-3, 4):
            for w, h in SIZES:
                cx, cy = x + w / 2, y + h / 2
                px, py = quarter_pivot(cx, cy)
                assert (px - py) == int(px - py) and 2 * px == int(2 * px)       # both whole, or both halves
                assert abs(px - cx) + abs(py - cy) == (0 if (w + h) % 2 == 0 else 0.5)


def test_a_box_and_its_quarter_rotations_share_one_pivot():
    for w, h in SIZES:
        box = (*AT, w, h)
        first = quarter_pivot(AT[0] + w / 2, AT[1] + h / 2)
        for quarters in (1, 2, 3):
            x, y, bw, bh = quarter_box(box, 90 * quarters, *first)
            assert (bw, bh) == ((h, w) if quarters % 2 else (w, h))
            assert quarter_pivot(x + bw / 2, y + bh / 2) == first, (w, h, quarters)


# -- one rotation ------------------------------------------------------------------------------------
@pytest.mark.commit
@pytest.mark.parametrize("kind", KINDS)
def test_the_first_quarter_rotation_gives_a_box_of_exactly_the_height_by_the_width(kind):
    for w, h in SIZES:
        obj = KINDS[kind](w, h)
        x, y, bw, bh = obj.box()
        for angle in (90, -90):
            after = rotated(obj, angle).box()
            assert after[2:] == (bh, bw), (kind, w, h, angle, after)
            px, py = pivot(obj)                              # the rotated box stays within half a pixel of the pivot
            assert abs(after[0] + bh / 2 - px) <= 0.5 and abs(after[1] + bw / 2 - py) <= 0.5


@pytest.mark.commit
@pytest.mark.parametrize("kind", ["rectangle", "bitmap", "stretched bitmap"])
def test_the_first_quarter_rotation_moves_every_pixel_to_where_the_rotation_takes_it(kind):
    for w, h in SIZES:
        obj = KINDS[kind](w, h)
        assert drawn(rotated(obj, 90)) == rotated_right(drawn(obj), *pivot(obj)), (kind, w, h)


@pytest.mark.commit
def test_a_text_object_rotated_by_a_quarter_keeps_every_lit_pixel():
    for text in ("Hi!", "I", "A long line\nand a short", "."):
        for sx, sy in ((1, 1), (2, 1), (1, 3)):
            obj = Text(*AT, text, "calculator", sx, sy, PLAIN, 1)
            x, y, w, h = obj.box()
            after = rotated(obj, 90)
            assert after.box()[2:] == (h, w)
            assert drawn(after) == rotated_right(drawn(obj), *pivot(obj)), (text, sx, sy)


# -- a rotation and its reverse ----------------------------------------------------------------------------------
@pytest.mark.commit
@pytest.mark.parametrize("kind", KINDS)
def test_rotate_right_then_rotate_left_returns_the_object_even_when_the_rotations_are_not_consecutive(kind):
    for w, h in SIZES:
        obj = KINDS[kind](w, h)
        for there, back in ((90, -90), (-90, 90)):
            assert rotated(rotated(obj, there), back) == obj, (kind, w, h, there)


@pytest.mark.commit
@pytest.mark.parametrize("kind", KINDS)
def test_four_quarter_rotations_in_one_direction_return_the_object(kind):
    for w, h in SIZES[::5]:
        obj = KINDS[kind](w, h)
        again = obj
        for _ in range(4):
            again = rotated(again, 90)                       # each rotation starts fresh: nothing is remembered between them
        assert again == obj, (kind, w, h)
        slide, rotations = Slide((obj,)), None
        for _ in range(4):                                   # and as consecutive rotations, as the key performs them
            slide, rotations = rotation.rotate(slide, 0, list(slide.objects), rotations, 90)
        assert slide.objects[0] == obj


@pytest.mark.commit
def test_a_rotation_by_180_degrees_leaves_the_box_in_place():
    for kind in KINDS:
        for w, h in SIZES[::7]:
            obj = KINDS[kind](w, h)
            assert rotated(obj, 180).box() == obj.box(), (kind, w, h)


# -- a group ---------------------------------------------------------------------------------------
def mixed_group() -> Group:
    """A group whose members have both odd and even sums of width and
    height. The members are placed so that the group's own width plus
    height is odd."""
    return Group((Rect(20, 30, 10, 5, PLAIN, 1),
                  Bitmap(33, 31, 3, 4, 3, 4, speckled(3, 4), 2),
                  Bitmap(24, 37, 7, 2, 7, 2, speckled(7, 2, 3), 3, 90),          # already rotated by a quarter
                  Text(21, 42, "Hi", "calculator", 1, 1, PLAIN, 4),
                  Rect(37, 39, 1, 6, Style(ink=(0, 255, 0, 255)), 5)), 9)


def test_a_group_of_mixed_sizes_rotated_by_a_quarter_is_the_exact_rotation_of_its_picture():
    group = mixed_group()
    x, y, w, h = group.box()
    assert (w + h) % 2 == 1                                  # the middle of the group's box lies on a half pixel
    after = rotated(group, 90)
    assert after.box()[2:] == (h, w)
    assert drawn(after) == rotated_right(drawn(group), *pivot(group))
    assert rotated(after, -90) == group
    left = rotated(group, -90)
    assert rotated_right(drawn(left), *pivot(left)) == drawn(group)


def test_every_member_of_a_group_keeps_its_position_in_the_group_through_four_rotations():
    group = mixed_group()
    again = group
    for _ in range(4):
        again = rotated(again, 90)
        for member in again.children:                        # each member's box keeps the member's own size, with width and height exchanged or not
            assert sorted(member.box()[2:]) == sorted(next(c for c in group.children if c.id == member.id).box()[2:])
    assert again == group
