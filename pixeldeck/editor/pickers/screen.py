"""The eyedropper (`E` in the color chooser): everything but the slide steps
aside, the chooser, any other box, the selection's marks and the readout,
so what is seen is the slide alone, and a click takes the color seen there,
as Ctrl+click does (Editor.take_color). Any pixel of any slide can be taken.

Every pixel can also be seen: the tag moves to whichever side of the
pointer has room for it (`tag_spot`), and the hint line moves to the
top-left corner when the pointer comes near it, as the editor's hint line
does (editor/placing.py)."""

from __future__ import annotations

from typing import Optional, Tuple

from ...doc.render import render_around, render_slide
from ...pixels.events import LEFT, RIGHT, Key, MouseDown
from ...pixels.geom import Box, clamp
from ...pixels.surface import H, W
from ...ui import theme as T
from ...ui.frost import fill
from ...ui.layers import Layer
from ...ui.widgets import HELP, fit, hint_line, hint_line_box, swatch, text_w
from .. import placing

HINTS = [("Click", "pick color"), ("PgUp/PgDn", "slide"), ("Esc", "back"), HELP]
HINT_GAP = 6
TAG_H = 11
TAG_OFF = 6        # from the pointer's tip to the nearest corner of the tag
PIPETTE = 12       # the eyedropper pointer runs this many pixels up and to the right of its tip


def hex_of(color) -> str:
    """A color's hex code, followed by its alpha unless it is solid."""
    alpha = color[3] if len(color) > 3 else 255
    return "#%02X%02X%02X" % tuple(color[:3]) + ("" if alpha == 255 else " %02X" % alpha)


def tag_w(color) -> int:
    return text_w(hex_of(color)) + 16


def tag_spot(mx: int, my: int, w: int) -> Tuple[int, int]:
    """Where the tag goes for the pointer's tip at (mx, my): below and to
    the right of the tip; to the left where the right edge of the screen
    is too near; above and to the left where the bottom edge is too near;
    and above, past the right of the pipette, in the bottom-left corner.
    The tag never covers the tip or the pipette above and to the right of
    it, so the pixel being picked always shows."""
    left, right = mx - TAG_OFF - w, mx + TAG_OFF
    below, above = my + TAG_OFF, my - TAG_OFF - TAG_H
    for x, y in ((right, below), (left, below), (left, above), (mx + PIPETTE + TAG_OFF, above)):
        if 1 <= x and x + w <= W - 1 and 1 <= y and y + TAG_H <= H - 1:
            return x, y
    return fit(right, below, w, TAG_H)


def color_tag(c, x, y, color) -> None:
    """The tag, its top-left corner at (x, y): a swatch of the color and
    its hex code."""
    text = hex_of(color)
    w = tag_w(color)
    c.frame(x - 1, y - 1, w + 2, 13, T.BACK)
    fill(c, x, y, w, 11, T.BG, frosted=True)
    swatch(c, x + 2, y + 2, color, 7)
    c.text(x + 13, y + 2, text, T.uifont(), T.FRONT)


class PickFromScreen(Layer):
    pointer = "dropper"
    needs_pointer = True

    def __init__(self, ed, picker):
        super().__init__()
        self.ed = ed
        self.picker = picker
        self.slide_no = ed.session.slide_no
        self.hint_at = "sw"     # the hint line's corner: at home in the bottom-left, or the top-left

    def view(self):
        return render_slide(self.ed.session.view.slides[self.slide_no], self.ed.elapsed())

    def back(self, color=None, button: int = LEFT) -> None:
        self.close()
        self.picker.hidden = False
        if color is not None:
            self.picker.take(color, button)

    def slide_at(self, x: int, y: int):
        return self.ed.view.to_slide(x, y)

    def hint_places(self) -> dict:
        return {"sw": [hint_line_box(HINTS, HINT_GAP)], "nw": [hint_line_box(HINTS, HINT_GAP, corner="nw")]}

    def tag_box(self) -> Optional[Box]:
        """Where the tag is drawn now, if it shows: under the pointer is a
        pixel of the slide."""
        app = self.ed.app
        pos = app.pointer_pos
        if pos is None or not app.pointer_visible:
            return None
        mx, my = pos
        frame = self.view()
        sx, sy = self.slide_at(mx, my)
        if not (0 <= mx < W and 0 <= my < H and 0 <= sx < frame.w and 0 <= sy < frame.h):
            return None
        color = frame.get(sx, sy)
        w = tag_w(color)
        x, y = tag_spot(mx, my, w)
        return (x - 1, y - 1, w + 2, TAG_H + 2)

    def place_hint(self) -> None:
        """After every event, the hint line keeps clear of the pointer and
        of the tag (editor/placing.py)."""
        tag = self.tag_box()
        pointer = self.ed.app.pointer_pos if self.ed.app.pointer_visible else None
        self.hint_at = placing.choose(self.hint_at, self.hint_places(), (), [tag] if tag else [], pointer)

    def handle(self, ev) -> bool:
        taken = self.handle_event(ev)
        self.place_hint()
        return taken

    def handle_event(self, ev) -> bool:
        if isinstance(ev, Key):
            if ev.key == "Esc":
                self.back()
            elif ev.key in ("PgUp", "PgDn"):
                n = len(self.ed.session.view.slides)
                self.slide_no = clamp(self.slide_no + (1 if ev.key == "PgDn" else -1), 0, n - 1)
            elif ev.key == "?":
                px, py = self.ed.app.pointer_pos or (60, 40)
                self.ed.help.about("picker.screen", "EYEDROPPER", px, py)
            return True
        if isinstance(ev, MouseDown):
            if ev.button in (LEFT, RIGHT):
                frame = self.view()
                x, y = self.slide_at(ev.x, ev.y)
                if 0 <= x < frame.w and 0 <= y < frame.h:      # a click in the black bars beside the
                    self.back(frame.get(x, y), ev.button)      # screen takes nothing: there is no pixel
            else:
                self.back()
            return True
        return True

    def draw(self, c, ctx=None) -> None:
        frame = self.view()
        if self.ed.view.half:                  # the 50% view: the slide and what is around it, as the editor shows it
            render_around(self.ed.session.view.slides[self.slide_no], self.ed.elapsed(),
                          self.ed.app.bars_color(), into=c)
        else:                                  # over every box and mark below
            c.blit_surface(self.ed.view.apply(frame))
        hint_line(c, HINTS, HINT_GAP, self.hint_at, frosted=True)
        tag = self.tag_box()
        if tag is not None:
            mx, my = self.ed.app.pointer_pos
            color_tag(c, tag[0] + 1, tag[1] + 1, frame.get(*self.slide_at(mx, my)))
