"""The color chooser (`ColorPicker`), and one opened over another box
(`color_over`, `sub_color`)."""

from __future__ import annotations

from typing import Callable, Optional, Tuple
from ....doc.style import NO_COLOR, rgba
from ....pixels.events import LEFT, RIGHT, Key, MouseDown, MouseMove, MouseUp
from ....pixels.geom import clamp, inside
from ....ui import theme as T
from ....ui.boxtext import (FIELD_H, GAP, OK_LINE, PAD, box_foot, box_panel, checker, cursor, fit_moved, font,
                            foot_h, hints, hints_w, swatch, text_w)
from ....ui.parts import Part, Parts
from ..base import Picker
from ..screen import PickFromScreen
from .draw import draw_hsv, draw_keep, draw_sample, draw_swatch_row, draw_values, row_name, sample_masks
from .keep import KeepOpen
from .layout import (BODY_H, CUSTOM, EYEDROPPER_LINE, HEX_MAX, NONE_CHANNEL, NO_COLOR_KEY, PAIR_FRAME, PAIR_SIZE,
                     SAMPLE, SWATCHES, SWATCH_STEP, SWATCH_Y, W_, hex_field, hs_box, keep_box, none_ring, pair_squares,
                     sample_spot, strip_box, swatches_frame, value_field)
from .model import HEX_DIGITS, hex_text, hsv_rgb, rgb_hsv, typed_color
from .parts import HSField, Pair, Strip, Swatches, Values
from .targets import Target, one_color


class ColorPicker(KeepOpen, Picker):
    """The color chooser. It edits a target (targets.py) that has one
    color or two, in one of three forms:

    * one color, shown as one square;
    * the two drawing colors, shown as two overlapping squares: the
      foreground in front, the background behind. The keys change the
      square ringed in yellow. A click on a square rings it, and so do
      Left and Right while the squares have the keys (`Pair`, a Tab stop
      after the alpha strip);
    * a shape's outline and interior, shown as a sample of the shape
      (`draw_sample`). `O`, `I`, and a click on the outline or inside the
      sample select the color that the keys change; the heading names it.
      Only the colors that were changed are set. Either color may be None
      (a hollow shape's interior), and it stays None unless it is changed.

    With two colors, the left button sets the selected color, and the
    right button selects the second color and sets it, on the rectangle,
    the strips, the swatches, the no color swatch and with the eyedropper.
    The heading, the ring and the values therefore always show the color
    that the mouse changes. The target remembers the color the user
    selects (`select`), for the next chooser. `X` swaps the two colors.
    With one color, both buttons set it. The colors changed join the most
    recent colors, the color changed last first."""

    help_name = "picker.color"
    help_title = "COLOR CHOOSER"

    def __init__(self, ed, target: Target, at, find: Optional[Callable[[], Target]] = None):
        """`find`: the function that finds the target afresh. A chooser
        given one offers Keep open, and kept open, it follows that target."""
        super().__init__(ed, at)
        self.find = find
        self.channel = 0
        self.field, self.values, self.swatches = HSField(self), Values(self), Swatches(self)
        self.strips = (Strip(self, 0), Strip(self, 1))
        self.pair_part = Pair(self)          # a Tab stop of its own, after the alpha strip, where it sits
        self.hidden = False             # stepped aside for pick from screen
        self.box = (0, 0, W_, 0)
        self.dragging: Optional[Part] = None     # the rectangle or a strip, while one is dragged
        self.typed: Optional[str] = None     # the hex code being typed in the heading, if one is
        self.value: Optional[Tuple[int, str]] = None   # (channel, digits) while a value is typed
        self.editing: Optional[int] = None   # the custom slot that follows the color, if one does
        self.start_keep()
        self.parts: Optional[Parts] = None
        self.aim(target)
        self._hsv = (0, 0, 255) if self.color == NO_COLOR else rgb_hsv(self.color)   # the chooser's own, so
        self._hsv_rgb = tuple(self.color[:3])   # that a step the 8 bits round away still moves the ring
        self.before_typing, self.unset_before_typing = self.color, self.unset
        if self.keeps and ed.app.keeps_colors:   # checked the last time: it opens kept open, with the keys
            self.keep_open(True)

    @classmethod
    def single(cls, ed, title: str, color, at, apply: Optional[Callable] = None, done: Optional[Callable] = None,
               cancel: Optional[Callable] = None):
        """A chooser of one color. `color` None: there is no color now (a
        hollow shape's interior, from a deck saved with one). The chooser
        then starts fully transparent, and Enter with nothing changed
        leaves the color as it was."""
        return cls(ed, one_color(title, color, apply, done, cancel), at)

    def aim(self, target: Target, which: Optional[int] = None) -> None:
        """The chooser edits `target` from now on, with color `which`
        selected for the keys (None: the target's own choice). The part
        that has the keys keeps them, if the new form has that part."""
        self.target = target
        self._apply, self._done, self._cancel = target.apply, target.done, target.cancel
        self.form, self.kind, self.titles = target.form, target.kind, target.titles
        self.held = [rgba(c) if c is not None else None for c in target.colors]
        self.starts = list(self.held)        # the colors when it last came to rest, to tell which were changed
        self.touched = set()                 # the indexes of the colors that were changed
        focus = self.parts.focus if self.parts is not None else None
        self.parts = Parts(self.form_parts(), self.ed.app.now)
        if focus in self.parts.parts:
            self.parts.at = self.parts.parts.index(focus)
        self.which = -1
        self.choose(target.which if which is None or which >= len(self.held) else which)

    def form_parts(self) -> list:
        """The parts that take the keys, in Tab order."""
        if self.form == "pair":
            return [self.field, *self.strips, self.pair_part, self.values, self.swatches]
        return self.color_parts() + [self.swatches]

    @property
    def unset(self) -> bool:
        """Is there no color, and none chosen yet?"""
        return self.held[self.which] is None

    def chosen(self) -> tuple:
        if self.form == "pair":
            return (self.held[0], self.held[1], self.which)
        if self.form == "shape":
            return (self.held[0], self.held[1], frozenset(self.touched))
        return (self.held[0],)

    def choose(self, which: int) -> None:
        """The keys and the mouse change color `which` (0 or 1) from now on.
        Selecting the other color ends editing a custom slot."""
        if which != self.which:
            self.end_editing()
        self.which = which
        now = self.held[which]
        self.color = now if now is not None else NO_COLOR
        self.title = self.titles[which]
        self.put()

    def select(self, which: int) -> None:
        """The user selects color `which`: with `O` or `I`, a click on the
        sample or a square, the arrows on the squares, or the right button.
        The target remembers it (`Target.remember`)."""
        self.choose(which)
        self.target.remember(which)

    def swap(self) -> None:
        """`X`: the two colors change places."""
        self.end_editing()
        self.held.reverse()
        self.touched = {0, 1}
        self.choose(self.which)
        self.changed()

    def color_parts(self) -> list:
        """The parts that mix the color, in Tab order: the rectangle, the
        brightness and alpha strips, the row of values."""
        return [self.field, *self.strips, self.values]

    def hsv(self) -> tuple:
        """The color's hue, saturation and brightness: the ones last set,
        while the color is still what they make; worked out again once the
        color was changed some other way (typed, a swatch, the eyedropper),
        a gray keeping the hue there was. No color keeps all three where
        they were (grayed out, the color they show is the one to go back to)."""
        rgb = tuple(self.color[:3])
        if rgb != self._hsv_rgb:
            if self.color != NO_COLOR:
                self._hsv = rgb_hsv(rgb, self._hsv)
            self._hsv_rgb = rgb
        return self._hsv

    def set_hsv(self, h: int, s: int, v: int) -> None:
        """A new hue (0-360), saturation and brightness (0-255), each kept in range.
        Values that are all as they were change nothing: a click on the
        brightness strip where its knob already is leaves alpha 0 at 0."""
        hsv = (clamp(h, 0, 360), clamp(s, 0, 255), clamp(v, 0, 255))
        if hsv == self.hsv():
            return
        rgb = hsv_rgb(*hsv)
        self._hsv, self._hsv_rgb = hsv, rgb
        self.set_rgb(*rgb)

    def colors(self):
        """The two rows of swatches: the deck's recent colors, and its
        custom slots (None where one is empty)."""
        s = self.ed.session
        return (s.deck.recent[:SWATCHES], s.deck.custom[:SWATCHES])

    def custom_slots(self) -> list:
        custom = list(self.ed.session.deck.custom)
        return custom + [None] * (SWATCHES - len(custom))

    def take_slot(self, row: int, n: int, click: bool = False) -> None:
        """Swatch `n` of `row` was chosen, by a `click` or an arrow. A MOST
        RECENT one gives its color and ends editing. A custom slot is edited
        from then on: a filled one gives its color first; an empty one is
        given the color by a click, and by an arrow only at the next change
        of the color (or `+`), so that arrows crossing the row fill nothing.
        A second click on the filled slot being edited ends editing it."""
        if row != CUSTOM:
            self.end_editing()
            cols = self.colors()[row]
            if n < len(cols):
                self.set_rgb(*cols[n][:3])
            return
        slot = self.custom_slots()[n]
        if click and slot is not None and n == self.editing:
            self.end_editing()
            return
        self.editing = None                  # not the slot that was edited: it keeps its color
        if slot is not None:
            self.set_rgb(*slot)
            self.editing = n
        elif click:
            self.store_custom(n)
        else:
            self.editing = n

    def end_editing(self) -> None:
        """No custom slot is edited any more: what is mixed next goes into none."""
        self.editing = None
        if self.swatches.row == CUSTOM:
            self.swatches.index = -1

    def store_custom(self, n: Optional[int] = None) -> None:
        """The color goes into custom slot `n` (`+`: the slot being edited,
        else the first empty one), which is edited from then on."""
        if self.unset:
            return
        slots = self.custom_slots()
        if n is None:
            n = self.editing if self.editing is not None else \
                next((i for i, c in enumerate(slots) if c is None), None)
            if n is None:
                return
        slots[n] = tuple(self.color[:3])
        self.ed.session.set_custom(slots)
        self.editing = n
        self.swatches.row, self.swatches.index = CUSTOM, n

    def remove_custom(self, n: int) -> None:
        """`Del`: custom slot `n` is emptied, and edited no longer."""
        slots = self.custom_slots()
        if 0 <= n < SWATCHES:
            slots[n] = None
            self.ed.session.set_custom(slots)
            if self.editing == n:
                self.end_editing()

    def slot_keys(self) -> list:
        """The keys for the custom slot being edited, beside the row's name:
        `Del` empties a filled one, `+` fills an empty one."""
        if self.editing is None or self.asleep:
            return []
        if self.custom_slots()[self.editing] is not None:
            return [("Del", "delete")]
        return [("+", "assign")]

    def follow_custom(self) -> None:
        """The color changed: so does the custom slot being edited."""
        if self.editing is not None and not self.unset:
            slots = self.custom_slots()
            slots[self.editing] = tuple(self.color[:3])
            self.ed.session.set_custom(slots)

    def used(self) -> list:
        """The colors changed, the color changed last first. They join the
        deck's most recent colors once they are used (`Session.colors_chosen`):
        at once, for an object's color."""
        order = (self.which, 1 - self.which) if len(self.held) == 2 else (0,)
        return [self.held[i] for i in order if self.held[i] is not None and self.held[i] != self.starts[i]]

    def changed(self) -> None:
        super().changed()
        self.put()

    @property
    def typing(self) -> bool:
        """Is a hex code, or a value, being typed?"""
        return self.typed is not None or self.value is not None

    def set(self, color) -> None:
        color = rgba(color)
        if color != self.color or self.unset:
            self.color = self.held[self.which] = color
            self.touched.add(self.which)
            self.follow_custom()
            self.changed()

    def set_rgb(self, r: int, g: int, b: int) -> None:
        """New red, green and blue; the alpha stays as it is. One exception:
        a fully see-through color becomes solid, since nothing would be
        seen of the color it was just given (the background drawing color
        starts see-through, and choosing a swatch for it must show)."""
        self.set((r, g, b, self.color[3] or 255))

    def take(self, color, button: int = LEFT) -> None:
        """A color picked from the screen (see `set_rgb`). With two colors,
        the left button sets the selected color, and the right button
        selects the second color and sets it. Kept open, the keys stay the
        chooser's, as they were for `E`."""
        if len(self.held) == 2 and button != LEFT:
            self.select(1)
        self.set_rgb(*color[:3])

    def no_color(self) -> None:
        """The no color swatch was clicked, or Space or `N`
        pressed: the color is no color. It ends editing a custom slot,
        which keeps its color (custom slots hold colors you can see)."""
        self.end_editing()
        self.set(NO_COLOR)

    def mixed(self) -> tuple:
        """The color, or for no color the one its grayed ring and strips
        show, at alpha 0: where a value stepped or typed starts from."""
        return hsv_rgb(*self.hsv()) + (0,) if self.color == NO_COLOR else self.color

    def set_channel_value(self, n: int, v: int) -> None:
        """Value `n` (R, G, B, A) is `v`. From no color, the others are
        those of the color the ring and strips show, grayed out."""
        none = self.color == NO_COLOR
        col = list(self.mixed())
        col[n] = clamp(v, 0, 255)
        if none and col[3] == 0 and n == 3:
            return                               # alpha 0 again: still no color
        if n < 3 and col[:3] != list(self.color[:3]):
            self.set_rgb(*col[:3])
        else:
            self.set(tuple(col))

    def handle_own(self, ev) -> bool:
        """An event that is the chooser's own: every event while it is not
        kept open. What only some forms do comes first: the check box, and a
        click on the sample. With two colors, the right button on the
        rectangle, a strip, a swatch or the no color swatch selects the
        second color, which it then sets."""
        if self.typing and isinstance(ev, Key):
            return self.handle_mix(ev)
        if self.hidden:
            return False                     # stepped aside for pick from screen
        if isinstance(ev, MouseDown) and self.typing:
            self.stop_all_typing()
        if isinstance(ev, MouseDown) and ev.button == LEFT and self.keeps and inside(self.keep_box(), ev.x, ev.y):
            self.keep_open(not self.kept)    # clicked, the chooser has the keys, checked or not
            self.pressed = self.kept
            return True
        if isinstance(ev, MouseDown) and inside(self.box, ev.x, ev.y) and not self.grabs(ev.x, ev.y):
            part = self.sample_part(ev.x, ev.y)
            if part is not None:
                self.select(part)
                if self.form == "pair":
                    self.focus_on(self.pair_part)
                return True
            self.place_parts()
            if len(self.held) == 2 and ev.button != LEFT and (any(part.contains(ev.x, ev.y) for part in [self.field, *self.strips])
                                        or self.swatches.at(ev.x, ev.y) is not None
                                        or self.on_none_swatch(ev.x, ev.y)):
                self.select(1)
        return self.handle_mix(ev)

    def handle_mix(self, ev) -> bool:
        """What every form does: typing a hex code or a value, the no color
        swatch, `Ctrl+V`, and then what every box does (`Dialog.handle`)."""
        if self.hidden:
            return False
        if isinstance(ev, Key) and self.typed is not None:
            self.type_key(ev)
            return True
        if isinstance(ev, Key) and self.value is not None:
            self.type_value_key(ev)
            return True
        if isinstance(ev, MouseDown) and self.typing:
            self.stop_all_typing()
        if isinstance(ev, MouseDown) and ev.button == LEFT and inside(hex_field(*self.box[:3]), ev.x, ev.y) \
                and hex_field(*self.box[:3])[0] >= 0:
            self.start_typing()               # the readout, though it is in the heading that drags
            return True                       # (dragged partly off the left edge, it drags like the rest)
        if isinstance(ev, MouseDown) and ev.button in (LEFT, RIGHT):
            for n in range(4):
                if inside(value_field(*self.box[:2], n), ev.x, ev.y):
                    self.start_value(n)
                    return True
            if self.on_none_swatch(ev.x, ev.y):
                self.channel = NONE_CHANNEL      # the keys on it, as a click on a box puts them there
                self.focus_on(self.values)
                self.no_color()
                return True
        if isinstance(ev, Key) and ev.ctrl and ev.key.lower() == "v":
            self.paste_hex()
            return True
        if isinstance(ev, Key) and ev.key == "?" and self.on_none():
            self.ed.help.about("picker.no_color", "NO COLOR", *self.help_at())    # help for what the keys are on
            return True
        return Picker.handle(self, ev)

    def on_none(self) -> bool:
        """Are the keys on the no color swatch?"""
        return self.parts.focus is self.values and self.channel == NONE_CHANNEL

    # -- typing a hex code ----------------------------------------------------------------------
    def on_none_swatch(self, x: int, y: int) -> bool:
        """Is (x, y) on the no color swatch or its ring?"""
        return inside(none_ring(*self.box[:2]), x, y)

    def stop_all_typing(self) -> None:
        """Whatever is typed, a hex code or a value, is kept, and typing ends."""
        self.stop_typing(keep=True)
        self.stop_value(keep=True)

    def focus_on(self, part) -> None:
        """The keys go to this part, if they are not its already."""
        if self.parts.focus is not part:
            self.parts.give(part, self.ed.app.now)

    def start_typing(self) -> None:
        self.stop_value(keep=True)
        self.typed = ""
        self.before_typing, self.unset_before_typing = self.color, self.unset

    # -- typing a value -------------------------------------------------------------------------
    def start_value(self, n: int) -> None:
        """Channel `n`'s box becomes empty, to type a number in; the row
        of values gets the keys, on that box."""
        self.stop_typing(keep=True)
        self.channel = n
        self.focus_on(self.values)
        self.value = (n, "")
        self.before_typing, self.unset_before_typing = self.color, self.unset

    def stop_value(self, keep: bool) -> None:
        """Typing the value ends: kept, or (Esc) the color as it was before."""
        if self.value is not None and not keep and self.color != self.before_typing:
            self.back_to_before_typing()
        self.value = None

    def type_value_key(self, ev: Key) -> None:
        """While a value is typed: digits (none that would make more than
        255), Backspace, Enter (typing ends, the chooser stays open), Esc
        (back to the color there was); Tab and Right, which keep the value
        and go on to type in the next box (Shift+Tab, Left: the one before);
        and Up and Down, which keep it and step it as the row's arrows do."""
        n, digits = self.value
        k = ev.key
        if self.typing_key(ev, self.stop_value):
            pass
        elif k in ("Tab", "Left", "Right"):
            back = k == "Left" or (k == "Tab" and ev.shift)
            self.stop_value(keep=True)
            self.start_value((n + (-1 if back else 1)) % 4)
        elif k in ("Up", "Down"):
            self.stop_value(keep=True)
            self.values.key(ev)
        elif k == "Backspace":
            digits = digits[:-1]
            self.value = (n, digits)
            self.set_channel_value(n, int(digits) if digits else self.before_typing[n])
        elif len(k) == 1 and k.isdigit() and not ev.ctrl and int(digits + k) <= 255 and len(digits) < 3:
            digits = (digits + k).lstrip("0") or "0"
            self.value = (n, digits)
            self.set_channel_value(n, int(digits))

    def typing_key(self, ev: Key, stop: Callable) -> bool:
        """What every field typed in takes: Esc (`stop` without keeping:
        back to the color there was), Enter (`stop`, keeping it; the chooser
        stays open) and `?`. True if `ev` was one of them."""
        if ev.key in ("Esc", "Enter"):
            stop(keep=ev.key == "Enter")
        elif ev.key == "?":
            self.explain()
        else:
            return False
        return True

    def stop_typing(self, keep: bool) -> None:
        """Typing ends: with `keep`, a short code typed (F0A) counts too;
        without (Esc), the color goes back to what it was before typing."""
        if keep and self.typed is not None:
            color = typed_color(self.typed, self.before_typing[3], finished=True)
            if color is not None:
                self.set(color)
        elif self.typed is not None and self.color != self.before_typing:
            self.back_to_before_typing()
        self.typed = None

    def back_to_before_typing(self) -> None:
        """Esc while typing: the color there was, and no color if there was none."""
        self.set(self.before_typing)
        if self.unset_before_typing:
            self.held[self.which] = None

    def type_key(self, ev: Key) -> None:
        """While a hex code is typed: its digits, Backspace, Enter (typing
        ends with the code, and the chooser stays open: a second Enter is
        OK) and Esc (back to the color there was before typing; the chooser
        stays too)."""
        k = ev.key
        if self.typing_key(ev, self.stop_typing):
            pass
        elif k == "Backspace":
            self.typed = self.typed[:-1]
        elif ev.ctrl and k.lower() == "v":
            self.paste_hex()
        elif len(k) == 1 and k.upper() in HEX_DIGITS and len(self.typed) < HEX_MAX and not ev.ctrl:
            self.typed += k.upper()
            color = typed_color(self.typed, self.before_typing[3])
            if color is not None:
                self.set(color)                 # shown at once, at 6 digits and at 8

    def paste_hex(self) -> None:
        """Ctrl+V: a hex code from the clipboard (#FF00AA, ff00aa80, F0A) is the color."""
        color = typed_color(self.ed.app.platform.get_clipboard_text() or "", self.color[3], finished=True)
        if color is not None:
            self.typed = None
            self.set(color)

    @property
    def focus(self) -> str:
        """The name of the part that has the keys: "field", "brightness",
        "alpha", "values", "swatches", or "pair", the drawing colors'
        squares."""
        return self.parts.focus.name

    def key(self, ev: Key) -> None:
        """E, #, +, N and Del are the chooser's own, and a digit while a part
        that mixes the color has the keys (it types in the box chosen in the
        row of values); Tab and the arrows are its parts'."""
        k = ev.key
        if len(self.held) == 2 and ev.letter == "X" and not ev.ctrl:
            self.swap()
        elif self.form == "shape" and ev.letter in ("O", "I") and not ev.ctrl:
            self.select(0 if ev.letter == "O" else 1)
        elif self.keeps and ev.letter == "K" and not ev.ctrl:
            self.keep_open(not self.kept)
        elif k == "#":
            self.start_typing()
        elif k in ("+", "=") and not ev.ctrl:
            self.store_custom()
        elif ev.letter == "N" and not ev.ctrl:
            self.no_color()
        elif k in ("Del", "Backspace") and self.editing is not None \
                and self.custom_slots()[self.editing] is not None:
            self.remove_custom(self.editing)
        elif len(k) == 1 and k.isdigit() and not ev.ctrl and self.parts.focus in self.color_parts() \
                and self.channel != NONE_CHANNEL:
            self.start_value(self.channel)
            self.type_value_key(ev)
        elif ev.letter == "E" and not ev.ctrl:
            self.hidden = True
            self.ed.app.stack.push(PickFromScreen(self.ed, self))
        else:
            self.parts.key(ev, self.ed.app.now)

    def mouse(self, ev) -> None:
        if isinstance(ev, MouseDown):
            if inside(self.box, ev.x, ev.y):
                self.place_parts()
                self.parts.click(ev.x, ev.y, self.ed.app.now)
        elif isinstance(ev, MouseMove):
            if self.dragging is not None:
                self.dragging.track(ev.x, ev.y)
        elif isinstance(ev, MouseUp):
            self.dragging = None

    def sample_part(self, x: int, y: int) -> Optional[int]:
        """The color whose part of the sample is at (x, y): a drawing color's
        square, or a shape's outline (0) or interior (1). None elsewhere."""
        if self.form == "pair":
            for which, (sx, sy) in enumerate(pair_squares(*self.box[:2])):
                if sx - 1 <= x <= sx + PAIR_SIZE and sy - 1 <= y <= sy + PAIR_SIZE:
                    return which
            return None
        if self.form != "shape":
            return None
        px, py = (n + 1 for n in sample_spot(*self.box[:2]))
        if not (px - 1 <= x <= px + SAMPLE and py - 1 <= y <= py + SAMPLE):
            return None
        return 1 if (x - px, y - py) in sample_masks(self.kind)[1] else 0      # the thin line is the interior's

    # -- how it is laid out and drawn --------------------------------------------------------
    def key_line(self) -> list:
        """The keys of the part that has them (of the hex code or the value,
        while one is typed), and Tab."""
        if self.typed is not None:
            keys = [("0-9 A-F", "hex"), ("Esc", "stop")]
        elif self.value is not None:
            keys = [("0-9", "0 to 255"), ("Esc", "stop")]
        else:
            keys = list(self.parts.focus.hints or HSField.hints)
        return keys + ([("Tab", "next")] if self.typed is None else [])    # Tab does nothing in a hex code

    def foot_lines(self) -> list:
        """Its lines of keys. Kept open, one line, which holds the check
        box and `keep_keys`. Otherwise, a chooser that offers Keep open has
        the check box first, where it stays when it is checked, with E and
        # beside it (`paint_extras`); then the active part's keys; then the
        lines of the form; then Enter, Esc and `?`. Without the check box,
        E and # have a line of their own after the part's keys, and with
        one color, N joins them."""
        if self.kept:
            return [[]]
        if self.form == "pair":
            form = [[("Right-click", "background"), ("X", "swap")]]
        elif self.form == "shape":
            form = [[("O", "outline"), ("I", "interior"), ("X", "swap")], [("Right-click", "interior"), NO_COLOR_KEY]]
        else:
            form = []
        if self.keeps:
            return [[], self.key_line()] + form + [list(OK_LINE)]
        eyedropper = list(EYEDROPPER_LINE) + ([NO_COLOR_KEY] if self.form == "one" else [])
        return [self.key_line(), eyedropper] + form + [list(OK_LINE)]

    def keep_box(self):
        return keep_box(self.box, len(self.foot_lines()))

    def body_h(self) -> int:
        """Its height down to the rule above its keys."""
        return BODY_H

    def size(self):
        return W_, self.body_h() + foot_h(self.foot_lines())

    def paint(self, c, x: int, y: int):
        """The hex code in the heading, the rectangle and the strips, the
        row of values, the preview (`paint_sample`), the two rows of
        swatches, its keys, and what a chooser has of its own
        (`paint_extras`). The part that has the keys is framed; kept open
        while the keys are the slide's (`asleep`), its heading has no band,
        and its letters and numbers are dim; the colors are as ever."""
        f = font()
        focus = self.parts.focus
        lit = focus.name if self.lit(focus) else None
        ink = T.DIM if self.asleep else T.TEXT
        color = self.color
        w, h = self.size()
        x, y = fit_moved(x, y, w, h)
        box_panel(c, x, y, w, h, self.title, asleep=self.asleep)
        fx, fy, fw, fh = hex_field(x, y, w)
        if self.typed is not None:           # a field, blue, with a block cursor after what is typed
            c.fill_rect(fx, fy, fw, fh, T.SEL)
            shown = "# " + self.typed
            c.text(fx + 2, fy + 1, shown, f, T.SEL_TEXT)
            cursor(c, fx + 2 + text_w(shown), fy + 1)
        else:                                # a dark well in the heading: it can be typed in
            c.fill_rect(fx, fy, fw, fh, T.BACK)
            c.text(fx + 2, fy + 1, hex_text(color), f, ink)
        clear = color[3] == 0                # no color at all: R, G and B mean nothing, and are grayed out
        draw_hsv(c, x, y, color, self.hsv(), lit, clear)
        draw_values(c, x, y, color, self.channel, lit == "values", self.value, ink, clear)
        self.paint_sample(c, x, y, lit)
        sy = y + SWATCH_Y
        if lit == "swatches":                # the swatches have the keys: framed in blue
            c.frame(*swatches_frame(x, y, w), T.SEL)
        keys_at = self.keys_at()
        for r, cols in enumerate(self.colors()):
            editing = r == CUSTOM and self.editing is not None
            c.text(x + PAD, sy + r * SWATCH_STEP, row_name(r, self.editing), f, T.HOT if editing else T.DIM)
            if r == CUSTOM:
                ringed = self.editing
            else:
                ringed = keys_at[1] if keys_at and keys_at[0] == r else None
            draw_swatch_row(c, x, y, r, cols, ringed)
        slot_keys = self.slot_keys()
        if slot_keys:                        # a row clear of the blue frame
            hints(c, x + w - 5 - hints_w(slot_keys), sy + CUSTOM * SWATCH_STEP, slot_keys)
        self.paint_extras(c, x, y, w, h, lit, ink, before_foot=True)
        box_foot(c, x, y, w, h, self.foot_lines())
        self.paint_extras(c, x, y, w, h, lit, ink, before_foot=False)
        return (x, y, w, h)

    def paint_sample(self, c, x: int, y: int, lit) -> None:
        """The preview: one square of the color; two overlapping squares for
        the drawing colors, the foreground in front and the selected one
        ringed in yellow; or a sample of the shape, its interior inside a
        ring of its outline (the heading names the color selected)."""
        if self.form == "pair":
            if lit == "pair":                # the squares have the keys: framed in blue, as the swatches are
                fx, fy, fw, fh = PAIR_FRAME
                c.frame(x + fx, y + fy, fw, fh, T.SEL)
            (fgx, fgy), (bgx, bgy) = pair_squares(x, y)
            swatch(c, bgx, bgy, self.held[1], PAIR_SIZE, selected=self.which == 1, ring=T.HOT)
            swatch(c, fgx, fgy, self.held[0], PAIR_SIZE, selected=self.which == 0, ring=T.HOT)
            return
        px, py = sample_spot(x, y)
        checker(c, px, py, 25, 25, 3)
        if self.form == "shape":
            draw_sample(c, self.kind, px + 1, py + 1, self.held[0], self.held[1])
        else:
            c.fill_rect(px, py, 25, 25, self.color)
        c.frame(px - 1, py - 1, 27, 27, T.EDGE)

    def paint_extras(self, c, x: int, y: int, w: int, h: int, lit, ink, before_foot: bool) -> None:
        """Drawn after the keys: the Keep open check box on the first line
        of keys, and after it E and # (not kept open) or `keep_keys` at the
        right (kept open)."""
        if before_foot or not self.keeps:
            return
        spot = keep_box((x, y, w, h), len(self.foot_lines()))
        draw_keep(c, spot, self.kept, ink)
        if not self.kept:
            hints(c, spot[0] + spot[2] + GAP, spot[1] + 1, EYEDROPPER_LINE)
        elif self.keep_keys():
            keys = self.keep_keys()
            hints(c, x + w - 5 - hints_w(keys), spot[1] + 1, keys)

    def draw(self, c, ctx=None) -> None:
        """Kept open, the chooser is hidden while it is set aside, and it
        shows its target as it is now while the keys are the slide's."""
        if self.kept:
            if self.aside:
                return
            if self.asleep:
                self.follow()
        if self.hidden:
            return
        super().draw(c, ctx)
        self.place_parts()

    def keys_at(self):
        """(row, index) of the swatch the arrows are on, while the swatches
        have the keys (in the custom row, it is the slot being edited)."""
        sw = self.swatches
        return (sw.row, sw.index) if self.lit(sw) and sw.index >= 0 else None

    def place_parts(self) -> None:
        """Where the parts are, in the chooser's box: the rectangle and the
        strips with their frames and a pixel more, so that a click on an
        edge reaches the end."""
        bx, by, bw, _bh = self.box
        fx, fy, fw, fh = hs_box(bx, by)
        self.field.box = (fx - 2, fy - 2, fw + 4, fh + 4)
        for strip in self.strips:
            sx, sy, sw, sh = strip_box(bx, by, strip.n)
            strip.box = (sx - 2, sy - 2, sw + 4, sh + 4)
        first, last = value_field(bx, by, 0), value_field(bx, by, 3)
        self.values.box = (first[0] - 5, first[1], last[0] + last[2] - first[0] + 5, FIELD_H)
        self.swatches.box = swatches_frame(bx, by, bw)
        fx, fy, fw, fh = PAIR_FRAME
        self.pair_part.box = (bx + fx, by + fy, fw, fh)

    def regions(self):
        if self.hidden or (self.kept and self.aside):
            return []
        return [(none_ring(*self.box[:2]), "picker.no_color")] + super().regions()


def type_hex_over(box: Picker) -> None:
    """A click on a hex code in `box` opened the color chooser over the
    box: the chooser starts with the hex code being typed, as `#` starts it."""
    top = box.ed.app.stack.top
    if isinstance(top, ColorPicker) and top is not box:
        top.start_typing()


def color_over(box: Picker, title: str, current, apply: Callable, cancel: Callable) -> None:
    """The color chooser over another box (`Picker.over`), for one of its
    colors: `apply(color)` as the color changes, `cancel()` on Esc, to put
    back what there was."""
    box.ed.app.stack.push(ColorPicker.single(box.ed, title, current, box.over(), apply, cancel=cancel))


def sub_color(picker: Picker, title: str, current, put: Callable) -> None:
    """A color chooser over another picker, for one of its colors:
    `put(color)` sets it there. Esc puts the color back."""
    def apply(col):
        put(col)
        picker.changed()

    def cancel():
        put(current)
        picker.changed()

    color_over(picker, title, current, apply, cancel)
