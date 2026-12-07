"""The QR CODE box, where the user types the text of a QR code and chooses
its error correction level. The QR code on the slide follows each change.

The text is edited in the same way as a text object (editor/textedit.py),
and a long line wraps at a space near the edge of the box. Enter starts a
new line, Ctrl+Z and Ctrl+Y undo and redo one word at a time, and Ctrl+A,
Ctrl+X, Ctrl+C and Ctrl+V work on the selected characters. Tab moves the
keys to the level and back to the text. Enter on the level, Ctrl+Enter
anywhere, or a click outside the box keeps the change as one undo step, and
Esc returns the QR code to what it was. Deleting all of the text deletes the QR code, and a new QR code is
created only when it has text.
"""

from __future__ import annotations

from ..doc.objects import QrCode
from ..edit import clipboard
from ..pixels import qr
from ..pixels.events import LEFT, Key, MouseDown, MouseMove, MouseUp, Wheel
from ..pixels.geom import clamp, inside
from ..pixels.surface import H, W
from ..ui import theme as T
from ..ui.boxtext import (BODY, CHAR_W, FIELD_H, PAD, ROW_H, Grayed, ScrollBar, box_foot, box_panel,
                          fit_hints, fit_moved, font, foot_h, label)
from ..ui.layers import caret_on
from ..ui.parts import Radios
from .dialogs.message import note
from .pickers.base import Picker
from .textedit import TextEdit

COLS, ROWS = 39, 8                 # characters across the text area, and lines shown
AREA_W, AREA_H = COLS * CHAR_W + 9, ROWS * ROW_H + 3
BOX_W = AREA_W + 2 * PAD
NEW_SIZE = 64                      # a new QR code at the right of the slide: the box opens clear of this square
TOO_LONG = "The text on the clipboard does not fit in a QR code at this error correction level. Nothing was pasted."


class QrBox(TextEdit, Picker):
    help_name = help_title = "box.qr"

    def __init__(self, ed, text: str, level: str, apply, done, cancel, new: bool = False):
        super().__init__(ed, ed.app.picker_at(), apply, done, cancel)
        self.new = new
        self.title, self.text = "QR CODE", text
        self.start_editing(len(text))
        self.undos, self.redos = [(text, len(text))], []
        self.levels = Radios(list(qr.LEVELS), qr.LEVELS.index(level), "level", "level", across=True)
        self.on_levels = False           # Tab gave the keys to Error correction
        self.area = (0, 0, 0, 0)         # where the text area was drawn
        self.scroll = ScrollBar()
        self.follow = True               # bring the cursor's line into view at the next draw

    def avoids(self) -> list:
        """A new QR code is not selected, so the box opens clear of the place
        where the new QR code appears."""
        return [self.ed.view.box((W - 8 - NEW_SIZE, (H - NEW_SIZE) // 2, NEW_SIZE, NEW_SIZE))] if self.new else []

    @property
    def level(self) -> str:
        return qr.LEVELS[self.levels.index]

    def chosen(self) -> tuple:
        return self.text, self.level

    def choose_level(self, choose) -> None:
        """`choose()` changes the level, unless the text is too long for it."""
        level = self.levels.index
        choose()
        if not self.fits(self.text):
            self.levels.index = level

    # -- TextEdit ------------------------------------------------------------------------------
    def set_text(self, text: str) -> None:
        self.text = text

    def fits(self, text: str) -> bool:
        return qr.fits(text, self.level)

    def checkpoint(self) -> None:
        self.run = None
        if self.undos[-1][0] != self.text:
            self.undos.append((self.text, self.caret))
            self.redos.clear()

    def undo_redo(self, redo: bool) -> None:
        self.checkpoint()
        if redo and self.redos:
            self.undos.append(self.redos.pop())
        elif not redo and len(self.undos) > 1:
            self.redos.append(self.undos.pop())
        self.text, self.caret = self.undos[-1]
        self.anchor = None

    def rows(self) -> list:
        """(first, one past the last) character of each line shown: each
        line of the text, wrapped after the last space that leaves at most
        COLS characters, or after COLS characters where there is none."""
        out, start = [], 0
        for line in self.text.split("\n"):
            k = 0
            while len(line) - k > COLS:
                cut = line.rfind(" ", k, k + COLS) + 1 or k + COLS
                out.append((start + k, start + cut))
                k = cut
            out.append((start + k, start + len(line)))
            start += len(line) + 1
        return out

    def last_in(self, end: int) -> int:
        """Where the cursor can go at the end of a line shown: the end of a
        line of the text, else the last character before the wrap."""
        return end if end == len(self.text) or self.text[end] == "\n" else end - 1

    def row_of(self, index: int, rows: list) -> int:
        return max(r for r, (first, _end) in enumerate(rows) if first <= index)

    def line_move(self, d: int) -> int:
        rows = self.rows()
        r = self.row_of(self.caret, rows)
        if not 0 <= r + d < len(rows):
            return 0 if d < 0 else len(self.text)
        first, end = rows[r + d]
        return min(first + self.caret - rows[r][0], self.last_in(end))

    def index_at(self, x: int, y: int) -> int:
        rows = self.rows()
        ax, ay = self.area[:2]
        first, end = rows[clamp(self.scroll.first + (y - ay - 2) // ROW_H, 0, len(rows) - 1)]
        return min(first + max(0, (x - ax - 2 + CHAR_W // 2) // CHAR_W), self.last_in(end))

    # -- keys and the mouse ---------------------------------------------------------------------
    def handle(self, ev) -> bool:
        """In the text, Enter, `?` and the other characters are typed. Enter
        on the level and Ctrl+Enter anywhere keep the change, and Esc
        cancels the change."""
        if isinstance(ev, Key) and ev.key == "Esc":
            self.cancel()
        elif isinstance(ev, Key) and ev.key == "Enter" and (ev.ctrl or self.on_levels):
            self.ok()
        elif isinstance(ev, Key):
            self.key(ev)
        elif not self.drag(ev):
            self.mouse(ev)
        return True

    def key(self, ev: Key) -> None:
        before = self.chosen()
        if ev.key == "Tab" and not ev.ctrl:
            self.on_levels = not self.on_levels
        elif self.on_levels:
            self.choose_level(lambda: self.levels.key(ev))
        else:
            self.text_key(ev)
        self.after(before)

    def text_key(self, ev: Key) -> None:
        """A key while the text area has the keys: the clipboard and undo
        with Ctrl, else the keys that type (`TextEdit.edit_key`)."""
        ops, letter = self.ed.objects, ev.letter if ev.ctrl and not ev.alt else ""
        if letter == "A":
            self.select_all()
        elif letter == "C":
            self.copy(ops)
        elif letter == "X":
            self.cut(ops)
        elif letter == "V":
            if not self.paste(clipboard.clean_text(self.ed.app.platform.get_clipboard_text())):
                self.ed.app.stack.push(note(self.ed, "CANNOT PASTE", TOO_LONG, self.help_name))
        elif letter in ("Z", "Y"):
            self.undo_redo(letter == "Y" or ev.shift)
        else:
            self.edit_key(ev)
        self.blink_from = self.ed.app.now

    def after(self, before: tuple) -> None:
        self.follow = True
        if self.chosen() != before:
            self.changed()

    def mouse(self, ev) -> None:
        before = self.chosen()
        if self.scroll.mouse(ev):
            return
        if isinstance(ev, MouseDown) and ev.button == LEFT:
            if not inside(self.box, ev.x, ev.y):
                self.ok()                     # a click outside the box keeps the change
            elif inside(self.area, ev.x, ev.y):
                self.on_levels = False
                self.press_index(self.index_at(ev.x, ev.y), "shift" in ev.mods, (ev.x, ev.y))
            elif self.levels.contains(ev.x, ev.y):
                self.on_levels = True
                self.choose_level(lambda: self.levels.click(ev.x, ev.y))
                self.after(before)
        elif isinstance(ev, MouseMove) and self.dragging:
            self.drag_index(self.index_at(ev.x, ev.y))
        elif isinstance(ev, MouseUp):
            self.dragging = False

    # -- drawing ---------------------------------------------------------------------------------
    def size(self):
        return BOX_W, BODY + AREA_H + 2 * FIELD_H + 2 + foot_h([()])

    def paint(self, c, x: int, y: int):
        """The text area, the bytes used, the level and the keys."""
        w, h = self.size()
        x, y = fit_moved(x, y, w, h)
        box_panel(c, x, y, w, h, self.title)
        self.paint_area(c, x + PAD, y + BODY)
        n = len(self.text.encode("utf-8"))
        status = f"{n} of {qr.capacity(self.level)} bytes, version {qr.version_for(n, self.level)}"
        label(c, x + PAD, y + BODY + AREA_H + 3, status, T.DIM)
        ly = y + BODY + AREA_H + FIELD_H + 2
        label(c, x + PAD, ly + 1, "Error correction", T.TEXT)
        self.levels.draw(c, x + PAD + 72, ly, 0, self.on_levels)
        ok = ("Enter", "ok")
        keys = [ok, ("←→", "level")] if self.on_levels else [Grayed(ok)]       # Enter types a new line here
        keys += [("Tab", "next"), ("Esc", "cancel")]
        box_foot(c, x, y, w, h, [fit_hints(keys, [], w - 2 * PAD)])
        return (x, y, w, h)

    def paint_area(self, c, ax: int, ay: int) -> None:
        """The lines, the selected characters marked and the block cursor."""
        f, lit = font(), not self.on_levels
        self.area = (ax, ay, AREA_W, AREA_H)
        c.fill_rect(ax, ay, AREA_W, AREA_H, T.SEL if lit else T.BACK)
        c.frame(ax, ay, AREA_W, AREA_H, T.EDGE if lit else T.SCROLL_TRACK)
        rows = self.rows()
        if self.follow:
            self.scroll.show(self.row_of(self.caret, rows))
            self.follow = False
        first = self.scroll.fit(ROWS, len(rows))
        chosen = self.selection()
        caret = chosen is None and lit and caret_on(self.blink_from, self.ed.app.now)
        for r, (start, end) in enumerate(rows[first:first + ROWS]):
            ty = ay + 2 + r * ROW_H
            c.text(ax + 2, ty, self.text[start:end], f, T.SEL_TEXT if lit else T.TEXT)
            lo, hi = chosen or ((self.caret, self.caret + 1) if caret else (0, 0))
            lo, hi = max(lo, start), min(hi, self.last_in(end) + 1)
            if lo < hi:                       # the selected characters, or the block cursor, inverted
                cx = ax + 2 + (lo - start) * CHAR_W
                c.fill_rect(cx - (chosen is not None), ty - 1, (hi - lo) * CHAR_W - (chosen is None), 7, T.SEL_TEXT)
                c.text(cx, ty, self.text[lo:hi].replace("\n", " "), f, T.SEL)
        self.scroll.draw(c, ax + AREA_W - 4, ay + 1, AREA_H - 2)


def open_box(ed, obj=None) -> None:
    """The QR CODE box for `obj`, or for a new QR code at the right of the
    current slide, its middle halfway down."""
    s = ed.session
    new_id = obj.id if obj is not None else s.new_id()

    def slide_for(text: str, level: str):
        if obj is not None:
            return s.current.replace_obj(obj.with_code(text, level)) if text else s.current.remove({new_id})
        if not text:
            return s.current
        n = len(qr.matrix(text, level)) + 8
        return s.current.add(QrCode(max(0, W - 8 - n), (H - n) // 2, n, n, text, level, new_id))      # 1x

    def apply(text, level):
        s.set_preview(s.base.with_slide(s.slide_no, slide_for(text, level)))

    def done(text, level):
        s.commit(s.base.with_slide(s.slide_no, slide_for(text, level)), {new_id} if text else ())

    start = (obj.text, obj.level) if obj is not None else ("", "M")
    ed.app.stack.push(QrBox(ed, *start, apply, done, s.cancel_preview, obj is None))
