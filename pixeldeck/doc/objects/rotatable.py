"""Kinds that keep their pixels as they are and record how they are rotated:
text, bitmaps and GIFs. `angle` is in clockwise degrees; `flip` mirrors left
to right, before the rotation. Each rotates about its own middle.

A picture's walls and where its pixels are, are two things. `x`, `y`, `w`,
`h` are its box before rotating, which it rotates about the middle of, and
for a picture never grown that is all there is. A canvas that grows or
shrinks (a stroke past the edge, a wall dragged) must not move a pixel, at
any stretch, mirror or angle, and the middle of the walls moves with them:
so the grown picture keeps where its pixels are as a `Pin`, the exact box
and the point it rotates about, which the walls no longer decide. The whole
numbers stay what everything else works with, as near as they come.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, replace
from fractions import Fraction
from functools import lru_cache
from typing import List, Optional, Tuple

from ...pixels.distort import IDENTITY, box_of, convex, corner_points, distorted, from_square
from ...pixels.outline import outlined
from ...pixels.rotate import cos_sin, mirrored, placed_box, quarter_box, quarter_rotated, rotate_point, rotated_box
from ...pixels.resample import LINEAR, MODES, NEAREST
from ...pixels.surface import H, W, Image, Raster
from ...pixels.transform import transformed, transformed_about
from .mirroring import shifted


def half_up(v: float) -> int:
    """`v` to the nearest whole number, a half always up: unlike `round`,
    which takes a half to the even number, it moves by exactly n when `v`
    does, so a place worked out from it never wobbles as the picture moves."""
    return math.floor(v + 0.5)


@dataclass(frozen=True)
class Pin:
    """Where a picture's pixels are, apart from its walls (see above), from
    its (x, y): the box before rotating (`ox`, `oy`, `w`, `h`, any of them
    fractional) and the point it is mirrored and rotated about (`px`, `py`).
    `key` is (w, h, angle, flip, its own size) of the picture it was made
    for: changed in any of them some other way (resized, rotated), the
    picture is placed by its whole numbers again, as one never grown."""
    ox: float
    oy: float
    w: float
    h: float
    px: float
    py: float
    key: tuple = ()

    def numbers(self) -> Tuple[float, ...]:
        return (self.ox, self.oy, self.w, self.h, self.px, self.py)


_QUARTERS = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}


def exact(v) -> Fraction:
    """A number as a fraction, exactly what it is (a float too)."""
    return v if isinstance(v, Fraction) else Fraction(v)


def rotate_point_exact(x, y, angle: int, cx, cy, flip: bool = False):
    """`rotate_point`, exactly: in fractions, a quarter rotation by whole
    numbers; any other angle as near as its cosine and sine are."""
    x, y, cx, cy = exact(x), exact(y), exact(cx), exact(cy)
    dx, dy = x - cx, y - cy
    if flip:
        dx = -dx
    q = _QUARTERS.get(angle % 360)
    if q is not None:
        c, s = q
        return cx + dx * c - dy * s, cy + dx * s + dy * c
    rx, ry = rotate_point(float(x), float(y), angle, float(cx), float(cy), flip)
    return Fraction(rx), Fraction(ry)


def placed_geometry(ox: float, oy: float, w: float, h: float, px: float, py: float,
                    angle: int, flip: bool, own: Tuple[int, int]):
    """A picture's place given exactly (the box before rotating and the
    point it rotates about, in slide pixels): (x, y, w, h, pin), the whole
    numbers as near as they come, the box rotated about its own middle
    where the exact one is, and the pin that says the rest (None when the
    whole numbers say it all, or when nothing shown depends on it: upright,
    unmirrored and pixel for pixel, where it rotates about makes no
    difference)."""
    ox, oy, w, h, px, py = (exact(v) for v in (ox, oy, w, h, px, py))
    iw, ih = max(1, half_up(w)), max(1, half_up(h))
    mx, my = rotate_point_exact(ox + w / 2, oy + h / 2, angle, px, py, flip)
    ix, iy = half_up(mx - iw / 2), half_up(my - ih / 2)
    whole = (ox, oy, w, h, px, py) == (ix, iy, iw, ih, ix + Fraction(iw, 2), iy + Fraction(ih, 2))
    plain = angle % 360 == 0 and not flip and (ox, oy, w, h) == (ix, iy, iw, ih) and (w, h) == own
    if whole or plain:
        return ix, iy, iw, ih, None
    return ix, iy, iw, ih, Pin(ox - ix, oy - iy, w, h, px - ix, py - iy, (iw, ih, angle % 360, flip) + tuple(own))


def upright_at(pic) -> Tuple[int, int]:
    """Where the top-left of a picture's own pixels is while it is shown
    pixel for pixel and upright, to be drawn in: about the point it rotates
    about, which stays where it is. It depends on where its pixels are and
    never on its walls, so a canvas grown, a step undone or a picture
    entered again shows every pixel where it was."""
    ox, oy, w, h, px, py = (exact(v) for v in pic.geometry())
    sw, sh = pic.source_size()
    return half_up(px - (px - ox) * sw / w), half_up(py - (py - oy) * sh / h)


def regrown(pic, at: Tuple[int, int], size: Tuple[int, int]):
    """`pic`, as it is kept, with its own pixels on a new canvas: of `size`,
    its top-left at `at` while shown upright (`upright_at`). (x, y, w, h,
    pin) that leave every pixel it had where it is on the slide, stretched,
    mirrored and rotated as before, wherever the walls go."""
    ox, oy, w, h, px, py = (exact(v) for v in pic.geometry())
    sw, sh = pic.source_size()
    kx, ky = w / sw, h / sh
    ux, uy = upright_at(pic)
    nw, nh = size
    return placed_geometry(ox + (at[0] - ux) * kx, oy + (at[1] - uy) * ky, nw * kx, nh * ky,
                           px, py, pic.angle, pic.flip, size)


def slide_cut(pic) -> Optional[Tuple[int, int, int, int]]:
    """Object > Image > Crop to slide: the part of a picture's own pixels
    that lies on the slide, as (left, top, right, bottom) in its own
    pixels. A pixel that lies partly on the slide is kept, so the slide
    shows exactly what it showed before. None when nothing of the picture
    lies outside the slide, when nothing of it lies on the slide, and for
    a picture that is rotated, mirrored or distorted."""
    if pic.is_rotated or pic.quad is not None:
        return None
    ox, oy, w, h, _px, _py = (exact(v) for v in pic.geometry())
    sw, sh = pic.source_size()
    kx, ky = w / sw, h / sh
    left, right = max(0, math.floor(-ox / kx)), min(sw, math.ceil((W - ox) / kx))
    top, bottom = max(0, math.floor(-oy / ky)), min(sh, math.ceil((H - oy) / ky))
    if left >= right or top >= bottom or (left, top, right, bottom) == (0, 0, sw, sh):
        return None
    return left, top, right, bottom


def cut_place(pic, cut: Tuple[int, int, int, int]):
    """(x, y, w, h, pin) of the upright, unmirrored picture `pic` with its
    own pixels cut to `cut` (`slide_cut`), every pixel left where it is on
    the slide. The pin is None when whole numbers place it exactly."""
    ox, oy, w, h, _px, _py = (exact(v) for v in pic.geometry())
    sw, sh = pic.source_size()
    kx, ky = w / sw, h / sh
    left, top, right, bottom = cut
    nx, ny, nw, nh = ox + left * kx, oy + top * ky, (right - left) * kx, (bottom - top) * ky
    return placed_geometry(nx, ny, nw, nh, nx + nw / 2, ny + nh / 2, 0, False, (right - left, bottom - top))


# A distorted picture's corners (`PlacedImage.quad`): eight numbers, the
# top-left, top-right, bottom-right and bottom-left corner in turn, each as
# a fraction of the picture's box before rotating, across and down. A
# picture that is not distorted has its corners at (0, 0), (1, 0), (1, 1)
# and (0, 1), and keeps no `quad`.
Quad = Tuple[float, ...]
# Each corner's own pixel lies half a pixel inside the box from the corner.
_INWARD = ((0.5, 0.5), (-0.5, 0.5), (-0.5, -0.5), (0.5, -0.5))


def regrown_quad(pic, at: Tuple[int, int], size: Tuple[int, int]) -> Optional[Quad]:
    """The corners of the distorted picture `pic` once its own pixels are
    on a new canvas (`regrown`, with the same `at` and `size`): the corners
    of the new canvas, placed so that every pixel the picture had stays
    where it is on the slide. None for a picture that is not distorted."""
    if pic.quad is None:
        return None
    sw, sh = pic.source_size()
    ux, uy = upright_at(pic)
    if tuple(at) == (ux, uy) and tuple(size) == (sw, sh):
        return pic.quad                              # the same canvas
    s0, t0 = (at[0] - ux) / sw, (at[1] - uy) / sh
    s1, t1 = s0 + size[0] / sw, t0 + size[1] / sh
    place = from_square(corner_points(pic.quad))
    pts = [place(s, t) for s, t in ((s0, t0), (s1, t0), (s1, t1), (s0, t1))] if place else [None]
    if any(p is None for p in pts):
        return pic.quad                              # past where the distortion reaches: the corners stay
    quad = tuple(v for u, w in pts for v in ((u - s0) / (s1 - s0), (w - t0) / (t1 - t0)))
    return quad if convex(corner_points(quad), 1e-9, either=False) else pic.quad


def _fitted(size: float, asked: int, low: float, high: float) -> int:
    """The width (or height) of a distorted picture's own box, near `size`,
    that makes the box around its corners `asked` pixels wide, or as near
    to that as a whole number of pixels comes. The corners lie from `low`
    to `high` across the box, as fractions of it."""
    def off(n: int) -> int:
        return abs(math.ceil(high * n - 1e-9) - math.floor(low * n + 1e-9) - asked)
    near = max(1, round(size))
    return min((n for n in (near, near - 1, near + 1) if n >= 1), key=lambda n: (off(n), abs(n - size)))


class RotatesAboutMiddle:
    """For a kind with `x`, `y`, `angle`, `flip` and a `middle()`."""

    @property
    def is_rotated(self) -> bool:
        return bool(self.angle % 360 or self.flip)

    def pivot(self):
        """It rotates about its own middle (exactly: not the middle of the
        box round its turned pixels)."""
        return self.middle()

    def moved_middle(self, mx: float, my: float, **kw):
        ox, oy = self.middle()
        return replace(self, x=self.x + round(mx - ox), y=self.y + round(my - oy), **kw)

    def rotated(self, angle, cx, cy, flip=False):
        obj = self.flipped(cx) if flip else self
        mx, my = rotate_point(*obj.middle(), angle, cx, cy)
        return self.on_pixels(obj.moved_middle(mx, my, angle=(obj.angle + angle) % 360), angle, cx, cy, flip)

    def flipped(self, cx):
        mx, my = self.middle()
        new = self.moved_middle(2 * cx - mx, my, angle=(-self.angle) % 360, flip=not self.flip)
        return self.on_pixels(new, 0, cx, 0, True)

    def on_pixels(self, new, angle, cx, cy, flip):
        """Move `new` so that its pixels are exactly where the rotation
        puts them. `new` is this object after it was mirrored (`flip`) and
        rotated by `angle` about (cx, cy).

        An object of this kind records the middle of its box before
        rotation. That middle lies on a half pixel when the object's width
        plus its height is odd, and is then rounded. Without this
        correction, a rotation by quarters would leave the pixels one
        pixel away from their exact position, and the members of a group
        would shift relative to each other. At any other angle no pixel
        has an exact position, and `new` is returned unchanged."""
        if angle % 90 or self.angle % 90:
            return new
        was, now = self.box(), new.box()
        if not (was[2] and was[3] and now[2] and now[3]):
            return new                               # nothing is drawn: a text object with no lit pixel
        tx, ty, _w, _h = quarter_box(was, angle, cx, cy, flip)
        dx, dy = tx - now[0], ty - now[1]
        return new.moved(dx, dy) if dx or dy else new


def canvas_cut(rgba: bytes, size, at, box) -> bytes:
    """Pixels `rgba` of `size` at slide pixel `at`, on a canvas that covers
    `box`: every pixel stays where it is; the canvas is clear where it grows
    and the picture is cut off where it shrinks."""
    sw, sh = size
    x, y, w, h = box
    data = bytearray(4 * w * h)
    x0, x1 = max(x, at[0]), min(x + w, at[0] + sw)          # what both canvases cover
    for j in range(max(y, at[1]), min(y + h, at[1] + sh)):
        if x1 > x0:
            src = 4 * ((j - at[1]) * sw + (x0 - at[0]))
            dst = 4 * ((j - y) * w + (x0 - x))
            data[dst:dst + 4 * (x1 - x0)] = rgba[src:src + 4 * (x1 - x0)]
    return bytes(data)


def whole_step(ratio: float, shrinks: bool) -> Tuple[int, int]:
    """The step (numerator, denominator) nearest to `ratio` of a picture's own
    size: a whole multiple, or with `shrinks` 1/d for a whole d >= 2. A ratio
    near 1 is 1, and a picture is never shown at less than 1 pixel."""
    if ratio >= 1 or not shrinks:
        return max(1, round(ratio)), 1
    d = round(1 / ratio) if ratio > 0 else 1
    return (1, d) if d >= 2 else (1, 1)


def stepped(size: int, step: Tuple[int, int]) -> int:
    """`size` times the step, rounded down, at least 1 pixel."""
    num, den = step
    return max(1, size * num // den)


# What the frame list shows a GIF's frames on (editor/dialogs/slides.py), as
# chosen for each GIF and kept with it in the deck: its see-through pixels
# show it. A bitmap keeps it too, being edited as a GIF of one frame.
BACKDROPS = ("black", "white", "checker")
CHECKER = "checker"


class PlacedImage(RotatesAboutMiddle):
    """A picture in a box: x, y, w, h are its place before rotating. Its
    pixels are sampled once for where it is shown, stretched, mirrored and
    rotated together (pixels/transform.py): nearest, so it gets blockier
    and never blurs, or with `interp` "linear" blended."""

    interp = NEAREST          # a field of the kinds that can change it
    backdrop = CHECKER        # a field of the kinds that have frames (BACKDROPS)
    pin = None                # a field of the kinds whose canvas can grow (`Pin`)
    PINS = True               # False: the kind keeps no `pin` (a photo)
    quad = None               # a field of the kinds that can be distorted (`Quad`)

    def __post_init__(self):
        if self.interp not in MODES:
            raise ValueError(f"unknown way of resizing: {self.interp!r}")
        if self.backdrop not in BACKDROPS:
            raise ValueError(f"unknown backdrop: {self.backdrop!r}")

    # -- where its pixels are -------------------------------------------------------------
    def pinned(self) -> bool:
        """Is it placed by its pin (it grew), and not by its whole numbers?"""
        p = self.pin
        return p is not None and p.key == (self.w, self.h, self.angle % 360, self.flip) + tuple(self.source_size())

    def geometry(self) -> Tuple[float, float, float, float, float, float]:
        """(ox, oy, w, h, px, py): its box before rotating and the point it
        is mirrored and rotated about, exactly, in slide pixels."""
        if self.pinned():
            ox, oy, w, h, px, py = self.pin.numbers()
            return self.x + ox, self.y + oy, w, h, self.x + px, self.y + py
        return self.x, self.y, self.w, self.h, self.x + self.w / 2, self.y + self.h / 2

    def unpinned(self, **kw):
        """Changed by `kw` and placed by its whole numbers alone (resized:
        a new place, which its old pixels need not keep)."""
        return replace(self, pin=None, **kw) if self.pin is not None else replace(self, **kw)

    def middle(self):
        if self.pinned():
            ox, oy, w, h, px, py = (exact(v) for v in self.geometry())
            return rotate_point_exact(ox + w / 2, oy + h / 2, self.angle, px, py, self.flip)
        return self.x + self.w / 2, self.y + self.h / 2

    def source_size(self):
        """The size of the picture's own pixels."""
        raise NotImplementedError

    # -- distorted: its four corners placed apart from its box (Object > Transform > Distort) -------
    # The distortion comes first: the picture is drawn in its four corners,
    # which are given as fractions of its box, and the box is then
    # stretched, mirrored and rotated as it always is. So resizing,
    # rotating and mirroring a distorted picture change its box and leave
    # `quad` as it is. Everything is still sampled once (pixels/distort.py),
    # and a quarter rotation or a mirroring moves the pixels of the
    # distorted picture exactly, as it moves any picture's
    # (`distorted_image`).
    def corners_before_rotating(self) -> List[Tuple[float, float]]:
        """Where the picture's four corners are on the slide before it is
        mirrored and rotated: top-left, top-right, bottom-right,
        bottom-left."""
        ox, oy, w, h, _px, _py = (float(v) for v in self.geometry())
        q = self.quad or IDENTITY
        return [(ox + q[2 * i] * w, oy + q[2 * i + 1] * h) for i in range(4)]

    def moved_exactly(self) -> bool:
        """Is it mirrored or rotated by quarters and nothing else? Then
        its pixels are moved, each onto a pixel, and not sampled again."""
        return self.angle % 90 == 0 and self.is_rotated

    def on_slide(self, pts) -> List[Tuple[float, float]]:
        """These points of the picture before it is mirrored and rotated,
        where they are on the slide. A picture rotated by quarters rotates
        about a point that takes each pixel onto a pixel: the points are
        placed as the pixels of its own box are (`quarter_box`), which can
        be half a pixel from where its middle would take them."""
        if not self.is_rotated:
            return list(pts)                     # exactly: the pixels a quarter rotation moves are these
        ox, oy, w, h, px, py = (float(v) for v in self.geometry())
        out = [rotate_point(x, y, self.angle, px, py, self.flip) for x, y in pts]
        if not self.moved_exactly():
            return out
        x, y, bw, bh = box_of([(ox, oy), (ox + w, oy + h)])
        qx, qy, _w, _h = quarter_box((x, y, bw, bh), self.angle, px, py, self.flip)
        ends = [rotate_point(a, b, self.angle, px, py, self.flip) for a, b in ((x, y), (x + bw, y + bh))]
        dx, dy = qx - min(a for a, _b in ends), qy - min(b for _a, b in ends)
        return [(a + dx, b + dy) for a, b in out] if dx or dy else out

    def corners_on_slide(self) -> List[Tuple[float, float]]:
        """Where the picture's four corners are on the slide, between
        pixels: top-left, top-right, bottom-right, bottom-left, as the
        picture itself has them (a mirrored picture's top-left is on the
        right)."""
        return self.on_slide(self.corners_before_rotating())

    def vertices(self):
        """Its four corners as slide pixels, for the Select tool to grab
        while Distort is on (editor/points.py): the pixel of the picture in
        each corner."""
        if not self.DISTORTS:
            return None
        inward = [(x + ix, y + iy) for (x, y), (ix, iy) in zip(self.corners_before_rotating(), _INWARD)]
        return [(math.floor(x + 1e-9), math.floor(y + 1e-9)) for x, y in self.on_slide(inward)], True

    def distorted_image(self, img: Image, mode: str, palette=None) -> Tuple[Image, int, int]:
        """`img` drawn in the picture's four corners, where the picture is:
        (its pixels, their x, their y). `palette`, a photo's, is put on the
        pixels sampled. A picture that is mirrored or rotated by quarters
        is distorted before that, and the pixels are then moved exactly,
        after `palette`, so a quarter rotation changes no pixel."""
        if not self.moved_exactly():
            out, x, y = distorted(img, self.corners_on_slide(), mode)
            return (palette(out) if palette else out), x, y
        out, x0, y0 = distorted(img, self.corners_before_rotating(), mode)
        if palette:
            out = palette(out)
        ends = self.on_slide([(x0, y0), (x0 + out.w, y0 + out.h)])
        x, y = round(min(a for a, _b in ends)), round(min(b for _a, b in ends))
        if self.flip:
            out = mirrored(out, True)
        return quarter_rotated(out, self.angle % 360 // 90), x, y

    def with_vertices(self, pts):
        """With its corners moved to these slide pixels (see `vertices`).
        Only a corner that moved changes, by as far as it moved. If the
        corners would no longer make a convex outline, or would make it
        the other way around (a side taken past the opposite side), the
        picture stays as it is."""
        got = self.vertices()
        if got is None:
            return self
        _ox, _oy, w, h, _px, _py = (float(v) for v in self.geometry())
        c, s = cos_sin(self.angle)
        q = list(self.quad or IDENTITY)
        for i, (new, old) in enumerate(zip(pts, got[0])):
            dx, dy = new[0] - old[0], new[1] - old[1]
            if dx or dy:
                bx, by = dx * c + dy * s, -dx * s + dy * c       # along the box's own sides
                q[2 * i] += (-bx if self.flip else bx) / w
                q[2 * i + 1] += by / h
        if not convex([(u * w, v * h) for u, v in corner_points(q)], either=False):
            return self                          # dented, folded over or almost flat at a corner
        plain = all(abs(a - b) < 1e-9 for a, b in zip(q, IDENTITY))
        return replace(self, quad=None if plain else tuple(q))

    def undistorted(self, **kw):
        """Changed by `kw`, with its corners back on its box."""
        return replace(self, quad=None, **kw) if self.quad is not None else replace(self, **kw)

    def placed(self, img: Image, interp: Optional[str] = None) -> Raster:
        """`img` drawn where the picture is: sampled as the picture is
        (or as `interp` says). It is worked out at the slide's top-left
        corner and moved, so it is the same wherever the picture is."""
        if self.quad is not None:
            img, x, y = self.distorted_image(img, interp or self.interp)
            return Raster().add_image(img, x, y)
        if self.pinned():
            ox, oy, w, h, px, py = self.geometry()
            img, x, y = transformed_about(img, ox, oy, w, h, px, py, self.angle, self.flip, interp or self.interp)
            return Raster().add_image(img, x, y)
        img, dx, dy = transformed(img, self.w, self.h, self.angle, self.flip, interp or self.interp)
        return Raster().add_image(img, self.x + dx, self.y + dy)

    def source_pixel(self, x: int, y: int, frame: int = 0) -> Optional[Tuple[int, int, int, int]]:
        """The exact color of the picture's own pixel that is shown at slide
        pixel (x, y) in frame `frame`, fully transparent pixels included.
        None where the picture has no pixel."""
        red, green, blue, inside = source_raster(self).to_image((x, y, 1, 1)).data
        if not inside:
            return None
        o = 4 * (red | green << 8 | blue << 16)
        blocks = self.pixel_blocks()
        return tuple(blocks[frame % len(blocks)][o:o + 4])

    def box(self):
        """The bounding box of the picture's pixels where they are drawn
        (`placed`). After a rotation by quarters, the box has exactly the
        picture's width and height, exchanged by one or three quarters
        (`placed_box`). A distorted picture's box holds its four corners."""
        if self.quad is not None:
            return box_of(self.corners_on_slide())
        if self.pinned():
            ox, oy, w, h, px, py = self.geometry()
            if all(v == math.floor(v) for v in (ox, oy, w, h)):      # whole numbers: its pixels are moved, not resampled
                return placed_box((int(ox), int(oy), int(w), int(h)), self.angle, px, py, self.flip)
            return rotated_box((ox, oy, w, h), self.angle, px, py, self.flip)
        if not self.is_rotated:
            return (self.x, self.y, self.w, self.h)
        return placed_box((self.x, self.y, self.w, self.h), self.angle, *self.middle(), self.flip)

    # -- rotated and mirrored: its pixels go exactly where they are taken ------------------
    def rotated(self, angle, cx, cy, flip=False):
        if not self.pinned():
            return super().rotated(angle, cx, cy, flip).unpinned()
        ox, oy, w, h, px, py = (exact(v) for v in self.geometry())
        a, f = self.angle, self.flip
        if flip:                                           # mirrored about the line x = cx
            npx = 2 * exact(cx) - px
            ox, px, a, f = ox + npx - px, npx, -a, not f
        npx, npy = rotate_point_exact(px, py, angle, cx, cy)
        ox, oy, px, py = ox + npx - px, oy + npy - py, npx, npy
        return self.at_geometry(ox, oy, w, h, px, py, (a + angle) % 360, f)

    def flipped(self, cx):
        return self.rotated(0, cx, 0, flip=True) if self.pinned() else super().flipped(cx).unpinned()

    def at_geometry(self, ox, oy, w, h, px, py, angle=None, flip=None):
        """Placed exactly so (see `geometry`), rotated to `angle` and
        mirrored as `flip` says (as it is, for None)."""
        angle = self.angle if angle is None else angle
        flip = self.flip if flip is None else flip
        x, y, iw, ih, pin = placed_geometry(ox, oy, w, h, px, py, angle, flip, self.source_size())
        return replace(self, x=x, y=y, w=iw, h=ih, angle=angle, flip=flip, pin=pin)

    def resized(self, box):
        """The box asked for is the rotated picture's; the picture keeps its
        rotate and gets the size that fills it."""
        x, y, w, h = box
        if tuple(box) == self.box():
            return self
        if self.quad is not None:
            # Distorted: the box that holds its corners takes the size
            # asked for, so its own box changes in the same proportion.
            _bx, _by, bw, bh = self.box()
            if self.angle % 180 == 90:
                w, h, bw, bh = h, w, bh, bw              # its own across is the slide's down
            us, vs = self.quad[0::2], self.quad[1::2]
            nw = _fitted(self.w * w / max(bw, 1), w, min(us), max(us))
            nh = _fitted(self.h * h / max(bh, 1), h, min(vs), max(vs))
            return self.unpinned(w=nw, h=nh).anchored_at(x, y)
        if not self.is_rotated:
            return self.unpinned(x=x, y=y, w=max(1, w), h=max(1, h))
        bx, by, bw, bh = self.box()
        if self.angle % 90 == 0:
            nw, nh = (h, w) if self.angle % 180 == 90 else (w, h)
        else:
            nw, nh = round(self.w * w / max(bw, 1)), round(self.h * h / max(bh, 1))
        return self.unpinned(w=max(1, nw), h=max(1, nh)).anchored_at(x, y)

    SHRINKS = False      # may also be shown at a whole fraction 1/2, 1/3, ... of its own size

    def resized_in_steps(self, box, sides):
        """Dragged by the mouse, a picture keeps to whole multiples of its
        own size, as a text keeps to whole-number scales: a corner gives the
        same factor across and down, a side a whole factor on its own axis
        alone, the other staying as it is. With SHRINKS, a picture smaller
        than its own size is shown at 1/d of it (see `whole_step`). A linear
        picture has no blocks to keep even, so it takes any size."""
        free = self.resized(box)
        if self.any_size() or self.quad is not None:     # a distorted picture has no even blocks either
            return free
        sw, sh = self.source_size()
        if len(sides) == 2:
            w, h = self.corner_size(free, sw, sh)
        else:
            w = self.side_size(free.w, sw) if free.w != self.w else self.w
            h = self.side_size(free.h, sh) if free.h != self.h else self.h
        if (w, h) == (self.w, self.h) and tuple(box[:2]) == self.box()[:2]:
            return self                          # no step reached: as it was, pin and all
        return self.unpinned(w=w, h=h).anchored_at(*box[:2])

    def any_size(self) -> bool:
        """Does it take any size the mouse drags it to? A linear picture
        has no blocks to keep even."""
        return self.interp == LINEAR

    def corner_size(self, free, sw: int, sh: int):
        """(w, h) for a corner dragged to make it `free`'s size: the same
        whole factor across and down, of its own size `sw` x `sh`."""
        step = whole_step(max(free.w / sw, free.h / sh), self.SHRINKS)
        return stepped(sw, step), stepped(sh, step)

    def side_size(self, asked: int, own: int) -> int:
        """The width (or height) for a side dragged to `asked`: a whole
        factor of its own, `own`."""
        return stepped(own, whole_step(asked / own, self.SHRINKS))

    def at_home(self):
        """At the slide's top-left corner: resampled and rotated there once,
        and moved."""
        return self.moved(-self.x, -self.y), self.x, self.y

    def original(self):
        """Untransform: its own size, upright and unmirrored, on whole
        pixels, where it shows while it is drawn in (`upright_at`), which
        depends on where its pixels are and not on its walls."""
        x, y = upright_at(self)
        w, h = self.source_size()
        return self.unpinned(x=x, y=y, w=w, h=h, angle=0, flip=False).undistorted()

    def slide_crop(self):
        """(cut, place) for Crop to slide (`slide_cut`, `cut_place`), or
        None if the picture cannot be cropped: also when its new place
        needs a pin and its kind keeps none. Quick: nothing is cut."""
        cut = slide_cut(self)
        if cut is None:
            return None
        place = cut_place(self, cut)
        if place[4] is not None and not self.PINS:
            return None
        return cut, place

    def cropped_to_slide(self):
        """Object > Image > Crop to slide: the picture with the pixels that
        lie outside the slide removed, and the slide showing exactly what
        it showed before. None if it cannot be cropped (`slide_crop`)."""
        got = self.slide_crop()
        return None if got is None else self.with_cut(got[0], *got[1])

    def with_cut(self, cut: Tuple[int, int, int, int], x: int, y: int, w: int, h: int, pin):
        """The picture with its own pixels cut to `cut` (left, top, right,
        bottom), placed at (x, y, w, h, pin) (`cut_place`)."""
        raise NotImplementedError

    def outlined(self, color):
        """Object > Image > Draw outline: the picture with an outline of
        `color` around its art, in every frame (`pixels.outline`). The
        picture grows where the outline lies outside it, and every pixel it
        had stays where it is on the slide. Itself if nothing is drawn."""
        if not color[3]:
            return self
        blocks, (w, h) = self.pixel_blocks(), self.source_size()
        new, (left, top, right, bottom) = outlined(w, h, blocks, color)
        if new == tuple(blocks):
            return self
        x, y = upright_at(self)
        at, size = (x - left, y - top), (w + left + right, h + top + bottom)
        place = (self.x, self.y, self.w, self.h, self.pin) if size == (w, h) else regrown(self, at, size)
        return self.with_blocks(new, size, place, quad=regrown_quad(self, at, size),
                                mirror=shifted(self.mirror, left, top))

    def with_blocks(self, blocks: Tuple[bytes, ...], size: Tuple[int, int], place, **kw):
        """The picture with the pixels `blocks` (`pixel_blocks`), each of
        `size`, placed at `place` (x, y, w, h, pin), and with the fields `kw`."""
        raise NotImplementedError

    def own_scale(self):
        """How many times its own size it is shown, across and down."""
        sw, sh = self.source_size()
        return self.w / sw, self.h / sh

    def size_shown(self) -> Tuple[int, int]:
        """Its width and height before rotating, as the status readout
        gives them: its box's, or for a distorted picture those of the box
        that holds its four corners."""
        if self.quad is None:
            return self.w, self.h
        _ox, _oy, w, h, _px, _py = (float(v) for v in self.geometry())
        return box_of([(u * w, v * h) for u, v in corner_points(self.quad)])[2:]

    def describe(self, frame: int = 0) -> str:
        return "{} {}x{}".format(self.KIND, *self.size_shown())     # its own size, whichever way it is rotated


@lru_cache(maxsize=8)
def source_raster(pic: PlacedImage) -> Raster:
    """The drawing of a picture in which every pixel is opaque and its color
    is the pixel's number in the picture, counted row by row, with the
    lowest byte in red. It shows which of the picture's pixels is drawn at
    each slide pixel, however the picture is resized, rotated or distorted
    (`PlacedImage.source_pixel`)."""
    w, h = pic.source_size()
    numbers = range(0xFF000000, 0xFF000000 + w * h)
    return pic.placed(Image(w, h, struct.pack(f"<{w * h}I", *numbers)), NEAREST)
