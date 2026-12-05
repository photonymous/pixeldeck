"""The parts of a dialog, and the one rule they all keep.

A dialog that has more than one thing to work in (a name and a folder list,
a scale, a choice of format, a checkbox, color sliders and swatches) holds
them as `Parts`. The rule, everywhere:

* Tab moves the keys to the next part (Shift+Tab to the one before).
* The part that has the keys is shown in the blue of whatever has the keys
  (`lit`), and it alone takes the arrow keys and the rest.
* A click on a part gives it the keys and is that part's to handle.
* The keys the part takes are the ones the dialog's hint line shows.

What the dialog does with Enter, Esc and `?` stays the dialog's own. The
ready-made parts here are the ones dialogs share: a line to type in
(`TextInput`), a number stepped up and down (`Stepper`), radio buttons
(`Radios`) and a checkbox (`Checkbox`). A dialog with a part of its own (a
folder list, color sliders) writes a `Part` for it.

They are drawn in a box's words (`boxtext`): Nano 3x5, a row FIELD_H high.
"""

from __future__ import annotations

from typing import Callable, List, Optional, Sequence, Tuple

from ..pixels.events import Key
from ..pixels.geom import Box, clamp, inside
from . import theme as T
from .layers import caret_on
from .boxtext import FIELD_H, TICK, font, label, parse_hot, text_field, text_w

ARROWS = ("Up", "Down", "Left", "Right")


class Part:
    """One thing in a dialog to work in. `box` is where it was last drawn,
    so a click can find it; `hints` the keys it takes while it has them."""

    name = ""
    hints: Sequence[Tuple[str, str]] = ()
    blink_from: Optional[int] = None    # a blinking cursor's clock, for a part that shows one

    def __init__(self):
        self.box: Optional[Box] = None
        self.boxes: List[Box] = []      # more places a click finds it (radio rows, - and +)

    def key(self, ev: Key) -> bool:
        """The keys while it has them. True if the key was its."""
        return False

    def click(self, x: int, y: int) -> None:
        """A click on it (it has the keys already)."""

    def gained(self, now: int) -> None:
        """It has just been given the keys."""

    def touched(self, now: int) -> None:
        """A key reached it while it has the keys (a cursor shows at once)."""

    def contains(self, x: int, y: int) -> bool:
        return any(b is not None and inside(b, x, y) for b in [self.box] + self.boxes)


class Parts:
    """A dialog's parts, in Tab order; the first has the keys at first."""

    def __init__(self, parts: Sequence[Part], now: int = 0):
        self.parts = [p for p in parts if p is not None]
        self.at = 0
        self.now = now
        if self.parts:
            self.parts[0].gained(now)

    @property
    def focus(self) -> Part:
        return self.parts[self.at]

    def lit(self, part: Part) -> bool:
        """Does this part have the keys (and so show blue)?"""
        return part is self.focus

    def give(self, part: Part, now: int) -> None:
        self.at = self.parts.index(part)
        part.gained(now)

    def key(self, ev: Key, now: int) -> bool:
        """Tab moves on; anything else is the focused part's. True if used.
        Either way the part that has the keys then is `touched`: its cursor
        shows while keys are typed."""
        if ev.key == "Tab" and not ev.ctrl:
            if len(self.parts) > 1:
                step = -1 if ev.shift else 1
                self.give(self.parts[(self.at + step) % len(self.parts)], now)
            used = True
        else:
            used = self.focus.key(ev)
        self.focus.touched(now)
        return used

    def click(self, x: int, y: int, now: int) -> bool:
        """A click on a part gives it the keys and is its. True if one was hit."""
        for part in self.parts:
            if part.contains(x, y):
                if part is not self.focus:
                    self.give(part, now)
                part.click(x, y)
                return True
        return False

    def hints(self) -> List[Tuple[str, str]]:
        """The keys the focused part takes, then Tab if there is somewhere to go."""
        out = list(self.focus.hints)
        if len(self.parts) > 1:
            out.append(("Tab", "next"))
        return out

    @property
    def blink_from(self) -> Optional[int]:
        """The focused part's cursor clock, if it shows a cursor."""
        return self.focus.blink_from


# ---------------------------------------------------------------------------
# The parts dialogs share
# ---------------------------------------------------------------------------
class TextInput(Part):
    """A line to type in: characters go in at the cursor, Left and Right
    move it, Home and End go to the ends, Backspace and Del delete. A click
    puts the cursor where it lands. The cursor blinks, and shows steadily
    while keys are typed. `allow(text, char)` says whether a character may
    go in; `suffix` is shown after the text, dim, and never typed."""

    hints = (("←→", "cursor"),)

    def __init__(self, value: str = "", name: str = "text", suffix: str = "",
                 allow: Optional[Callable[[str, str], bool]] = None, now: int = 0):
        super().__init__()
        self.name = name
        self.value = value
        self.caret = len(value)
        self.suffix = suffix
        self.allow = allow or (lambda text, ch: True)
        self.blink_from = now

    def set(self, value: str) -> None:
        self.value, self.caret = value, len(value)

    def gained(self, now: int) -> None:
        self.blink_from = now

    def key(self, ev: Key) -> bool:
        v, at, k = self.value, self.caret, ev.key
        if k in ("Left", "Right"):
            self.caret = clamp(at + (1 if k == "Right" else -1), 0, len(v))
        elif k in ("Home", "End"):
            self.caret = 0 if k == "Home" else len(v)
        elif k == "Backspace":
            if at:
                self.value, self.caret = v[:at - 1] + v[at:], at - 1
        elif k == "Del":
            self.value = v[:at] + v[at + 1:]
        elif ev.char and not ev.ctrl and len(ev.char) == 1 and self.allow(v, ev.char):
            self.value, self.caret = v[:at] + ev.char + v[at:], at + 1
        else:
            return False
        return True

    def touched(self, now: int) -> None:
        """A key reached it: the cursor shows at once."""
        self.blink_from = now

    def click(self, x: int, y: int) -> None:
        if self.box is not None:
            fx = self.box[0] + 2
            self.caret = min(range(len(self.value) + 1),
                             key=lambda i: abs(fx + text_w(self.value[:i]) - x))

    def draw(self, c, x: int, y: int, w: int, lit: bool, now: int) -> None:
        self.box = (x, y, w, FIELD_H)
        text_field(c, x, y, w, self.value, self.suffix, active=lit,
                   caret=caret_on(self.blink_from, now), at=self.caret)


class Stepper(Part):
    """A whole number from `lo` to `hi`: the arrows step it (Up and Right
    up), and so do clicks on its - and +."""

    hints = (("↑↓", "change"),)

    def __init__(self, value: int, lo: int, hi: int, label: str, name: str = "stepper"):
        super().__init__()
        self.name, self.value, self.lo, self.hi, self.label = name, value, lo, hi, label
        self.hints = (("↑↓", label.lower()),)

    def step(self, d: int) -> None:
        self.value = clamp(self.value + d, self.lo, self.hi)

    def key(self, ev: Key) -> bool:
        if ev.key not in ARROWS:
            return False
        self.step(1 if ev.key in ("Up", "Right") else -1)
        return True

    def click(self, x: int, y: int) -> None:
        minus, plus = self.boxes
        if inside(minus, x, y):
            self.step(-1)
        elif inside(plus, x, y):
            self.step(1)

    def draw(self, c, x: int, y: int, w: int, lit: bool, shown: Optional[str] = None) -> None:
        """LABEL  -  value  +, the row blue while it has the keys; the text at y."""
        f = font()
        self.box = (x - 2, y - 2, w + 2, FIELD_H)
        if lit:
            c.fill_rect(*self.box, T.SEL)
        ink = T.SEL_TEXT if lit else T.TEXT
        c.text(x, y, self.label, f, ink if lit else T.DIM)
        minus, plus = (x + 28, y - 2, 7, FIELD_H), (x + w - 7, y - 2, 7, FIELD_H)
        value = shown if shown is not None else str(self.value)
        step_marks(c, minus, plus, y, value, self.value > self.lo, self.value < self.hi, ink,
                   T.SEL_TEXT if lit else T.FRONT)
        self.boxes = [minus, plus]


def step_marks(c, minus, plus, ty: int, shown: str, down: bool, up: bool, ink, value_ink) -> None:
    """A value stepped up and down: the - in the box `minus` and the + in
    `plus` (gray where it can go no further: `down`, `up` false), and the
    value `shown` centered between them, the text at row ty."""
    f = font()
    c.text(minus[0] + 2, ty, "-", f, ink if down else T.DIM)
    c.text(plus[0] + 2, ty, "+", f, ink if up else T.DIM)
    mid = (minus[0] + minus[2] + plus[0]) // 2
    c.text(mid - text_w(shown) // 2, ty, shown, f, value_ink)


def tick_box(c, x: int, y: int, on: bool, ink, tick_ink) -> None:
    """A check box: its TICK square at (x, y) in `ink`, ticked when `on`."""
    c.frame(x, y, TICK, TICK, ink)
    if on:
        c.text(x + 1, y + 1, "✓", font(), tick_ink)


class Radios(Part):
    """One of several, as radio buttons a row each (or side by side, with
    `across`): the arrows choose, and so does a click on one. Side by side,
    only Left and Right choose, so Up and Down are left to the dialog. A
    label may mark its hot letter with '&', shown in yellow."""

    hints = (("↑↓", "choose"),)

    def __init__(self, labels: Sequence[str], index: int = 0, name: str = "radios",
                 hint: str = "choose", across: bool = False):
        super().__init__()
        self.name, self.labels, self.index = name, list(labels), index
        self.across = across
        self.hints = (("←→" if across else "↑↓", hint),)

    def width(self) -> int:
        """How wide the buttons are side by side."""
        return sum(10 + text_w(parse_hot(t)[0]) + 6 for t in self.labels) - 6

    def key(self, ev: Key) -> bool:
        if ev.key not in (("Left", "Right") if self.across else ARROWS):
            return False
        step = 1 if ev.key in ("Down", "Right") else -1
        self.index = (self.index + step) % len(self.labels)
        return True

    def click(self, x: int, y: int) -> None:
        for n, box in enumerate(self.boxes):
            if inside(box, x, y):
                self.index = n

    def draw(self, c, x: int, y: int, w: int, lit: bool) -> None:
        if self.across:
            self.draw_across(c, x, y, lit)
            return
        f = font()
        self.boxes = []
        for n, text in enumerate(self.labels):
            ry = y + n * FIELD_H
            box = (x - 2, ry - 1, w + 2, FIELD_H)
            if lit:
                c.fill_rect(*box, T.SEL)
            ink = T.SEL_TEXT if lit else T.TEXT
            radio(c, x, ry, n == self.index, ink, T.SEL_TEXT if lit else T.FRONT)
            c.text(x + 10, ry + 1, text, f, ink)
            self.boxes.append(box)
        self.box = None

    def draw_across(self, c, x: int, y: int, lit: bool) -> None:
        """The buttons side by side on one row, blue across them while lit."""
        self.boxes = []
        if lit:
            c.fill_rect(x - 2, y - 1, self.width() + 4, FIELD_H, T.SEL)
        ink = T.SEL_TEXT if lit else T.TEXT
        for n, text in enumerate(self.labels):
            bw = 10 + text_w(parse_hot(text)[0])
            radio(c, x, y, n == self.index, ink, T.SEL_TEXT if lit else T.FRONT)
            label(c, x + 10, y + 1, text, ink)
            self.boxes.append((x - 2, y - 1, bw + 4, FIELD_H))
            x += bw + 6
        self.box = None


class Checkbox(Part):
    """On or off: Space or an arrow toggles it, and so does a click."""

    def __init__(self, label: str, on: bool, name: str = "check"):
        super().__init__()
        self.name, self.label, self.on = name, label, on
        self.hints = (("Space", label.split()[0].lower()),)

    def key(self, ev: Key) -> bool:
        if ev.key in ("Space",) + ARROWS or ev.char == " ":
            self.on = not self.on
            return True
        return False

    def click(self, x: int, y: int) -> None:
        self.on = not self.on

    def draw(self, c, x: int, y: int, w: int, lit: bool) -> None:
        self.box = (x - 2, y - 1, w + 2, FIELD_H)
        if lit:
            c.fill_rect(*self.box, T.SEL)
        ink = T.SEL_TEXT if lit else T.TEXT
        tick_box(c, x, y, self.on, ink, T.SEL_TEXT if lit else T.FRONT)
        c.text(x + 10, y + 1, self.label, font(), ink)


def radio(c, x: int, y: int, on: bool, ink, dot) -> None:
    """A radio button for a row whose text is at y + 1: a 7 px square,
    with a dot when it is the one chosen."""
    c.frame(x, y, TICK, TICK, ink)
    if on:
        c.fill_rect(x + 2, y + 2, 3, 3, dot)
