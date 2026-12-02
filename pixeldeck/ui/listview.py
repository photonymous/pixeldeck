"""A list of rows in a box, one of them chosen: the file lists, the slide
and frame lists, Search help, the character map and the font picker.

The list owns what they all do (specification, section 12, Lists in a box,
one way): which row is chosen, its scroll bar (`ScrollBar`: the wheel, the
bar dragged), its clicks (`Clicks`: a second press on the same row is a
double-click), the boxes its rows were drawn in, and the keys that move
the chosen row: `Up` and `Down`, `PgUp` and `PgDn`, `Home` and `End`, and
in a grid (the character map) `Left` and `Right` too. The keys bring the
chosen row back into view; a click never scrolls, so the row stays under
the pointer for a second click.

What the box does with the row it chooses, and with Enter, stays the box's.
"""

from __future__ import annotations

from typing import Callable, Dict, Optional, Sequence, Tuple

from ..pixels.events import LEFT, Key, MouseDown
from ..pixels.geom import Box, clamp, inside
from .boxtext import Clicks, ScrollBar


class ListView:
    """`count()`: how many rows there are now. `across`:
    the rows a line of a grid holds (`Left` and `Right` move along it, and
    the scroll bar counts lines). `show_least`: the keys scroll as little
    as brings the chosen row into view, `shown` lines being shown (else
    they bring it to the middle). `buttons`: the mouse buttons that choose
    a row (None: any). `moved()`: called after a key moved the chosen row.
    `centered`: the chosen row is shown in the middle when it is first
    drawn (else the list opens at its top)."""

    def __init__(self, count: Callable[[], int], chosen: int = 0, across: int = 1,
                 show_least: bool = False, shown: int = 1, buttons: Optional[Sequence[int]] = (LEFT,),
                 moved: Optional[Callable[[], None]] = None, centered: bool = True):
        self.count = count
        self.chosen = chosen
        self.across = across
        self.show_least = show_least
        self.shown = shown
        self.buttons = buttons
        self.moved = moved or (lambda: None)
        self.bar = ScrollBar()
        self.clicks = Clicks()
        self.rows: Dict[int, Box] = {}      # {row: its box}, where they were drawn last
        if centered:
            self.bar.center(chosen // across)

    # -- the chosen row ---------------------------------------------------------------
    def choose(self, n: int) -> None:
        """Row n (kept to the list) is chosen and brought into view."""
        last = self.count() - 1
        if last < 0:
            return
        self.chosen = clamp(n, 0, last)
        self.bring_into_view()

    def bring_into_view(self) -> None:
        line = self.chosen // self.across
        if self.show_least:
            self.bar.fit(self.shown, -(-self.count() // self.across))
            self.bar.show(line)
        else:
            self.bar.center(line)

    def reveals(self) -> bool:
        """A key is about to act on the chosen row: if it is scrolled out of
        sight, it is only brought back into view (True)."""
        return self.bar.reveals(self.chosen // self.across)

    def page_step(self) -> int:
        """How many rows `PgUp` and `PgDn` move by: the rows shown less one
        (of a grid, its lines), so that one of them stays in view. One rule
        for every list."""
        return max(1, self.bar.shown - 1) * self.across

    # -- keys and the mouse -------------------------------------------------------------
    def key(self, ev: Key) -> bool:
        """The keys that move the chosen row; True if `ev` was one."""
        k = ev.key
        if k in ("Up", "Down"):
            step = self.across
        elif k in ("Left", "Right") and self.across > 1:
            step = 1
        elif k in ("PgUp", "PgDn"):
            step = self.page_step()
        elif k in ("Home", "End"):
            step = self.count()
        else:
            return False
        self.choose(self.chosen + (step if k in ("Down", "Right", "PgDn", "End") else -step))
        self.moved()
        return True

    def row_at(self, x: int, y: int) -> Optional[int]:
        """The row drawn at (x, y), if one is."""
        for n, box in self.rows.items():
            if inside(box, x, y):
                return n
        return None

    def mouse(self, ev, now: int) -> Optional[Tuple[int, bool]]:
        """The wheel and the bar scroll it (None); a press on a row at time
        `now` chooses it: (that row, whether it was a double-click). Else None."""
        if self.bar.mouse(ev):
            return None
        if isinstance(ev, MouseDown) and (self.buttons is None or ev.button in self.buttons):
            return self.press_at(ev.x, ev.y, now)
        return None

    def press_at(self, x: int, y: int, now: int) -> Optional[Tuple[int, bool]]:
        """A press at (x, y) at time `now`: (the row chosen, a double-click?)."""
        n = self.row_at(x, y)
        if n is None:
            return None
        self.chosen = n
        return n, self.clicks.press(n, now)
