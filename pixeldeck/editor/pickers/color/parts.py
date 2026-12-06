"""The color chooser's parts (ui/parts.py): the rectangle, the two strips,
the row of values, the drawing colors' squares and the swatches."""

from __future__ import annotations

from ....ui.boxtext import hints
from ....ui.parts import Part
from .layout import CUSTOM, NONE_CHANNEL, ROWS, SW, SWATCHES, SW_STEP, hs_box, strip_box, swatch_spot
from .model import hue_at, level_at


class Dragged(Part):
    """A part a click sets and a drag goes on setting (`track`), wherever
    the pointer goes until it is let go."""

    def __init__(self, picker):
        super().__init__()
        self.picker = picker

    def click(self, x: int, y: int) -> None:
        self.picker.dragging = self
        self.track(x, y)

    def track(self, x: int, y: int) -> None:
        raise NotImplementedError


class HSField(Dragged):
    """The hue and saturation rectangle: Left and Right change the hue,
    Up and Down the saturation (16 at a time with Shift); a click or a drag
    sets both, the edges reaching 0 and the most. At brightness 0, a change
    here also sets the brightness to the maximum, because no hue or
    saturation shows in black."""

    name = "field"
    hints = (("←→", "hue"), ("↑↓", "saturation"))

    def key(self, ev) -> bool:
        h, s, v = self.picker.hsv()
        v = v or 255
        step = 16 if ev.shift else 1
        if ev.key in ("Left", "Right"):
            self.picker.set_hsv(h + (step if ev.key == "Right" else -step), s, v)
        elif ev.key in ("Up", "Down"):
            self.picker.set_hsv(h, s + (step if ev.key == "Up" else -step), v)
        else:
            return False
        return True

    def track(self, x: int, y: int) -> None:
        bx, by, _w, _h = hs_box(*self.picker.box[:2])
        self.picker.set_hsv(hue_at(x - bx), level_at(y - by), self.picker.hsv()[2] or 255)


class Strip(Dragged):
    """The brightness strip (0) or the alpha strip (1): Up and Down move it
    (16 at a time with Shift); a click or a drag sets it."""

    def __init__(self, picker, n: int):
        super().__init__(picker)
        self.n = n
        self.name = ("brightness", "alpha")[n]
        self.hints = (("↑↓", self.name),)

    def level(self) -> int:
        return self.picker.hsv()[2] if self.n == 0 else self.picker.color[3]

    def put(self, v: int) -> None:
        p = self.picker
        if self.n == 0:
            h, s, _v = p.hsv()
            p.set_hsv(h, s, v)
        else:
            p.set_channel_value(3, v)

    def key(self, ev) -> bool:
        if ev.key not in ("Up", "Down"):
            return False
        step = 16 if ev.shift else 1
        self.put(self.level() + (step if ev.key == "Up" else -step))
        return True

    def track(self, x: int, y: int) -> None:
        self.put(level_at(y - strip_box(*self.picker.box[:2], self.n)[1]))


class Values(Part):
    """The row of R, G, B and A boxes, and after them the no color swatch:
    Left and Right choose one, Up and Down change a box (16 at a time with
    Shift), Space on the swatch sets no color; a digit, or a click on a
    box, starts typing a number in it (`ColorPicker.start_value`)."""

    name = "values"

    def __init__(self, picker):
        super().__init__()
        self.picker = picker

    @property
    def hints(self):
        if self.picker.channel == NONE_CHANNEL:
            return (("←→", "channel"), ("Space", "none"))
        return (("←→", "channel"), ("↑↓", "value"))

    def key(self, ev) -> bool:
        p, k = self.picker, ev.key
        if k in ("Left", "Right"):
            p.channel = (p.channel + (1 if k == "Right" else -1)) % (NONE_CHANNEL + 1)
        elif p.channel == NONE_CHANNEL:
            if k != "Space" and ev.char != " ":
                return k in ("Up", "Down")       # nothing to step on the swatch
            p.no_color()
        elif k in ("Up", "Down"):
            step = 16 if ev.shift else 1
            p.set_channel_value(p.channel, p.mixed()[p.channel] + (step if k == "Up" else -step))
        else:
            return False
        return True


class Pair(Part):
    """The drawing colors' two squares (`ColorPicker`, "pair"): Left or Up
    rings the foreground, Right or Down the background, which the keys
    then change (N, the other parts' arrows)."""

    name = "pair"
    hints = (("←→", "fore/back"),)

    def __init__(self, picker):
        super().__init__()
        self.picker = picker

    def key(self, ev) -> bool:
        if ev.key in ("Left", "Up", "Right", "Down"):
            self.picker.select(0 if ev.key in ("Left", "Up") else 1)
            return True
        return False


class Swatches(Part):
    """The two rows of swatches (ROWS), sixteen slots each: Left and Right
    go along a row, Home and End to its first and last slot, and Up and
    Down from row to row; a click takes a color.
    In the custom row the arrows and a click choose the slot being edited
    (`ColorPicker.editing`, `ColorPicker.take_slot`), empty or not, and the
    keys come back to it after a Tab away."""

    name = "swatches"
    hints = (("←→", "color"), ("↑↓", "row"))

    def __init__(self, picker):
        super().__init__()
        self.picker = picker
        self.row = 0                     # an index of ROWS
        self.index = -1                  # nothing taken until an arrow is pressed

    def gained(self, now: int) -> None:
        """The keys come back to the custom slot being edited, if one is,
        so that nothing need be crossed (and taken) to reach it again."""
        editing = self.picker.editing
        if editing is not None:
            self.row, self.index = CUSTOM, editing
        else:
            self.index = -1

    def key(self, ev) -> bool:
        k = ev.key
        if k in ("Left", "Right"):
            self.index += 1 if k == "Right" else -1
        elif k in ("Up", "Down"):
            self.row = (self.row + (1 if k == "Down" else -1)) % len(ROWS)
            self.index = max(self.index, 0)
        elif k in ("Home", "End"):
            count = SWATCHES if self.row == CUSTOM else len(self.picker.colors()[self.row])
            self.index = 0 if k == "Home" else count - 1
        else:
            return False
        row = self.picker.colors()[self.row]
        if self.row == CUSTOM:               # every slot, empty or not
            self.index %= SWATCHES
            self.picker.take_slot(self.row, self.index)
        elif row:
            self.index %= len(row)
            self.picker.take_slot(self.row, self.index)
        else:
            self.index = -1
        return True

    def at(self, x: int, y: int):
        """(row, index) of the slot at (x, y), or None."""
        bx, by, _w, _h = self.picker.box
        for r in range(len(ROWS)):
            for n in range(SWATCHES):
                sx, sy = swatch_spot(bx, by, r, n)
                if sx - 1 <= x < sx - 1 + SW_STEP and sy - 1 <= y < sy + SW + 1:
                    return r, n
        return None

    def click(self, x: int, y: int) -> None:
        slot = self.at(x, y)
        if slot is not None:
            self.row, self.index = slot
            self.picker.take_slot(*slot, click=True)
