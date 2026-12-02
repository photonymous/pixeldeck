"""When holding Ctrl switches the pointer to the eyedropper, with the Pencil
or Floodfill (SPECIFICATION.md, "Taking a color").

Ctrl also starts shortcuts such as Ctrl+Z, so the pointer does not switch
the moment Ctrl goes down. It switches when the mouse moves with Ctrl held,
or once Ctrl has been held for SWITCH_MS. If another key is pressed while
Ctrl is held, the pointer switches back to the tool's pointer and stays
there until Ctrl is released. Ctrl+click samples the color either way: only
the pointer image follows these rules.

The platform reports the release of Ctrl but not of most other keys, so
"until Ctrl is released" stands in for "until every key is released". A key
still held when Ctrl is pressed again repeats with Ctrl, and that blocks the
switch again.
"""

from __future__ import annotations

from typing import Optional, Tuple

from ..pixels.events import Key, MouseDown, MouseMove
from .keypointer import KEY_BUTTONS

# How long Ctrl is held on its own, with the mouse still, before the pointer
# switches to the eyedropper.
SWITCH_MS = 500
# How far the mouse moves with Ctrl held before the pointer switches, in
# canvas pixels along either axis.
SWITCH_MOVE = 1


class DropperSwitch:
    def __init__(self, ed):
        self.ed = ed
        self.since: Optional[int] = None              # when Ctrl went down, while it is held
        self.start: Optional[Tuple[int, int]] = None  # where the pointer was then, in canvas pixels
        self.moved = False      # the mouse has moved SWITCH_MOVE with Ctrl held
        self.blocked = False    # another key was pressed while Ctrl was held

    def reset(self) -> None:
        """Ctrl was released, or the window lost the keys."""
        self.since, self.start, self.moved, self.blocked = None, None, False, False

    def ctrl_down(self, at: Optional[Tuple[int, int]]) -> None:
        """Ctrl is seen held. The keyboard repeats a held Ctrl on some
        systems: a repeat does not start the timer again."""
        if self.since is None:
            self.since, self.start, self.moved = self.ed.app.now, at, False

    def key(self, ev: Key) -> None:
        """A key was pressed, before anything else handles it."""
        if ev.key == "Ctrl":
            self.ctrl_down(self.ed.app.pointer_pos)
        elif self.since is not None or ev.ctrl:
            if ev.key in KEY_BUTTONS and self.ed.keypointer.active():
                return          # `;` or `'` held as a mouse button: Ctrl+click from the keyboard
            self.ctrl_down(self.ed.app.pointer_pos)
            self.blocked = True

    def mouse(self, ev, before: Optional[Tuple[int, int]]) -> None:
        """The mouse moved or a button was pressed. `before` is where the
        pointer was until this event."""
        if not isinstance(ev, (MouseMove, MouseDown)):
            return
        if "ctrl" not in ev.mods:
            self.reset()        # Ctrl is not held: its release went missing
            return
        self.ctrl_down(before if before is not None else (ev.x, ev.y))
        if not self.moved and self.start is not None:
            sx, sy = self.start
            self.moved = max(abs(ev.x - sx), abs(ev.y - sy)) >= SWITCH_MOVE

    def shows(self) -> bool:
        """Has the pointer switched to the eyedropper?"""
        if self.since is None or self.blocked:
            return False
        return self.moved or self.ed.app.now - self.since >= SWITCH_MS

    def wait(self, now: int) -> Optional[int]:
        """Milliseconds until the pointer switches by itself, if it is still
        waiting to switch."""
        if self.since is None or self.blocked or self.moved or not self.ed.tool.takes_colors:
            return None
        left = self.since + SWITCH_MS - now
        return left if left > 0 else None
