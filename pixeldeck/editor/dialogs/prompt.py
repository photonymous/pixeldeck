"""A small box asking for one line of text (a slide's title, a frame's time).
The thing being named follows as each key is pressed. It may also have a
checkbox (a slide title's Show on the slide), which the thing follows too.

Its line and its checkbox are parts (ui/parts.py): Tab moves the keys
between them, the one that has them is blue, and either takes a click.
"""

from __future__ import annotations

from typing import Callable, Optional

from ...pixels.events import LEFT, Key, MouseDown
from ...ui.parts import Checkbox, Parts, TextInput
from ...ui.boxtext import BODY, FIELD_H, HELP, PAD, box_foot, box_panel, fit_hints, fit_moved, foot_h
from ..boxes import Dialog, HoldsParts
from ..pickers.base import Picker

W_ = 124              # the box without a checkbox; with one it is wide enough for its keys
W_CHECK = 160


def digits_only(text: str, ch: str) -> bool:
    """A number of milliseconds: digits, at most five."""
    return ch.isdigit() and len(text) < 5


class Prompt(HoldsParts, Picker):
    help_name = "slide.title"

    def __init__(self, ed, title: str, value: str, on_change: Callable, done: Callable,
                 cancel: Callable, digits: bool = False, help_name: str = "",
                 check: Optional[str] = None, ticked: bool = False):
        super().__init__(ed, None, on_change, done, cancel)
        self.title = self.help_title = title
        self.text = TextInput(value, allow=digits_only if digits else None, now=ed.app.now)
        self.checkbox = Checkbox(check, ticked) if check else None
        self.parts = Parts([self.text, self.checkbox], ed.app.now)
        if help_name:
            self.help_name = help_name

    @property
    def value(self) -> str:
        return self.text.value

    @property
    def ticked(self) -> bool:
        return bool(self.checkbox and self.checkbox.on)

    def chosen(self) -> tuple:
        return (self.value, self.ticked) if self.checkbox else (self.value,)

    help_at = Dialog.help_at                  # under the box

    def key(self, ev: Key) -> None:
        before, now = self.chosen(), self.ed.app.now
        self.parts.key(ev, now)
        if self.chosen() != before:
            self.changed()

    def mouse(self, ev) -> None:
        if isinstance(ev, MouseDown) and ev.button == LEFT:
            before = self.chosen()
            self.parts.click(ev.x, ev.y, self.ed.app.now)
            if self.chosen() != before:
                self.changed()

    def size(self):
        bottom = BODY + FIELD_H + 1 + (FIELD_H + 2 if self.checkbox else 0)
        return W_CHECK if self.checkbox else W_, bottom + foot_h([()])

    def paint(self, c, x: int, y: int):
        """The title, the line, the checkbox if there is one, and the keys of
        whichever part has them."""
        w, h = self.size()
        field_y = BODY
        x, y = fit_moved(x, y, w, h)
        box_panel(c, x, y, w, h, self.title)
        self.text.draw(c, x + PAD, y + field_y, w - 2 * PAD, self.parts.lit(self.text), self.ed.app.now)
        if self.checkbox:
            self.checkbox.draw(c, x + PAD, y + field_y + FIELD_H + 3, w - 2 * PAD, self.parts.lit(self.checkbox))
        keys = [("Enter", "ok")] + [k for k in self.parts.hints() if k[0] != "←→"]
        box_foot(c, x, y, w, h, [fit_hints(keys, [("Esc", "cancel"), HELP], w - 2 * PAD)])
        return (x, y, w, h)
