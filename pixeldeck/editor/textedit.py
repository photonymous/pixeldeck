"""Editing a string of characters: the cursor, the selected characters, the
keys that move the cursor, type and delete, the mouse, the clipboard and
the undo steps a word at a time.

A text object typed on the slide (tools/text.py, `Typing`) and a QR code's
text typed in its box (editor/qrbox.py, `QrBox`) share all of this. Each
one says where its lines are (`line_move`), whether a longer text still
fits (`fits`), how a change is kept (`set_text`) and where an undo step
ends (`checkpoint`).

Shift with the arrow keys, Home and End selects characters, from where the
cursor was. A click puts the cursor on the character clicked; Shift+click
selects from the cursor to there, a drag selects the characters dragged
over, a double-click a word and a triple-click the entire text. Typing
replaces the selected characters; Backspace and Del remove them.
"""

from __future__ import annotations

from typing import Optional, Tuple

from ..pixels.events import Clicks


class TextEdit:
    """Mixed into an editor of text, which has `ed` and these:

    * `text`: the text, as it is now;
    * `set_text(text)`: the text changed;
    * `fits(text)`: may the text grow to `text`?
    * `checkpoint()`: the current undo step ends;
    * `line_move(d)`: where Up (`d` -1) or Down (1) takes the cursor.
    """

    caret = 0
    anchor: Optional[int] = None    # the other end of the selected characters, if any
    run: Optional[str] = None       # "type", "delete" or "paste": what the current undo step is doing
    dragging = False                # the mouse is selecting characters
    blink_from = 0

    def start_editing(self, caret: int) -> None:
        self.caret, self.anchor, self.run = caret, None, None
        self.blink_from = self.ed.app.now
        self.clicks = Clicks()              # a press's place in a run: a double-click, a triple-click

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
        self.anchor, self.caret = 0, len(self.text)
        self.run = None

    def selected_text(self) -> str:
        chosen = self.selection()
        return self.text[chosen[0]:chosen[1]] if chosen else ""

    # -- changes and undo steps ------------------------------------------------------------
    def edit(self, kind: str, text: str, caret: int, new_word: bool = False) -> bool:
        """Change the text to `text` and move the cursor to `caret`. A
        change that adds characters is refused if the longer text does not
        fit (`fits`): the text is then unchanged and the result is False, in
        the same way that a full text field accepts no more characters. A
        change that makes the text shorter is always accepted."""
        if len(text) > len(self.text) and not self.fits(text):
            return False
        if self.run != kind or new_word:
            self.checkpoint()
        self.run = kind
        self.set_text(text)
        self.caret = caret
        return True

    def replace_selection(self, kind: str, new: str) -> bool:
        """Put `new` in place of the selected characters, or at the cursor.
        The result is False if the text was not added (`edit`)."""
        text = self.text
        lo, hi = self.selection() or (self.caret, self.caret)
        replacing = hi > lo
        new_word = replacing or (new[:1] and not new[0].isspace() and lo > 0 and text[lo - 1].isspace())
        if not self.edit(kind, text[:lo] + new + text[hi:], lo + len(new), bool(new_word)):
            return False                         # the selected characters remain selected
        self.anchor = None
        return True

    def type(self, ch: str) -> None:
        """Type at the cursor, in place of the selected characters if any."""
        self.replace_selection("type", ch)
        self.blink_from = self.ed.app.now

    def paste(self, text: str) -> bool:
        """Text from the clipboard, typed at the cursor (in place of the
        selected characters) as one undo step of its own. The result is
        False if the text was not added because it does not fit (`edit`)."""
        if not text:
            return True
        self.checkpoint()
        added = self.replace_selection("paste", text)
        self.blink_from = self.ed.app.now
        return added

    # -- the clipboard keys: the selected characters -----------------------------------------
    def copy(self, ops) -> bool:
        """Ctrl+C: the selected characters, onto the system clipboard as
        text. False if none are selected: then what was copied before stays."""
        return ops.copy_text(self.selected_text())

    def cut(self, ops) -> None:
        if self.copy(ops):
            self.replace_selection("delete", "")

    def delete(self, ops, copied: bool = False) -> None:
        if self.selection():
            self.replace_selection("delete", "")

    # -- the mouse -------------------------------------------------------------------------------
    def press_index(self, index: int, shift: bool, at) -> None:
        """A press on the character `index` (at canvas pixel `at`): the
        cursor goes there, Shift selects from where it was to there, and a
        drag selects the characters dragged over. A second press soon after,
        in the same place, selects a word; a third, the entire text."""
        now = self.ed.app.now
        if shift:
            count = 1
            self.clicks.start(None, now, at)
        else:
            count = self.clicks.count(None, now, at, most=3)
        self.blink_from = now
        if count == 3:
            self.select_all()
        elif count == 2:
            self.anchor, self.caret = self.word_at(index)
            self.run = None
        else:
            self.move_to(index, shift)
            if self.anchor is None:
                self.anchor = index              # where a drag selects from
            self.dragging = True

    def drag_index(self, index: int) -> None:
        """The characters from the press to the character `index` under the
        pointer, both included, are selected."""
        text = self.text
        if self.anchor is not None and index > self.anchor and index < len(text) and text[index] != "\n":
            index += 1
        self.caret = index
        self.blink_from = self.ed.app.now
        if self.selection() is not None:
            self.clicks.forget()                 # a drag is not the first half of a double-click

    def word_at(self, index: int) -> Tuple[int, int]:
        """(first, one past the last) of the word at the character `index`
        (a run of spaces, if it is on one), within its line."""
        text = self.text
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

    # -- keys ----------------------------------------------------------------------------------
    def edit_key(self, ev) -> bool:
        """The keys that move the cursor, type and delete: True if the key
        was one of them. Commands with Ctrl (undo, the clipboard) are each
        editor's own, before this."""
        self.blink_from = self.ed.app.now
        k = ev.key
        text, at = self.text, self.caret
        if ev.ctrl:
            # What is left of Ctrl is the cursor: a word left or right, the
            # start or the end of the text.
            jumps = {"Left": self.word_start(at), "Right": self.next_word(at), "Home": 0, "End": len(text)}
            if ev.mods == {"ctrl"} and k in jumps:
                self.move_to(jumps[k], False)
                return True
            return ev.mods == {"ctrl"} and k in ("Up", "Down")     # nothing; not a reason to stop typing
        if k == "Enter":
            self.type("\n")
            return True
        if k in ("Backspace", "Del") and self.selection():
            self.replace_selection("delete", "")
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
        if ev.char:
            self.type(ev.char)
            return True
        return False

    def word_start(self, at: int) -> int:
        """Where Ctrl+Left goes: the start of the word the cursor is in, or
        of the word before."""
        text = self.text
        while at > 0 and text[at - 1].isspace():
            at -= 1
        while at > 0 and not text[at - 1].isspace():
            at -= 1
        return at

    def next_word(self, at: int) -> int:
        """Where Ctrl+Right goes: the start of the next word, or the end."""
        text = self.text
        while at < len(text) and not text[at].isspace():
            at += 1
        while at < len(text) and text[at].isspace():
            at += 1
        return at
