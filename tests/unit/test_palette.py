"""The palettes a JPEG comes in with (pixels/palette.py): made from a number
of bits alone, black and white always exact, and a picture brought to one
holds only its colors."""

import random

import pytest

from pixeldeck.editor.pickers.photo import colors_text
from pixeldeck.pixels.palette import FULL, MAX_BITS, palette, reduced
from pixeldeck.pixels.surface import Image

BLACK, WHITE = (0, 0, 0), (255, 255, 255)


def noise(w=24, h=16, seed=3):
    rnd = random.Random(seed)
    return Image(w, h, bytes(v for _ in range(w * h)
                             for v in (rnd.randrange(256), rnd.randrange(256), rnd.randrange(256), 255)))


def ramp(w=64):
    """Black to white, left to right, a row of it."""
    return Image(w, 1, b"".join(bytes((v, v, v, 255)) for v in (round(255 * x / (w - 1)) for x in range(w))))


def colors_in(img):
    return {img.data[i:i + 3] for i in range(0, len(img.data), 4)}


@pytest.mark.commit                      # 16 bits lists 65536 colors
@pytest.mark.parametrize("gray", [False, True])
def test_every_palette_holds_black_and_white_and_says_how_many_colors_it_has(gray):
    for bits in range(1, MAX_BITS + 1):
        p = palette(bits, gray)
        cols = p.colors()
        assert BLACK in cols and WHITE in cols, bits
        assert len(cols) == len(p), bits


def test_between_the_formats_a_palette_is_an_even_cube_and_grays_between_its_own():
    p = palette(10, False)
    levels = [round(255 * i / 9) for i in range(10)]
    assert p.axes == (levels,) * 3 and len(p) == 1024           # 10x10x10 + 24 grays
    assert len(p.grays) == 34 and set(levels) <= set(p.grays)   # the cube's grays are on the ramp


@pytest.mark.parametrize("bits,count,text", [
    (1, 2, "black and white"), (2, 4, "4 gray levels"), (3, 8, "black, white and 6 colors"),
    (4, 16, "16 colors"), (6, 64, "64 colors"), (8, 249, "249 colors"), (9, 512, "512 colors"),
    (10, 1024, "1024 colors"), (11, 1972, "1972 colors"), (12, 4096, "4096 colors"),
    (13, 8192, "8192 colors"), (14, 15856, "15856 colors"), (15, 32768, "32768 colors"),
    (16, 65536, "65536 colors"), (FULL, 256, "all colors"),
])
def test_the_line_under_the_rows_says_how_many_colors_grays_counted_in(bits, count, text):
    assert (len(palette(bits, False)), colors_text(bits, False)) == (count, text)


def test_at_11_and_14_bits_the_grays_run_out_all_256_of_them():
    for bits in (11, 14):
        assert palette(bits, False).grays == list(range(256)), bits


@pytest.mark.parametrize("bits,levels", [(3, [2, 2, 2]), (6, [4, 4, 4]), (9, [8, 8, 8]),
                                         (12, [16, 16, 16]), (15, [32, 32, 32]), (16, [32, 64, 32])])
def test_where_a_format_has_the_bits_the_palette_is_that_format(bits, levels):
    p = palette(bits, False)
    assert [len(a) for a in p.axes] == levels and not p.ramp and not p.extras
    assert palette(12, False).axes[0] == [17 * i for i in range(16)]  # RGB444, exactly


def test_8_bits_is_the_terminal_256_colors():
    p = palette(8, False)
    assert p.axes == ([0, 95, 135, 175, 215, 255],) * 3
    assert {8, 18, 238, 127, 229} <= set(p.grays) and len(p.grays) == 32
    assert sorted(p.extras) == [(0, 0, 238), (0, 205, 0), (0, 205, 205), (92, 92, 255),
                                (205, 0, 0), (205, 0, 205), (205, 205, 0)]
    assert p.nearest(200, 10, 5) == (205, 0, 0)             # a system color
    assert p.nearest(10, 10, 230) == (0, 0, 238)


def test_rgb565_has_its_own_levels_and_rounding_each_is_nearest():
    p = palette(16, False)
    assert p.nearest(130, 130, 130) == (132, 130, 132)      # a gray tinted by under half a level
    assert p.nearest(0, 0, 0) == (0, 0, 0) and p.nearest(255, 255, 255) == (255, 255, 255)


def test_gray_palettes_stop_at_the_256_grays_there_are():
    assert palette(2, True).grays == [0, 85, 170, 255]
    assert [len(palette(b, True)) for b in (1, 4, 8, 9, 16)] == [2, 16, 256, 256, 256]
    assert [colors_text(b, True) for b in (1, 2, 4, 12, FULL)] == [
        "black and white", "4 gray levels", "16 gray levels", "256 gray levels", "256 gray levels"]


def test_the_nearest_color_is_the_cubes_or_the_ramps_whichever_is_nearer():
    p = palette(8, False)
    assert p.nearest(250, 3, 2) == (255, 0, 0)
    assert p.nearest(120, 121, 119) == (118, 118, 118)      # a gray of the ramp, not the cube's 135
    assert p.nearest(-40, 300, 0) == (0, 255, 0)            # beyond the ends: the ends


@pytest.mark.parametrize("bits,gray,dither", [(8, False, True), (8, False, False), (4, False, True),
                                              (11, False, True), (16, False, True),
                                              (2, False, True), (3, True, True), (1, True, False)])
def test_a_reduced_picture_holds_only_the_palettes_colors(bits, gray, dither):
    allowed = {bytes(c) for c in palette(bits, gray).colors()}
    assert colors_in(reduced(noise(), bits, gray, dither)) <= allowed


def test_full_keeps_every_color_and_in_gray_every_gray():
    img = noise()
    assert reduced(img, FULL, False, True) is img
    out = reduced(img, FULL, True, True)
    assert all(c[0] == c[1] == c[2] for c in colors_in(out))
    assert out.pixel(0, 0)[:3] == (round(sum(w * v for w, v in zip((0.299, 0.587, 0.114), img.pixel(0, 0)))),) * 3


def test_dithering_keeps_the_brightness_a_plain_mapping_loses():
    img = Image(32, 32, bytes((100, 100, 100, 255)) * (32 * 32))
    plain = reduced(img, 1, True, False)
    dithered = reduced(img, 1, True, True)
    assert colors_in(plain) == {bytes(BLACK)}
    mean = sum(dithered.data[0::4]) / (32 * 32)
    assert abs(mean - 100) < 6 and colors_in(dithered) == {bytes(BLACK), bytes(WHITE)}


def test_black_and_white_pixels_stay_exactly_black_and_white():
    for bits in (1, 2, 5, 8, 13):
        out = reduced(ramp(), bits, False, True)
        assert out.pixel(0, 0)[:3] == BLACK and out.pixel(63, 0)[:3] == WHITE


def test_see_through_is_left_as_it_was():
    img = Image(2, 1, bytes((10, 200, 30, 0, 250, 250, 250, 128)))
    assert reduced(img, 3, False, True).data[3::4] == bytes((0, 128))
