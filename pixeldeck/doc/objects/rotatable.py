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
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Optional, Tuple

from ...pixels.rotate import placed_box, quarter_box, rotate_point, rotated_box
from ...pixels.resample import LINEAR, MODES, NEAREST
from ...pixels.surface import Image, Raster
from ...pixels.transform import transformed, transformed_about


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

    def placed(self, img: Image, interp: Optional[str] = None) -> Raster:
        """`img` drawn where the picture is: sampled as the picture is
        (or as `interp` says). It is worked out at the slide's top-left
        corner and moved, so it is the same wherever the picture is."""
        if self.pinned():
            ox, oy, w, h, px, py = self.geometry()
            img, x, y = transformed_about(img, ox, oy, w, h, px, py, self.angle, self.flip, interp or self.interp)
            return Raster().add_image(img, x, y)
        img, dx, dy = transformed(img, self.w, self.h, self.angle, self.flip, interp or self.interp)
        return Raster().add_image(img, self.x + dx, self.y + dy)

    def box(self):
        """The bounding box of the picture's pixels where they are drawn
        (`placed`). After a rotation by quarters, the box has exactly the
        picture's width and height, exchanged by one or three quarters
        (`placed_box`)."""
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
        if self.any_size():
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
        return self.unpinned(x=x, y=y, w=w, h=h, angle=0, flip=False)

    def own_scale(self):
        """How many times its own size it is shown, across and down."""
        sw, sh = self.source_size()
        return self.w / sw, self.h / sh

    def describe(self, frame: int = 0) -> str:
        return f"{self.KIND} {self.w}x{self.h}"     # its own size, whichever way it is rotated
