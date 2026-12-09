"""Editing an object in place: a text typed (tools/text.py, `Typing`), a
bitmap drawn in (tools/pencil.py, `Sketching`), a GIF's frames edited
(editor/gifedit.py, `GifEditing`). The editor holds at most one, in one
slot (`Editor.editing`; `typing`, `sketching` and `gif_editing` name the
kinds), and the object is the session's working object while it lasts
(edit/session.py). The editor asks it what it needs, and never which kind
it is: the defaults here do nothing, and each kind says what is its own.
"""

from __future__ import annotations

from typing import Optional


class Editing:
    id = None                 # the object's id
    slide = 0                 # the slide it is on
    playing = False           # a GIF being edited may play; nothing else does
    one_to_one = False        # shown otherwise than it is kept (stretched, mirrored, rotated): EDITING 1:1
    dragging = False          # the mouse is selecting characters (`drag`)
    note_help = None          # the help topic of the note by the readout, if it has one there

    def note(self) -> Optional[str]:
        """What the note by the status readout says while it lasts."""
        return None

    def boxes(self) -> list:
        """Its parts on the canvas beside the object (a GIF's frame bar):
        the hint line and the readout keep clear of them, and a box opens
        clear of them."""
        return []

    def regions(self) -> list:
        """(canvas box, help topic) of each of those parts."""
        return []

    def hint(self, pointer) -> Optional[list]:
        """The hint line while nothing is dragged, the pointer at canvas
        `pointer`; None for the tool's."""
        return None

    def aim(self, x: int, y: int):
        """The pointer at canvas pixel (x, y), when it is over a part of its
        own; None otherwise."""
        return None

    def readout(self) -> Optional[str]:
        """What the status readout says about it; None for the selection's."""
        return None

    def mouse_down(self, ev, sx: int, sy: int, on_bar: bool) -> bool:
        """A press, at slide pixel (sx, sy): True if it was its own. A press
        that is not may end it (a text being typed)."""
        return False

    def drag(self, sx: int, sy: int) -> None:
        """While `dragging`: the pointer is at slide pixel (sx, sy)."""

    def key(self, ev) -> bool:
        """A key, before the tool's and the commands': True if it was taken.
        A key that is not may end it."""
        return False

    def undo_redo(self, redo: bool) -> bool:
        """Undo or redo of a step of its own; False to leave the step to the
        deck's history."""
        return False

    def slide_marks(self, c) -> None:
        """Drawn on the slide before it is zoomed (the text cursor)."""

    def marks(self, c) -> None:
        """Drawn on the canvas over everything else (the frame bar)."""

    def onion(self):
        """What is drawn under the object (a GIF's onion skin), or None."""
        return None

    def finish(self) -> None:
        """It ends: the object is kept as it is shown."""

    def after_history(self) -> None:
        """After undo or redo of the deck while it lasts."""

    def resume_state(self) -> dict:
        """Where it was, to come back to after the 50% view (`Resume`)."""
        return {}


class PictureEditing(Editing):
    """A picture being edited in place, a bitmap or a GIF's frame: the
    Pencil, Floodfill and Select pixels work in it. Its keys come before
    the tool's: Esc lets go of what Select pixels has chosen, then ends the
    drawing; Enter does nothing (it is drawn in already); a key of nothing
    does nothing; and a key of something else ends it."""

    def __init__(self, ed, obj):
        self.ed = ed
        self.id = obj.id
        self.slide = ed.session.slide_no

    def own_key(self, ev) -> bool:
        """A key of this kind of picture's own, while nothing is dragged."""
        return False

    def after_history(self) -> None:
        """After undo or redo: when the step removed the picture or changed
        its kind, the session no longer has a working object, and the
        editing ends. The active tool stays active. A GIF that became a
        bitmap again is then drawn in as a bitmap (`Editor.sync_sketching`)."""
        if self.ed.session.working is None:
            self.ed.end_lost_editing()

    def key(self, ev) -> bool:
        ed = self.ed
        busy = ed.tool.busy
        if ev.key == "Esc" and not ev.mods and not busy and ed.drawing_clip() is not None:
            ed.pixels.drop()                       # first what is chosen goes: drawing anywhere again
            return True
        if not busy and not ev.mods and ev.key in ("Esc", "Enter"):
            if ev.key == "Esc":
                ed.step_out()                      # out to the picture selected; every stroke is kept
            return True                            # Enter: it is being drawn in already
        if not busy and self.own_key(ev):
            return True
        if ed.tool.first_key(ed, ev):
            return True                            # + and -: the tip
        if not busy and ed.idle_key(ev):
            return True                            # a key of nothing: nothing changes
        if busy or not (ed.keeps_sketching(ev) or ed.shift_arrow(ev)):
            ed.finish_sketching()                  # a key of something else ends the drawing
        return False

    def resume_state(self) -> dict:
        ed, w = self.ed, self.ed.session.working
        return {"obj_id": self.id, "at": w.box()[:2] if w is not None else None,
                "pixels": ed.pixels.sel if ed.tool.draws_in_bitmaps else None}
