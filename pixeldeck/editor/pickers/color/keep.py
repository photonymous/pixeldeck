"""Keep open: a color chooser that stays open beside the editor.

A chooser opened directly on the slide (`C`, Tools > Colors...,
Interior > Color...) offers a Keep open check box (`K`). While the box is
checked, the chooser stays open while the user works on the slide: it sits
beside the editor (`beside`), not in front of it.

* While the keys belong to the slide (`asleep`), the chooser shows what
  `C` would color at that moment (`follow`): the selected objects, the
  next object the tool makes, or the drawing colors, as they are now.
* A click on the chooser or `C` gives the chooser the keys (`take_keys`)
  and starts a visit. Tab and the arrows then move through its parts as
  in any chooser. Enter, or a click on the slide, ends the visit
  (`give_back`), and the keys belong to the slide again. Esc reverts the
  visit and closes the chooser.
* The colors of selected objects show as a preview during a visit, and
  the end of the visit keeps them as one undo step. A click on the slide
  keeps them before the click acts. The drawing colors and the colors of
  the next object are session values (`Target.session`): each change
  takes effect at once (`put`) and makes no undo step.
* Kept open, the chooser has one line of keys. While the keys belong to
  the slide, its letters and numbers are dim.
* The chooser is hidden while a box or the title menu is open over it
  (`aside`).
"""

from __future__ import annotations

from ....doc.style import rgba
from ....pixels.events import Key, MouseDown, MouseMove, MouseUp, Wheel
from ....pixels.geom import inside


class KeepOpen:
    """Mixed into `ColorPicker`, before `Picker`. The chooser offers Keep
    open when it was given `find`, the function that finds its target
    afresh."""

    def start_keep(self) -> None:
        self.kept = False                    # Keep open is checked
        self.keys = True                     # kept open: the keys are the chooser's, not the slide's
        self.before: list = []               # kept open: the colors there were when it took the keys
        self.pressed = False                 # kept open: a button was pressed on it, so the release is its too

    @property
    def keeps(self) -> bool:
        """Does it offer Keep open?"""
        return self.find is not None

    # -- where it stands --------------------------------------------------------------------------
    @property
    def modal(self) -> bool:
        return not self.kept

    @property
    def aside(self) -> bool:
        """Kept open, it is hidden while a box or the title menu is open
        over it, so that one chooser shows at a time."""
        return self.kept and any(layer.sets_aside for layer in self.ed.app.stack.above(self))

    @property
    def beside(self) -> bool:
        return self.kept and not self.hidden and not self.aside

    @property
    def awake(self) -> bool:
        """Do the keys belong to the chooser? Always, unless it is kept
        open: then only after a click on it or `C`, and while a value or a
        hex code is typed."""
        return not self.kept or self.keys or self.typing

    @property
    def in_front(self) -> bool:
        return self.awake

    @property
    def asleep(self) -> bool:
        return not self.awake

    def holds(self, x: int, y: int) -> bool:
        """Is a click here the chooser's? On the chooser, or while the
        chooser, its rectangle or a strip is dragged; never while a stroke
        on the slide passes under it."""
        if not self.beside:
            return False
        if self.grab is not None or self.dragging is not None:
            return True
        return inside(self.box, x, y) and not self.ed.mid_gesture()

    def lit(self, part) -> bool:
        return self.awake and self.parts.lit(part)

    def keep_keys(self) -> list:
        """The keys shown at the right of the line of the check box, kept open."""
        if self.typing:
            return [("Enter", "ok"), ("Esc", "stop")]
        return [("Enter", "ok"), ("Esc", "close")] if self.awake else [("C", "colors")]

    # -- the colors ----------------------------------------------------------------------------------
    def keep_open(self, on: bool) -> None:
        """The check box. Checked, the colors chosen so far take effect at
        once. The setting is remembered until the program quits, as the
        position of the chooser is."""
        self.kept = self.ed.app.keeps_colors = on
        self.keys = True
        if on:
            self.put()
            self.before = list(self.held)

    def put(self) -> None:
        """Kept open, session values chosen (the drawing colors, the next
        object's colors) take effect at once."""
        if self.kept and self.target.session:
            self._done(*self.chosen())

    def follow(self) -> None:
        """Kept open, the chooser shows what `C` would color now: another
        target when the selection, the tool or the slide changed, and the
        colors as they are when something else changed them (`Ctrl`+click,
        `X`, undo). A custom slot is then no longer edited."""
        target = self.find()
        same = target.of == self.target.of
        if same and [rgba(c) if c is not None else None for c in target.colors] == self.held:
            return
        self.aim(target, self.which if same else None)

    def note_used(self) -> None:
        """The colors chosen since the chooser last came to rest join the
        most recent colors once they are drawn with (`Session.colors_chosen`)."""
        self.ed.session.colors_chosen(self.used())
        self.starts = list(self.held)

    def take_keys(self) -> None:
        """`C` on the slide, or a click on the chooser, while it is kept
        open: the keys are the chooser's, and a visit starts. A text object
        being typed is finished first, and stays selected for the visit."""
        if self.ed.typing is not None:
            self.ed.finish_typing()
        self.follow()
        self.keys = True
        self.before = list(self.held)

    def give_back(self) -> None:
        """The visit ends, and the keys belong to the slide again; the
        chooser stays open. The colors of selected objects are kept as one
        undo step, which also adds them to the most recent colors."""
        self.keys = False
        if self.target.session:
            self.note_used()
            return
        if self.touched:
            self.ed.session.colors_chosen(self.used())
            self._done(*self.chosen())
        self.starts, self.touched = list(self.held), set()

    # -- Enter and Esc -------------------------------------------------------------------------------
    def ok(self) -> None:
        """Enter. Kept open, the colors are in use already: the keys go
        back to the slide."""
        if self.kept:
            self.give_back()
        else:
            self.ed.session.colors_chosen(self.used())
            super().ok()

    def cancel(self) -> None:
        """Esc. Kept open, the visit is reverted and the chooser closes:
        session values are those it had when it took the keys, and the
        preview of selected objects is dropped."""
        if self.kept:
            if self.target.session:
                self.held = list(self.before)
                self.end_editing()
                self.put()
            else:
                self._cancel()
            self.close()
        else:
            super().cancel()

    # -- events --------------------------------------------------------------------------------------
    def handle(self, ev) -> bool:
        if not self.kept:
            return self.handle_own(ev)
        if self.hidden or self.aside:
            return False
        if self.asleep:
            self.follow()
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
        """Kept open, what the mouse does on the chooser is the chooser's,
        and everything else is the slide's. A press on the chooser gives it
        the keys (`take_keys`), and a press on the slide gives them to the
        slide."""
        on = inside(self.box, ev.x, ev.y)
        if isinstance(ev, MouseDown):
            if not on:                       # a click on the slide: the visit ends before the click acts
                self.stop_all_typing()
                if self.keys:
                    self.give_back()
                self.keys = False
                return False
            if self.asleep:
                self.take_keys()             # Esc then restores the colors there are now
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
