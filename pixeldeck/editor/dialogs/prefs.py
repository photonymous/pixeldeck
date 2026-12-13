"""File > Preferences...: how the program looks, kept for the next time it
starts. A row for each preference: the mode (Dark or Light), and the color
of the bars beside the picture, where the window is not the picture's
shape (Default: the mode's own gray; Custom...: one color, the same in
every mode, chosen in the color chooser). Up and Down, or Tab, move from
one row to the other; Left and Right choose along the row.

The whole screen follows the choice as it moves, the box included, and
nothing behind the box is veiled, so the slide and the status readout
show the mode changing too, and the bars their color. Enter keeps the
choices and writes them to the preferences; Esc puts back what the box
opened with. It opens in the middle; its heading drags it, and it then
opens where it was put.

Custom... opens the color chooser over the box, whichever way it is chosen
(an arrow key, a click or `C`), and again when chosen again, to change the
color. The bars follow the chooser; its Enter comes back to the box with
that color, its Esc with the choice as it was. A swatch at the end of the
row shows the bars' color, since a window of the picture's own shape (a
16:9 screen, fullscreen) has no bars to show it.
"""

from __future__ import annotations

from ...pixels.events import LEFT, Key, MouseDown
from ...ui import theme as T
from ...ui.parts import Parts, Radios
from ...ui.boxtext import BODY, FIELD_H, HELP, PAD, box_foot, box_panel, font, foot_h, hints_w, text_w
from ...ui.widgets import index_by_hot_letter
from ..boxes import Dialog
from ..pickers.color import ColorPicker

TITLE = "PREFERENCES"
MODE_LABELS = {"dark": "&Dark", "light": "&Light"}
BARS_LABELS = ["De&fault", "&Custom..."]
DEFAULT, CUSTOM = 0, 1
KEYS = [("Enter", "ok"), ("Esc", "cancel"), ("←→", "choose"), ("Tab", "next"), HELP]
LABEL_W = 26          # the names of the rows, before their choices
SWATCH = 7            # the square that shows the bars' color, after its choices


class BarsColorPicker(ColorPicker):
    """The color chooser for the bars beside the picture. Their color is
    the program's and no deck's: it does not join the deck's recent colors."""

    def used(self) -> list:
        return []


class PreferencesBox(Dialog):
    help_name = "dialog.preferences"
    help_title = TITLE

    def __init__(self, ed):
        super().__init__(ed)
        self.opened_with = T.mode
        self.opened_bars = ed.app.bars            # the bars' color it opened with; None: the mode's
        self.modes = list(T.MODES)
        self.radios = Radios([MODE_LABELS[m] for m in self.modes], self.modes.index(T.mode),
                             name="mode", across=True)
        self.custom = ed.app.bars                 # the color Custom... stands for, once one was chosen
        self.bars = Radios(BARS_LABELS, CUSTOM if self.custom is not None else DEFAULT, name="bars", across=True)
        self.parts = Parts([self.radios, self.bars], ed.app.now)

    @property
    def chosen(self) -> str:
        return self.modes[self.radios.index]

    @property
    def chosen_bars(self):
        """The bars' color chosen: (red, green, blue), or None for the mode's own."""
        return self.custom if self.bars.index == CUSTOM else None

    def follow(self) -> None:
        """The screen shows the mode chosen and the bars their color,
        before they are kept."""
        app = self.ed.app
        if self.chosen != T.mode:
            app.set_mode(self.chosen)
        if self.chosen_bars != app.bars:
            app.set_bars(self.chosen_bars)

    def pick_bars(self, was: int) -> None:
        """Custom...: the color chooser over the box, on the color the bars
        have. They follow it; Enter keeps its color as the custom one, Esc
        leaves the choice as it was (`was`: Default or Custom). The bars
        are solid whatever its alpha strip says."""
        app = self.ed.app
        self.bars.index = CUSTOM

        def done(color):
            self.custom = tuple(color[:3])
            self.follow()

        def cancel():
            self.bars.index = was
            app.set_bars(self.chosen_bars)

        start = tuple(app.bars_color()) + (255,)
        app.stack.push(BarsColorPicker.single(self.ed, "BAR COLOR", start, app.picker_at(),
                                       apply=lambda color: app.set_bars(tuple(color[:3])), done=done, cancel=cancel))

    def bars_chosen(self, was: int) -> None:
        """The bars' row was worked (it was on `was`): Custom... opens the
        chooser, also when it is chosen again; Default is the mode's gray."""
        if self.bars.index == CUSTOM:
            self.pick_bars(was)
        else:
            self.follow()

    def enter(self) -> None:
        """Keep what is chosen. The bars' color is written only when it is
        no longer what the preferences hold, so a file that never had one
        gets none until one is chosen."""
        self.close()
        platform = self.ed.app.platform
        platform.set_pref("mode", self.chosen)
        bars = list(self.chosen_bars) if self.chosen_bars is not None else None
        if bars != platform.prefs().get("bars"):
            platform.set_pref("bars", bars)

    def cancel(self) -> None:
        self.close()
        self.ed.app.set_mode(self.opened_with)
        self.ed.app.set_bars(self.opened_bars)

    def key(self, ev: Key) -> None:
        was = self.bars.index
        on_bars = self.parts.focus is self.bars
        if self.parts.key(ev, self.ed.app.now):
            if on_bars and ev.key != "Tab":
                self.bars_chosen(was)
            else:
                self.follow()
        elif ev.key in ("Up", "Down") and not ev.ctrl:          # from one row to the other, as Tab does
            self.parts.key(Key("Tab", frozenset({"shift"}) if ev.key == "Up" else frozenset()), self.ed.app.now)
        elif ev.char and not ev.ctrl:
            for part in (self.radios, self.bars):
                n = index_by_hot_letter(part.labels, ev.char)
                if n is not None:
                    self.parts.give(part, self.ed.app.now)
                    part.index = n
                    self.bars_chosen(was) if part is self.bars else self.follow()

    def mouse(self, ev) -> None:
        if isinstance(ev, MouseDown) and ev.button == LEFT:
            was = self.bars.index
            if self.parts.click(ev.x, ev.y, self.ed.app.now):
                if self.parts.focus is self.bars and self.bars.contains(ev.x, ev.y):
                    self.bars_chosen(was)
                else:
                    self.follow()

    def size(self):
        rows_w = max(self.radios.width(), self.bars.width() + 4 + SWATCH)
        w = max(text_w(TITLE) + 18, LABEL_W + rows_w + 10, hints_w(KEYS) + 8)
        return w, BODY + 1 + 2 * FIELD_H + foot_h([KEYS])

    def draw(self, c, ctx=None) -> None:
        f = font()
        w, h = self.size()
        x, y = self.corner(c, w, h)
        self.box = (x, y, w, h)
        box_panel(c, x, y, w, h, TITLE, frosted=True)
        ry = y + BODY + 1                      # its blue row starts a row under the rule
        c.text(x + PAD, ry + 1, "Mode", f, T.TEXT)
        self.radios.draw(c, x + PAD + LABEL_W, ry, 0, self.parts.lit(self.radios))
        ry += FIELD_H
        c.text(x + PAD, ry + 1, "Bars", f, T.TEXT)
        self.bars.draw(c, x + PAD + LABEL_W, ry, 0, self.parts.lit(self.bars))
        sx = x + PAD + LABEL_W + self.bars.width() + 4
        c.fill_rect(sx, ry, SWATCH, SWATCH, self.ed.app.bars_color())      # the bars' color, as it is now
        c.frame(sx, ry, SWATCH, SWATCH, T.EDGE)
        box_foot(c, x, y, w, h, [KEYS])
