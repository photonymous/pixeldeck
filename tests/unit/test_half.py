"""Pictures at half size, for the 50% view (pixels/half.py): of each four
pixels the most opaque shows, so nothing an object draws ever vanishes."""

from pixeldeck.pixels.half import half_image, half_surface
from pixeldeck.pixels.surface import Image, Surface

R, G, B, K = b"\xff\x00\x00\xff", b"\x00\xff\x00\xff", b"\x00\x00\xff\xff", b"\x00\x00\x00\xff"
FAINT, CLEAR = b"\xff\xff\xff\x40", bytes(4)
NAMES = {"r": R, "g": G, "b": B, "k": K, "f": FAINT, ".": CLEAR}


def img(rows) -> Image:
    return Image(len(rows[0]), len(rows), b"".join(NAMES[ch] for row in rows for ch in row))


def rows_of(image: Image) -> list:
    back = {v: k for k, v in NAMES.items()}
    return ["".join(back[image.data[4 * (y * image.w + x):4 * (y * image.w + x) + 4]] for x in range(image.w))
            for y in range(image.h)]


def test_a_filled_picture_shows_the_top_left_pixel_of_each_four():
    got, hx, hy = half_image(img(["rgrg", "bkbk", "rgrg", "bkbk"]), 0, 0)
    assert rows_of(got) == ["rr", "rr"] and (hx, hy) == (0, 0)   # a dither: one of its colors, all over


def test_the_most_opaque_of_the_four_shows_wherever_in_the_block_it_is():
    for n, rows in enumerate((["r.", ".."], [".r", ".."], ["..", "r."], ["..", ".r"])):
        got, _hx, _hy = half_image(img(rows), 0, 0)
        assert rows_of(got) == ["r"], n
    got, _hx, _hy = half_image(img(["f.", ".r"]), 0, 0)           # a solid pixel before a faint one
    assert rows_of(got) == ["r"]
    got, _hx, _hy = half_image(img(["fg", "br"]), 0, 0)           # the first of those that tie
    assert rows_of(got) == ["g"]
    got, _hx, _hy = half_image(img(["f.", ".."]), 0, 0)           # nothing more opaque: the faint one, as faint
    assert rows_of(got) == ["f"]


def test_a_one_pixel_line_survives_at_every_place():
    for oy in range(-3, 4):
        got, _hx, hy = half_image(img(["rrrrrrr"]), 0, oy)
        assert rows_of(got) == ["rrrr"] and hy == oy >> 1, oy
    for ox in range(-3, 4):
        got, hx, _hy = half_image(img(["r", "r", "r", "r", "r"]), ox, 0)
        assert rows_of(got) == ["r", "r", "r"] and hx == ox >> 1, ox
    got, hx, hy = half_image(img(["r"]), -7, -5)                  # a single pixel, off the slide
    assert rows_of(got) == ["r"] and (hx, hy) == (-4, -3)


def test_blocks_are_the_slides_even_pixels_wherever_the_picture_is():
    pic = img(["rg", "bk"])
    assert rows_of(half_image(pic, 0, 0)[0]) == ["r"]             # one block
    assert rows_of(half_image(pic, 1, 0)[0]) == ["rg"]            # across two: each has one column of it
    assert rows_of(half_image(pic, 0, 1)[0]) == ["r", "b"]
    assert rows_of(half_image(pic, 1, 1)[0]) == ["rg", "bk"]
    assert half_image(pic, 1, 1)[1:] == (0, 0) and half_image(pic, -1, -1)[1:] == (-1, -1)
    assert half_image(pic, 2, 2) == half_image(pic, 0, 0)[:1] + (1, 1)     # two pixels on: the same, one on


def test_a_picture_of_nothing_is_nothing_at_half_size_too():
    got, _hx, _hy = half_image(img(["....", "...."]), 3, 3)
    assert set(got.data) == {0}
    assert half_image(Image(0, 0), 5, 5)[0].size == (0, 0)


def test_a_whole_opaque_picture_is_its_top_left_pixels():
    s = Surface(4, 4)
    for y in range(4):
        for x in range(4):
            s.put(x, y, (10 * x, 10 * y, 7))
    h = half_surface(s)
    assert (h.w, h.h) == (2, 2)
    assert [h.get(x, y) for y in range(2) for x in range(2)] == [(0, 0, 7), (20, 0, 7), (0, 20, 7), (20, 20, 7)]


# -- the slide and what is around it, at half size (doc/render.py) ---------------------------------
from dataclasses import replace  # noqa: E402

from pixeldeck.doc.background import ColorBg  # noqa: E402
from pixeldeck.doc.deck import Slide  # noqa: E402
from pixeldeck.doc.objects import Bitmap, half_raster_of, raster_of  # noqa: E402
from pixeldeck.doc.render import HALF_AT, render_around  # noqa: E402

GRAY, NAVY = (64, 64, 64), (0, 0, 80)


def bitmap(rows, x, y, oid=1) -> Bitmap:
    return Bitmap.from_image(img(rows), x, y, oid)


def around(*objs):
    return render_around(Slide(tuple(objs), background=ColorBg(NAVY + (255,))), 0, GRAY)


def test_the_slide_is_in_the_middle_at_half_size_on_the_surround():
    s, faint = around()
    assert HALF_AT == (80, 45) and (s.w, s.h) == (320, 180) and faint == []
    assert s.get(80, 45) == NAVY and s.get(239, 134) == NAVY     # its corners
    assert s.get(79, 45) == GRAY and s.get(240, 134) == GRAY and s.get(80, 44) == GRAY and s.get(239, 135) == GRAY
    assert s.get(0, 0) == GRAY and s.get(319, 179) == GRAY


def test_an_object_is_drawn_where_it_is_at_half_size_off_the_slide_too():
    s, faint = around(bitmap(["rrrr", "rrrr"], 10, 20), bitmap(["gggg", "gggg"], -160, -90, 2),
                      bitmap(["bbbb", "bbbb"], 476, 268, 3))
    assert faint == [2, 3]                                       # two pixels each, out on their own
    assert [s.get(x, 55) for x in range(84, 88)] == [NAVY, (255, 0, 0), (255, 0, 0), NAVY]
    assert s.get(85, 54) == NAVY and s.get(85, 56) == NAVY
    assert s.get(0, 0) == (0, 255, 0) and s.get(1, 0) == (0, 255, 0) and s.get(2, 0) == GRAY
    assert s.get(318, 179) == (0, 0, 255) and s.get(319, 179) == (0, 0, 255)


def test_a_thin_line_shows_whole_and_a_later_object_lies_over_an_earlier_one():
    line = bitmap(["r" * 21], 11, 31)                            # one pixel high, on an odd row and column
    s, _faint = around(bitmap(["gggggg"] * 6, 20, 28, 2), line)
    assert [s.get(x, 60) for x in range(84, 97)] == [NAVY] + [(255, 0, 0)] * 11 + [NAVY]
    s, _faint = around(line, bitmap(["gggggg"] * 6, 20, 28, 2))  # the other way up: the square covers it
    assert [s.get(x, 60) for x in range(89, 94)] == [(255, 0, 0), (0, 255, 0), (0, 255, 0), (0, 255, 0), (255, 0, 0)]


def test_moving_an_object_two_pixels_moves_its_half_size_drawing_one():
    a = bitmap(["rg", "bk", "gr"], 7, 9)
    b = a.moved(-200, 64)
    one, two = half_raster_of(a), half_raster_of(b)
    assert [(k, [(y + 32, x - 100, row) for y, x, row in d]) for k, d in one.ops] == two.ops
    assert half_raster_of(a) is one                              # kept, as its whole drawing is
    assert raster_of(a).bounds() == (7, 9, 9, 12) and one.bounds() == (3, 4, 5, 6)


def test_what_would_be_missed_is_named():
    solid, clear = bitmap(["rr", "rr"], 10, 10), bitmap(["..", ".."], 30, 10, 2)
    tint, dot = bitmap(["ff", "ff"], 50, 10, 3), bitmap(["r"], 70, 10, 4)
    assert around(solid, clear, tint, dot)[1] == [2]             # on the slide: only what shows nothing at all
    navy = replace(solid, id=5).painted({(10, 10), (11, 10), (10, 11), (11, 11)}, NAVY + (255,))
    assert around(navy)[1] == [5]                                # the color of what is behind it
    out = [o.moved(-150, 0) for o in (solid, clear, tint, dot)]
    assert around(*out)[1] == [1, 2, 3, 4]                       # off the slide: what shows too little as well
    big = bitmap(["r" * 6] * 6, -150, 10, 6)                     # nine pixels at half size
    assert around(big)[1] == [] and around(bitmap(["r" * 6] * 4, -150, 10, 7))[1] == [7]
    under = bitmap(["gggg"] * 4, -152, 8, 8)
    assert around(under, replace(out[0], id=9))[1] == [8, 9]     # each on its own is too little
