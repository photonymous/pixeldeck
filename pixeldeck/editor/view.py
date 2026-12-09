"""The editor's view of the slide: a whole-number zoom and which slide pixel is
at the top-left corner of the canvas.

The slide is drawn at its own size and then enlarged by `k`, every slide
pixel becoming a k x k block, never blended. Everything the interface draws
over it (ants, handles, tags, menus, the pointer) stays one canvas pixel
thin. Mouse positions arrive in canvas pixels and are turned into slide
pixels here.

One step out from 1x there is the 50% view (`half`): the slide at half size
in the middle of the screen, with everything around it that can hold an
object (`surface.AROUND`: half a slide past each edge), which at half size
is exactly one screen. A canvas pixel is then a block of four slide pixels,
the block that starts on the slide's even column and row. The picture is
not this module's to make (doc/render.py, `render_around`): here are only
the places.
"""

from __future__ import annotations

from typing import Tuple

from ..pixels.geom import clamp
from ..pixels.scale import enlarge_row
from ..pixels.surface import AROUND, H, W, Surface

MAX_ZOOM = 16
PAN = 32                 # an arrow key moves a zoomed view this many canvas pixels


class View:
    def __init__(self):
        self.k = 1
        self.ox = 0
        self.oy = 0
        self.half = False        # the 50% view: the slide and what is around it (k is 1, nothing scrolled)

    @property
    def zoomed(self) -> bool:
        return self.k > 1

    def shown(self) -> Tuple[int, int]:
        """How many slide pixels fit across and down (the last may be cut)."""
        if self.half:
            return AROUND[2], AROUND[3]
        return -(-W // self.k), -(-H // self.k)

    def set_half(self, on: bool) -> None:
        """Into the 50% view, or out of it to 1x."""
        self.half = on
        self.k, self.ox, self.oy = 1, 0, 0

    # -- canvas <-> slide -----------------------------------------------------------------
    def to_slide(self, cx: int, cy: int) -> Tuple[int, int]:
        if self.half:                # the top-left slide pixel of the four the canvas pixel stands for
            return AROUND[0] + 2 * cx, AROUND[1] + 2 * cy
        return self.ox + cx // self.k, self.oy + cy // self.k

    def block(self, x: int, y: int) -> Tuple[int, int]:
        """Top-left canvas pixel of slide pixel (x, y)."""
        if self.half:                # the one canvas pixel it shares with three others
            return (x - AROUND[0]) >> 1, (y - AROUND[1]) >> 1
        return (x - self.ox) * self.k, (y - self.oy) * self.k

    def at(self, x: float, y: float) -> Tuple[float, float]:
        """A point of the slide (not a pixel: any place in one) on the
        canvas, exactly."""
        if self.half:
            return (x - AROUND[0]) / 2, (y - AROUND[1]) / 2
        return (x - self.ox) * self.k, (y - self.oy) * self.k

    def slide_at(self, cx: float, cy: float) -> Tuple[float, float]:
        """A point of the canvas on the slide, exactly (`at`, the other way)."""
        if self.half:
            return AROUND[0] + 2 * cx, AROUND[1] + 2 * cy
        return self.ox + cx / self.k, self.oy + cy / self.k

    def pt(self, x: int, y: int) -> Tuple[int, int]:
        """The canvas pixel at the middle of slide pixel (x, y)."""
        bx, by = self.block(x, y)
        return bx + self.k // 2, by + self.k // 2

    def box(self, box) -> Tuple[int, int, int, int]:
        """A box of slide pixels as canvas pixels: at 50%, every canvas
        pixel any of it is in (so at least one each way)."""
        x, y, w, h = box
        bx, by = self.block(x, y)
        if self.half:
            ex, ey = self.block(x + w + 1, y + h + 1)
            return bx, by, max(1, ex - bx), max(1, ey - by)
        return bx, by, w * self.k, h * self.k

    # -- zooming --------------------------------------------------------------------------
    def zoom_at(self, cx: int, cy: int, k: int) -> None:
        """Zoom to k, keeping the slide pixel under canvas (cx, cy) under it.
        (The 50% view is not a zoom of these: `set_half`.)"""
        self.half = False
        k = clamp(k, 1, MAX_ZOOM)
        sx, sy = self.to_slide(cx, cy)
        self.k = k
        sw, sh = self.shown()
        self.ox = clamp(sx - cx // k, 0, W - sw)
        self.oy = clamp(sy - cy // k, 0, H - sh)

    def can_pan(self, dx: int, dy: int) -> bool:
        """Would `pan` move a zoomed view this way: is it short of that edge
        of the slide?"""
        if not self.zoomed:
            return False
        sw, sh = self.shown()
        return (dx < 0 < self.ox) or (dx > 0 and self.ox < W - sw) or (dy < 0 < self.oy) or (dy > 0 and self.oy < H - sh)

    def pan(self, dx: int, dy: int) -> None:
        """Move a zoomed view one step right (dx = 1), left, down or up: PAN
        canvas pixels, in whole slide pixels, stopping at the slide's edges."""
        step = max(1, PAN // self.k)
        sw, sh = self.shown()
        self.ox = clamp(self.ox + dx * step, 0, W - sw)
        self.oy = clamp(self.oy + dy * step, 0, H - sh)

    # -- drawing ----------------------------------------------------------------------------
    def apply(self, s: Surface) -> Surface:
        """The slide as it appears on the canvas: enlarged by k, never blended.
        At 50% it is not shown this way at all (`render_around`), and what
        asks all the same (the preview, picking a color from the screen)
        gets the slide at 1x."""
        if self.half or (self.k == 1 and self.ox == 0 and self.oy == 0):
            return s
        k = self.k
        sw, _sh = self.shown()
        out = Surface()
        stride = 3 * W
        last = None
        for y in range(H):
            row_no = self.oy + y // k
            if row_no != last:
                line = bytes(enlarge_row(s.row(row_no, self.ox, sw), k)[:stride])
                last = row_no
            out.put_row(y, line)
        return out
