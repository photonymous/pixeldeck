"""A question or a message in a box, with named choices. It opens in the
middle; its heading drags it, and each kind then opens where it was put."""

from __future__ import annotations

from typing import Callable, Optional, Sequence

from ...pixels.events import LEFT, Key, MouseDown
from ...pixels.geom import inside
from ...ui import theme as T
from ...ui.boxtext import (BODY, CHAR_W, FIELD_H, HELP, PAD, ROW_H, box_foot, box_panel,
                           font, foot_h, label, text_w)
from ...ui.widgets import index_by_hot_letter, parse_hot, wrap
from ..boxes import Dialog

W_ = 140              # its width


class MessageBox(Dialog):
    def __init__(self, ed, title: str, text: str, choices: Sequence[str],
                 on_choice: Callable[[Optional[int]], None], keys, frame=None, mark: str = "",
                 help_name: str = "dialog.message", selected: int = 0):
        super().__init__(ed)
        self.title = self.help_title = title
        self.text, self.choices = text, list(choices)
        self.on_choice = on_choice
        self.keys = keys
        self.frame, self.mark = frame, mark
        self.selected = selected         # the answer Enter gives
        self.help_name = help_name
        self.buttons = []

    def choose(self, n: Optional[int]) -> None:
        self.close()
        self.on_choice(n)

    def cancel(self) -> None:
        self.choose(None)

    def enter(self) -> None:
        self.choose(self.selected)

    def key(self, ev: Key) -> None:
        k = ev.key
        if k in ("Left", "Right", "Tab"):
            back = k == "Left" or (k == "Tab" and ev.shift)
            self.selected = (self.selected + (-1 if back else 1)) % len(self.choices)
        elif ev.char:
            n = index_by_hot_letter(self.choices, ev.char)
            if n is not None:
                self.choose(n)

    def mouse(self, ev) -> None:
        if isinstance(ev, MouseDown) and ev.button == LEFT:
            for n, box in enumerate(self.buttons):
                if inside(box, ev.x, ev.y):
                    self.choose(n)

    def lines(self) -> list:
        """Its text, as the lines it is drawn in."""
        return wrap(self.text, (W_ - 2 * PAD) // CHAR_W)

    def size(self):
        return W_, BODY + len(self.lines()) * ROW_H + 1 + FIELD_H + 1 + foot_h([self.keys])

    def draw(self, c, ctx=None) -> None:
        """The question or the message, and the choices, each named with its
        own letter. It is in the middle of the screen, or where it was put
        once it has been moved."""
        w, h = self.size()
        x, y = self.corner(c, w, h)
        box_panel(c, x, y, w, h, self.title, mark=self.mark, mark_color=self.frame, frame=self.frame, frosted=True)
        f = font()
        cy = y + BODY
        for line in self.lines():
            c.text(x + PAD, cy, line, f, T.TEXT)
            cy += ROW_H
        cy += 1
        bx = x + PAD
        self.buttons = []
        for n, choice in enumerate(self.choices):
            bw = text_w(parse_hot(choice)[0]) + 7
            if n == self.selected:
                c.fill_rect(bx, cy, bw, FIELD_H, T.SEL)
                label(c, bx + PAD, cy + 2, choice, T.SEL_TEXT)
            else:
                c.frame(bx, cy, bw, FIELD_H, T.EDGE)
                label(c, bx + PAD, cy + 2, choice)
            self.buttons.append((bx, cy, bw, FIELD_H))
            bx += bw + 4
        box_foot(c, x, y, w, h, [self.keys])
        self.box = (x, y, w, h)


def ask_unsaved(ed, filename: str, then: Callable[[str], None]) -> MessageBox:
    """New deck, Open and Quit with unsaved changes: Save, Discard or Cancel."""
    def chosen(n):
        then({0: "save", 1: "discard"}.get(n, "cancel"))
    return MessageBox(ed, "UNSAVED CHANGES",
                      f"{filename} has unsaved changes. Save them first?",
                      ["&Save", "&Discard", "&Cancel"], chosen,
                      [("←→", "choose"), ("Enter", "ok"), HELP], help_name="dialog.unsaved")


def ask_replace(ed, filename: str, then: Callable[[], None], count: int = 1) -> MessageBox:
    """Saving over a file that already exists: Replace or Cancel. Cancel is
    the answer Enter gives, so a file is never replaced by a stray key.
    `count`: how many of the files about to be written already exist, when
    it is more than this one (all slides as PNGs): asked once for all, the
    first of them named."""
    def chosen(n):
        if n == 0:
            then()
    if count == 1:
        title, text = "REPLACE FILE", f"{filename} already exists. Replace it?"
    else:
        others = count - 1
        title = "REPLACE FILES"
        text = f"{filename} and {others} other file{'s' if others > 1 else ''} already exist. Replace them?"
    return MessageBox(ed, title, text,
                      ["&Replace", "&Cancel"], chosen, [("←→", "choose"), ("Enter", "ok"), HELP],
                      help_name="dialog.replace", selected=1)


def error(ed, title: str, text: str) -> MessageBox:
    """Something went wrong: what, and what it means for the open deck."""
    return MessageBox(ed, title, text, ["&OK"], lambda n: None, [("Enter", "ok"), HELP],
                      frame=T.ALERT, mark="!", help_name="dialog.error")


def note(ed, title: str, text: str, help_name: str = "dialog.message") -> MessageBox:
    """Nothing went wrong, but what was asked for could not be done here:
    says why, in a plain box."""
    return MessageBox(ed, title, text, ["&OK"], lambda n: None, [("Enter", "ok"), HELP],
                      help_name=help_name)
