"""A group: objects that select, move, resize, rotate and restyle as one.

The members keep their own kinds and values; the group only holds them, in
drawing order. Their ids are not used while they are grouped (ungrouping
gives them fresh ones).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Tuple

from ...pixels.geom import union
from ...pixels.surface import Raster
from ..style import Style
from .base import ARROWS, DASHES, DITHER, FILL, INK, TEXT_INK, WIDTH, Obj, raster_of, register

# Which style property each restyle keyword belongs to.
KW_PROP = {"ink": INK, "fill": FILL, "fill2": DITHER, "pattern": DITHER, "gradient": DITHER, "width": WIDTH,
           "dash": DASHES, "arrow_start": ARROWS, "arrow_end": ARROWS}
# What a group has of its members' properties: their style, and a text's color.
STYLE_PROPS = frozenset(KW_PROP.values()) | {TEXT_INK}


@register
@dataclass(frozen=True)
class Group(Obj):
    members: Tuple[Obj, ...] = ()
    id: int = 0

    TYPE = "group"
    KIND = "GROUP"
    HELP = "kind.group"

    def __post_init__(self):
        object.__setattr__(self, "members", tuple(self.members))

    # -- drawing -----------------------------------------------------------------
    def frame_at(self, elapsed_ms: int, starts=None):
        """Each member's frame, as a tuple (its drawing is cached against
        them all); 0 while every one shows its first."""
        frames = tuple(c.frame_at(elapsed_ms, starts) for c in self.members)
        return frames if any(frames) else 0

    def animates(self) -> bool:
        return any(c.animates() for c in self.members)

    def raster(self, frame=0) -> Raster:
        r = Raster()
        for n, c in enumerate(self.members):
            r.extend(raster_of(c, frame[n] if isinstance(frame, tuple) else 0))
        return r

    def box(self):
        """What holds every member that has any size at all."""
        boxes = [b for b in (c.box() for c in self.members) if b[2] > 0 and b[3] > 0]
        return union(boxes) if boxes else (0, 0, 0, 0)

    def hit(self, x, y, raster):
        return any(c.hit(x, y, raster_of(c)) for c in self.members)

    # -- describing ------------------------------------------------------------------
    def props(self) -> frozenset:
        out = frozenset()
        for c in self.members:
            out |= c.props()
        return out & STYLE_PROPS

    @property
    def style(self):
        """The style of the first member that has one (for the Object menu's
        current choices)."""
        for c in self.members:
            s = c.style
            if s is not None:
                return s
        return Style()

    def colors(self):
        out = []
        for c in self.members:
            out += c.colors()
        return out

    def walk(self):
        yield self
        for c in self.members:
            yield from c.walk()

    # -- editing -----------------------------------------------------------------------
    def moved(self, dx: int, dy: int) -> "Group":
        return replace(self, members=tuple(c.moved(dx, dy) for c in self.members))

    def resized(self, box) -> "Group":
        """Every member keeps its place and share of the group's box."""
        gx, gy, gw, gh = self.box()
        x, y, w, h = box
        if not gw or not gh:
            return self

        def mx(v):
            return x + (v - gx) * w // gw

        def my(v):
            return y + (v - gy) * h // gh

        out = []
        for c in self.members:
            cx, cy, cw, ch = c.box()
            nx, ny = mx(cx), my(cy)
            out.append(c.resized((nx, ny, max(1, mx(cx + cw) - nx), max(1, my(cy + ch) - ny))))
        return replace(self, members=tuple(out))

    def restyled_for(self, prop: str, **kw) -> "Group":
        return replace(self, members=tuple(c.restyled_for(prop, **kw) if prop in c.props() else c
                                           for c in self.members))

    def rotated(self, angle, cx, cy, flip=False) -> "Group":
        return replace(self, members=tuple(c.rotated(angle, cx, cy, flip) for c in self.members))

    def flipped(self, cx) -> "Group":
        return replace(self, members=tuple(c.flipped(cx) for c in self.members))

    def original(self) -> "Group":
        return replace(self, members=tuple(c.original() for c in self.members))
