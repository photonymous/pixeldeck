"""Mirror for one bitmap or GIF (Tools > Mirror; specification, section 6):
the folds it draws about, worked out from what the picture keeps
(doc/objects/mirroring.py), and the picture with Mirror changed.

Mirror belongs to each picture, as its angle does: left to right
(`across`), top to bottom (`down`), and where each fold is once its line
has been dragged. It is saved with the deck, and a change to it is an
undo step, made by the editor with the picture these functions return.

A fold is given here in half slide pixels: the vertical fold's x, the
horizontal fold's y. An even number falls between two pixels, an odd one
through the middle of one. The picture is the one drawn in, upright and
pixel for pixel, so its box is its own pixels on the slide. A fold runs
through the middle until its line is dragged (`with_fold`); a dragged fold
goes with the picture when it is moved, stays where it was on the slide
while the picture grows or its walls move, and is always inside it."""

from __future__ import annotations

from dataclasses import replace
from typing import Callable, List, NamedTuple, Optional, Tuple

from ..doc.objects.mirroring import OFF, Mirroring, kept
from ..pixels.geom import Box, clamp


def middle(box: Box) -> Tuple[int, int]:
    """The folds through the middle of `box`, in half slide pixels."""
    x, y, w, h = box
    return 2 * x + w, 2 * y + h


def inside(box: Box, axis: str, at: int) -> int:
    """`at` half slide pixels along `axis` ("x" or "y"), kept inside `box`:
    at least half a pixel in from either wall."""
    x, y, w, h = box
    lo, n = (x, w) if axis == "x" else (y, h)
    return clamp(at, 2 * lo + 1, 2 * (lo + n) - 1)


class Mirror(NamedTuple):
    """Mirror as it is for one picture (`of`): whether it folds left
    to right (`across`) and top to bottom (`down`), where (`fx`, `fy`, in
    half slide pixels) and the picture's box. What is drawn, chosen or
    moved in the picture is mirrored by these, which need no editor."""
    across: bool = False
    down: bool = False
    fx: int = 0
    fy: int = 0
    box: Optional[Box] = None

    def images(self, points) -> set:
        """Slide pixels and their mirror images about the folds."""
        pts = set(points)
        if self.across:
            pts |= {(self.fx - 1 - x, y) for x, y in pts}
        if self.down:
            pts |= {(x, self.fy - 1 - y) for x, y in pts}
        return pts

    def region(self, region):
        """`region` and its mirror images, cut to the picture's box: what
        Select pixels chooses, or takes away. `region` itself while Mirror
        is off."""
        if region is None or not (self.across or self.down):
            return region
        if self.across:
            region = region.union(region.flipped("x", self.fx))
        if self.down:
            region = region.union(region.flipped("y", self.fy))
        return region.clipped(self.box)

    def sides(self, region) -> list:
        """`region` cut at the folds: [(part, (sx, sy)), ...], where sx is -1
        for the part left of the vertical fold, 1 for the part right of it
        and 0 while Mirror is off left to right, and sy the same about the
        horizontal fold. A pixel the fold runs through the middle of is in
        the parts on both sides. While chosen pixels or their outline are
        moved, each part moves as the mirror image of the other."""
        far = 1 << 20

        def halves(on: bool, f: int):
            if not on:
                return [(-far, 2 * far, 0)]
            return [(-far, (f - 1) // 2 + 1 + far, -1), (f // 2, far, 1)]

        out = []
        for x0, w, sx in halves(self.across, self.fx):
            for y0, h, sy in halves(self.down, self.fy):
                part = region.clipped((x0, y0, w, h))
                if part is not None:
                    out.append((part, (sx, sy)))
        return out

    def side_of(self, x: int, y: int) -> Tuple[int, int]:
        """The side of the folds slide pixel (x, y) is on, as `sides` names
        them. A pixel a fold runs through the middle of counts as left of
        it, or above it."""
        return ((-1 if 2 * x + 1 <= self.fx else 1) if self.across else 0,
                (-1 if 2 * y + 1 <= self.fy else 1) if self.down else 0)

    def twins(self) -> List[Callable]:
        """Where slide pixel (x, y) and its mirror images are, as functions
        of (x, y): itself alone while Mirror is off."""
        fx, fy = self.fx, self.fy
        xs = [lambda x: x] + ([lambda x: fx - 1 - x] if self.across else [])
        ys = [lambda y: y] + ([lambda y: fy - 1 - y] if self.down else [])
        return [lambda x, y, a=a, b=b: (a(x), b(y)) for a in xs for b in ys]

    def kept_walls(self, box: Box, walls: str, was: Box) -> Box:
        """The rectangle `box` its `walls` are being dragged to, kept the
        mirror image of itself about each fold it was the mirror image of
        when the drag began (from `was`): the wall across from the one
        dragged moves the other way. Never thinner than the fold allows."""
        if not (self.across or self.down):
            return box
        ox, oy, ow, oh = was
        x, y, w, h = box

        def kept(lo: int, n: int, f: int, was_lo: int, was_n: int, low: str, high: str):
            if 2 * was_lo + was_n != f:
                return lo, n                   # it was not the mirror image of itself
            if low in walls:
                lo = min(lo, (f - 1) // 2)
                return lo, f - 2 * lo
            if high in walls:
                hi = max(lo + n, f // 2 + 1)
                return f - hi, 2 * hi - f
            return lo, n

        if self.across:
            x, w = kept(x, w, self.fx, ox, ow, "w", "e")
        if self.down:
            y, h = kept(y, h, self.fy, oy, oh, "n", "s")
        return (x, y, w, h)


def mirroring(obj) -> Mirroring:
    """Mirror as the picture `obj` keeps it (off for None, or for an
    object that cannot have it)."""
    m = obj.mirror if obj is not None else None
    return m if m is not None else OFF


def mirrors(obj) -> Tuple[bool, bool]:
    """Whether Mirror draws in `obj` left to right, and top to bottom."""
    m = mirroring(obj)
    return m.across, m.down


def at(obj) -> Tuple[int, int]:
    """Where Mirror folds the picture `obj`: (the vertical fold's x, the
    horizontal fold's y), in half slide pixels."""
    box = obj.box()
    fx, fy = middle(box)
    m = mirroring(obj)
    if m.fx is not None:
        fx = inside(box, "x", 2 * box[0] + m.fx)
    if m.fy is not None:
        fy = inside(box, "y", 2 * box[1] + m.fy)
    return fx, fy


def of(obj) -> Mirror:
    """Mirror as it is for `obj` now (off, for None)."""
    across, down = mirrors(obj)
    if not (across or down):
        return Mirror(box=obj.box() if obj is not None else None)
    return Mirror(across, down, *at(obj), obj.box())


def moved(obj) -> bool:
    """Has a fold of `obj` been dragged away from the middle?"""
    m = mirroring(obj)
    return m.fx is not None or m.fy is not None


def _with(obj, m: Mirroring):
    return replace(obj, mirror=kept(m))


def toggled(obj, axis: str):
    """`obj` with Mirror switched left to right ("x", about the vertical
    fold) or top to bottom ("y")."""
    m = mirroring(obj)
    return _with(obj, replace(m, across=not m.across) if axis == "x" else replace(m, down=not m.down))


def with_fold(obj, axis: str, half: Optional[int]):
    """`obj` with its fold along `axis` ("x": the vertical line, "y": the
    horizontal one) at `half` half slide pixels, kept inside it, or back
    in the middle (None)."""
    x, y, _w, _h = box = obj.box()
    rel = None if half is None else inside(box, axis, half) - 2 * (x if axis == "x" else y)
    m = mirroring(obj)
    return _with(obj, replace(m, fx=rel) if axis == "x" else replace(m, fy=rel))


def centered(obj):
    """Tools > Mirror > Center: `obj` with both folds back in its middle."""
    return _with(obj, replace(mirroring(obj), fx=None, fy=None))
