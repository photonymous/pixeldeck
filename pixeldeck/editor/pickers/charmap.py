"""The character map: every character of the text's own font, drawn in that
font. Enter types the highlighted one; the map stays open for the next."""

from __future__ import annotations

from typing import Callable

from ...pixels import font as fonts
from ...pixels.events import Key
from ...pixels.surface import W as SCREEN_W
from ...ui import theme as T
from ...ui.boxtext import BODY, HELP, PAD, box_foot, box_panel, fit_moved, font, foot_h
from ...ui.listview import ListView
from .base import Picker

COLS, ROWS = 24, 3


def layout(font_key: str):
    font = fonts.font(font_key)
    chars = font.characters()
    cw = max(font.glyph(ch)[0] for ch in chars) + 3
    ch_h = font.line_h + 3
    return font, chars, cw, ch_h


def columns(font_key: str) -> int:
    """How many characters a row of the map holds: COLS, or as many as fit
    on the screen (a wide font's cells are wide)."""
    cw = layout(font_key)[2]
    return max(1, min(COLS, (SCREEN_W - 2 - 13) // cw))


KEYS = [[("Arrows", "move"), ("Enter", "insert")], [("PgUp/PgDn", "page"), ("type", "jump")],
        [("Esc", "close"), HELP]]
TOP = BODY - 1                    # the grid's cells start a row below, at BODY


class CharMap(Picker):
    help_name = "edit.char_map"
    help_title = "CHARACTER MAP"

    def __init__(self, ed, font_key: str, current: str, at, type_char: Callable):
        super().__init__(ed, at)
        self.font_key = font_key
        self.face, self.chars, self.cw, self.ch_h = layout(font_key)    # the font never changes
        self.cols = columns(font_key)
        self.list = ListView(lambda: len(self.chars), self.chars.index(current) if current in self.chars else 0,
                             across=self.cols, buttons=None, moved=self.moved)    # its characters
        self.loose = None            # a character set from outside the font, until the highlight moves
        self.type_char = type_char

    bar = property(lambda self: self.list.bar, doc="Its scroll bar, by rows of characters.")
    n = property(lambda self: self.list.chosen, doc="The highlighted character's place.")

    @property
    def current(self) -> str:
        """The highlighted character (what Enter types)."""
        return self.loose if self.loose is not None else self.chars[self.n]

    @current.setter
    def current(self, ch: str) -> None:
        if ch in self.chars:
            self.list.chosen, self.loose = self.chars.index(ch), None
        else:
            self.loose = ch

    def moved(self) -> None:
        self.loose = None

    @property
    def cells(self) -> dict:
        """{character: its cell}, where they were drawn."""
        return {self.chars[n]: box for n, box in self.list.rows.items()}

    def enter(self) -> None:
        """Enter types the highlighted character; the map stays open. One
        scrolled out of sight is brought back into view first."""
        if self.loose is None and self.list.reveals():
            return
        self.type_char(self.current)

    def key(self, ev: Key) -> None:
        if not self.list.key(ev) and ev.char in self.chars:
            self.list.choose(self.chars.index(ev.char))
            self.loose = None

    def mouse(self, ev) -> None:
        """A click chooses a character, a double-click types it (as Enter
        does); the wheel and the bar scroll the rows."""
        hit = self.list.mouse(ev, self.ed.app.now)
        if hit is not None:
            self.loose = None
        if hit is not None and hit[1]:
            self.type_char(self.chars[hit[0]])

    def size(self):
        bottom = TOP + ROWS * self.ch_h + 2      # the rule above the keys
        return self.cols * self.cw + 13, bottom + foot_h(KEYS)

    def paint(self, c, x: int, y: int):
        """The rows of characters it is scrolled to, the highlighted one blue."""
        face, chars, cw, ch_h, cols, at = self.face, self.chars, self.cw, self.ch_h, self.cols, self.n
        first = self.bar.fit(ROWS, -(-len(chars) // cols))
        w, h = self.size()
        x, y = fit_moved(x, y, w, h)
        box_panel(c, x, y, w, h, "CHARACTERS", right="U+%04X  %d/%d" % (ord(chars[at]), at + 1, len(chars)))
        self.list.rows = {}
        for n in range(first * cols, min(len(chars), (first + ROWS) * cols)):
            cx = x + PAD + (n % cols) * cw
            cy = y + TOP + 1 + (n // cols - first) * ch_h
            is_sel = n == at
            if is_sel:
                c.fill_rect(cx, cy, cw, ch_h, T.SEL)
            gw = face.glyph(chars[n])[0]
            c.text(cx + (cw - gw) // 2, cy + 2, chars[n], face, T.SEL_TEXT if is_sel else T.TEXT)
            self.list.rows[n] = (cx, cy, cw, ch_h)
        self.bar.draw(c, x + w - 5, y + TOP + 1, ROWS * ch_h)
        box_foot(c, x, y, w, h, KEYS)
        return (x, y, w, h)
