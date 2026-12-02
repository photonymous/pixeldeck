"""Text: click, a block cursor blinks, type.

Enter starts a new line in the same text; Backspace at the start of a line
joins it to the line before. Esc or a click elsewhere finishes, and leaves
the text selected. A text with nothing typed in it is not kept. Undo takes
back a word at a time, and typing carries on after it.

Shift with the arrow keys, Home and End selects characters, from where the
cursor was. A click in the text puts the cursor on the character clicked;
Shift+click selects from the cursor to there, a drag selects the characters
dragged over, a double-click a word and a triple-click the whole text.
Typing replaces what is selected; Backspace and Del remove it.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Optional, Tuple

from ...doc import pdeck
from ...doc.objects import Text
from ...doc.objects.base import TEXT
from ...doc.render import render_slide
from ...pixels.events import LEFT, Clicks
from ...pixels.geom import inside
from ...ui.layers import caret_on
from ..aim import Aim
from ..editing import Editing
from ..marks import caret_at, caret_end
from ..marks import caret_on as caret_on_cell
from .base import Tool

# A press this near the text being typed (slide pixels) is a press in it.
TEXT_REACH = 2


class TextTool(Tool):
    name, label, shortcut = "text", "&Text", "T"
    readout, help = "TEXT", "tool.text"
    makes = Text
    pointer_kind = "text"

    def down(self, ed, x, y, ev):
        obj = ed.hit(x, y)
        if obj is not None and TEXT in obj.props():
            ed.step_in(obj, (x, y), ev)       # the cursor where the text is clicked
            return
        ed.new_text(x, y)

    def hover(self, ed, x, y):
        """The text pointer. Over a text object that a click would type in
        (`down`), the aim also names that text object, which the hover strobe
        marks, just as the Select tool marks the object a click would
        select."""
        obj = ed.hit(*ed.view.to_slide(x, y))
        return Aim(self.pointer_kind, target=obj if obj is not None and TEXT in obj.props() else None)


def upright(text: Text) -> Text:
    """A rotated or mirrored text as it is shown while typed in."""
    return replace(text, angle=0, flip=False) if text.is_rotated else text


def rotated_again(text: Text, origin: Text) -> Optional[Text]:
    """The text as it is kept: rotated as it was. A text with nothing typed in
    it is not kept."""
    if text.text == "":
        return None
    return replace(text, angle=origin.angle, flip=origin.flip)


class Typing(Editing):
    """A text being typed or edited (editor/editing.py): where the cursor
    is, and where the undo steps fall.

    The text is the session's working object (edit/session.py): rotated or
    mirrored text is shown upright while it is typed in, and kept rotated in
    every undo step and when typing ends. Changes become undo steps a word
    at a time: a step ends where a new word starts, where typing turns into
    deleting or back, and where the cursor is moved.
    """

    def __init__(self, ed, obj: Text, caret: int):
        self.ed = ed
        self.slide = ed.session.slide_no
        self.caret = caret
        self.anchor: Optional[int] = None    # the other end of the selected characters, if any
        self.run = None                      # "type" or "delete": what the step is doing
        self.blink_from = ed.app.now
        self.dragging = False                # the mouse is selecting characters
        self.clicks = Clicks()               # a press's place in a run: a double-click, a triple-click
        ed.session.begin_working(obj, upright, rotated_again)

    @property
    def obj(self) -> Optional[Text]:
        return self.ed.session.working

    @property
    def id(self):
        return self.obj.id if self.obj is not None else None

    def set_obj(self, obj: Text) -> None:
        self.ed.session.set_working(obj)

    # -- the selected characters -------------------------------------------------------------
    def selection(self) -> Optional[Tuple[int, int]]:
        """(first, one past the last) of the selected characters, or None."""
        if self.anchor is None or self.anchor == self.caret:
            return None
        return min(self.anchor, self.caret), max(self.anchor, self.caret)

    def move_to(self, caret: int, selecting: bool) -> None:
        """Move the cursor. With Shift the characters passed over are
        selected, from where the cursor was when Shift was first used;
        without it nothing is selected any more."""
        if not selecting:
            self.anchor = None
        elif self.anchor is None:
            self.anchor = self.caret
        self.caret = caret
        self.run = None

    def select_all(self) -> None:
        self.anchor, self.caret = 0, len(self.obj.text)
        self.run = None

    def selected_text(self) -> str:
        chosen = self.selection()
        return self.obj.text[chosen[0]:chosen[1]] if chosen else ""

    def paste(self, text: str) -> bool:
        """Text from the clipboard, typed at the cursor (in place of the
        selected characters) as one undo step of its own. The result is
        False if the text was not added because the text object would be
        too large (`edit`)."""
        if not text:
            return True
        self.checkpoint()
        added = self.put("paste", text)
        self.blink_from = self.ed.app.now
        return added

    def put(self, kind: str, new: str) -> bool:
        """Put `new` in place of the selected characters, or at the cursor.
        The result is False if the text was not added (`edit`)."""
        text = self.obj.text
        lo, hi = self.selection() or (self.caret, self.caret)
        replacing = hi > lo
        new_word = replacing or (new[:1] and not new[0].isspace() and lo > 0 and text[lo - 1].isspace())
        if not self.edit(kind, text[:lo] + new + text[hi:], lo + len(new), bool(new_word)):
            return False                         # the selected characters remain selected
        self.anchor = None
        return True

    # -- the mouse ------------------------------------------------------------------------------
    def holds(self, x: int, y: int) -> bool:
        """Is slide pixel (x, y) in the text being typed: its lines' cells
        or its lit pixels, or a pixel or two beside them?"""
        obj = self.obj
        if obj is None:
            return False
        w, h = obj.size()
        r = TEXT_REACH
        return any(inside((bx - r, by - r, bw + 2 * r, bh + 2 * r), x, y)
                   for bx, by, bw, bh in ((obj.x, obj.y, w, h), obj.box()))

    def mouse_down(self, ev, sx, sy, on_bar):
        """A press in the text puts the cursor there (`press`); anywhere
        else, but on the menu bar, typing ends."""
        if on_bar:
            return False                         # a click on the menu bar leaves the typing be
        if ev.button == LEFT and self.holds(sx, sy):
            self.press(sx, sy, ev)
            return True
        self.ed.finish_typing()
        return False

    def clicked_in(self, x: int, y: int, ev, double: bool) -> None:
        """Typing started with a click at slide pixel (x, y), on a text that
        is not rotated: a press of the Text tool puts the cursor there as a
        press in the text does (`press`, which may go on to select); the
        second click of a double-click puts it on the character clicked,
        and a third click selects the whole text."""
        if double:
            self.caret = caret_at(self.obj, x, y)
            self.clicks.start(None, self.ed.app.now, self.ed.canvas_at, 2)
        else:
            self.press(x, y, ev)

    def press(self, x: int, y: int, ev) -> None:
        """A press in the text being typed: the cursor goes to the character
        clicked, Shift selects from where it was to there, and a drag selects
        the characters dragged over. A second press soon after, in the same
        place, selects a word; a third, the whole text."""
        ed = self.ed
        now = ed.app.now
        if "shift" in ev.mods:
            count = 1
            self.clicks.start(None, now, ed.canvas_at)
        else:
            count = self.clicks.count(None, now, ed.canvas_at, most=3)
        self.blink_from = now
        index = caret_at(self.obj, x, y)
        if count == 3:
            self.select_all()
        elif count == 2:
            self.anchor, self.caret = self.word_at(index)
            self.run = None
        else:
            self.move_to(index, "shift" in ev.mods)
            if self.anchor is None:
                self.anchor = index              # where a drag selects from
            self.dragging = True

    def drag(self, x: int, y: int) -> None:
        """The characters from the press to the one under the pointer, both
        included, are selected."""
        text = self.obj.text
        index = caret_at(self.obj, x, y)
        if self.anchor is not None and index > self.anchor and index < len(text) and text[index] != "\n":
            index += 1
        self.caret = index
        self.blink_from = self.ed.app.now
        if self.selection() is not None:
            self.clicks.forget()                 # a drag is not the first half of a double-click

    def word_at(self, index: int) -> Tuple[int, int]:
        """(first, one past the last) of the word at the character `index`
        (a run of spaces, if it is on one), within its line."""
        text = self.obj.text
        if index >= len(text) or text[index] == "\n":
            if index == 0 or text[index - 1] == "\n":
                return index, index
            index -= 1                           # beyond the end of a line: its last word
        space = text[index].isspace()
        same = lambda ch: ch != "\n" and ch.isspace() == space
        lo = hi = index
        while lo > 0 and same(text[lo - 1]):
            lo -= 1
        while hi < len(text) and same(text[hi]):
            hi += 1
        return lo, hi

    # -- undo steps ------------------------------------------------------------------------
    def checkpoint(self) -> None:
        """End the current undo step (a text emptied on the way is not a step)."""
        obj = self.obj
        self.run = None
        if obj is None or obj.text == "":
            return
        self.ed.session.checkpoint()

    def edit(self, kind: str, text: str, caret: int, new_word: bool = False) -> bool:
        """Change the text object's text to `text` and move the cursor to
        `caret`. The change is refused if it adds characters and would make
        the text object larger than the limit for a deck (`pdeck.fits`).
        The text object is then unchanged and the result is False, in the
        same way that a full text field accepts no more characters. A
        change that makes the text shorter is always accepted."""
        changed = self.obj.with_text(text)
        if len(text) > len(self.obj.text) and not pdeck.fits(changed):
            return False
        if self.run != kind or new_word:
            self.checkpoint()
        self.run = kind
        self.set_obj(changed)
        self.caret = caret
        return True

    def undo_redo(self, redo: bool) -> bool:
        """Ctrl+Z / Ctrl+Y while typing: the step goes, typing carries on."""
        ed, s = self.ed, self.ed.session
        self.checkpoint()
        if not (s.redo() if redo else s.undo()):
            return True
        if self.obj is None:                 # the step that made the text is gone
            ed.typing = None
            return True
        self.caret = min(self.caret, len(self.obj.text))
        self.anchor = None
        s.select(())
        return True

    # -- keys --------------------------------------------------------------------------------
    def key(self, ev) -> bool:
        """Typing takes the keys, but for the menu bar (Alt) and the commands
        that work while typing (undo, redo, the text scale, the character
        map); a key it has no use for ends it."""
        ed = self.ed
        if ev.alt and not ev.ctrl and ed.barkeys.key(ev):
            return True                            # the menu bar; typing carries on
        name = ed.key_action(ev, while_typing=True) if self.obj is not None else None
        if name is not None:
            self.blink_from = ed.app.now
            ed.run(name)
            return True
        if self.type_key(ev):
            return True
        ed.finish_typing()
        return False

    def type_key(self, ev) -> bool:
        """True if the key was used for typing."""
        ed = self.ed
        obj = self.obj
        if obj is None:
            return False
        self.blink_from = ed.app.now
        k = ev.key
        text, at = obj.text, self.caret
        if ev.ctrl:
            # Commands (undo, redo, the clipboard, the text scale) have run as
            # actions before this. What is left of Ctrl is the cursor: a word
            # left or right, the start or the end of the text.
            jumps = {"Left": self.word_start(at), "Right": self.next_word(at), "Home": 0, "End": len(text)}
            if ev.mods == {"ctrl"} and k in jumps:
                self.move_to(jumps[k], False)
                return True
            return ev.mods == {"ctrl"} and k in ("Up", "Down")     # nothing; not a reason to stop typing
        if k == "Esc":
            ed.finish_typing()                 # one level out: the text selected,
            if ed.session.tool == "text":      # with the Select tool's handles, as a picture drawn in
                ed.set_tool("select")
            return True
        if k == "Enter":
            self.type("\n")
            return True
        if k in ("Backspace", "Del") and self.selection():
            self.put("delete", "")
            return True
        if k == "Backspace":
            if at > 0:
                self.edit("delete", text[:at - 1] + text[at:], at - 1)
            return True
        if k == "Del":
            if at < len(text):
                self.edit("delete", text[:at] + text[at + 1:], at)
            return True
        start = text.rfind("\n", 0, at) + 1
        end = text.find("\n", at)
        end = len(text) if end < 0 else end
        moves = {"Left": max(0, at - 1), "Right": min(len(text), at + 1), "Home": start, "End": end}
        if k in moves:
            self.move_to(moves[k], ev.shift)
            return True
        if k in ("Up", "Down"):
            self.move_to(self.line_move(-1 if k == "Up" else 1), ev.shift)
            return True
        if k == "Tab":
            return True
        ch = ev.char
        if ch:
            self.type(ch)
            return True
        return False

    def word_start(self, at: int) -> int:
        """Where Ctrl+Left goes: the start of the word the cursor is in, or
        of the word before."""
        text = self.obj.text
        while at > 0 and text[at - 1].isspace():
            at -= 1
        while at > 0 and not text[at - 1].isspace():
            at -= 1
        return at

    def next_word(self, at: int) -> int:
        """Where Ctrl+Right goes: the start of the next word, or the end."""
        text = self.obj.text
        while at < len(text) and not text[at].isspace():
            at += 1
        while at < len(text) and text[at].isspace():
            at += 1
        return at

    def line_move(self, d: int) -> int:
        """The cursor one line up or down, as near the same place across as
        the characters allow."""
        obj = self.obj
        lines = obj.text.split("\n")
        font = obj.bitmap_font()
        n = obj.text.count("\n", 0, self.caret)
        start = obj.text.rfind("\n", 0, self.caret) + 1
        starts = font.line_offsets(obj.text, obj.align)       # where each line begins (its alignment)
        x = starts[n] + font.line_width(obj.text[start:self.caret])
        m = n + d
        if not 0 <= m < len(lines):
            return 0 if d < 0 else len(obj.text)
        line = lines[m]
        col = 0
        while col < len(line) and starts[m] + font.line_width(line[:col + 1]) <= x:
            col += 1
        return sum(len(l) + 1 for l in lines[:m]) + col

    def type(self, ch: str) -> None:
        """Type at the cursor, in place of the selected characters if any."""
        self.put("type", ch)
        self.blink_from = self.ed.app.now

    def caret_visible(self, now: int) -> bool:
        return caret_on(self.blink_from, now)

    # -- the clipboard keys (`ObjectOps.inner`): its characters ---------------------------------------
    def copy(self, ops) -> bool:
        """Ctrl+C: the selected characters, onto the system clipboard as
        text. False if none are selected: then what was copied before stays."""
        return ops.copy_text(self.selected_text())

    def cut(self, ops) -> None:
        if self.copy(ops):
            self.put("delete", "")

    def delete(self, ops, copied: bool = False) -> None:
        if self.selection():
            self.put("delete", "")

    def rotate(self, quarters: int = 0, flip: str = "") -> bool:
        return False                           # the text being typed is rotated as an object

    # -- what the editor asks of what is edited in place -------------------------------------------
    def readout(self):
        return self.obj.describe() if self.obj is not None else None

    def slide_marks(self, c) -> None:
        """The block cursor, blinking; or, while characters are selected,
        those characters marked the same way, cell by cell, and steady."""
        obj = self.obj
        if obj is None:
            return
        chosen = self.selection()
        if chosen is None and not self.caret_visible(self.ed.app.now):
            return
        if chosen is None and self.caret >= len(obj.text):
            caret_end(c, obj)
            return
        behind = render_slide(self.ed.session.slide.remove({obj.id}), self.ed.elapsed())
        for index in (range(*chosen) if chosen else (self.caret,)):
            caret_on_cell(c, obj, index, behind)

    def finish(self) -> None:
        """Typing ends, and the text is left selected (a text with nothing
        typed in it is not kept, so nothing is)."""
        obj = self.obj
        s = self.ed.session
        s.end_working()
        if obj is not None and obj.text:
            self.ed.objects.remember_style(obj)
            if s.slide.find(obj.id) is not None:
                s.select({obj.id})

    def resume_state(self):
        obj = self.obj
        return {"obj_id": obj.id, "caret": self.caret} if obj is not None else {}
