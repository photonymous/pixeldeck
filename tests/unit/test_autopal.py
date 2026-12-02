"""`auto`, the palette a picture was drawn in found again from its pixels
(pixels/autopal.py): the colors come back through noise, a photograph has
none, and the picture made smaller in its palette is never blended
(pixels/fewcolors.py).

The first tests make their noise here, bell-shaped, so that they need no
Pillow; the last ones save real JPEGs."""

import io
import math
import random

import pytest

from pixeldeck.pixels import autopal, fewcolors, jpeg
from pixeldeck.editor.pickers.photo import auto_text
from pixeldeck.pixels.palette import MAX_BITS, in_auto, palette, reduced
from pixeldeck.pixels.surface import Image

pytestmark = pytest.mark.commit

W_, H_ = 160, 90
PICO = [(0, 0, 0), (29, 43, 83), (126, 37, 83), (0, 135, 81), (171, 82, 54), (95, 87, 79), (194, 195, 199),
        (255, 241, 232), (255, 0, 77), (255, 163, 0), (255, 236, 39), (0, 228, 54), (41, 173, 255),
        (131, 118, 156), (255, 119, 168), (255, 204, 170)]
PURE = [(r, g, b) for r in (0, 255) for g in (0, 255) for b in (0, 255)]
MID = [(60, 60, 60), (200, 60, 60), (60, 200, 60), (60, 60, 200), (200, 200, 60), (190, 190, 190)]    # none near an end


def picture(colors, w=W_, h=H_):
    """`colors`, one for each pixel, row by row."""
    return Image(w, h, b"".join(bytes(c) + b"\xff" for c in colors))


def fields(colors, w=W_, h=H_, step=10):
    """Flat fields, each color in turn."""
    return [colors[(x // step + 3 * (y // step)) % len(colors)] for y in range(h) for x in range(w)]


def scattered(colors, w=W_, h=H_, seed=5):
    """Every pixel one of the colors by chance: no two neighbors alike, as
    in a picture dithered all over."""
    rnd = random.Random(seed)
    return [rnd.choice(colors) for _ in range(w * h)]


def noisy(pixels, width, seed=11):
    """Each value off by bell-shaped noise of this width, kept within 0 to 255."""
    rnd = random.Random(seed)
    return [tuple(max(0, min(255, round(v + rnd.gauss(0, width)))) for v in c) for c in pixels]


def near(a, b, by=3):
    return max(abs(x - y) for x, y in zip(a, b)) <= by


def same(found, colors, by=3):
    """Every color found once, and nothing else."""
    return len(found) == len(colors) and all(any(near(f, c, by) for f in found) for c in colors)


def colors_in(img):
    return {tuple(img.data[i:i + 3]) for i in range(0, len(img.data), 4)}


def palette_and_picture(img):
    """The palette found in a picture, and the picture in it."""
    return autopal.find(img).colors, autopal.drawn_in(img)


def at_auto(img, gray):
    """A picture as `auto` shows it."""
    return in_auto(img, autopal.drawn_in(img), gray)


# -- finding the palette ----------------------------------------------------------------------------
def test_a_clean_picture_gives_back_its_colors_exactly_the_most_used_first():
    pixels = fields(PICO)
    pixels[:400] = [PICO[7]] * 400                       # more of one color than of any other
    found, img = palette_and_picture(picture(pixels))
    assert set(found) == set(PICO) and found[0] == PICO[7]
    assert img.data == picture(pixels).data


def test_the_colors_come_back_through_noise_in_flat_fields_and_in_a_picture_dithered_all_over():
    for pixels in (fields(PICO), scattered(PURE)):
        true = picture(pixels)
        found, img = palette_and_picture(picture(noisy(pixels, 5)))
        assert same(found, set(pixels)), found
        right = sum(near(img.data[i:i + 3], true.data[i:i + 3]) for i in range(0, len(true.data), 4))
        assert right >= 0.995 * W_ * H_
        assert colors_in(img) <= set(found)              # every pixel a color of the palette


def test_the_noise_is_measured_in_brightness_and_the_two_color_differences():
    """Noise of one width in red, green and blue is 0.67, 0.62 and 0.65 of
    it in Y, Cb and Cr (their weights, squared, added, and the root)."""
    for width in (3, 6):
        found = autopal.find(picture(noisy(scattered(MID), width)))
        assert same(found.colors, MID)
        for got, share in zip(found.noise, (0.67, 0.62, 0.65)):
            assert 0.8 * share * width < got < 1.25 * share * width, (width, found.noise)


def test_a_photograph_has_no_palette():
    from tests.golden.scenarios import landscape
    rnd = random.Random(2)
    smooth = [(x * 255 // (W_ - 1), y * 255 // (H_ - 1), (x + y) % 256) for y in range(H_) for x in range(W_)]
    grain = [tuple(rnd.randrange(256) for _ in range(3)) for _ in range(W_ * H_)]
    for img in (landscape(), picture(smooth), picture(grain)):
        assert autopal.find(img) is None
        assert autopal.drawn_in(img) is None


def test_one_color_is_no_palette_and_two_are():
    assert autopal.find(picture([(40, 90, 200)] * (W_ * H_))) is None
    found = autopal.find(picture(fields([(0, 0, 0), (255, 255, 255)])))
    assert set(found.colors) == {(0, 0, 0), (255, 255, 255)}


def test_a_few_pixels_of_a_color_of_their_own_are_a_rare_color_found_where_they_are():
    """The first look needs a hill of pixels; the second finds a color by
    having nothing round it that a JPEG could have made it from."""
    pixels = noisy(fields(MID, step=30), 2)
    spots = [W_ * 15 + 15, W_ * 16 + 15, W_ * 16 + 16, W_ * 70 + 100]      # three touching, and one alone
    for at in spots:
        pixels[at] = (255, 0, 255)
    img = picture(pixels)
    found = autopal.find(img)
    assert same(found.colors, MID + [(255, 0, 255)]) and found.colors[-1] == (255, 0, 255)
    back = autopal.recovered(img, found)
    shown = [n for n in range(W_ * H_) if back.data[4 * n:4 * n + 3] == bytes((255, 0, 255))]
    assert shown == spots


def test_noise_alone_makes_no_rare_color_and_one_color_with_a_lone_pixel_is_a_palette_of_two():
    for width in (2, 5):
        assert len(autopal.find(picture(noisy(fields(MID, step=30), width))).colors) == len(MID)
    sea = [(30, 60, 200)] * (W_ * H_)
    sea[W_ * 40 + 77] = (220, 30, 30)
    found, img = palette_and_picture(picture(sea))
    assert found == [(30, 60, 200), (220, 30, 30)] and img.data == picture(sea).data


def test_a_lone_pixel_dimmed_takes_the_color_the_picture_has_elsewhere_and_two_brightnesses_stay_two():
    """A JPEG keeps most of a lone pixel, not all: stars at 255, some of
    them come back at 230, are one color; stars drawn at half that are
    another."""
    sky = [(0, 0, 0)] * (W_ * H_)
    bright = [W_ * 10 + 20, W_ * 30 + 90, W_ * 50 + 40, W_ * 70 + 130]
    for n, at in enumerate(bright):
        sky[at] = (255, 255, 255) if n % 2 else (230, 230, 230)
    half = [W_ * 20 + 60, W_ * 60 + 100]
    for at in half:
        sky[at] = (120, 120, 120)
    found = autopal.find(picture(sky))
    back = autopal.recovered(picture(sky), found)
    assert len(found.colors) == 3
    assert len({back.data[4 * at:4 * at + 3] for at in bright}) == 1
    assert {back.data[4 * at:4 * at + 3] for at in half} == {bytes((120, 120, 120))}


def test_a_color_cut_off_at_white_or_black_is_found_at_the_end():
    colors = [(255, 255, 255), (0, 0, 0), (255, 0, 0), (120, 130, 140)]
    found = autopal.find(picture(noisy(scattered(colors), 6)))
    assert same(found.colors, colors)
    assert (255, 255, 255) in found.colors and (0, 0, 0) in found.colors and (255, 0, 0) in found.colors


def test_every_pixel_of_a_large_picture_is_counted_and_a_small_dot_in_it_is_found():
    big = fields(PICO[:4], 600, 500, step=50)
    for dy in range(3):
        for dx in range(3):
            big[600 * (220 + dy) + 320 + dx] = (255, 0, 255)
    img = picture(big, 600, 500)
    assert sum(autopal._counted(img).values()) == 600 * 500
    found = autopal.find(img)
    assert same(found.colors, PICO[:4] + [(255, 0, 255)])
    assert autopal.recovered(img, found).data == img.data


# -- the picture in its palette -------------------------------------------------------------------------
def test_at_auto_a_picture_is_in_its_palette_or_without_one_as_at_16_bits_undithered():
    from tests.golden.scenarios import landscape
    pixels = noisy(fields(MID), 3)
    got = at_auto(picture(pixels), False)
    assert len(colors_in(got)) == 6 and all(any(near(c, p) for p in MID) for c in colors_in(got))
    gray = at_auto(picture(pixels), True)
    assert all(r == g == b for r, g, b in colors_in(gray)) and len(colors_in(gray)) == 6
    photo = landscape(60, 40)
    assert at_auto(photo, False).data == reduced(photo, MAX_BITS, False, False).data
    assert colors_in(at_auto(photo, False)) <= {tuple(c) for c in palette(MAX_BITS, False).colors()}


def test_the_line_under_the_rows_at_auto():
    img = picture(fields(MID))
    assert auto_text(img, False) == "auto: 6 colors" and auto_text(img, True) == "auto: 6 gray levels"
    assert auto_text(None, False) == "auto: 65536 colors" and auto_text(None, True) == "auto: 256 gray levels"


def test_made_smaller_each_pixel_is_its_blocks_most_central_color_never_a_blend():
    black, white, red = (0, 0, 0), (255, 255, 255), (255, 0, 0)
    # 2 x 2 blocks: three of a color; a checkerboard; one color.
    rows = [[black, black, black, white, red, red],
            [black, white, white, black, red, red]]
    small = fewcolors.resized(picture([c for row in rows for c in row], 6, 2), 3, 1)
    assert [small.pixel(x, 0)[:3] for x in range(3)] == [black, black, red]    # a tie: the more used in the picture
    # Grays: the median, not the gray nearest the average (22).
    grays = [(v, v, v) for v in (0, 0, 0, 10, 100)]
    assert fewcolors.resized(picture(grays, 5, 1), 1, 1).pixel(0, 0)[:3] == (0, 0, 0)
    # Three colors: the one in the middle of the others, though each has one pixel in three.
    three = [(0, 0, 0), (100, 100, 100), (255, 255, 255)]
    assert fewcolors.resized(picture(three, 3, 1), 1, 1).pixel(0, 0)[:3] == (100, 100, 100)


def test_made_smaller_by_any_ratio_a_picture_keeps_to_its_own_colors_and_larger_each_pixel_stands_for_one():
    img = picture(scattered(PICO))
    for size in ((80, 45), (53, 31), (159, 89), (7, 90)):
        small = fewcolors.resized(img, *size)
        assert small.size == size and colors_in(small) <= set(PICO)
    big = fewcolors.resized(picture(PICO, 4, 4), 8, 8)
    assert all(big.pixel(x, y)[:3] == PICO[4 * (y // 2) + x // 2] for x in range(8) for y in range(8))


def test_in_grays_each_color_is_its_brightness_and_snapped_takes_the_nearest_color():
    img = picture(fields([(255, 0, 0), (0, 255, 0), (0, 0, 255)]))
    assert colors_in(fewcolors.grays(img)) == {(76, 76, 76), (150, 150, 150), (29, 29, 29)}
    off = picture([(250, 10, 5), (3, 240, 20), (120, 120, 250)], 3, 1)
    snapped = fewcolors.snapped(off, [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
    assert [snapped.pixel(x, 0)[:3] for x in range(3)] == [(255, 0, 0), (0, 255, 0), (0, 0, 255)]


# -- real JPEGs --------------------------------------------------------------------------------------
def saved(img, quality, whole):
    """The picture as a JPEG file, its color kept whole (4:4:4) or at half size (4:2:0)."""
    pil = pytest.importorskip("PIL.Image")
    out = io.BytesIO()
    pil.frombytes("RGBA", img.size, img.data).convert("RGB").save(out, "JPEG", quality=quality,
                                                                 subsampling=0 if whole else 2)
    return out.getvalue()


def test_a_jpegs_header_says_whether_its_color_is_at_half_size():
    img = picture(fields(PICO))
    assert jpeg.halved(saved(img, 85, whole=False)) and not jpeg.halved(saved(img, 85, whole=True))
    assert not jpeg.halved(b"\xff\xd8\xff\xe0 not really")


@pytest.mark.parametrize("quality, whole", [(90, True), (75, True), (50, True), (85, False), (75, False)])
def test_a_flat_picture_saved_as_a_jpeg_gives_back_its_16_colors(quality, whole):
    data = saved(picture(fields(PICO, step=20)), quality, whole)
    found = autopal.find(jpeg.read(data), jpeg.halved(data))
    assert same(found.colors, PICO, by=4), found.colors


def test_a_picture_dithered_all_over_and_saved_as_a_jpeg_gives_back_its_colors():
    from pixeldeck.pixels.palette import reduced as in_bits
    smooth = picture([(x * 255 // (W_ - 1), y * 255 // (H_ - 1), int(127 + 127 * math.sin(x / 23 + y / 17)))
                      for y in range(H_) for x in range(W_)])
    dithered = in_bits(smooth, 3, False, True)           # the eight pure colors, Floyd-Steinberg
    data = saved(dithered, 85, whole=True)
    found = autopal.find(jpeg.read(data), jpeg.halved(data))
    assert same(found.colors, colors_in(dithered), by=4), found.colors
    back = autopal.recovered(jpeg.read(data), found)
    right = sum(near(back.data[i:i + 3], dithered.data[i:i + 3], 4) for i in range(0, len(back.data), 4))
    assert right >= 0.99 * W_ * H_


def test_a_large_jpeg_of_pixel_art_comes_in_as_the_art_was_drawn():
    """Each pixel four across and four down, saved as most JPEGs are: the
    palette is found from the file's own pixels, and made a quarter the
    size, every pixel is the one that was drawn."""
    pil = pytest.importorskip("PIL.Image")
    art = picture(fields(PICO, 320, 180, step=6), 320, 180)
    big = pil.frombytes("RGBA", art.size, art.data).convert("RGB").resize((1280, 720), pil.Resampling.NEAREST)
    out = io.BytesIO()
    big.save(out, "JPEG", quality=85)
    got = jpeg.recovered(out.getvalue(), (320, 180))
    assert got.size == (320, 180) and len(colors_in(got)) == 16
    right = sum(near(got.data[i:i + 3], art.data[i:i + 3], 4) for i in range(0, len(art.data), 4))
    assert right >= 0.999 * 320 * 180
    averaged = jpeg.read_fitted(out.getvalue(), (320, 180))
    assert len(colors_in(averaged)) > 100                # as it came in before: blended at every edge


def night_sky(stars=5):
    """Black, with a few white pixels scattered on it."""
    rnd = random.Random(4)
    sky = [(0, 0, 0)] * (W_ * H_)
    where = set()
    while len(where) < stars:
        where.add(W_ * rnd.randrange(3, H_ - 3) + rnd.randrange(3, W_ - 3))
    for at in where:
        sky[at] = (255, 255, 255)
    return picture(sky), sorted(where)


@pytest.mark.parametrize("quality, whole", [(90, True), (75, False), (50, True), (50, False)])
def test_a_few_stars_in_a_black_sky_saved_as_a_jpeg_all_come_back_and_nothing_else_does(quality, whole):
    sky, where = night_sky()
    data = saved(sky, quality, whole)
    img = jpeg.read(data)
    found = autopal.find(img, jpeg.halved(data))
    back = autopal.recovered(img, found)
    assert len(found.colors) == 2 and found.colors[0] == (0, 0, 0) and min(found.colors[1]) > 200
    lit = [n for n in range(W_ * H_) if back.data[4 * n:4 * n + 3] != bytes(3)]
    assert lit == where


def test_small_lamps_on_a_panel_saved_as_a_jpeg_come_back_in_their_colors():
    lamps = [(220, 30, 30), (40, 220, 60), (255, 190, 0), (60, 140, 255)]
    panel = [(150, 150, 158)] * (W_ * H_)
    where = {}
    for k in range(8):                                   # 2 x 2 each, two of each color
        x, y = 20 + 16 * k, 30 + 20 * (k % 2)
        for dy in range(2):
            for dx in range(2):
                panel[W_ * (y + dy) + x + dx] = lamps[k % 4]
                where[W_ * (y + dy) + x + dx] = lamps[k % 4]
    data = saved(picture(panel), 90, whole=True)
    img = jpeg.read(data)
    found = autopal.find(img, jpeg.halved(data))
    assert same(found.colors, [(150, 150, 158)] + lamps, by=16), found.colors
    back = autopal.recovered(img, found)
    assert all(near(back.data[4 * at:4 * at + 3], color, 16) for at, color in where.items())
    assert sum(1 for n in range(W_ * H_) if n not in where and not near(back.data[4 * n:4 * n + 3], (150, 150, 158))) == 0


def test_a_jpeg_of_a_photograph_has_no_palette_to_recover():
    from tests.golden.scenarios import landscape
    assert jpeg.recovered(saved(landscape(), 85, whole=False), (320, 180)) is None
