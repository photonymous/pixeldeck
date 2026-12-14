"""Input events, already in canvas coordinates.

Defined at the bottom layer so that the platform (which produces them) and
the program (which consumes them) share them without importing each other.

Keys are named by the character they type when they type one (`a`, `A`,
`?`, `]`), so `?` works on every keyboard layout. Other keys have names:
Esc Enter Tab Backspace Del Up Down Left Right PgUp PgDn Home End Space
F1-F12 Alt Shift Ctrl.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, Optional, Tuple

NAMED = {"Esc", "Enter", "Tab", "Backspace", "Del", "Up", "Down", "Left", "Right",
         "PgUp", "PgDn", "Home", "End", "Space", "Alt", "Shift", "Ctrl", "Insert"} | \
        {f"F{n}" for n in range(1, 13)}
MODIFIERS = {"Alt", "Shift", "Ctrl"}
# The keys besides the modifiers whose release the platform reports, as a
# KeyUp, with a held key's auto-repeat told apart: a key that repeats sends
# its press again and again, and its KeyUp once, when it is let go. Space
# previews while held; `+` `-` `=` are the zoom keys with Ctrl, where a
# held key stops at 1x and only a fresh press goes on to the 50% view; `;`
# and `'` are the mouse buttons with the Pencil and Floodfill, held as a
# button is held (with Shift, on many keyboards, they type `:` and `"`);
# `M` is held as a modifier for the Mirror keys, M+H, M+V and M+C.
RELEASED = {"Space", "+", "-", "=", ";", "'", ":", '"', "m", "M"}
HELD_M = {"m", "M"}

LEFT, RIGHT = 1, 3          # the mouse buttons, as events number them


@dataclass(frozen=True)
class Key:
    key: str                         # character typed, or a name from NAMED
    mods: FrozenSet[str] = frozenset()   # "ctrl", "shift", "alt"

    @property
    def ctrl(self) -> bool:
        return "ctrl" in self.mods

    @property
    def shift(self) -> bool:
        return "shift" in self.mods

    @property
    def alt(self) -> bool:
        return "alt" in self.mods

    @property
    def letter(self) -> str:
        """A one-character key as a capital (`x` and `X` are "X"), whatever is
        held; "" for a named key."""
        return self.key.upper() if len(self.key) == 1 else ""

    @property
    def char(self) -> str:
        """The character this key types, or "" for named keys and Ctrl chords."""
        if self.key == "Space":
            return "" if self.ctrl else " "
        if self.key in NAMED or self.ctrl or self.alt:
            return ""
        return self.key


@dataclass(frozen=True)
class KeyUp:
    key: str


@dataclass(frozen=True)
class MouseMove:
    x: int
    y: int
    mods: FrozenSet[str] = frozenset()   # "shift", "ctrl" while they are held


@dataclass(frozen=True)
class MouseDown:
    x: int
    y: int
    button: int = LEFT               # LEFT or RIGHT
    mods: FrozenSet[str] = frozenset()


@dataclass(frozen=True)
class MouseUp:
    x: int
    y: int
    button: int = LEFT


DOUBLE_MS = 400           # a second click this soon after the first,
DOUBLE_PX = 2             # and this near it (canvas pixels), is a double-click


class Clicks:
    """Tells a click from the second (or third) of a run: a press on the
    same thing as the last (`what`: a list's row, an object, a line),
    within DOUBLE_MS of it and, where `at` is given, within DOUBLE_PX of it
    (canvas pixels). Every double-click and triple-click is told so."""

    def __init__(self):
        self.last = None          # (what, when, at, its place in the run) of the last press

    def count(self, what, now: int, at=None, most: Optional[int] = 2) -> int:
        """A press: its place in the run, 1 for a first. After `most` the
        run starts again (a third press after a double-click is a first);
        with `most` None it goes on."""
        last, n = self.last, 1
        if last is not None and last[0] == what and now - last[1] <= DOUBLE_MS and (
                at is None or (abs(at[0] - last[2][0]) <= DOUBLE_PX and abs(at[1] - last[2][1]) <= DOUBLE_PX)):
            n = last[3] + 1 if most is None else last[3] % most + 1
        self.last = (what, now, at, n)
        return n

    def start(self, what, now: int, at=None, n: int = 1) -> None:
        """A press taken as the `n`th of a run, whatever came before."""
        self.last = (what, now, at, n)

    def press(self, row, now: int) -> bool:
        """A press on a list's `row`: True if it is the second of a
        double-click. Every list in a box chooses a row with one click and
        opens it (as Enter does) with two."""
        return self.count(row, now) == 2

    def forget(self) -> None:
        """The next press is a first (a drag is not the first half of a
        double-click; a polygon begun again)."""
        self.last = None


@dataclass(frozen=True)
class Wheel:
    x: int
    y: int
    dy: int                          # +1 = down (toward the user), -1 = up


@dataclass(frozen=True)
class Leave:
    """The pointer left the canvas: out of the window, or into the bars
    beside the canvas (`bars`). In the bars, each movement of the mouse is
    a Leave of its own, so that the pointer there hides when the mouse is
    still, as it does over the canvas. `at` is the pointer's position in
    the bars, in canvas pixels outside the canvas."""
    bars: bool = False
    at: Optional[Tuple[int, int]] = None


@dataclass(frozen=True)
class CloseRequested:
    """The window's close button was pressed: the program is asked to quit
    (and asks about unsaved changes first)."""


@dataclass(frozen=True)
class FocusLost:
    """The window lost the keys (Alt+Tab, a click in another window): a key
    held down will send no release."""
