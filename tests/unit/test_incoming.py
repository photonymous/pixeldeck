"""What a picture brought in is looked at for, and the sizes it is offered
at (pixels/incoming.py)."""

import pytest

from pixeldeck.pixels import incoming as inc
from pixeldeck.pixels.surface import Image


def flat(w, h, colors):
    """w x h, the colors in vertical stripes a pixel wide, in turn."""
    return Image(w, h, b"".join(bytes(colors[x % len(colors)]) for _y in range(h) for x in range(w)))


RED, BLUE, CLEAR = (255, 0, 0, 255), (0, 0, 255, 255), (9, 9, 9, 0)


def test_see_through_tells_none_hard_and_soft_apart():
    assert inc.see_through(flat(4, 2, [RED, BLUE])) == inc.NONE
    assert inc.see_through(flat(4, 2, [RED, CLEAR])) == inc.HARD
    assert inc.see_through(flat(4, 2, [RED, (1, 2, 3, 128)])) == inc.SOFT


def test_clear_pixels_of_any_color_count_as_none():
    img = inc.cleared(flat(4, 2, [RED, CLEAR, (5, 5, 5, 0)]))
    assert img.pixel(1, 0) == img.pixel(2, 0) == (0, 0, 0, 0) and img.pixel(0, 0) == RED
    assert inc.few_colors(img) == 1


def test_few_colors_counts_exactly_up_to_256_and_says_none_past_it():
    assert inc.few_colors(flat(300, 2, [(i, 0, 0, 255) for i in range(256)])) == 256
    assert inc.few_colors(flat(300, 2, [(i % 256, i // 256, 0, 255) for i in range(257)])) is None


def test_block_scale_finds_the_largest_blocks_and_one_pixel_out_of_place_spoils_them():
    small = flat(6, 4, [RED, BLUE, BLUE])
    rows = []
    for y in range(4):
        row = b"".join(small.data[4 * (6 * y + x):4 * (6 * y + x) + 4] * 6 for x in range(6))
        rows += [row] * 6
    big = Image(36, 24, b"".join(rows))
    assert inc.block_scale(big) == 6
    spoiled = bytearray(big.data)
    spoiled[4 * (36 * 7 + 8):4 * (36 * 7 + 8) + 4] = bytes(BLUE if big.pixel(8, 7) == RED else RED)
    assert inc.block_scale(Image(36, 24, bytes(spoiled))) == 1
    assert inc.block_scale(small) == 1


def test_the_sizes_are_fit_then_one_nth_then_fill_with_pixel_arts_own_size_first_and_a_gif_gets_whole_fractions():
    assert [s.text() for s in inc.sizes(200, 100)] == ["200x100"]
    assert [s.text() for s in inc.sizes(4032, 3024)] == ["fit 240x180", "1/17 237x177", "fill 320x180"]
    assert [s.text() for s in inc.sizes(1920, 1080)] == ["fit 320x180"]
    assert [s.text() for s in inc.sizes(1280, 1080)] == ["fit 213x180", "fill 320x180"]     # 1/6 is fit
    assert [s.text() for s in inc.sizes(2000, 150)] == ["fit 320x24", "1/7 285x21", "fill 320x180"]
    # Pixel art is offered at its own size first, and a size the same as it is left out.
    assert [s.text() for s in inc.sizes(600, 600, 3)] == ["1/3 200x200", "fit 180x180", "1/4 150x150", "fill 320x180"]
    assert [s.text() for s in inc.sizes(640, 360, 8)] == ["1/8 80x45", "fit 320x180"]
    assert [s.text() for s in inc.sizes(640, 360, 2)] == ["1/2 320x180"]
    # A GIF is offered every whole fraction down to the first that fits, and down to its blocks.
    assert [s.text() for s in inc.gif_sizes(200, 100)] == ["200x100"]
    assert [s.text() for s in inc.gif_sizes(600, 600)] == ["1/1 600x600", "1/2 300x300", "1/3 200x200", "1/4 150x150"]
    assert [s.n for s in inc.gif_sizes(640, 360, 4)] == [1, 2, 3, 4]       # 1/2 fits, and its blocks are 4x4
    assert [s.text() for s in inc.gif_sizes(1000, 2)] == ["1/1 1000x2", "1/2 500x1"]     # 1/4 would be 0 pixels high


def blocks(img, n):
    """`img` with each pixel an n x n block."""
    rows = []
    for y in range(img.h):
        rows += [b"".join(img.data[4 * (y * img.w + x):4 * (y * img.w + x) + 4] * n for x in range(img.w))] * n
    return Image(img.w * n, img.h * n, b"".join(rows))


def test_a_gifs_frames_are_blocks_of_the_largest_size_they_all_have_and_decimation_takes_each_blocks_center():
    a, b = flat(4, 2, [RED, BLUE]), flat(4, 2, [BLUE, RED, RED])
    assert inc.frames_block_scale([blocks(a, 6), blocks(b, 6)]) == 6
    assert inc.frames_block_scale([blocks(a, 6), blocks(blocks(b, 2), 3)]) == 6
    assert inc.frames_block_scale([blocks(a, 6), blocks(flat(12, 6, [RED, BLUE, BLUE]), 2)]) == 2     # 2x2 blocks alone
    assert inc.frames_block_scale([blocks(a, 6), flat(24, 12, [RED, BLUE])]) == 1
    img = Image(7, 5, b"".join(bytes((x, y, 0, 255)) for y in range(5) for x in range(7)))
    got = inc.decimated(img, 3)                                 # a part block at the edge is left out
    assert got.size == (2, 1) and got.pixel(0, 0) == (1, 1, 0, 255) and got.pixel(1, 0) == (4, 1, 0, 255)
    got = inc.decimated(img, 2)
    assert got.size == (3, 2) and got.pixel(2, 1) == (5, 3, 0, 255)
    assert inc.decimated(img, 1) is img
    a = flat(5, 3, [RED, BLUE, CLEAR])
    assert inc.decimated(blocks(a, 4), 4).data == a.data


def test_fill_trims_evenly_and_says_which_way():
    img = flat(10, 4, [RED, BLUE])
    cut = inc.trimmed(img, 6, 4)
    assert cut.size == (6, 4) and all(cut.pixel(x, y) == img.pixel(x + 2, y) for x in range(6) for y in range(4))
    assert inc.trim_text(4032, 3024) == "top and bottom trimmed"
    assert inc.trim_text(2000, 150) == "sides trimmed"


@pytest.mark.commit                      # makes every offered size of a picture larger than the slide
def test_a_picture_of_few_colors_made_smaller_keeps_to_them():
    img = flat(700, 300, [RED, RED, BLUE])
    pic = inc.Incoming(img)
    assert pic.kind == inc.FEW and pic.count == 2 and pic.too_big
    for size in pic.sizes:
        made = pic.picture(size)
        assert (made.w, made.h) == (size.w, size.h)
        assert {made.data[i:i + 4] for i in range(0, len(made.data), 4)} <= {bytes(RED), bytes(BLUE)}
    blended = pic.picture(pic.sizes[0], blend=True)
    assert len({blended.data[i:i + 4] for i in range(0, len(blended.data), 4)}) > 2


def test_a_jpegs_colors_are_never_few_and_progress_is_reported_up_to_one():
    done = []
    pic = inc.Incoming(flat(40, 30, [RED, BLUE]), report=done.append, noisy=True)
    assert pic.kind == inc.MANY and done[-1] == 1.0 and done == sorted(done)


# -- very thin and very wide pictures ---------------------------------------------------------------
def gradient(w: int, h: int) -> Image:
    """w x h pixels of many colors, with a different color in every column."""
    return Image(w, h, b"".join(bytes((x % 256, (x // 7) % 256, (x * 3 + y) % 256, 255))
                                for y in range(h) for x in range(w)))


@pytest.mark.parametrize("w, h", [(1920, 4), (4, 1920), (5000, 1), (1, 5000), (321, 1), (1, 181), (1920, 1080)])
def test_no_size_offered_has_a_side_of_zero_pixels(w, h):
    offered = inc.sizes(w, h)
    assert offered[0].kind == "fit" and all(size.w >= 1 and size.h >= 1 for size in offered), offered


def test_a_thin_wide_picture_is_offered_fit_and_fill_but_no_size_with_a_side_of_zero_pixels():
    assert inc.sizes(1920, 4) == [inc.Size("fit", 320, 1), inc.Size("fill", 320, 180)]
    assert inc.sizes(4, 1920) == [inc.Size("fit", 1, 180), inc.Size("fill", 320, 180)]
    assert inc.sizes(1920, 1080) == [inc.Size("fit", 320, 180)]            # a picture with the slide's shape is offered one size
    assert inc.Size("whole", 228, 171, 7) in inc.sizes(1600, 1200)         # a whole fraction is offered when both of its sides are at least 1 pixel


@pytest.mark.commit
@pytest.mark.parametrize("w, h", [(1920, 4), (4, 1920)])
def test_every_size_of_a_thin_picture_is_made_quickly_and_fill_shows_its_middle(w, h):
    import time
    start = time.monotonic()
    pic = inc.Incoming(gradient(w, h), halved=False, noisy=True)
    for size in pic.sizes:
        for blend in (False, True):
            assert pic.picture(size, blend).size == (size.w, size.h)
    assert time.monotonic() - start < 3
    fill = pic.picture(pic.sizes[-1], True)
    middle = gradient(w, h).pixel(w // 2, h // 2)
    shown = fill.pixel(160, 90)
    assert all(abs(a - b) <= 24 for a, b in zip(shown, middle)), (shown, middle)     # the middle of the picture


@pytest.mark.commit
def test_fill_of_an_ordinary_picture_is_the_entire_picture_enlarged_and_trimmed_as_before():
    """Only a picture whose shape is far from the slide's shape is cut
    first. A 4:3 picture or a square picture covers the slide at a modest
    size, and Fill makes such a picture exactly as it did before."""
    for w, h in ((400, 300), (640, 100)):
        pic = inc.Incoming(gradient(w, h), halved=False, noisy=True)
        cw, ch = inc.covering(w, h)
        assert cw <= inc.FILL_MOST * 320 and ch <= inc.FILL_MOST * 180
        from pixeldeck.pixels.resample import LINEAR, resample
        whole = inc.trimmed(resample(pic.averaged, cw, ch, LINEAR), 320, 180)
        assert pic.picture(pic.sizes[-1], True).data == whole.data
