"""The wheel, the zoom keys and the 50% view, for the editor.

The wheel and Ctrl++ and Ctrl+- zoom by whole numbers from 1x up; one step
further out is the 50% view (editor/view.py), the slide and all there is
around it, for arranging. Nothing ends by going there: what was going on
is laid aside, underneath, until something is done there (`engage`), and
then it is remembered (`Resume`) and comes back at 1x (`resume_editing`).
"""

from __future__ import annotations

from typing import NamedTuple, Optional, Tuple

from ..doc.objects.base import TEXT
from ..pixels.events import Key, Wheel
from ..pixels.region import Selected
from ..pixels.surface import H, W
from ..ui.widgets import HELP
from .actions import ACTIONS
from .keypointer import NUDGE_KEYS

# The 50% view (editor/view.py) is one step out from 1x, and the wheel does
# not roll into it or out of it by accident. A roll that arrives at 1x stops
# there: its further ticks do nothing until the wheel has rested this long.
# Then the first tick only says so on the hint line, and a second within
# WHEEL_AGAIN_MS goes through.
WHEEL_REST_MS = 400
WHEEL_AGAIN_MS = 1500
WHEEL_OUT_HINT = [("Wheel again", "whole area")]
WHEEL_IN_HINT = [("Wheel again", "normal size")]
HALF_HINT = [("Drag", "move"), ("Wheel", "normal size"), HELP]    # in the 50% view


class Resume(NamedTuple):
    """What was going on when something was first done in the 50% view,
    to come back to at 1x (`HalfView.engage`, `HalfView.resume_editing`). What
    was edited in place says what of it there was (`Editing.resume_state`)."""
    tool: str                      # the tool in hand
    slide: int
    kept: object = None            # the object edited in place as the deck kept it then
    obj_id: Optional[int] = None   # the picture drawn in or the text typed in, if one was
    caret: Optional[int] = None    # the cursor, if a text was typed in
    frame: Optional[int] = None    # the frame, if a GIF's frames were edited
    pixels: object = None          # what Select pixels had selected in the picture (`Selected`), if anything
    at: Optional[tuple] = None     # where the picture was as it was drawn in (its box's top-left)


class HalfView:
    def __init__(self, ed):
        self.ed = ed
        self.resume: Optional[Resume] = None  # set once something is done in the 50% view (`engage`)
        self.wheel_at = -WHEEL_REST_MS   # when the wheel last rotated
        self.wheel_held = 0              # the way (1 out, -1 in) of the roll that arrived at 1x and has not rested
        self.wheel_armed = (0, -WHEEL_AGAIN_MS)   # (which way, when) of a first tick at the door of the 50% view
        self.zoom_stopped = False        # the zoom key held now has arrived at 1x (`zoom_key`)

    def wheel(self, ev: Wheel) -> None:
        """The wheel zooms by whole numbers, about the pointer, from 1x up.
        One step further out is the 50% view, the slide and all there is
        around it, and that step is not taken by accident: a roll that
        arrives at 1x stops there (its further ticks do nothing until the
        wheel has rested WHEEL_REST_MS), and then it takes two ticks, the
        first of which only says so on the hint line. The same coming
        back: two ticks in, and that roll stops at 1x. That step is not
        taken in the middle of a drag."""
        now, v = self.ed.app.now, self.ed.view
        way = 1 if ev.dy > 0 else -1               # 1: out
        if now - self.wheel_at >= WHEEL_REST_MS:
            self.wheel_held = 0
        self.wheel_at = now
        if self.wheel_held == way:
            return                                 # the roll that arrived at 1x: it stops here
        self.wheel_held = 0
        door = (v.half and way < 0) or (not v.half and v.k == 1 and way > 0)
        if not door:
            self.wheel_armed = (0, 0)
            if not v.half:                         # (at 50% there is no further out)
                v.zoom_at(ev.x, ev.y, v.k - ev.dy)
                if v.k == 1:
                    self.wheel_held = way          # rolled out to 1x: no further by this roll
            return
        if self.ed.tool.busy:
            return                                 # not in the middle of a drag
        armed, when = self.wheel_armed
        if armed != way or now - when > WHEEL_AGAIN_MS:
            self.wheel_armed = (way, now)          # the first tick: the hint line says what a second does
            return
        self.wheel_armed = (0, 0)
        if way > 0:
            self.enter()
        else:
            self.leave()
            self.wheel_held = way                  # rolled in to 1x: no further by this roll

    def zoom_key(self, way: int) -> None:
        """Ctrl++ (`way` -1, in) and Ctrl+- (1, out): one whole step, as one
        tick of the wheel, about the pointer when it shows over the slide
        and about the middle of the view otherwise. The step between 1x and
        the 50% view is one press, either way (the wheel takes two ticks
        there), but only a fresh press takes it: a held key's repeats stop
        at 1x, from above and from the 50% view alike, and never cross
        (`App.key_repeat`). Not in the middle of a drag, as for the wheel.
        While a box is open, the zoom works as ever (`Picker.passes`): the
        box takes every click, so nothing is done in the 50% view, and
        nothing is laid aside, until the box closes."""
        v, repeat = self.ed.view, self.ed.app.key_repeat
        if not repeat:
            self.zoom_stopped = False
        elif self.zoom_stopped:
            return                                 # this hold arrived at 1x: no further
        self.wheel_armed = (0, 0)
        if v.half or (v.k == 1 and way > 0):       # at the door of the 50% view
            if repeat or self.ed.tool.busy or (v.half and way > 0):
                return
            if way > 0:
                self.enter()
            else:
                self.leave()
                self.zoom_stopped = True
            return
        v.zoom_at(*self.zoom_center(), v.k - way)
        if v.k == 1:
            self.zoom_stopped = True

    def zoom_actual(self) -> None:
        """Ctrl+0: 1x with the whole slide showing, from any zoom and from
        the 50% view (as the wheel back in from it: what was going on comes
        back); not in the middle of a drag."""
        if self.ed.view.half:
            if not self.ed.tool.busy:
                self.leave()
        else:
            self.ed.view.zoom_at(0, 0, 1)

    def zoom_center(self) -> Tuple[int, int]:
        """What the zoom keys zoom about (canvas pixels): the pointer, when
        it shows over the slide, else the middle of the view."""
        app = self.ed.app
        at = app.editor_pointer() if app.pointer_shows() else None
        if at is None or self.ed.on_bar_row(at[1]):
            return W // 2, H // 2
        return at

    def wheel_hint(self):
        """The hint line for a moment after a first tick at the door of
        the 50% view: what a second one does."""
        way, when = self.wheel_armed
        if not way or self.ed.app.now - when > WHEEL_AGAIN_MS:
            return None
        return WHEEL_OUT_HINT if way > 0 else WHEEL_IN_HINT

    def wheel_until(self) -> int:
        """When that hint goes (`App.next_wake`)."""
        way, when = self.wheel_armed
        return when + WHEEL_AGAIN_MS + 1 if way else -1

    def enter(self) -> None:
        """Into the 50% view. Nothing ends by it: the tool, the selection,
        selected pixels, pixels in hand, a text being typed and a GIF's
        frame being edited are all as they were, underneath, and are there
        again at 1x if nothing is done here (`engage`)."""
        self.ed.view.set_half(True)
        self.resume = None

    def leave(self, resume: bool = True) -> None:
        """Back to 1x. If something was done in the 50% view, what was
        going on before comes back as far as it can (`resume_editing`),
        unless the author has chosen something else meanwhile (no `resume`)."""
        if not self.ed.view.half:
            return
        self.ed.view.set_half(False)
        r, self.resume = self.resume, None
        if r is not None and resume:
            self.resume_editing(r)

    def engage(self) -> None:
        """Something is about to be done in the 50% view (a press of the
        mouse, an arranging key, a menu): it is done with the Select tool,
        the only tool there. So the editing in place ends first, as a click
        elsewhere at 1x ends it (pixels in hand are put down, the text typed
        is kept, the picture drawn in is left selected), and what there was
        is remembered, to come back to at 1x. Only the first time: after
        that the Select tool is the tool until the view is left."""
        if not self.ed.view.half or self.resume is not None:
            return
        s = self.ed.session
        r = Resume(s.tool, s.slide_no, **(self.ed.editing.resume_state() if self.ed.editing is not None else {}))
        obj_id = r.obj_id
        self.ed.pixels.put_down()
        self.ed.finish_typing()
        if s.tool != "select":
            self.ed.set_tool("select")
        else:
            self.ed.finish_sketching()
        kept = s.deck.slides[s.slide_no].find(obj_id) if obj_id is not None else None
        if kept is not None:
            s.select({obj_id})
        self.resume = r._replace(kept=kept)

    def resume_editing(self, r: Resume) -> None:
        """Back at 1x after something was done in the 50% view: the tool
        there was is the tool again, if it can be. If the picture that was
        drawn in, or the text that was typed in, is still the one object
        selected, it is drawn in or typed in again: the text with its
        cursor where it was, the GIF on its frame, and the picture with
        the pixels that were selected in it, moved with it if it was moved
        (they are let go if it changed otherwise)."""
        s = self.ed.session
        if s.tool != "select" or self.ed.typing is not None or self.ed.sketching is not None:
            return
        one = s.selected_one()
        same = one is not None and one.id == r.obj_id and s.slide_no == r.slide and r.kept is not None
        if r.tool != "select" and self.ed.tool_fits(r.tool):
            self.ed.set_tool(r.tool)
        if r.caret is not None:
            if same and TEXT in one.props():
                self.ed.start_typing(one, min(r.caret, len(one.text)))
            return
        if not self.ed.tool.draws_in_bitmaps:
            return
        if same and r.frame is not None:
            if self.ed.gif_editing is None:
                self.ed.edit_frames()
            if self.ed.gif_editing is not None:
                self.ed.gif_editing.go(r.frame)
        self.ed.sync_sketching()                      # the bitmap is drawn in again at once
        pic = s.working if self.ed.sketching is not None else None
        if not same or pic is None or r.pixels is None or r.at is None:
            return
        now = s.deck.slides[s.slide_no].find(r.obj_id)
        kx, ky = r.kept.box()[:2]
        nx, ny = now.box()[:2]
        if now.moved(kx - nx, ky - ny) != r.kept:
            return                                 # the picture is not the picture it was
        dx, dy = pic.box()[0] - r.at[0], pic.box()[1] - r.at[1]
        sel = r.pixels if not (dx or dy) else Selected(r.pixels.region.moved(dx, dy))
        self.ed.pixels.take(sel)
        s.select_pixels(sel, step=False)

    def key(self, ev: Key) -> bool:
        """A key in the 50% view: False if it has been dealt with here.
        `?`, `/` and the menu bar are as ever. Esc goes back to 1x, after it has
        deselected what was selected here. While nothing has been done
        here yet (`engage`), a key of nothing does nothing; a key of a tool
        or of the editing in place, Enter, and every key while a text is
        typed go back to 1x, to what was going on, and do there what they
        do; an arranging key (the arrows, Del, the clipboard's, undo,
        another slide) is something done here."""
        if ev.key in ("?", "/", "Alt") or ev.alt:
            return True
        if ev.key == "Esc" and not ev.mods:
            if self.resume is not None and self.ed.session.selection:
                return True                        # the Select tool's Esc: what is selected goes
            self.leave()
            return False
        name = self.ed.key_action(ev)
        if name is not None and ACTIONS[name].views:
            return True                            # the zoom keys, as the wheel
        if self.resume is not None:
            return True                            # the Select tool has the keys
        if self.ed.typing is not None:
            self.leave()
            return True
        arrow = ev.key in NUDGE_KEYS and not ev.mods
        if name is None and not arrow:
            if ev.key != "Enter" or ev.mods:
                return False                       # a key of nothing, or one the tool laid aside would take
            self.leave()
            return True
        if name is not None and not ACTIONS[name].half_view:     # its key goes back to 1x first
            self.leave()
            return True
        self.engage()
        return True
