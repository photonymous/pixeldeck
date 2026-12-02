"""Which chosen colors a change put on a slide: the color chooser's MOST
RECENT row takes a color once it is used (edit/session.py)."""

from __future__ import annotations

from typing import List, Sequence

from .deck import Deck


def _in_pixels(rgba: bytes, rgb) -> bool:
    """Is the solid color `rgb` one of these RGBA pixels?"""
    want = bytes(rgb) + b"\xff"
    at = rgba.find(want)
    while at >= 0:
        if at % 4 == 0:
            return True
        at = rgba.find(want, at + 1)
    return False


def colors_put(before: Deck, after: Deck, wanted: Sequence[tuple]) -> List[tuple]:
    """Which of the `wanted` colors (red, green, blue) the change from
    `before` to `after` put on a slide: in an object new or changed by it,
    as its style or as pixels drawn, or in a new background. In the order
    they are wanted."""
    found: List[tuple] = []
    for n, slide in enumerate(after.slides):
        old = before.slides[n] if n < len(before.slides) else None
        for obj in slide.objects:
            if old is not None and old.find(obj.id) == obj:
                continue
            for o in obj.walk():
                blocks = o.pixel_blocks()
                for rgb in wanted:
                    if rgb in found:
                        continue
                    if rgb in [c[:3] for c in o.colors()] or any(_in_pixels(b, rgb) for b in blocks):
                        found.append(rgb)
        if old is not None and slide.background != old.background:
            found += [c[:3] for c in slide.background.colors() if c[:3] in wanted]
    return [c for c in wanted if c in found]
