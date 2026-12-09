"""Text: click, a block cursor blinks, type.

Enter starts a new line in the same text; Backspace at the start of a line
joins it to the line before. Esc or a click elsewhere finishes, and leaves
the text selected. A text with nothing typed in it is not kept. Undo takes
back a word at a time, and typing carries on after it.

The cursor, selecting, the keys and the clipboard are shared with the QR
code's box (editor/textedit.py).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Optional

from ...doc import pdeck
from ...doc.objects import Text
from ...doc.objects.base import TEXT
from ...doc.render import render_slide
from ...pixels.events import LEFT
from ...pixels.geom import inside
from ...pixels.rotate import rotate_point
from ...ui.layers import caret_on
from ..aim import Aim
from ..editing import Editing
from ..marks import caret_at, caret_end
from ..marks import caret_on as caret_on_cell
from ..textedit import TextEdit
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


# The point of the upright block that stays on the same slide pixel when
# typing changes a rotated text object, as a fraction of the block's width
# along its top edge (`rotated_again`).
ALIGN_FIXED = {"left": 0.0, "center": 0.5, "right": 1.0}


def rotated_again(text: Text, origin: Text) -> Optional[Text]:
    """The text object as it is kept: rotated and mirrored as `origin` was.
    A text object rotates about the middle of its lit pixels, and that
    middle moves when the text grows. The kept text object is therefore
    moved so that one point of its upright block lands on the slide pixel
    where `origin` put that point. The point is on the top edge of the
    block: the left end for left alignment, the middle for centered text,
    and the right end for right alignment (specification, section 7). A
    text object with nothing typed in it is not kept."""
    if text.text == "":
        return None
    kept = replace(text, angle=origin.angle, flip=origin.flip)
    if not kept.is_rotated:
        return kept
    f = ALIGN_FIXED[kept.align]
    was = rotate_point(origin.x + f * origin.size()[0], origin.y, origin.angle, *origin.middle(), origin.flip)
    now = rotate_point(kept.x + f * kept.size()[0], kept.y, kept.angle, *kept.middle(), kept.flip)
    return replace(kept, x=kept.x + round(was[0] - now[0]), y=kept.y + round(was[1] - now[1]))


class Typing(TextEdit, Editing):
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
        self.start_editing(caret)
        ed.session.begin_working(obj, upright, rotated_again)

    @property
    def obj(self) -> Optional[Text]:
        return self.ed.session.working

    @property
    def id(self):
        return self.obj.id if self.obj is not None else None

    def set_obj(self, obj: Text) -> None:
        self.ed.session.set_working(obj)

    @property
    def text(self) -> str:
        return self.obj.text

    def set_text(self, text: str) -> None:
        self.set_obj(self.obj.with_text(text))

    def fits(self, text: str) -> bool:
        """Within the limit for a deck (`pdeck.fits`)."""
        return pdeck.fits(self.obj.with_text(text))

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
        """A press in the text being typed (`TextEdit.press_index`)."""
        self.press_index(caret_at(self.obj, x, y), "shift" in ev.mods, self.ed.canvas_at)

    def drag(self, x: int, y: int) -> None:
        self.drag_index(caret_at(self.obj, x, y))

    # -- undo steps ------------------------------------------------------------------------
    def checkpoint(self) -> None:
        """End the current undo step (a text emptied on the way is not a step)."""
        obj = self.obj
        self.run = None
        if obj is None or obj.text == "":
            return
        self.ed.session.checkpoint()

    def undo_redo(self, redo: bool) -> bool:
        """Ctrl+Z / Ctrl+Y while typing: the step goes, typing carries on."""
        ed, s = self.ed, self.ed.session
        self.checkpoint()
        before = self.obj
        if not (s.redo() if redo else s.undo()):
            return True
        if self.obj is None:                 # the step that made the text object is gone
            if before is None or s.slide_no != self.slide:
                ed.typing = None
                return True
            # Typing continues in an empty text object at the same place,
            # with the same style. Nothing is kept unless something is typed.
            s.begin_working(replace(before, text=""), upright, rotated_again)
            self.caret, self.anchor, self.run = 0, None, None
            s.select(())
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
        if self.obj is None:
            return False
        if ev.key == "Esc" and not ev.ctrl:
            ed.finish_typing()                 # one level out: the text selected,
            if ed.session.tool == "text":      # with the Select tool's handles, as a picture drawn in
                ed.set_tool("select")
            return True
        return self.edit_key(ev)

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

    def caret_visible(self, now: int) -> bool:
        return caret_on(self.blink_from, now)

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
