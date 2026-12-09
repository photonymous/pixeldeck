"""Rotating and mirroring the selection.

Rotations in a row on the same selection are worked out from the objects as they
were before the first, so nothing drifts by rounding: four quarter rotations, or
right then left, give back exactly what was there. `Rotations` is what has to be
remembered between one rotation and the next for that.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Sequence, Tuple

from ..doc.deck import Slide
from ..doc.objects import Obj
from ..pixels.rotate import quarter_pivot


@dataclass(frozen=True)
class Rotations:
    slide_no: int
    base: Dict[int, Obj]         # the objects before the first rotation, by id
    angle: int                   # the rotation so far, clockwise degrees
    flip: bool                   # mirrored left to right, before the rotation
    result: Dict[int, Obj]       # the objects after the rotation so far


def rotate(slide: Slide, slide_no: int, objs: Sequence[Obj], before: Optional[Rotations],
         angle: int = 0, flip: str = "") -> Tuple[Slide, Optional[Rotations]]:
    """Each of `objs` rotated about its own middle by `angle`, or mirrored
    ("across": left to right, "down": top to bottom). `before` is what the
    last call returned. (The new slide, what to hand to the next call.)"""
    now = {o.id: o for o in objs}
    if not now:
        return slide, before
    if before is None or before.slide_no != slide_no or before.result != now:
        before = Rotations(slide_no, now, 0, False, now)
    a, f = before.angle, before.flip
    if flip == "across":
        a, f = -a, not f
    elif flip == "down":
        a, f = 180 - a, not f
    else:
        a += angle
    a %= 360
    result = {}
    for oid, base in before.base.items():
        cx, cy = pivot_for(base, a)
        o = base.flipped(cx) if f else base
        o = o.rotated(a, cx, cy) if a else o
        result[oid] = o
        slide = slide.replace_obj(o)
    return slide, Rotations(slide_no, before.base, a, f, result)


def pivot_for(obj: Obj, angle: int) -> Tuple[float, float]:
    """The point that `obj` rotates about when it is rotated by `angle`.

    When `angle` is a multiple of 90 degrees, as for the flips and the
    rotations in the Object menu, the point is the middle of the bounding
    box of the object's pixels, at any angle of the object. A flip or a
    rotation by 180 degrees then leaves the bounding box in place
    (specification, section 5.5). For one or three quarters of an object
    that is upright or rotated by quarters, that middle is moved to a
    point that maps the pixel grid onto itself (`quarter_pivot`). Every
    pixel of the object then lands exactly on a pixel, and the members of
    a group keep their positions relative to each other. For any other
    `angle`, the point is the object's own pivot."""
    if angle % 90:
        return obj.pivot()
    x, y, w, h = obj.box()
    cx, cy = x + w / 2, y + h / 2
    return quarter_pivot(cx, cy) if angle % 180 and not obj.angle % 90 else (cx, cy)
