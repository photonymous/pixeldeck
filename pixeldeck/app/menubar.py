"""The menu bar's state: whether it shows, and which of its menus is
highlighted.

The bar shows while Alt is held, with the menu used last highlighted. Alt
tapped (pressed and released with nothing else pressed or clicked in
between) leaves it visible until it is hidden again: by a second tap, by
Esc, by a click away from it or by one of the program's shortcuts, which
then acts. A menu dropped from the bar holds it for as long as it is open
(`Layer.holds_bar`), and Esc out of that menu gives it back visible, with
that menu highlighted.

The app tells it of Alt, of everything else pressed or clicked and of the
window losing the keys (app.py); the editor and its menus tell it of menus
dropped and left (editor/editor.py, editor/menus.py).
"""

from __future__ import annotations

from typing import Sequence


class MenuBarState:
    def __init__(self) -> None:
        self.alt_held = False      # Alt is down: the bar shows
        self.alt_alone = False     # nothing else was pressed or clicked since Alt went down
        self.visible = False       # Alt was tapped: the bar stays visible after it
        self.swallow_up = False    # a click hid the bar: its release goes nowhere
        self.pick = "File"         # the menu highlighted while the bar shows
        self.last = "File"         # the menu used most recently: Alt highlights it

    @property
    def shown(self) -> bool:
        """Is the bar showing with no menu dropped from it: Alt held, or tapped?"""
        return self.alt_held or self.visible

    # -- Alt ------------------------------------------------------------------------------
    def alt_down(self) -> None:
        """Alt shows the bar with the menu used last highlighted (a bar a
        tap left visible keeps its highlight)."""
        if self.alt_held:
            return
        self.alt_held = self.alt_alone = True
        if not self.visible:
            self.pick = self.last

    def alt_up(self) -> bool:
        """Alt is released. True if it was tapped: nothing else was pressed
        or clicked since it went down."""
        tapped = self.alt_alone
        self.alt_held = self.alt_alone = False
        return tapped

    def touched(self) -> None:
        """Another key, a click or the wheel: an Alt that is down is no tap."""
        self.alt_alone = False

    def focus_lost(self) -> None:
        """The window lost the keys: Alt's release would go missing."""
        self.alt_held = self.alt_alone = self.visible = False

    # -- the bar and its menus --------------------------------------------------------------
    def hide(self, by_click: bool = False) -> None:
        """A tapped Alt's bar is hidden again; `by_click`, by a click away
        from it, whose release then goes nowhere."""
        self.visible = False
        if by_click:
            self.swallow_up = True

    def dropped(self, name: str) -> None:
        """The menu `name` is dropped: it holds the bar now."""
        self.last = self.pick = name
        self.visible = False

    def back_from(self, name: str) -> None:
        """Esc out of the menu `name`: the bar stays visible, that menu highlighted."""
        self.visible = True
        self.pick = name

    def move(self, names: Sequence[str], by: int) -> None:
        """Left and Right: the highlight moves along the bar, round its ends."""
        n = names.index(self.pick) if self.pick in names else 0
        self.pick = names[(n + by) % len(names)]

    def picked(self, names: Sequence[str]) -> str:
        """The menu Down or Enter drops: the one highlighted."""
        return self.pick if self.pick in names else self.last
