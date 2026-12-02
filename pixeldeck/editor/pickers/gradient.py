"""The gradient picker: color stops at heights on the slide, with dither
bands between them. The slide behind is the preview."""

from __future__ import annotations

from typing import Callable, Optional

from ...pixels.events import Key, MouseDown
from ...pixels.surface import H
from ...pixels.geom import clamp, inside
from ...ui import theme as T
from ...ui.boxtext import (BODY, LIST_H, OK_LINE, PAD, ROW_H, TEXT_DY, box_foot, box_panel, fit_moved, font,
                           foot_h, hints, hints_w, label, swatch)
from .base import Picker
from .color import sub_color

MAX_STOPS = 9
W_ = 116
TOP = BODY                      # the first stop's row, down from the top
KEYS = [[("↑↓", "stop"), ("←→", "position")], [("1-9", "stop")], OK_LINE]


class GradientPicker(Picker):
    help_name = "picker.gradient"
    help_title = "GRADIENT"

    def __init__(self, ed, stops, bands, at, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None):
        super().__init__(ed, at, apply, done, cancel)
        self.stops = [tuple(s) for s in stops]
        self.bands = bands
        self.current = 0
        self.box = (0, 0, W_, 0)

    def chosen(self) -> tuple:
        return (tuple(self.stops), self.bands)

    def mouse(self, ev) -> None:
        if isinstance(ev, MouseDown) and inside(self.box, ev.x, ev.y):
            n = (ev.y - self.box[1] - self.stop_y(0)) // LIST_H
            if 0 <= n < len(self.stops):
                self.current = n

    def key(self, ev: Key) -> None:
        k = ev.key
        n = self.current
        if k == "Up":
            self.current = max(0, n - 1)
        elif k == "Down":
            self.current = min(len(self.stops) - 1, n + 1)
        elif k in ("Left", "Right"):
            lo = self.stops[n - 1][0] + 1 if n > 0 else 0
            hi = self.stops[n + 1][0] - 1 if n + 1 < len(self.stops) else H - 1
            step = (8 if ev.shift else 1) * (1 if k == "Right" else -1)
            at, col = self.stops[n]
            self.stops[n] = (clamp(at + step, lo, hi), col)
            self.changed()
        elif k in ("+", "="):
            self.bands = min(16, self.bands + 1)
            self.changed()
        elif k == "-":
            self.bands = max(1, self.bands - 1)
            self.changed()
        elif k.isdigit() and k != "0":
            if int(k) <= len(self.stops):
                self.current = int(k) - 1
        elif ev.letter == "C" and not ev.ctrl:
            self.choose_color()
        elif ev.letter == "A" and not ev.ctrl and len(self.stops) < MAX_STOPS:
            at, col = self.stops[n]
            nxt = self.stops[n + 1][0] if n + 1 < len(self.stops) else H - 1
            if nxt - at >= 2:
                self.stops.insert(n + 1, ((at + nxt) // 2, col))
                self.current = n + 1
                self.changed()
        elif k.upper() == "R" and not ev.ctrl and len(self.stops) > 1:
            del self.stops[n]
            self.current = min(n, len(self.stops) - 1)
            self.changed()

    def choose_color(self) -> None:
        n = self.current

        def put(col):
            self.stops[n] = (self.stops[n][0], col)

        sub_color(self, f"STOP {n + 1} COLOR", self.stops[n][1], put)

    def layout(self):
        """(width, height, the BANDS row, the rule above Color, Add and
        Remove), down from the box's top."""
        by = TOP + len(self.stops) * LIST_H          # BANDS
        fy = by + ROW_H + 1                          # the rule above Color, Add and Remove
        bottom = fy + 2 + ROW_H                      # the rule above the keys
        return W_, bottom + foot_h(KEYS), by, fy

    def size(self):
        return self.layout()[:2]

    def stop_y(self, n: int) -> int:
        """Stop n's row, down from the box's top."""
        return TOP + n * LIST_H

    def paint(self, c, x: int, y: int):
        f = font()
        stops, current = self.stops, self.current
        w, h, by, fy = self.layout()
        x, y = fit_moved(x, y, w, h)
        box_panel(c, x, y, w, h, "GRADIENT", right=f"{len(stops)} stops")
        for n, (at, color) in enumerate(stops):
            ry = y + self.stop_y(n)
            is_sel = n == current
            if is_sel:
                c.fill_rect(x + 1, ry, w - 2, LIST_H, T.SEL)
            c.text(x + PAD, ry + TEXT_DY, str(n + 1), f, T.HOT)
            swatch(c, x + 11, ry + 1, color, 6)
            c.text(x + 20, ry + TEXT_DY, "#%02X%02X%02X" % tuple(color[:3]), f, T.SEL_TEXT if is_sel else T.TEXT)
            c.text(x + w - 26, ry + TEXT_DY, "at", f, T.SEL_DIM if is_sel else T.DIM)
            c.text(x + w - 16, ry + TEXT_DY, "%3d" % at, f, T.SEL_TEXT if is_sel else T.TEXT)
        c.text(x + PAD, y + by + 1, "BANDS", f, T.DIM)
        c.text(x + 28, y + by + 1, str(self.bands), f, T.TEXT)
        hints(c, x + w - 4 - hints_w([("+ -", "bands")]), y + by + 1, [("+ -", "bands")])
        c.hline(x + 1, y + fy, w - 2, T.EDGE)
        cx = x + PAD
        for part in ("&Color", "&Add", "&Remove"):
            cx += label(c, cx, y + fy + 2, part, T.DIM) + 6
        box_foot(c, x, y, w, h, KEYS)
        return (x, y, w, h)
