"""Two colors in one chooser: the two drawing colors (`DrawingColorsPicker`,
which can be kept open beside the editor) and a shape's outline and fill
(`ShapeColorPicker`)."""

from __future__ import annotations

from typing import Callable
from ....doc.style import NO_COLOR, rgba
from ....pixels.events import LEFT, Key, MouseDown, MouseMove, MouseUp, Wheel
from ....pixels.geom import inside
from ....ui import theme as T
from ....ui.boxtext import GAP, OK_LINE, checker, hints, hints_w, swatch
from ....ui.parts import Parts, Radios
from .draw import draw_keep, sample_shape
from .layout import (EYEDROPPER_LINE, PAIR_FRAME, PAIR_SIZE, RADIOS_H, RADIOS_Y, SAMPLE, keep_box, pair_squares,
                     sample_spot)
from .parts import Pair
from .picker import ColorPicker


class PairColorPicker(ColorPicker):
    """Two colors in one chooser (`both`), one of them being changed
    (`which`): the two drawing colors, a shape's outline and fill. What the
    keys and the mouse change is the one chosen; X swaps the two; the ones
    changed join the most recent colors, the one chosen last first."""

    both: list
    which: int

    def was_changed(self, i: int) -> bool:
        raise NotImplementedError

    def used(self) -> list:
        """The colors changed, the one chosen last first."""
        order = (self.which, 1 - self.which)
        return [self.both[i] for i in order if self.was_changed(i)]

    def choose(self, which: int) -> None:
        """The keys and the mouse change color `which` (0 or 1) now;
        changing which ends editing a custom slot."""
        if which != self.which:
            self.end_editing()
        self.which = which
        now = self.both[which]
        self.color = rgba(now) if now is not None else NO_COLOR
        self.chose()

    def chose(self) -> None:
        """What follows the color chosen to change."""

    def swap(self) -> None:
        """X: the two change places."""
        self.end_editing()
        self.both.reverse()
        self.choose(self.which)


class DrawingColorsPicker(PairColorPicker):
    """The two drawing colors in one chooser, as overlapping squares:
    foreground in front, background behind. The left button sets the
    foreground and the right button the background, on the rectangle, the
    strips, the swatches and when picking from the screen; the keys change
    the one ringed yellow. Clicking a square rings it, and so do Left and
    Right while the squares have the keys (`Pair`, a Tab stop after the
    alpha strip); X swaps the two colors.

    **Keep open** (its check box, `K`) keeps it open while the slide is
    drawn on: beside the editor (`beside`), not in front of it. Kept open,

    * a color is the drawing color as soon as it is chosen (`put`), and
      the chooser shows the drawing colors as they are, whatever changed
      them (`sync`);
    * the keys are the slide's until it is clicked, or `C` is pressed
      (`take_keys`): then they are its, the arrows going round its parts
      as in any chooser, until a click on the slide or Enter gives them
      back. Esc closes it, the colors as they were when it took them. A
      color chosen with the mouse is the brush's at once;
    * it has one line of keys left, and while the keys are the slide's
      (`asleep`) its letters and numbers are dim;
    * it steps aside while a box or the title menu is open (`aside`)."""

    two_buttons = True

    def __init__(self, ed, fg, bg, which: int, at, done: Callable):
        self.both = [rgba(fg), rgba(bg)]
        self.starts = list(self.both)
        self.which = which
        self.kept = False                    # Keep open is ticked
        self.keys = True                     # kept open: the keys are its, and not the slide's
        self.before = list(self.both)        # kept open: the colors there were when it took the keys
        self.pressed = False                 # kept open: a button went down on it, so its release is its too
        super().__init__(ed, "COLORS", self.both[which], at, done=done)
        self.pair_part = Pair(self)          # a Tab stop of its own, after the alpha strip, as they sit
        self.parts = Parts([self.field, *self.strips, self.pair_part, self.values, self.swatches], ed.app.now)
        if ed.app.keeps_colors:              # ticked the last time: it opens kept open, with the keys
            self.keep_open(True)

    # -- kept open: where it stands -----------------------------------------------------------
    @property
    def modal(self) -> bool:
        return not self.kept

    @property
    def aside(self) -> bool:
        """Kept open, it is hidden while a box or the title menu is open
        over it: one chooser shows at a time."""
        return self.kept and any(layer.sets_aside for layer in self.ed.app.stack.above(self))

    @property
    def beside(self) -> bool:
        return self.kept and not self.hidden and not self.aside

    @property
    def awake(self) -> bool:
        """Are the keys its? Always, but kept open: then after `C`, and
        while a value or a hex code is typed."""
        return not self.kept or self.keys or self.typing

    @property
    def in_front(self) -> bool:
        return self.awake

    @property
    def asleep(self) -> bool:
        return not self.awake

    def holds(self, x: int, y: int) -> bool:
        """Is a click here its own? On it, or while it, its rectangle or a
        strip is dragged; never while a stroke on the slide passes under it."""
        if not self.beside:
            return False
        if self.grab is not None or self.dragging is not None:
            return True
        return inside(self.box, x, y) and not self.ed.mid_gesture()

    def lit(self, part) -> bool:
        return self.awake and super().lit(part)

    def keep_keys(self) -> list:
        if self.typing:
            return [("Enter", "ok"), ("Esc", "stop")]
        return [("Enter", "ok"), ("Esc", "close")] if self.awake else [("C", "colors")]

    def keep_box(self):
        return keep_box(self.box, self.kept)

    # -- kept open: the colors -------------------------------------------------------------------
    def keep_open(self, on: bool) -> None:
        """The check box. Ticked, what is chosen so far becomes the drawing
        colors at once; it is remembered until the program quits, as where
        the box was put is."""
        self.kept = self.ed.app.keeps_colors = on
        self.keys = True
        if on:
            self.put()
            self.before = list(self.both)

    def put(self) -> None:
        """Kept open, the colors chosen are the drawing colors already."""
        if self.kept:
            self._done(*self.chosen())

    def sync(self) -> None:
        """Kept open, it shows the drawing colors as they are: changed on
        the slide (`Ctrl`+click, `X`), they change here, and a custom slot
        is edited no longer."""
        s = self.ed.session
        now = [rgba(s.style.ink or T.INK), rgba(s.bg_ink)]
        if now != self.both:
            self.both, self.starts = now, list(now)
            self.color = now[self.which]
            self.end_editing()

    def note_used(self) -> None:
        """The colors chosen since it last came to rest are ones to join
        the most recent, once they are drawn with (`Session.colors_chosen`)."""
        self.ed.session.colors_chosen(self.used())
        self.starts = list(self.both)

    def take_keys(self) -> None:
        """`C` on the slide while it is kept open: the keys are its."""
        self.sync()
        self.keys = True
        self.before = list(self.both)

    def give_back(self) -> None:
        """The keys are the slide's again, and the chooser stays."""
        self.keys = False
        self.note_used()

    def ok(self) -> None:
        """Enter. Kept open, the colors are in use already: the keys go
        back to the slide."""
        if self.kept:
            self.give_back()
        else:
            super().ok()

    def cancel(self) -> None:
        """Esc. Kept open, it closes, with the colors there were when it
        took the keys."""
        if self.kept:
            self.both = list(self.before)
            self.color = self.both[self.which]
            self.end_editing()
            self.put()
            self.close()
        else:
            super().cancel()

    def was_changed(self, i: int) -> bool:
        return self.both[i] != self.starts[i]

    def chosen(self) -> tuple:
        return (self.both[0], self.both[1], self.which)

    def set(self, color) -> None:
        super().set(color)
        self.both[self.which] = self.color
        self.put()

    def chose(self) -> None:
        """The foreground (0) or the background (1); kept open, the colors
        are the drawing colors at once."""
        self.put()

    # -- events -------------------------------------------------------------------------------------
    def handle(self, ev) -> bool:
        if not self.kept:
            return self.handle_own(ev)
        if self.hidden or self.aside:
            return False
        self.sync()
        if isinstance(ev, Key):
            used = self.awake
            if used:
                self.handle_own(ev)
        else:
            used = self.handle_mouse(ev)
        if self.kept and self.asleep and self.dragging is None and self.grab is None:
            self.note_used()                 # at rest: what was chosen can join the most recent
        return used

    def handle_mouse(self, ev) -> bool:
        """Kept open: what the mouse does on it is its own, and everything
        else is the slide's. A press on it gives it the keys (`take_keys`),
        a press on the slide gives them to the slide."""
        on = inside(self.box, ev.x, ev.y)
        if isinstance(ev, MouseDown):
            if not on:                       # a click on the slide: the slide's, and so are the keys
                self.stop_all_typing()
                self.keys = False
                return False
            if self.asleep:
                self.take_keys()             # Esc then goes back to the colors there are now
            self.pressed = True
            self.handle_own(ev)
            return True
        if isinstance(ev, MouseMove):
            if self.grab is not None or self.dragging is not None:
                self.handle_own(ev)
                return True
            return on and not self.ed.mid_gesture()      # a stroke on the slide passes under it
        if isinstance(ev, MouseUp):
            if not self.pressed:
                return False
            self.pressed = False
            self.handle_own(ev)
            return True
        return isinstance(ev, Wheel) and on

    def handle_own(self, ev) -> bool:
        if self.typing and isinstance(ev, Key):
            return super().handle(ev)
        if self.hidden:
            return False                     # stepped aside for pick from screen
        if isinstance(ev, Key) and ev.letter == "X" and not ev.ctrl:
            self.swap()
            return True
        if isinstance(ev, MouseDown) and ev.button == LEFT and inside(self.keep_box(), ev.x, ev.y):
            self.stop_all_typing()
            self.keep_open(not self.kept)    # clicked, the chooser has the keys, ticked or not
            self.pressed = self.kept
            return True
        if isinstance(ev, MouseDown) and inside(self.box, ev.x, ev.y) and not self.grabs(ev.x, ev.y):
            square = self.square_at(ev.x, ev.y)
            if square is not None:
                self.choose(square)
                self.focus_on(self.pair_part)
                return True
            self.place_parts()
            if any(part.contains(ev.x, ev.y) for part in [self.field, *self.strips]) \
                    or self.swatches.at(ev.x, ev.y) is not None or self.on_none_swatch(ev.x, ev.y):
                self.choose(0 if ev.button == LEFT else 1)      # the rectangle, a strip or a swatch: the button says which
        return super().handle(ev)

    def key(self, ev: Key) -> None:
        if ev.letter == "K" and not ev.ctrl:
            self.keep_open(not self.kept)
        else:
            super().key(ev)

    def draw(self, c, ctx=None) -> None:
        if self.kept:
            if self.aside:
                return
            self.sync()
        super().draw(c, ctx)

    def regions(self):
        return [] if self.kept and self.aside else super().regions()

    def place_parts(self) -> None:
        super().place_parts()
        bx, by = self.box[:2]
        fx, fy, fw, fh = PAIR_FRAME
        self.pair_part.box = (bx + fx, by + fy, fw, fh)

    def square_at(self, x: int, y: int):
        for which, (sx, sy) in enumerate(pair_squares(*self.box[:2])):
            if sx - 1 <= x <= sx + PAIR_SIZE and sy - 1 <= y <= sy + PAIR_SIZE:
                return which
        return None

    def foot_lines(self) -> list:
        """Kept open, one line: the check box and `keep_keys`. Else the check
        box first, where it stays when ticked, then E and # (no room for N);
        the part's keys on the next line; then the right button and X."""
        if self.kept:
            return [[]]
        return [[], self.key_line(), [("Right-click", "background"), ("X", "swap")], list(OK_LINE)]

    def paint_sample(self, c, x, y, lit):
        """Two overlapping squares, the foreground in front; the one every
        change goes to is ringed yellow."""
        if lit == "pair":                    # the squares have the keys: framed in blue, as the swatches are
            fx, fy, fw, fh = PAIR_FRAME
            c.frame(x + fx, y + fy, fw, fh, T.SEL)
        (fgx, fgy), (bgx, bgy) = pair_squares(x, y)
        swatch(c, bgx, bgy, self.both[1], PAIR_SIZE, selected=self.which == 1, ring=T.HOT)
        swatch(c, fgx, fgy, self.both[0], PAIR_SIZE, selected=self.which == 0, ring=T.HOT)

    def paint_extras(self, c, x, y, w, h, lit, ink, before_foot):
        """The Keep open check box on the first line of keys, and after it
        E and # (not kept open) or `keep_keys` at the right (kept open)."""
        if before_foot:
            return
        spot = keep_box((x, y, w, h), self.kept)
        draw_keep(c, spot, self.kept, ink)
        if not self.kept:
            hints(c, spot[0] + spot[2] + GAP, spot[1] + 1, EYEDROPPER_LINE)
        elif self.keep_keys():
            keys = self.keep_keys()
            hints(c, x + w - 5 - hints_w(keys), spot[1] + 1, keys)

    def take(self, color, button: int = LEFT) -> None:
        """Pick from screen: the left button takes the foreground, the right
        the background. Kept open, the keys stay the chooser's, as they were
        for `E`."""
        self.choose(0 if button == LEFT else 1)
        super().take(color, button)


class ShapeColorPicker(PairColorPicker):
    """A rectangle's, circle's or closed polygon's outline and fill in one
    chooser. The preview is a sample of the shape, its fill inside a ring of
    its outline. Which one the chooser changes is chosen by the
    Outline and Interior buttons (a third part: Tab reaches them, Left and
    Right choose), by O and I, or by a click on the ring or the inside; X swaps
    the two. Only what was changed is set: the outline, the fill, or both.
    Either may be None (a hollow shape's fill): it stays so unless changed."""

    def __init__(self, ed, kind: str, outline, fill, which: int, at, apply=None, done=None, cancel=None):
        self.kind = kind
        self.both = [outline, fill]          # either may be None: no outline, no fill
        self.which = which                   # 0: the outline, 1: the fill
        self.touched = set()                 # which of the two have been changed
        start = self.both[which]
        self.radios = Radios(["&Outline", "&Interior"], which, name="which", hint="outline/interior", across=True)
        super().__init__(ed, self.title_for(which), start, at, apply, done, cancel)
        self.parts = Parts(self.color_parts() + [self.swatches, self.radios], ed.app.now)

    @staticmethod
    def title_for(which: int) -> str:
        return ("OUTLINE COLOR", "INTERIOR COLOR")[which]

    def chosen(self) -> tuple:
        return (self.both[0], self.both[1], frozenset(self.touched))

    def was_changed(self, i: int) -> bool:
        return i in self.touched

    def body_h(self):
        return RADIOS_Y + RADIOS_H                # and a row of Outline and Interior

    def paint_sample(self, c, x, y, lit):
        """A sample of the shape, its fill inside a ring of its outline (the
        heading names the part being changed)."""
        px, py = sample_spot(x, y)
        checker(c, px, py, 25, 25, 3)
        sample_shape(self.kind, px + 1, py + 1, self.both[0], self.both[1]).raster().apply(c)
        c.frame(px - 1, py - 1, 27, 27, T.EDGE)

    def paint_extras(self, c, x, y, w, h, lit, ink, before_foot):
        """The Outline and Interior buttons, and X."""
        if before_foot:
            self.radios.draw(c, x + 5, y + RADIOS_Y + 1, 0, lit == self.radios.name)
            hints(c, x + 5 + self.radios.width() + 10, y + RADIOS_Y + 2, [("X", "swap")])

    def changed(self) -> None:
        self.both[self.which] = self.color
        self.touched.add(self.which)
        super().changed()

    def chose(self) -> None:
        """The outline (0) or the fill (1): its button, and the heading."""
        self.radios.index = self.which
        self.title = self.title_for(self.which)
        self.unset = False                   # what the two are is `both`, and `touched`

    def swap(self) -> None:
        self.touched = {0, 1}
        super().swap()
        ColorPicker.changed(self)            # both are set, whichever is being changed

    def key(self, ev: Key) -> None:
        k = ev.key.lower() if len(ev.key) == 1 else ev.key
        if k in ("o", "i") and not ev.ctrl:
            self.choose(0 if k == "o" else 1)
        elif k == "x" and not ev.ctrl:
            self.swap()
        else:
            super().key(ev)
            self.follow_radios()

    def follow_radios(self) -> None:
        """The buttons were pressed (the arrows, a click): change that one."""
        if self.radios.index != self.which:
            self.choose(self.radios.index)

    def mouse(self, ev) -> None:
        if isinstance(ev, MouseDown) and inside(self.box, ev.x, ev.y):
            part = self.part_at(ev.x, ev.y)
            if part is not None:
                self.choose(part)
                return
        super().mouse(ev)
        self.follow_radios()

    def part_at(self, x: int, y: int):
        """0 on the sample's ring (or a pixel beside it), 1 inside it, else None."""
        px, py = (n + 1 for n in sample_spot(*self.box[:2]))
        if not (px <= x < px + SAMPLE and py <= y < py + SAMPLE):
            return None
        ring = sample_shape(self.kind, px, py, (255, 255, 255, 255), None).raster()
        near = any(ring.covers(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
        return 0 if near else 1
