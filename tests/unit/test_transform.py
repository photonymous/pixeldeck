"""A picture stretched, mirrored and rotated in one sampling
(pixels/transform.py; specification, section 5.5)."""

import random

import pytest

from pixeldeck.doc.objects.bitmap import Bitmap
from pixeldeck.pixels.resample import LINEAR, NEAREST, resample
from pixeldeck.pixels.rotate import mirrored, quarter_rotated, rotate_image, rotate_point
from pixeldeck.pixels.surface import Image, Surface
from pixeldeck.pixels.transform import MOST_POINTS, transformed


def noisy(w, h, seed=3, clear=0.0):
    rng = random.Random(seed)
    return Image(w, h, bytes(v for _ in range(w * h) for v in (
        rng.randrange(256), rng.randrange(256), rng.randrange(256), 0 if rng.random() < clear else 255)))


def flat(w, h, color=(200, 90, 30, 255)):
    return Image(w, h, bytes(color) * (w * h))


def pixels(img):
    return [img.data[i:i + 4] for i in range(0, len(img.data), 4)]


def two_samplings(img, w, h, angle, flip, mode=NEAREST):
    """The way it was: resized, and that picture rotated by its nearest pixel."""
    if (w, h) != img.size:
        img = resample(img, w, h, mode)
    return rotate_image(img, 0, 0, angle, w / 2, h / 2, flip)


def mean_color(img):
    """Its colors weighted by their alpha, and how much of it there is."""
    total = [0.0, 0.0, 0.0]
    amount = 0.0
    for r, g, b, a in pixels(img):
        amount += a / 255
        for n, v in enumerate((r, g, b)):
            total[n] += v * a / 255
    return [t / amount for t in total], amount


# -- nearest ------------------------------------------------------------------------------------
@pytest.mark.commit
def test_nearest_at_its_own_size_or_a_whole_multiple_is_what_two_samplings_gave():
    """Each pixel a block: the pixel under a center is the block's, both ways."""
    for (sw, sh), (kx, ky) in (((7, 5), (1, 1)), ((8, 8), (2, 2)), ((9, 4), (3, 1)), ((1, 6), (5, 5)), ((6, 7), (1, 4))):
        img = noisy(sw, sh, clear=0.2)
        for angle in range(360):
            for flip in (False, True):
                assert transformed(img, sw * kx, sh * ky, angle, flip) == two_samplings(img, sw * kx, sh * ky, angle, flip), \
                    (sw, sh, kx, ky, angle, flip)


def test_nearest_takes_the_pixel_under_each_center_from_the_pictures_own_pixels():
    img = noisy(10, 6)
    w, h, angle = 15, 4, 33                       # no whole multiple: half as wide again, and squashed
    out, x, y = transformed(img, w, h, angle)
    two, _x, _y = two_samplings(img, w, h, angle, False)
    differ = 0
    for j in range(out.h):
        for i in range(out.w):
            bx, by = rotate_point(x + i + 0.5, y + j + 0.5, -angle, w / 2, h / 2)
            under = img.pixel(int(bx * 10 / w), int(by * 6 / h)) if 0 <= bx < w and 0 <= by < h else (0, 0, 0, 0)
            assert out.pixel(i, j) == under
            differ += two.pixel(i, j) != under
    assert differ > 5                             # resized first, many pixels showed a neighbor of theirs


def test_nearest_makes_no_color_of_its_own_and_nothing_half_there():
    img = noisy(12, 9)
    own = set(pixels(img)) | {bytes(4)}
    for w, h in ((12, 9), (18, 9), (5, 4), (30, 31)):
        out, _x, _y = transformed(img, w, h, 23)
        assert set(pixels(out)) <= own


# -- linear -------------------------------------------------------------------------------------
def test_linear_blends_a_picture_that_is_only_rotated():
    """White pixels on black, rotated: grays between them (it was nearest whatever was asked)."""
    data = bytearray(bytes((0, 0, 0, 255)) * 256)
    for y in range(0, 16, 2):
        for x in range(0, 16, 2):
            data[4 * (16 * y + x):4 * (16 * y + x) + 3] = b"\xff\xff\xff"
    img = Image(16, 16, bytes(data))
    grays = {p[0] for p in pixels(transformed(img, 16, 16, 30, False, LINEAR)[0]) if p[3] == 255}
    assert len(grays) > 50
    assert {p[0] for p in pixels(transformed(img, 16, 16, 30)[0]) if p[3]} == {0, 255}


def test_linear_keeps_a_flat_color_flat_and_only_its_edge_is_soft():
    for w, h in ((20, 12), (40, 24), (10, 6), (20, 30)):          # own size, bigger, smaller, one side each way
        out, _x, _y = transformed(flat(20, 12), w, h, 25, False, LINEAR)
        there = [p for p in pixels(out) if p[3]]
        assert {bytes(p[:3]) for p in there} == {bytes((200, 90, 30))}
        assert any(0 < p[3] < 255 for p in there)
        _color, amount = mean_color(out)
        assert abs(amount - w * h) < 0.02 * w * h                 # as much of it as the box holds


def test_the_soft_edge_stays_in_the_box_the_picture_had():
    img = noisy(14, 9)
    for mode in (NEAREST, LINEAR):
        for w, h in ((14, 9), (28, 18), (7, 5)):
            a, b = transformed(img, w, h, 40, False, mode), two_samplings(img, w, h, 40, False, mode)
            assert a[1:] == b[1:] and a[0].size == b[0].size


@pytest.mark.commit
def test_a_picture_shown_smaller_is_the_average_of_all_its_pixels():
    img = noisy(60, 45)
    want, _amount = mean_color(img)
    for w, h in ((40, 30), (20, 15), (12, 9), (5, 4), (30, 60)):
        got, _amount = mean_color(transformed(img, w, h, 20, False, LINEAR)[0])
        assert all(abs(g - v) < 4 for g, v in zip(got, want)), (w, h, got, want)


def test_no_pixel_of_a_picture_shown_much_smaller_is_passed_over():
    """One white pixel in black, wherever it is, still lightens the picture shown at a tenth."""
    assert 50 / 5 > MOST_POINTS / 2
    for at in (0, 617, 1212, 2499):
        data = bytearray(bytes((0, 0, 0, 255)) * 2500)
        data[4 * at:4 * at + 3] = b"\xff\xff\xff"
        out, _x, _y = transformed(Image(50, 50, bytes(data)), 5, 5, 20, False, LINEAR)
        assert any(p[0] and p[3] for p in pixels(out)), at


def test_linear_weighs_colors_by_their_alpha():
    """A clear pixel gives no color to its neighbors, only see-through."""
    img = Image(2, 1, bytes((255, 0, 0, 255)) + bytes((0, 255, 0, 0)))
    out, _x, _y = transformed(img, 8, 4, 10, False, LINEAR)
    assert {bytes(p[:3]) for p in pixels(out) if p[3]} == {bytes((255, 0, 0))}


# -- upright, the quarters, the mirror ----------------------------------------------------------
def test_upright_and_at_the_quarters_it_is_the_resized_picture_with_its_pixels_moved():
    img = noisy(6, 6)
    for mode in (NEAREST, LINEAR):
        big = resample(img, 9, 9, mode)
        assert transformed(img, 9, 9, 0, False, mode) == (big, 0, 0)
        for q in (1, 2, 3):
            assert transformed(img, 9, 9, 90 * q, False, mode) == (quarter_rotated(big, q), 0, 0)
        assert transformed(img, 9, 9, 0, True, mode) == (mirrored(big, True), 0, 0)


def test_mirrored_it_is_the_mirror_image_rotated():
    img = noisy(9, 5)
    for mode, slack in ((NEAREST, 0), (LINEAR, 1)):
        for w, h in ((9, 5), (18, 10), (6, 3)):
            a, ax, ay = transformed(img, w, h, 37, True, mode)
            b, bx, by = transformed(mirrored(img, True), w, h, 37, False, mode)
            assert (ax, ay, a.size) == (bx, by, b.size)
            assert all(abs(p - q) <= slack for p, q in zip(a.data, b.data))


def test_a_rotated_picture_is_drawn_the_same_wherever_it_stands():
    for interp in (NEAREST, LINEAR):
        home = Bitmap(0, 0, 12, 8, 6, 4, noisy(6, 4).data, 1, 45, False, interp)
        a, b = Surface(), Surface()
        home.moved(101, 57).raster().apply(a)
        home.raster().moved(101, 57).apply(b)
        assert a.to_bytes() == b.to_bytes()



# -- a picture of few colors: nothing blended (pixels/fewcolors.py) -------------------------------
def quarters(w, h):
    """Four flat fields: red, green over blue, white."""
    four = ((200, 30, 30), (30, 160, 60), (30, 60, 200), (255, 255, 255))
    return Image(w, h, b"".join(bytes(four[(x >= w // 2) + 2 * (y >= h // 2)]) + b"\xff" for y in range(h) for x in range(w)))


def test_few_colors_made_smaller_and_rotated_take_the_most_central_color_of_what_each_pixel_covers():
    from pixeldeck.pixels import fewcolors
    img = quarters(40, 40)
    own = set(pixels(img))
    out, x, y = fewcolors.transformed(img, 20, 20, 30)
    assert (out.size, x, y) == (transformed(img, 20, 20, 30)[0].size,) + transformed(img, 20, 20, 30)[1:]
    assert set(pixels(out)) == own | {bytes(4)}                   # its own colors, whole or clear: nothing blended
    for j in range(out.h):                                        # well inside a field, that field's color
        for i in range(out.w):
            bx, by = rotate_point(x + i + 0.5, y + j + 0.5, -30, 10, 10)
            if 2 <= bx < 18 and 2 <= by < 18 and abs(bx - 10) > 2 and abs(by - 10) > 2:
                assert out.pixel(i, j) == img.pixel(int(bx * 2), int(by * 2))


def test_few_colors_keep_the_color_most_of_a_pixel_covers_where_nearest_would_take_whichever_is_under_it():
    from pixeldeck.pixels import fewcolors
    stripes = Image(30, 30, b"".join(bytes((255, 255, 255, 255) if y % 3 == 0 else (0, 0, 0, 255))
                                     for y in range(30) for _x in range(30)))
    voted = pixels(fewcolors.transformed(stripes, 30, 10, 20)[0])
    picked = pixels(transformed(stripes, 30, 10, 20)[0])
    white = bytes((255, 255, 255, 255))
    assert voted.count(white) < 0.1 * len([p for p in voted if p[3]])      # black has two rows in three
    assert picked.count(white) > 0.2 * len([p for p in picked if p[3]])    # the pixel under each center: one in three


def test_few_colors_no_smaller_take_the_pixel_under_each_center_and_upright_are_resized():
    from pixeldeck.pixels import fewcolors
    img = quarters(12, 8)
    for w, h, angle in ((12, 8, 30), (24, 16, 30), (24, 8, 77)):
        assert fewcolors.transformed(img, w, h, angle) == transformed(img, w, h, angle)
    assert fewcolors.transformed(img, 6, 4, 0) == (fewcolors.resized(img, 6, 4), 0, 0)
    assert fewcolors.transformed(img, 6, 6, 90)[0] == quarter_rotated(fewcolors.resized(img, 6, 6), 1)


def test_few_colors_shown_much_smaller_pass_over_no_pixel():
    from pixeldeck.pixels import fewcolors
    img = quarters(80, 80)
    out, _x, _y = fewcolors.transformed(img, 8, 8, 25)
    assert set(pixels(out)) == set(pixels(img)) | {bytes(4)}
