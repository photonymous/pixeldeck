"""The menu bar's keys and clicks, for the editor: Alt with a menu's
letter drops that menu, Left and Right move the highlight along the bar,
Down drops the highlighted one; and while a tapped Alt keeps the bar
visible, the keys that work then (`visible_key`). What the bar shows and
which menu is highlighted is the app's (app/menubar.py, `MenuBarState`)."""

from __future__ import annotations

from ..pixels.events import LEFT, Key
from ..ui import theme as T
from . import menus
from .actions import actions_for
from .tools.base import TIP_KEYS


class BarKeys:
    def __init__(self, ed):
        self.ed = ed

    def places(self) -> dict:
        """{menu name: (x, width)} along the menu bar."""
        return menus.bar_places(self.ed)

    def open(self, name: str) -> None:
        self.ed.engage()                     # in the 50% view its entries are about the Select tool
        self.ed.app.bar.dropped(name)        # the menu holds the bar now (`Esc` gives it back)
        self.ed.app.stack.push(menus.BarMenu(self.ed, name, self.places()))

    def on_name(self, ev) -> bool:
        """Is this click on a menu's name in the menu bar?"""
        return ev.button == LEFT and ev.y <= T.BAR_H and any(
            x <= ev.x < x + w for x, w in self.places().values())

    def is_shortcut(self, ev: Key) -> bool:
        """Is this key one of the program's regular shortcuts, whatever is
        selected: a menu entry's key, a tool's, `?`, `/` (the command bar),
        Space (the preview), or the pencil's + and -?"""
        return bool(actions_for(ev)) or (not ev.ctrl and (ev.key in ("?", "/", "Space") or ev.char in TIP_KEYS))

    def visible_key(self, ev: Key) -> bool:
        """A key while a tapped Alt keeps the menu bar visible. A menu's
        letter drops that menu, with Alt or without; Left and Right move the
        highlight, Down and Enter drop the highlighted menu; Esc hides the
        bar. Another regular shortcut hides the bar and then does what it
        always does (False: it goes on). Any other key is taken for an
        accident: it does nothing, and the bar stays visible."""
        bar = self.ed.app.bar
        if not ev.ctrl and self.key(ev):
            return True
        if ev.key == "Enter" and not ev.mods:
            self.open(bar.picked(menus.bar_names(self.ed)))
            return True
        if ev.key == "Esc" and not ev.mods:
            bar.hide()
            return True
        if self.is_shortcut(ev):
            bar.hide()
            return False
        return True

    def key(self, ev: Key) -> bool:
        """Alt held: a menu letter drops that menu (Alt+F), Left and Right move
        the highlight along the bar, Down drops the highlighted menu."""
        name = menus.bar_menu_for(ev.key, self.ed.session.modified)
        if name:
            self.open(name)
            return True
        bar = self.ed.app.bar
        if ev.key in ("Left", "Right"):
            bar.move(menus.bar_names(self.ed), 1 if ev.key == "Right" else -1)
            return True
        if ev.key == "Down":
            self.open(bar.picked(menus.bar_names(self.ed)))
            return True
        return False
