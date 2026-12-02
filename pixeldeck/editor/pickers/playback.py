"""The Playback box: how a GIF plays, in one place, its way of playing, its
speed and the frame it holds, each change seen on the slide at once, the
GIF playing on under the box (or standing on the frame held).

It replaces a submenu whose entries each closed the menu, so that a speed
had to be tried by opening the menu again for each step.

One row for each. Up and Down (or Tab) choose a row, which is blue; Left
and Right choose along it. A row's hot letter jumps to it, and `+` and `-`
change the speed from any row, as they do on a selected GIF. Only what was
changed is set: on several GIFs, a new speed leaves each one's way of
playing as it was. Enter keeps it all as one step; Esc puts it all back.
"""

from __future__ import annotations

from typing import Callable, Dict, Optional

from ...doc.objects.gif import MAX_SPEED, MIN_SPEED
from ...pixels.events import Key
from ...pixels.geom import clamp
from ...ui import theme as T
from ...ui.boxtext import OK_LINE, TEXT_DY, font, text_w
from .rows import CELL_H, RowsBox

SPEED_CELL = 8
ROWS = ["mode", "speed", "hold"]
MODES = (("loop", "Loop"), ("once", "Once"), ("pingpong", "Ping-pong"))
SPEEDS = range(MIN_SPEED, MAX_SPEED + 1)
# Hold: Off, or a frame, stepped through with Left and Right round the ends
# (Off, 1, 2 ... the last), or with the arrows beside the frame's number. On
# several GIFs, only frames every one of them has.
ARROW = {"prev": ((2, 2), (1, 2), (0, 2), (1, 2), (2, 2)), "next": ((0, 0), (0, 1), (0, 2), (0, 1), (0, 0))}
ARROW_W = 7


def speed_text(speed: int) -> str:
    """A speed as it reads: `1x` as made, `2x` a step faster, `1/2x` a step slower."""
    return f"{1 << speed}x" if speed >= 0 else f"1/{1 << -speed}x"


class PlaybackBox(RowsBox):
    help_name = "picker.playback"
    help_title = title = "GIF PLAYBACK"
    width = 128
    cells_x = 28
    labels = {"mode": "&Play", "speed": "&Speed", "hold": "&Hold"}
    keys = [[("↑↓", "row"), ("←→", "choose"), ("+ -", "speed")], OK_LINE]

    def __init__(self, ed, start: Dict[str, object], at, apply: Optional[Callable] = None,
                 done: Optional[Callable] = None, cancel: Optional[Callable] = None, frames: int = 1):
        """`start`: the `mode`, `speed` and `hold` it starts at; `frames`:
        how many frames Hold offers (those every GIF has). What is chosen
        is given as `ops.set_gif` keywords."""
        self.frames = max(1, frames)
        start = dict(start, hold=clamp(int(start.get("hold", 0)), 0, self.frames))
        super().__init__(ed, at, ROWS, start, ROWS.index("speed"), apply, done, cancel)

    def options(self, row: str) -> list:
        if row == "mode":
            return [m for m, _ in MODES]
        if row == "hold":
            return list(range(self.frames + 1))
        return list(SPEEDS)

    def step(self, by: int) -> None:
        """A step along the row: the speed stops at its ends, the others go round."""
        row = self.rows[self.row]
        opts = self.options(row)
        n = opts.index(self.values[row]) + by
        n = clamp(n, 0, len(opts) - 1) if row == "speed" else n % len(opts)
        self.set(**{row: opts[n]})

    def own_key(self, ev: Key) -> bool:
        if ev.key not in ("+", "=", "-"):
            return False
        self.row = ROWS.index("speed")
        self.step(-1 if ev.key == "-" else 1)
        return True

    def click(self, row: str, value) -> None:
        if row == "hold" and value in ARROW:
            self.step(-1 if value == "prev" else 1)
        elif row == "hold" and value == "frame":
            if not self.values["hold"]:
                self.set(hold=1)                 # on, at the frame it shows: the first
        else:
            self.set(**{row: value})

    def paint_row(self, c, row: str, cx: int, ry: int, lit: bool) -> None:
        f = font()
        v = self.values
        if row == "speed":
            for n, speed in enumerate(SPEEDS):
                cell = (cx + n * SPEED_CELL, ry, SPEED_CELL - 1, CELL_H)
                tall = 1 + n * (CELL_H - 3) // (len(SPEEDS) - 1)     # faster: taller
                c.fill_rect(cell[0] + 2, ry + CELL_H - 1 - tall, SPEED_CELL - 5, tall, T.TEXT)
                self.choice_cell(c, (row, speed), cell, speed == v["speed"], lit)
            c.text(cx + len(SPEEDS) * SPEED_CELL + 4, ry + TEXT_DY, speed_text(v["speed"]), f, T.TEXT)
            return
        if row == "hold":
            self.paint_hold(c, cx, ry, lit)
            return
        for value, name in MODES:
            cell = (cx, ry, text_w(name) + 5, CELL_H)
            c.text(cx + 3, ry + TEXT_DY, name, f, T.TEXT)
            self.choice_cell(c, (row, value), cell, value == v[row], lit)
            cx += cell[2] + 2

    def paint_hold(self, c, cx: int, ry: int, lit: bool) -> None:
        """`Off`, then `Frame 3` between an arrow each way: the frame held,
        or the first while it is off (what a click on it gives)."""
        f, hold = font(), self.values["hold"]
        cell = (cx, ry, text_w("Off") + 5, CELL_H)
        c.text(cx + 3, ry + TEXT_DY, "Off", f, T.TEXT)
        self.choice_cell(c, ("hold", 0), cell, not hold, lit)
        cx += cell[2] + 2
        for part in ("prev", "frame", "next"):
            if part == "frame":
                name = f"Frame {hold or 1}"
                cell = (cx, ry, text_w(name) + 5, CELL_H)
                c.text(cx + 3, ry + TEXT_DY, name, f, T.TEXT if hold else T.DIM)
                self.choice_cell(c, ("hold", "frame"), cell, bool(hold), lit)
            else:
                cell = (cx, ry, ARROW_W, CELL_H)
                for j, (a, b) in enumerate(ARROW[part]):
                    c.hline(cx + 2 + a, ry + TEXT_DY + j, b - a + 1, T.TEXT)
                self.cells[("hold", part)] = cell
            cx += cell[2] + 1
