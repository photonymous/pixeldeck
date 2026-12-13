"""Find command: the command bar, which finds a command by its name.

`/` opens the command bar at the top of the screen, where the menu bar is.
Typing in its field lists the commands that match, best first. Each row
shows the command's menu route, its label as the menu shows it, and its
shortcut. Enter runs the highlighted command, as the menu runs it.

The list holds no data of its own. It is read from the menu bar each time
the command bar opens (`commands`): the bar menus and their submenus in
`menus.py`, and each action's label, shortcut and gray state in the
action registry. A command that moves in the menus moves in the list too.
The help topics give each command its everyday words (`also:`) and the
reason that it is gray (`gray:`). The ranking is the ranking of Search
help (`search.score`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from ..pixels import blur
from ..pixels.blur import beneath
from ..pixels.events import LEFT, Key, MouseDown, MouseMove, MouseUp
from ..pixels.geom import inside
from ..pixels.surface import H, W
from ..ui import theme as T
from ..ui.boxtext import HELP_W, shortened
from ..ui.layers import Layer, caret_on
from ..ui.listview import ListView
from ..ui.menu import RING, RING_IN, draw_band, draw_reveal, reveal_wait
from ..ui.widgets import hint_line, parse_hot, spelled, text_w, wrap
from . import menus, search
from .actions import ACTIONS
from .actions.registry import never
from .help import action_keys, action_title, menu_path, topic


@dataclass
class Command(search.Entry):
    """A command in the list, as the menu bar shows it now."""
    label: str = ""              # as the menu shows it, without the hot letter: "Frame time..."
    where: str = ""              # the menu route before the label: "Object > Image > Frames > "
    order: int = 0               # its place in the menu bar, top to bottom and left to right
    gray: bool = False           # it cannot apply now: the menu bar shows it gray
    why: str = ""                # what a gray command needs (`gray:` in the help file)
    mark: str = ""               # "check" or "radio" for an entry with a mark, else ""
    on: bool = False             # the mark is checked
    by_menu: str = ""            # the keys that reach it through the menu bar: "Alt+O I E T"


def walk() -> List[tuple]:
    """Every command that the menu bar holds, once, in menu-bar order:
    (action name, the actions whose submenus lead to it). An entry that
    opens a submenu is not a command; the entries of its submenu are. A
    submenu that the program fills as it opens (Open recent, Examples) is
    left out. A row of targets (View > Pan) lists each target. The unsaved
    mark's menu repeats commands of the File menu, and is left out."""
    out, seen = [], set()

    def visit(names, path):
        for n in names:
            if n is None or n in seen:
                continue
            a = ACTIONS[n]
            if a.sub is not None:
                if a.sub in menus.SUBMENUS:
                    visit(menus.SUBMENUS[a.sub], path + [n])
                continue
            seen.add(n)
            if a.cells:
                for cell, _glyph, _key in a.cells:
                    if cell not in seen:
                        seen.add(cell)
                        out.append((cell, path + [n]))
            else:
                out.append((n, path))

    for menu in menus.BAR_NAMES:                 # along the bar: BAR holds Object after Help
        visit(menus.BAR[menu], [menu])
    return out


def route_of(name: str, path: list) -> List[str]:
    """The steps from the menu bar to the entry that runs `name`, in words:
    ["Object", "Image", "Frames"]. The shortest way, as help gives it
    (`menus.menu_route`). A target of a row of targets is in the row's menu."""
    r = menus.menu_route(name) or menus.menu_route(path[-1])     # a target: the route of its row
    return [r[0]] + [search.plain(ACTIONS[n].label) for n in r[1:-1]]


def commands(ed) -> List[Command]:
    """The list of commands, as the menu bar shows them now: labels,
    shortcuts, marks and gray states follow the selection."""
    objs = ed.targets()
    out = []
    for order, (name, path) in enumerate(walk()):
        a = ACTIONS[name]
        t = topic(a.topic)
        label = parse_hot(a.label_now(ed))[0]
        steps = route_of(name, path)
        shortcut = a.shortcut if a.key_fits(objs) else ""     # in full: the bar has room for Shift+C
        cell = next((c for c in ACTIONS[path[-1]].cells if c[0] == name), None) if len(path) > 1 else None
        if cell is not None:                     # a target of View > Pan: Shift and its arrow
            shortcut = f"Shift+{cell[1]}"
        # Gray where the menu bar shows it gray: the command itself, or a
        # submenu or a row on the way to it.
        blocked = [n for n in [name] + path[1:] if not menus.fits(ed, n)]
        why = next((topic(ACTIONS[n].topic)["gray"] for n in blocked if topic(ACTIONS[n].topic)["gray"]), "")
        mark = "" if a.checked is never else "check" if a.toggle else "radio"
        plain_name = search.plain(label)
        out.append(Command(topic=a.topic, name=plain_name, action=name, names=[plain_name.lower()],
                           also=[w.lower() for w in t.get("also") or []],
                           route=" > ".join(steps + [plain_name]), shortcut=shortcut, text=t["text"].lower(),
                           label=label, where="".join(f"{s} > " for s in steps), order=order,
                           gray=bool(blocked), why=why, mark=mark, on=bool(mark) and bool(a.checked(ed)),
                           by_menu=menu_path(name) or menu_path(path[-1]) or ""))
    return out


def menu_order(c: Command) -> int:
    return c.order


KEYS = [("Tab", "complete"), ("Esc", "close")]


def short_route(where: str, room: int) -> str:
    """The route before a label, in at most `room` pixels: whole if it
    fits; else without its middle steps, from the second step on, which
    `...` replaces: "Tools > ... > ". The top menu stays."""
    if text_w(where) <= room:
        return where
    steps = where.split(" > ")[:-1]
    for drop in range(1, len(steps)):
        shown = " > ".join([steps[0], "..."] + steps[1 + drop:]) + " > "
        if text_w(shown) <= room:
            return shown
    return shortened(where, room, "start", T.uifont())


def ink(c, x: int, y: int, text: str, color) -> None:
    """Text in the menu font, with the font's own ellipsis for `...`."""
    f = T.uifont()
    c.text(x, y, spelled(text, f), f, color)


PANEL_Y = T.UNDER_BAR + 1        # the drop-down's top edge, below the rule under the field's row


class FindCommand(Layer):
    """The command bar: a field in the place of the menu bar, and a menu of
    the commands that match what is typed in the field. The menu drops
    down below the field, as a menu drops down from the menu bar. It is as
    wide as the screen and does not move. Its background is
    semi-transparent, over a blurred copy of what is beneath it
    (`pixels/blur.py`).

    Typing updates the list. `↑` `↓`, `PgUp` `PgDn`, `Home` and `End`
    highlight a row, and so does hovering over a row. The menu shows
    `ROWS` commands. A band above or below the rows says how many more
    commands match. A click on a band, or the wheel, scrolls the list.
    `Tab` fills the field with the name of the highlighted command. `Enter`
    or a click runs the highlighted command, as its menu entry does. A gray
    command cannot run: a box at the bottom of the screen says what the
    command needs. `?` explains the highlighted command in a box of help.
    `Esc`, a second `/`, or a click outside the command bar closes the
    command bar and changes nothing."""

    help_name = "help.find"
    ROWS = 6

    def __init__(self, ed, now: int):
        super().__init__()
        self.ed = ed
        self.all = commands(ed)
        self.query = ""
        self.found: List[Command] = search.search(self.all, "", menu_order)
        self.list = ListView(lambda: len(self.found), show_least=True, shown=self.ROWS, buttons=None,
                             centered=False)
        self.blink_from = now
        self.box = (0, 0, W, PANEL_Y)    # the field's row and the drop-down, as drawn last
        self.up: Optional[tuple] = None   # the bands, where they were drawn last
        self.down: Optional[tuple] = None
        self.foot: Optional[tuple] = None  # the hint line, or the box of the gray reason
        self.lit: tuple = (None, 0)       # (the highlighted command, when the highlight landed)
        self.reveal: Optional[tuple] = None   # (that time, how far the route moves), while it moves
        self.frosted: Optional[tuple] = None  # (the background's box, color, the pixels beneath, the result)

    selected = property(lambda self: self.list.chosen, lambda self, n: setattr(self.list, "chosen", n),
                        doc="The row highlighted.")
    rows = property(lambda self: self.list.rows, lambda self, rows: setattr(self.list, "rows", rows),
                    doc="{row: its box}, where they were drawn.")
    bar = property(lambda self: self.list.bar, doc="Which row shows first.")

    def chosen(self) -> Optional[Command]:
        return self.found[self.selected] if self.found else None

    def retype(self, query: str, now: int, keep: Optional[Command] = None) -> None:
        """The field now holds `query`: the list is found again, and its
        first row is highlighted (or `keep`, if it is still listed)."""
        self.query = query
        self.found = search.search(self.all, query, menu_order)
        self.selected, self.bar.first = 0, 0
        at = next((n for n, e in enumerate(self.found) if e is keep), None)
        if at is not None:
            self.list.choose(at)
        self.blink_from = now

    def complete(self, now: int) -> None:
        """Tab: the field holds the name of the highlighted command."""
        c = self.chosen()
        if c is not None:
            self.retype(c.name, now, keep=c)

    def run(self) -> None:
        """Enter or a click: the bar closes, and the highlighted command
        runs, as its menu entry runs it. A gray command does not run, and
        the bar stays open. In the 50% view, a command that is not for the
        50% view returns to 1x first and runs there, as the command's key
        does (`HalfView.key`)."""
        c = self.chosen()
        if c is None or c.gray:
            return
        self.close()
        if not ACTIONS[c.action].half_view:
            self.ed.halfview.leave()
        self.ed.run(c.action)

    def explain(self) -> None:
        """`?`: the highlighted command in a box of help, below its row. A
        gray command's help starts with what the command needs."""
        c = self.chosen()
        if c is None:
            return
        t = topic(ACTIONS[c.action].topic)
        text = f"{c.why}\n{t['text']}" if c.gray and c.why else t["text"]
        x, y, w, _h = self.rows.get(self.selected, self.box)
        self.ed.help.open_box(x + w - HELP_W - 8, y + T.ROW_H + 2, t["title"] or action_title(c.action), text,
                              action_keys(c.action), under=self)

    def handle(self, ev) -> bool:
        now = self.ed.app.now
        if isinstance(ev, Key):
            k = ev.key
            if k in ("Esc", "/"):
                self.close()
            elif k == "Enter":
                if self.found and not self.bar.reveals(self.selected):
                    self.run()
            elif k == "Tab":
                self.complete(now)
            elif k == "?":
                self.explain()
            elif self.list.key(ev):
                pass
            elif k == "Backspace":
                self.retype(self.query[:-1], now)
            elif ev.char:
                self.retype(self.query + ev.char, now)
            return True
        if self.bar.mouse(ev):                   # the wheel
            return True
        if isinstance(ev, MouseMove):
            n = self.list.row_at(ev.x, ev.y)
            if n is not None:
                self.selected = n                # hovering over a row highlights it, as in a menu
            return True
        if isinstance(ev, MouseDown):
            for band, step in ((self.up, -1), (self.down, 1)):
                if band is not None and inside(band, ev.x, ev.y):
                    self.bar.scroll(step)
                    return True
            if self.foot is not None and inside(self.foot, ev.x, ev.y):
                return True
            if not inside(self.box, ev.x, ev.y):
                self.close()
                return True
            n = self.list.row_at(ev.x, ev.y)
            if n is not None:
                self.selected = n
                if ev.button == LEFT:
                    self.run()
            return True
        return isinstance(ev, MouseUp)

    def next_wake(self, now: int) -> Optional[int]:
        """The cursor blinks, and a shortened route on the highlighted row
        moves to reveal the full route."""
        wake = super().next_wake(now)
        if self.reveal is not None:
            at, distance = self.reveal
            moves = reveal_wait(now - at, distance)
            if moves is not None:
                wake = moves if wake is None else min(wake, moves)
        return wake

    # -- drawing ------------------------------------------------------------------------
    def draw(self, c, ctx=None) -> None:
        now = ctx.now if ctx is not None else 0
        e = self.chosen()
        if self.lit[0] is not e:
            self.lit = (e, now)
        x, w = 1, W - 2
        empty = [] if self.found else wrap(f"No commands match '{self.query.strip()}'. Try other words, "
                                           "or press Backspace to edit the search.", (w - 15) // T.CHAR_W)
        first = self.bar.fit(self.ROWS, len(self.found))
        stop = min(len(self.found), first + self.ROWS)
        lines = len(empty) + (stop - first) + (first > 0) + (stop < len(self.found))
        h = 4 + lines * T.ROW_H
        self.box = (0, 0, W, PANEL_Y + h + 1)
        self.frost(c, self.box)
        self.draw_field(c, now)
        c.frame(x - 1, PANEL_Y - 1, w + 2, h + 2, T.BACK)
        c.frame(x, PANEL_Y, w, h, T.EDGE)
        cy = PANEL_Y + 2
        for line in empty:
            ink(c, x + 10, cy + 1, line, T.DIM)
            cy += T.ROW_H
        self.up = self.down = None
        if first > 0:
            self.up = (x, cy, w, T.ROW_H)
            draw_band(c, x, cy, w, "▴", first)
            cy += T.ROW_H
        self.rows = {}
        self.reveal = None
        for n in range(first, stop):
            self.rows[n] = (x, cy, w, T.ROW_H)
            self.draw_row(c, self.found[n], self.rows[n], now - self.lit[1] if n == self.selected else None)
            cy += T.ROW_H
        if stop < len(self.found):
            self.down = (x, cy, w, T.ROW_H)
            draw_band(c, x, cy, w, "▾", len(self.found) - stop)
        self.draw_foot(c, e)

    def frost(self, c, box) -> None:
        """The background: what is beneath `box`, blurred and mixed into the
        panel color. The blur runs again only when the pixels beneath
        change, such as when a GIF beneath shows its next frame."""
        under = beneath(c, box)
        kept = self.frosted
        if kept is None or kept[:3] != (box, T.BG, under):
            kept = self.frosted = (box, T.BG, under, blur.blurred_mix(c, box, T.BG))
        c.blit_surface(kept[3], box[0], box[1])

    def draw_field(self, c, now: int) -> None:
        """The field's row, in the menu bar's place: the mark `/`, then the
        field with its cursor. A query too long for the row shows its end."""
        f = T.uifont()
        c.hline(0, T.BAR_H, W, T.EDGE)
        c.hline(0, T.UNDER_BAR, W, T.BACK)
        ink(c, 4, 1, "/", T.HOT)
        tx = 4 + T.CHAR_W + 4
        room = (W - tx - 4) // T.CHAR_W - 1
        shown = self.query[-room:] if len(self.query) > room else self.query
        ink(c, tx, 1, shown, T.TEXT)
        if caret_on(self.blink_from, now):
            c.fill_rect(tx + text_w(shown), 1, T.CHAR_W - 1, f.line_h, T.TEXT)

    def draw_foot(self, c, e: Optional[Command]) -> None:
        """The hint line at the bottom-left of the screen: how the menu bar
        reaches the highlighted command, then the keys. While a gray command
        is highlighted, a box as wide as the screen says what the command
        needs instead, on as many lines as the reason needs."""
        if e is not None and e.gray and e.why:
            lines = wrap(e.why, (W - 6) // T.CHAR_W)
            h = len(lines) * T.ROW_H + 1          # one line: as high as the hint line (T.BAR_H)
            y = H - h
            c.frame(-1, y - 1, W + 2, h + 2, T.BACK)
            c.fill_rect(0, y, W, h, T.BG)
            c.hline(0, y, W, T.EDGE)
            for n, line in enumerate(lines):
                ink(c, 3, y + 2 + n * T.ROW_H, line, T.TEXT)
            self.foot = (0, y, W, h)
            return
        pairs = ([(e.by_menu, "by menu")] if e is not None and e.by_menu else []) + KEYS
        self.foot = hint_line(c, pairs)

    def draw_row(self, c, e: Command, row, t: Optional[int]) -> None:
        """A row: the mark of an entry that has one, the menu route in a dim
        color, the label, and the shortcut at the right. A gray command is
        gray throughout. `t` is the time since the highlight landed on the
        row, or None for a row that is not highlighted. A highlighted row
        whose route is shortened reveals the full route."""
        x, y, w, _h = row
        f = T.uifont()
        lit = t is not None
        if lit:
            c.fill_rect(x + 1, y, w - 2, T.ROW_H, T.SEL)
        if e.gray:
            dim = text = T.SEL_GRAYED if lit else T.DIM
        else:
            dim, text = (T.SEL_DIM, T.SEL_TEXT) if lit else (T.DIM, T.TEXT)
        ty = y + 1
        mx = x + 2
        if e.mark == "radio":
            for px, py in RING:
                c.put(mx + px, ty + 1 + py, dim if e.gray else T.HOT)
            if e.on:
                for px, py in RING_IN:
                    c.put(mx + px, ty + 1 + py, dim if e.gray else T.FRONT)
        elif e.mark == "check" and e.on:
            c.text(mx, ty, "✓", f, dim if e.gray else T.HOT)
        tx = x + 10
        end = right = x + w - 5
        if e.shortcut:
            end = right - text_w(e.shortcut) - 2 * T.CHAR_W
            ink(c, right - text_w(e.shortcut), ty, e.shortcut, dim)
        label = e.label if text_w(e.label) <= end - tx else shortened(e.label, end - tx, f=f)
        where = short_route(e.where, end - tx - text_w(label)) if e.where else ""
        if lit and where != e.where:
            room = text_w(where)
            draw_reveal(c, (tx, y, tx + room, y + T.ROW_H), tx + room, ty, spelled(where, f),
                        spelled(e.where, f), t, dim)
            self.reveal = (self.lit[1], text_w(e.where) - room)
        else:
            ink(c, tx, ty, where, dim)
        ink(c, tx + text_w(where), ty, label, text)

    def regions(self):
        return [(self.box, self.help_name)] + ([(self.foot, self.help_name)] if self.foot else [])
