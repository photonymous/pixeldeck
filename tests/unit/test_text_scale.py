"""A text's scale, whole or not, and its pixels, Soft or Hard
(doc/objects/text.py; specification, section 7)."""

import math
import random
from dataclasses import replace

from pixeldeck.doc import pdeck
from pixeldeck.doc.objects import Text
from pixeldeck.doc.objects.text import scale_label, step, tidy
from pixeldeck.doc.style import Style
from pixeldeck.editor import marks
from pixeldeck.pixels.rotate import cos_sin, rotate_mask
from pixeldeck.pixels.rotsprite import Enlarged8
from pixeldeck.pixels.surface import Surface

from devtools.driver import Driver

INK = (200, 40, 40, 255)


def text(**kw) -> Text:
    return Text(10, 20, kw.pop("text", "Hi mom\nok"), kw.pop("font", "console8"), style=Style(ink=INK), id=1, **kw)


def lit_font_pixels(t: Text):
    """The lit font pixels, from the top-left of the box round them."""
    ix, iy, _iw, _ih = t.own_ink()
    return {(px - ix, py - iy) for px, py in t.bitmap_font().pixels(t.text, t.align)}


def test_a_scale_is_kept_whole_as_a_whole_number_and_within_1_16th_and_16():
    assert tidy(2.0) == 2 and isinstance(tidy(2.0), int)
    assert tidy(0.001) == 1 / 16 and tidy(99) == 16
    assert [scale_label(v) for v in (3, 0.5, 1 / 3, 1.375)] == ["3", "1/2", "1/3", "1.38"]
    assert [step(v) for v in (2.4, 1.2, 0.8, 0.45, 0.3, 0.01)] == [2, 1, 1, 0.5, 1 / 3, 1 / 16]


def test_hard_at_whole_scales_is_each_font_pixel_a_block_as_ever():
    t = text(sx=3, sy=2)
    blocks = {(t.x + px * 3 + i, t.y + py * 2 + j) for px, py in t.bitmap_font().pixels(t.text)
              for i in range(3) for j in range(2)}
    assert set(t.plain_points()) == blocks
    from pixeldeck.doc.objects.text import _hard_points
    assert set(_hard_points(Text(**{**t.__dict__, "x": 0, "y": 0}), t.x, t.y)) == blocks                  # the general way gives the same


def test_hard_made_smaller_keeps_every_stroke_ink_preserving():
    t = text(sx=0.5, sy=0.5)
    x0, y0, w, h = t.ink_place()
    _ix, _iy, iw, ih = t.own_ink()
    assert (w, h) == (math.floor(iw / 2 + 0.5), math.floor(ih / 2 + 0.5))
    font_px = lit_font_pixels(t)
    lit = set(t.plain_points())
    # a pixel is lit exactly when a lit font pixel's center falls in it
    want = {(x0 + min(w - 1, int((px + 0.5) * w / iw)), y0 + min(h - 1, int((py + 0.5) * h / ih)))
            for px, py in font_px}
    assert lit == want
    nearest = {(x0 + i, y0 + j) for i in range(w) for j in range(h)
               if (min(iw - 1, int((i + 0.5) * iw / w)), min(ih - 1, int((j + 0.5) * ih / h))) in font_px}
    assert lit > nearest                                            # more than nearest would keep
    assert len(lit) and t.box() == (x0, y0, w, h)


def test_hard_wide_and_short_at_once_each_way_its_own_rule():
    t = text(sx=2, sy=1 / 3)
    x0, y0, w, h = t.ink_place()
    _ix, _iy, iw, ih = t.own_ink()
    assert w == 2 * iw and h == math.floor(ih / 3 + 0.5)
    assert all(t.y <= y < t.y + 10 for _x, y in t.plain_points())


def test_hard_at_a_scale_in_between_is_nearest_and_one_color():
    t = text(sx=1.5, sy=1.5)
    x0, y0, w, h = t.ink_place()
    _ix, _iy, iw, ih = t.own_ink()
    font_px = lit_font_pixels(t)
    want = {(x0 + i, y0 + j) for i in range(w) for j in range(h)
            if (min(iw - 1, int((i + 0.5) * iw / w)), min(ih - 1, int((j + 0.5) * ih / h))) in font_px}
    assert set(t.points()) == want
    c = Surface(320, 180)
    t.raster().apply(c)
    assert {c.get(x, y)[:3] for x, y in want} == {INK[:3]}


def scale2x(grid):
    """Scale2x of a grid of 0 and 1, the pixels outside it clear: the whole
    picture, worked out the plain way."""
    h, w = len(grid), len(grid[0])

    def at(x, y):
        return grid[y][x] if 0 <= x < w and 0 <= y < h else 0
    out = [[0] * (2 * w) for _ in range(2 * h)]
    for y in range(h):
        for x in range(w):
            p, a, b, c, d = at(x, y), at(x, y - 1), at(x + 1, y), at(x - 1, y), at(x, y + 1)
            out[2 * y][2 * x] = a if (c == a and c != d and a != b) else p
            out[2 * y][2 * x + 1] = b if (a == b and a != c and b != d) else p
            out[2 * y + 1][2 * x] = c if (d == c and d != b and c != a) else p
            out[2 * y + 1][2 * x + 1] = d if (b == d and b != a and d != c) else p
    return out


def test_scale2x_three_times_is_worked_out_pixel_by_pixel_as_the_whole_picture_would_be():
    rng = random.Random(7)
    pts = {(x, y) for x in range(9) for y in range(7) if rng.random() < 0.45}
    grid = [[1 if (x - 2, y - 2) in pts else 0 for x in range(13)] for y in range(11)]   # 2 clear pixels around
    for _ in range(3):
        grid = scale2x(grid)
    big = Enlarged8(pts)
    assert all(big.lit(x - 16, y - 16) == bool(grid[y][x]) for y in range(len(grid)) for x in range(len(grid[0])))


def test_hard_rotated_is_rotsprite_in_a_single_step_at_any_scale():
    for kw in ({"angle": 37}, {"angle": 10, "flip": True}, {"angle": 60, "sx": 1.5, "sy": 2}, {"angle": 45, "sx": 0.5, "sy": 0.5}):
        t = text(text="mom\nok", **kw)      # two lines, with curves, arches and diagonals
        x0, y0, w, h = t.ink_place()
        ix, iy, iw, ih = t.own_ink()
        cx, cy = x0 + w / 2, y0 + h / 2
        big = Enlarged8(t.bitmap_font().pixels(t.text, t.align))
        c, s = cos_sin(t.angle)
        r = math.hypot(w, h) / 2 + 1        # every rotation of the box stays within this distance of its center
        want = set()
        for j in range(math.floor(cy - r), math.ceil(cy + r)):
            for i in range(math.floor(cx - r), math.ceil(cx + r)):
                dx, dy = i + 0.5 - cx, j + 0.5 - cy
                ux, uy = dx * c + dy * s, -dx * s + dy * c
                ux, uy = cx + (-ux if t.flip else ux), cy + uy
                if x0 <= ux < x0 + w and y0 <= uy < y0 + h:
                    if big.lit(math.floor((ix + (ux - x0) * iw / w) * 8), math.floor((iy + (uy - y0) * ih / h) * 8)):
                        want.add((i, j))
        assert set(t.points()) == want, kw


def test_hard_rotated_by_quarters_moves_its_upright_pixels_exactly():
    for kw in ({"angle": 90}, {"angle": 180, "sx": 1.5, "sy": 1.5}, {"flip": True, "sx": 2, "sy": 3}):
        t = text(**kw)
        upright = replace(t, angle=0, flip=False)
        assert set(t.points()) == rotate_mask(upright.plain_points(), t.angle, *t.middle(), t.flip), kw


def test_rotsprite_leaves_fewer_lone_pixels_than_sampling_the_font_itself():
    def lone(pts):
        return sum(not any((x + a, y + b) in pts for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))) for x, y in pts)
    before = after = 0
    for font in ("console16", "fixed6x13"):
        for angle in (10, 37, 60):
            t = text(text="SOME texts", font=font, angle=angle)
            before += lone(rotate_mask(replace(t, angle=0).points(), angle, *t.middle()))
            after += lone(set(t.points()))
    assert 2 * after <= before


def test_smooth_at_its_own_size_is_the_hard_text():
    hard, smooth = text(), text(smooth=True)
    img, x, y = smooth.smooth_pixels()
    lit = {(x + i % img.w, y + i // img.w) for i in range(img.w * img.h) if img.data[4 * i + 3]}
    assert lit == set(hard.points())
    assert {bytes(img.data[4 * i:4 * i + 4]) for i in range(img.w * img.h) if img.data[4 * i + 3]} == {bytes(INK)}


def test_smooth_blends_made_smaller_bigger_and_rotated():
    for kw in ({"sx": 0.5, "sy": 0.5}, {"sx": 2, "sy": 2}, {"sx": 1.4, "sy": 1}, {"angle": 30}):
        img, _x, _y = text(smooth=True, **kw).smooth_pixels()
        alphas = set(img.data[3::4])
        assert any(0 < a < 255 for a in alphas), kw                # semi-transparent pixels: blended
        colors = {tuple(img.data[i:i + 3]) for i in range(0, len(img.data), 4) if img.data[i + 3] == 255}
        assert colors <= {INK[:3]}, kw                             # and blended with nothing but clear


def test_rotated_text_rotates_about_the_middle_of_its_lit_pixels_at_any_scale():
    for kw in ({"sx": 0.5, "sy": 0.5}, {"sx": 1.5, "sy": 2}, {"sx": 2, "sy": 2, "smooth": True}):
        t = text(**kw)
        rotated = Text(**{**t.__dict__, "angle": 90})
        mx, my = t.middle()
        bx, by, bw, bh = rotated.box()
        assert abs(bx + bw / 2 - mx) <= 1 and abs(by + bh / 2 - my) <= 1, kw
        assert abs(bw - t.box()[3]) <= 1 and abs(bh - t.box()[2]) <= 1, kw


def test_resized_a_hard_text_keeps_to_steps_a_smooth_one_to_any_scale():
    t = text(sx=2, sy=2, font="console16")                         # 26 rows of ink: 3/4 of it is 1.5 exactly
    x, y, w, h = t.box()
    half = (x, y, w // 2, h * 3 // 4)
    stepped = t.resized_in_steps(half, "se")
    assert (stepped.sx, stepped.sy) == (1, 2) and stepped.box()[:2] == (x, y)
    small = t.resized_in_steps((x, y, w // 4, h // 4), "se")
    assert (small.sx, small.sy) == (0.5, 0.5)
    free = t.resized(half)                                          # Ctrl: any scale
    assert (free.sx, free.sy) == (1, 1.5)                          # 3/4 as tall: 1.5, not a step
    smooth = text(sx=2, sy=2, smooth=True, font="console16")
    assert smooth.resized_in_steps(half, "se") == smooth.resized(half)
    assert smooth.resized(half).box()[2:] == (w // 2, h * 3 // 4)


def test_a_scale_that_is_not_whole_and_smooth_are_kept_in_the_file_and_nothing_more_for_others():
    a = text(sx=0.5, sy=1.37, smooth=True)
    b = Text(0, 0, "x", "lcd", 2, 3, id=2)
    obj_a, obj_b = pdeck._object(a), pdeck._object(b)
    assert obj_a["sx"] == 0.5 and obj_a["sy"] == 1.37 and obj_a["smooth"] is True
    assert obj_b["sx"] == 2 and isinstance(obj_b["sx"], int) and "smooth" not in obj_b
    back = pdeck._read_object(obj_a, lambda name: None)
    assert back == a and isinstance(pdeck._read_object(obj_b, lambda name: None).sx, int)


def test_the_cursor_takes_its_cells_from_the_scale_whatever_it_is():
    for kw in ({}, {"sx": 0.5, "sy": 0.5}, {"sx": 1.5, "sy": 1 / 3}):
        t = text(text="Hi mom", **kw)
        xs = [marks.caret_place(t, i)[0] for i in range(len(t.text) + 1)]
        assert xs == sorted(xs) and xs[0] == t.x, kw
        for i in range(len(t.text)):
            if xs[i + 1] > xs[i]:
                assert marks.caret_at(t, xs[i], t.y) == i, kw     # a click on a cell's left edge: that character
        c = Surface(320, 180)
        marks.caret_end(c, t)                                      # a block at least a pixel each way
        assert any(c.get(x, y)[:3] == INK[:3] for x in range(320) for y in range(180)), kw


def test_the_text_style_box_sets_soft_or_hard_as_one_step_and_the_next_text_follows():
    d = Driver().open_sample(3)
    d.click(*d.pixel_of("wide"))
    before = d.obj("wide")
    d.key("Alt+o", "s", "p", "Left")
    assert d.session.slide.find(before.id).smooth                  # shown at once
    d.key("Enter")
    assert d.obj("wide").smooth and d.session.smooth
    d.key("Ctrl+z")
    assert d.obj("wide") == before


def test_ctrl_shift_arrows_take_a_text_below_1_and_back():
    d = Driver().open_sample(3)
    d.click(*d.pixel_of("wide"))                                    # WIDE, 4x1
    d.key("Ctrl+Shift+Down")
    assert d.obj("wide").sy == 0.5 and d.app.editor.readout().endswith("4x1/2")
    d.key("Ctrl+Shift+Up")
    assert d.obj("wide").sy == 1


def test_a_hard_text_dragged_smaller_snaps_to_a_half():
    d = Driver().open_sample(3)
    d.click(*d.pixel_of("wide"))                                    # WIDE, 4x1
    x, y, w, h = d.obj("wide").box()
    d.drag((x + w - 1, y + h - 1), (x + w - 1, y + h // 2 - 1))
    t = d.obj("wide")
    assert (t.sx, t.sy) == (4, 0.5) and t.box()[:2] == (x, y)
