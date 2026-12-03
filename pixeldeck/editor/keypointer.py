"""Drawing with the keyboard, for the editor: with the Pencil or Floodfill
in hand (`Tool.keys_point`) the arrow keys move the pointer a slide pixel
a press, and `;` and `'` are its left and right buttons, held as a button
is held. With Shift (a straight line) many keyboards type them as `:` and
`"`."""

from __future__ import annotations

from typing import Tuple

from ..pixels.events import Key, KeyUp, MouseDown, MouseMove, MouseUp
from ..pixels.geom import clamp
from ..pixels.surface import H, W

NUDGE_KEYS = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}
KEY_BUTTONS = {";": 1, ":": 1, "'": 3, '"': 3}


class KeyPointer:
    def __init__(self, ed):
        self.ed = ed
        self.held: dict = {}      # the keys held as mouse buttons: {key: button}

    def active(self) -> bool:
        """Do the arrow keys move the pointer, and `;` and `'` press its
        buttons? With the Pencil or Floodfill in hand, at 1x or zoomed in,
        while nothing is typed (Select pixels keeps its arrows, which move
        what it has chosen)."""
        ed = self.ed
        return ed.tool.keys_point and ed.typing is None and not ed.view.half and ed.app.stack.front is ed

    def key(self, ev: Key) -> bool:
        """An arrow key moves the pointer one slide pixel, never the picture,
        and the drawing in place goes on; `;` is the left button and `'` the
        right one, exactly: pressed is a button pressed (with Shift, a
        straight line; with Ctrl, the color under the pointer), let go
        (`key_up`) is it let go. A held key's repeats press nothing more.
        While the help pointer is out, the key is its click instead: `;`
        explains what the pointer is on, and `'` opens the right-click
        menu. True if the key was taken."""
        if not self.active():
            return False
        if ev.key in NUDGE_KEYS and not ev.mods:
            self.move(*NUDGE_KEYS[ev.key])
            return True
        if ev.key in (";", "'") or (ev.key in (":", '"') and ev.shift):
            if self.ed.help.active_pointer() is not None:
                if not self.ed.app.key_repeat:      # the help pointer's click (`HelpPointer.handle`)
                    self.ed.app.stack.handle(MouseDown(*self.here(), KEY_BUTTONS[ev.key]))
                return True
            if not ev.key in self.held and not self.ed.app.key_repeat:
                button = KEY_BUTTONS[ev.key]
                if button not in self.held.values() and not self.ed.app.buttons:
                    self.held = dict(self.held, **{ev.key: button})
                    cx, cy = self.here()
                    self.ed.app.buttons.add(button)
                    self.ed.handle(MouseDown(cx, cy, button, frozenset(ev.mods) & {"shift", "ctrl"}))
            return True
        return False

    def key_up(self, ev) -> None:
        """A key held as a mouse button let go: the button is let go, where
        the pointer is."""
        button = self.held.get(ev.key)
        if button is None:
            return
        self.held = {k: b for k, b in self.held.items() if k != ev.key}
        self.ed.app.buttons.discard(button)
        cx, cy = self.here()
        self.ed.handle(MouseUp(cx, cy, button))
        self.ed.sync_sketching()
        self.ed.status.place()

    def let_go(self) -> None:
        """The window lost the keys: every key held as a button is let go."""
        for key in list(self.held):
            self.key_up(KeyUp(key))

    def here(self) -> Tuple[int, int]:
        """Where the pointer is (canvas pixels): where the mouse left it, or
        the middle of the screen before it has been seen."""
        at = self.ed.app.pointer_pos
        return at if at is not None else (W // 2, H // 2)

    def move(self, dx: int, dy: int) -> None:
        """The pointer one slide pixel that way, staying on the slide: the
        view scrolls along when it reaches an edge of what is shown, and it
        counts as the mouse moving (it shows the pointer, and the 5 seconds
        start again). The system pointer is moved with it where the system
        allows it (`Platform.move_pointer`)."""
        app, v = self.ed.app, self.ed.view
        sx, sy = v.to_slide(*self.here())
        sx, sy = clamp(sx + dx, 0, W - 1), clamp(sy + dy, 0, H - 1)
        if v.zoomed:
            sw, sh = W // v.k, H // v.k              # the slide pixels shown whole
            v.ox = clamp(W - v.shown()[0], 0, min(sx, max(v.ox, sx - sw + 1)))
            v.oy = clamp(H - v.shown()[1], 0, min(sy, max(v.oy, sy - sh + 1)))
        cx, cy = v.pt(sx, sy)
        app.pointer_pos, app.pointer_visible, app.pointer_moved_at = (cx, cy), True, app.now
        app.platform.move_pointer(cx, cy)
        if self.ed.help.active_pointer() is not None:
            app.stack.handle(MouseMove(cx, cy))      # the help pointer's: the slide is not hovered
        else:
            self.ed.handle(MouseMove(cx, cy))
