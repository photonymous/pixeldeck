"""The pixel layer: surface semantics, fonts, scaling, PNG and GIF."""

import random

import pytest

from pixeldeck.pixels import font, gif, png, scale
from pixeldeck.pixels.blur import blurred_mix
from pixeldeck.pixels.patterns import PATTERNS, Paint
from pixeldeck.pixels.resample import LINEAR, resample
from pixeldeck.pixels.surface import Image, Raster, Surface, nearest_indices
from pixeldeck.ui import frost, pointers


def test_alpha_blends_to_the_nearest_whole_value_and_never_softens_edges():
    s = Surface(4, 1, (0, 0, 0))
    s.put(0, 0, (255, 255, 255, 128))
    s.put(1, 0, (255, 0, 0, 255))
    s.put(2, 0, (255, 0, 0, 0))
    assert s.get(0, 0) == (128, 128, 128)
    assert s.get(1, 0) == (255, 0, 0)
    assert s.get(2, 0) == (0, 0, 0)


def test_drawing_clips():
    s = Surface(10, 10)
    s.clip = (2, 2, 5, 5)
    s.fill_rect(0, 0, 10, 10, (9, 9, 9))
    lit = [(x, y) for y in range(10) for x in range(10) if s.get(x, y) != (0, 0, 0)]
    assert lit == [(x, y) for y in range(2, 5) for x in range(2, 5)]


def test_a_raster_replays_exactly_as_drawing_one_pixel_at_a_time():
    pts = [(1, 1), (2, 1), (1, 1), (5, 3), (6, 3)]
    for paint in ((200, 10, 10, 255), (200, 10, 10, 90), Paint((1, 2, 3), (9, 8, 7, 100), "d8")):
        a, b = Surface(8, 5, (40, 50, 60)), Surface(8, 5, (40, 50, 60))
        a.paint_mask(pts, paint)
        Raster().add_points(pts, paint).apply(b)
        assert a.buf == b.buf


def test_a_dithered_fill_contains_only_its_two_colors():
    for pat in PATTERNS:
        s = Surface(32, 32)
        s.fill_rect(0, 0, 32, 32, Paint((1, 2, 3), (9, 8, 7), pat))
        colors = {s.get(x, y) for y in range(32) for x in range(32)}
        assert colors <= {(1, 2, 3), (9, 8, 7)}, pat


def test_scaled_text_is_made_of_whole_blocks():
    f = font.font("arcade")
    s = Surface(40, 40)
    s.text(0, 0, "I", f, (255, 255, 255), 3, 4)
    lit = sum(1 for y in range(40) for x in range(40) if s.get(x, y) == (255, 255, 255))
    assert lit == len(f.glyph("I")[1]) * 12


def test_fonts_run_smallest_first_and_keys_follow_the_order():
    infos = font.infos()
    assert [(f.line_h, f.m_width) for f in infos] == sorted((f.line_h, f.m_width) for f in infos)
    assert font.picker_key(infos[0].key) == "1"
    assert font.picker_key(infos[10].key) == "A"
    assert len(infos) == 23


@pytest.mark.parametrize("size,expected", [((1920, 1080), (6, 0, 0)), ((1366, 768), (4, 43, 24)),
                                           ((3840, 2160), (12, 0, 0)), ((320, 180), (1, 0, 0)),
                                           ((300, 100), (1, -10, -40))])
def test_whole_number_scale_and_bars(size, expected):
    assert scale.placement(*size) == expected


def test_window_positions_map_back_to_canvas_pixels():
    assert scale.to_canvas(43, 24, 1366, 768) == (0, 0)
    assert scale.to_canvas(42, 24, 1366, 768) == (-1, 0)       # in the bar
    assert scale.to_canvas(1919, 1079, 1920, 1080) == (319, 179)


def test_the_pointer_is_held_on_the_canvas():
    assert scale.onto_canvas(42, 24, 1366, 768) == (0, 0)       # in the bar: the edge
    assert scale.onto_canvas(1365, 767, 1366, 768) == (319, 179)
    assert scale.onto_canvas(1440, 10, 2880, 1800) == (160, 0)   # 9x, bars of 90 px top and bottom
    assert scale.onto_canvas(-500, 5000, 1920, 1080) == (0, 179)  # dragged past the window
    assert scale.window_xy(0, 0, 2880, 1800) == (4, 94)


def test_nearest_neighbor_takes_every_pixel_whole_from_the_source_pixel_under_its_center():
    assert nearest_indices(320, 80)[:3] == [2, 6, 10]               # one pixel in n when shrinking by n
    assert nearest_indices(16, 64)[:8] == [0, 0, 0, 0, 1, 1, 1, 1]
    from pixeldeck.pixels.resample import NEAREST, resample_at
    for sw, sh, w, h in [(7, 5, 21, 15), (9, 6, 4, 3), (10, 7, 23, 13), (5, 5, 5, 11), (6, 4, 1, 1)]:
        img = Image(sw, sh, bytes((i * 37 + 11) % 256 for i in range(4 * sw * sh)))
        out = img.resize(w, h)
        xs, ys = nearest_indices(sw, w), nearest_indices(sh, h)
        assert out.size == (w, h)
        assert all(out.pixel(i, j) == img.pixel(xs[i], ys[j]) for j in range(h) for i in range(w))
        placed, x0, y0 = resample_at(img, 0, 0, w, h, NEAREST)        # whole numbers: the same as a resize
        assert (placed, x0, y0) == (out, 0, 0)


def test_png_round_trip():
    img = Image(3, 2, bytes([255, 0, 0, 255, 0, 255, 0, 128, 0, 0, 255, 0,
                             1, 2, 3, 255, 4, 5, 6, 255, 7, 8, 9, 255]))
    assert png.read(png.write_rgba(img)) == img
    rgb = bytes(range(18))
    back = png.read(png.write_rgb(3, 2, rgb))
    assert back.data[0::4] + back.data[1::4] == rgb[0::3] + rgb[1::3]
    assert png.size(png.write_rgb(3, 2, rgb)) == (3, 2)


# -- PNGs from other programs: every color type, bit depth, filter, palette,
# tRNS and Adam7, written here with zlib and checked pixel by pixel against
# what the PNG standard says they are.
ADAM7 = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
PNG_W, PNG_H = 9, 5                      # odd, so Adam7's passes and the packed bits come out ragged


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def _png_rows(rows, depth, bpp):
    """Packed scanlines, each filtered by the next of the five filter types."""
    out, prev = b"", None
    for n, samples in enumerate(rows):
        if depth >= 8:
            raw = b"".join(v.to_bytes(depth // 8, "big") for v in samples)
        else:
            bits = "".join(format(v, f"0{depth}b") for v in samples)
            bits += "0" * (-len(bits) % 8)
            raw = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))
        prev = prev if prev is not None else bytes(len(raw))
        ftype = n % 5
        line = bytearray()
        for i, x in enumerate(raw):
            a = raw[i - bpp] if i >= bpp else 0
            b, c = prev[i], prev[i - bpp] if i >= bpp else 0
            pred = (0, a, b, (a + b) >> 1, _paeth(a, b, c))[ftype]
            line.append((x - pred) & 255)
        out += bytes([ftype]) + bytes(line)
        prev = raw
    return out


def _png(ctype, depth, pixels, interlace, plte=b"", trns=None):
    import struct
    import zlib

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    bpp = max(1, CHANNELS[ctype] * depth // 8)
    passes = ADAM7 if interlace else ((0, 0, 1, 1),)
    raw = b""
    for x0, y0, dx, dy in passes:
        rows = [[v for x in range(x0, PNG_W, dx) for v in pixels[y * PNG_W + x]] for y in range(y0, PNG_H, dy)]
        if rows and rows[0]:
            raw += _png_rows(rows, depth, bpp)
    head = struct.pack(">IIBBBBB", PNG_W, PNG_H, depth, ctype, 0, 0, interlace)
    return (png.SIGNATURE + chunk(b"IHDR", head) + (chunk(b"PLTE", plte) if plte else b"")
            + (chunk(b"tRNS", trns) if trns is not None else b"") + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


@pytest.mark.parametrize("interlace", [0, 1])
@pytest.mark.parametrize("ctype,depth", [(0, 1), (0, 2), (0, 4), (0, 8), (0, 16), (2, 8), (2, 16),
                                         (3, 1), (3, 2), (3, 4), (3, 8), (4, 8), (4, 16), (6, 8), (6, 16)])
def test_png_from_other_programs_reads_as_the_standard_says(ctype, depth, interlace):
    rng = random.Random(ctype * 100 + depth)
    top = (1 << depth) - 1
    # Random rows, then a gradient (x - y) for the last two: the last row is
    # filtered by Paeth, and a gradient gives it ties to break.
    pixels = [tuple((x - y) * (c + 3) % (top + 1) if y >= PNG_H - 2 else rng.choice((0, top, rng.randint(0, top)))
                    for c in range(CHANNELS[ctype])) for y in range(PNG_H) for x in range(PNG_W)]
    to8 = (lambda v: v >> 8) if depth == 16 else (lambda v: v * 255 // top)
    plte = trns = None
    if ctype == 3:
        plte = bytes((n * 37 + k * 91) % 256 for n in range(top + 1) for k in range(3))
        trns = bytes([0, 128])
        expected = [plte[3 * i:3 * i + 3] + bytes([trns[i] if i < len(trns) else 255]) for (i,) in pixels]
    elif ctype == 0:
        key = pixels[3][0]
        trns = key.to_bytes(2, "big")
        expected = [bytes([to8(g)] * 3 + [0 if g == key else 255]) for (g,) in pixels]
    elif ctype == 2:
        key = pixels[3]
        trns = b"".join(v.to_bytes(2, "big") for v in key) if depth == 16 else None
        expected = [bytes([to8(v) for v in p] + [0 if trns and p == key else 255]) for p in pixels]
    elif ctype == 4:
        expected = [bytes([to8(g)] * 3 + [to8(a)]) for g, a in pixels]
    else:
        expected = [bytes(to8(v) for v in p) for p in pixels]
    img = png.read(_png(ctype, depth, pixels, interlace, plte or b"", trns))
    assert (img.w, img.h) == (PNG_W, PNG_H)
    assert [img.data[4 * n:4 * n + 4] for n in range(PNG_W * PNG_H)] == expected


def test_png_whole_number_scale():
    big = png.scale_rgb(2, 1, bytes([1, 2, 3, 4, 5, 6]), 3)
    assert big == bytes([1, 2, 3] * 3 + [4, 5, 6] * 3) * 3


@pytest.mark.parametrize("data", [b"", b"\x89PNG\r\n\x1a\n", b"GIF89a", b"not a picture",
                                  b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR\0\0\0\x05\0\0\0\x05\x08\x02\0\0\0xxxx"])
def test_damaged_pictures_raise_image_error(data):
    with pytest.raises(png.ImageError):
        (gif.read if data.startswith(b"GIF") else png.read)(data)


@pytest.mark.commit
def test_a_filled_polygon_never_spills_outside_its_drawn_edge():
    """Bug: pixel centers just inside the true edge were filled although the
    drawn edge passed a row further in, leaving stray pixels outside it."""
    import math
    from pixeldeck.pixels import shapes
    rng = random.Random(2)
    for _ in range(40):
        k = rng.randint(5, 12)
        pts = [(round(100 + rng.uniform(20, 90) * math.cos(2 * math.pi * j / k)),
                round(100 + rng.uniform(20, 90) * math.sin(2 * math.pi * j / k))) for j in range(k)]
        edge = set(shapes.polyline_points(pts, True))
        mask = shapes.polygon_mask(pts)
        assert edge <= mask
        # Flood from the filled pixels without crossing the drawn edge: the
        # corner of the box is reached only if one of them is outside it.
        # (From the inside, not the corner: a quarter of the pixels to walk.)
        reach = mask - edge
        todo = list(reach)
        while todo:
            x, y = todo.pop()
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= q[0] < 200 and 0 <= q[1] < 200 and q not in reach and q not in edge:
                    reach.add(q)
                    todo.append(q)
        assert (0, 0) not in reach


def test_the_pencil_pointer_looks_the_same_wherever_it_is():
    """It must not change as the mouse moves."""
    for size in (1, 2, 3, 5, 7, 9):
        for zoom in (1, 3):
            looks = set()
            for x, y in ((20, 20), (21, 20), (21, 21), (30, 37)):
                s = Surface(60, 60, (9, 9, 9))
                pointers.tip_ring(s, x, y, size, zoom)
                looks.add(frozenset(((i - x, j - y), s.get(i, j)) for j in range(60) for i in range(60)
                                    if s.get(i, j) != (9, 9, 9)))
            assert len(looks) == 1, (size, zoom)
def test_the_pencil_pointer_has_an_outline_without_corners():
    """The 3x3 tip from the request: a one-pixel ring, corners left out, the
    color under it, lightened or darkened, whatever the pencil's color. The
    2x2 tip has no middle pixel: the pixel pointed at is its lower-right one."""
    for color, under in (((127, 127, 127), (9, 9, 9)), ((128, 128, 128), (9, 9, 9)),
                         ((0, 0, 255), (200, 100, 140)), ((255, 255, 0), (200, 100, 140))):
        art = {"#": pointers.contrasting(under), "0": color, " ": under}
        for size, rows in ((3, [" ### ", "#000#", "#000#", "#000#", " ### "]),
                           (2, [" ## ", "#00#", "#00#", " ## "])):
            s = Surface(20, 20, under)
            pointers.tip_ring(s, 10, 10, size, 1, color)
            for j, row in enumerate(rows):
                for i, ch in enumerate(row):
                    assert s.get(8 + i, 8 + j) == art[ch], (color, size, i, j)




@pytest.mark.parametrize("data", [b"", b"\x89PNG\r\n\x1a\n", b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR\0\0", b"GIF89a", b"GIF89a\x01"])
def test_the_size_of_a_cut_off_picture_is_an_image_error_not_a_crash(data):
    for size in (png.size, gif.size):
        with pytest.raises(png.ImageError):
            size(data)


def test_a_drawing_on_its_own_is_exactly_as_see_through_as_what_was_drawn():
    half_red, solid = (200, 10, 20, 128), (1, 2, 3)
    r = Raster().add_points([(5, 5)], half_red).add_points([(6, 5), (7, 5)], solid)
    r.add_points([(7, 5)], half_red)                           # over a solid pixel
    r.add_points([(8, 5)], (0, 0, 255, 100)).add_points([(8, 5)], (255, 0, 0, 100))    # two see-through ones
    img = r.to_image((4, 4, 6, 3))
    assert img.pixel(1, 1) == half_red                         # the color and alpha that went in
    assert img.pixel(2, 1) == solid + (255,) and img.pixel(0, 0) == (0, 0, 0, 0)
    on_solid = Surface(10, 10, solid)
    on_solid.put(7, 5, half_red)
    assert img.pixel(3, 1) == on_solid.get(7, 5) + (255,)      # blended as a surface blends
    r2, g2, b2, a2 = img.pixel(4, 1)
    assert a2 == 100 + (100 * 155 + 127) // 255 and r2 > b2 > 0 and g2 == 0
    assert r.to_image((6, 5, 1, 1)).pixel(0, 0) == solid + (255,)     # clipped to the box asked for
    # and shown on any background it looks as the drawing itself does
    for back in ((0, 0, 0), (255, 255, 255), (40, 90, 200)):
        direct, via = Surface(12, 12, back), Surface(12, 12, back)
        r.apply(direct)
        via.blit(r.to_image((0, 0, 12, 12)), 0, 0)
        assert all(abs(p - q) <= 1 for p, q in zip(direct.to_bytes(), via.to_bytes()))


# -- Resampling: nearest and linear -------------------------------------------------------------
def test_linear_made_smaller_averages_the_pixels_each_new_pixel_covers():
    checker = Image(2, 2, bytes([0, 0, 0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 0, 0, 0, 255]))
    assert resample(checker, 1, 1, LINEAR).data == bytes([128, 128, 128, 255])
    half_clear = Image(2, 1, bytes([255, 0, 0, 255, 0, 0, 0, 0]))     # a clear pixel gives no color
    assert resample(half_clear, 1, 1, LINEAR).data == bytes([255, 0, 0, 128])


def test_linear_made_bigger_interpolates_between_pixel_centers():
    ramp = Image(2, 1, bytes([0, 0, 0, 255, 255, 255, 255, 255]))
    got = resample(ramp, 4, 1, LINEAR).data
    assert [got[i] for i in range(0, 16, 4)] == [0, 64, 191, 255]
    assert all(got[i] == 255 for i in range(3, 16, 4))


def test_nearest_is_the_plain_resize_and_linear_taps_always_add_up_to_one():
    from pixeldeck.pixels.resample import NEAREST, taps
    img = Image(3, 2, bytes(range(24)))
    assert resample(img, 7, 5, NEAREST) == img.resize(7, 5)
    assert resample(img, 3, 2, LINEAR) is img
    for src, dst in ((7, 3), (3, 7), (5, 5), (13, 4), (1, 9), (9, 1)):
        for tap in taps(src, dst, LINEAR):
            assert abs(sum(w for _k, w in tap) - 1) < 1e-9 and all(0 <= k < src for k, _w in tap)


def blurred_mix_by_hand(s, box, color):
    """`blurred_mix` the slow way: each channel of each pixel, the screen's
    edge pixels repeated."""
    x, y, w, h = box
    taps = [(i, j, (2 - abs(i)) * (2 - abs(j))) for j in (-1, 0, 1) for i in (-1, 0, 1)]
    rows = []
    for py in range(y, y + h):
        row = bytearray()
        for px in range(x, x + w):
            near = [(s.get(min(max(px + i, 0), s.w - 1), min(max(py + j, 0), s.h - 1)), k) for i, j, k in taps]
            row += bytes((48 * color[ch] + sum(p[ch] * k for p, k in near) + 32) >> 6 for ch in range(3))
        rows.append(bytes(row))
    return rows


def test_the_blurred_background_matches_the_kernel_at_every_edge_and_never_overflows():
    """The background of a panel (pixels/blur.py): the kernel
    [1 2 1; 2 4 2; 1 2 1] / 16, then 1/4 of the result mixed into 3/4 of
    the panel color."""
    s = Surface()
    rng = random.Random(7)
    s.put_row(0, bytes(rng.randrange(256) for _ in range(3 * s.w * s.h)))
    for box in [(0, 0, 320, 89), (0, 60, 12, 30), (300, 100, 20, 20), (40, 170, 50, 10), (5, 5, 1, 1)]:
        out = blurred_mix(s, box, (14, 14, 20))
        assert [out.row(n) for n in range(box[3])] == blurred_mix_by_hand(s, box, (14, 14, 20)), box
    flat = Surface(color=(200, 40, 0))
    assert blurred_mix(flat, (0, 0, 320, 180), (0, 100, 255)).to_bytes() == bytes((50, 85, 191)) * (320 * 180)
    white = Surface(color=(255, 255, 255))
    assert blurred_mix(white, (0, 170, 320, 10), (255, 255, 255)).to_bytes() == b"\xff" * (3 * 320 * 10)
    # A panel's background (ui/frost.py): only the part of the box inside
    # the clip and the screen changes, and it is the blur of that part.
    c = Surface()
    c.put_row(0, s.to_bytes())
    c.clip = (10, 20, 300, 170)
    frost.frost(c, (-30, 150, 100, 60), (14, 14, 20))
    inside = blurred_mix(s, (10, 150, 60, 20), (14, 14, 20))
    for y in range(180):
        for x in range(320):
            want = inside.get(x - 10, y - 150) if 10 <= x < 70 and 150 <= y < 170 else s.get(x, y)
            assert c.get(x, y) == want, (x, y)
