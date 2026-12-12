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

from ..pixels.events import LEFT, Key, MouseDown, MouseMove, MouseUp
from ..pixels.geom import inside
from ..pixels.surface import W
from ..ui import theme as T
from ..ui.boxtext import (BODY, CHAR_W, FIELD_H, HELP_W, LIST_H, PAD, ROW_H, TEXT_DY, box_foot, box_panel,
                          font, foot_h, hints, shortened, text_field, text_w, wrap)
from ..ui.layers import Layer, caret_on
from ..ui.listview import ListView
from ..ui.menu import RING, RING_IN
from ..ui.widgets import parse_hot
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


KEYS = [("↑↓", "choose"), ("Tab", "complete"), ("Enter", "run"), ("?", "help"), ("Esc", "close")]


class FindCommand(Layer):
    """The command bar: a field, and the commands that match what is typed
    in it. It is as wide as the screen, and its top edge is at the top of
    the screen, where the menu bar is. It does not move.

    Typing updates the list. `↑` `↓`, `PgUp` `PgDn`, `Home` and `End`
    highlight a row, and so does hovering over a row. `Tab` fills the field
    with the name of the highlighted command. `Enter` or a click runs the
    highlighted command, as its menu entry does. A gray command cannot run:
    the foot of the bar says what the command needs. `?` explains the
    highlighted command in a box of help. `Esc`, or a click outside the
    bar, closes the bar and changes nothing."""

    help_name = "help.find"
    ROWS = 11

    def __init__(self, ed, now: int):
        super().__init__()
        self.ed = ed
        self.all = commands(ed)
        self.query = ""
        self.found: List[Command] = search.search(self.all, "", menu_order)
        self.list = ListView(lambda: len(self.found), show_least=True, shown=self.ROWS, buttons=None,
                             centered=False)
        self.blink_from = now
        self.box = (1, 1, W - 2, self.height())

    selected = property(lambda self: self.list.chosen, lambda self, n: setattr(self.list, "chosen", n),
                        doc="The row highlighted.")
    rows = property(lambda self: self.list.rows, lambda self, rows: setattr(self.list, "rows", rows),
                    doc="{row: its box}, where they were drawn.")
    bar = property(lambda self: self.list.bar, doc="Its scroll bar.")

    @classmethod
    def height(cls) -> int:
        return BODY + FIELD_H + 1 + cls.ROWS * LIST_H + 1 + foot_h([(), ()])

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
        self.ed.help.open_box(x + w - HELP_W - 8, y + LIST_H + 2, t["title"] or action_title(c.action), text,
                              action_keys(c.action), under=self)

    def handle(self, ev) -> bool:
        now = self.ed.app.now
        if isinstance(ev, Key):
            k = ev.key
            if k == "Esc":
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
        if self.bar.mouse(ev):                   # the wheel, or the bar dragged
            return True
        if isinstance(ev, MouseMove):
            n = self.list.row_at(ev.x, ev.y)
            if n is not None:
                self.selected = n                # hovering over a row highlights it, as in a menu
            return True
        if isinstance(ev, MouseDown):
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

    def draw(self, c, ctx=None) -> None:
        now = ctx.now if ctx is not None else 0
        x, y, w, h = self.box
        f = font()
        box_panel(c, x, y, w, h, "FIND COMMAND", mark="/", has_grip=False)
        cy = y + BODY
        room = (w - 2 * PAD - 4 - 4) // CHAR_W
        shown = self.query[-room:] if len(self.query) > room else self.query
        text_field(c, x + PAD, cy, w - 2 * PAD, shown, caret=caret_on(self.blink_from, now))
        cy += FIELD_H + 1
        top = cy
        self.rows = {}
        if not self.found:
            lines = wrap(f"No commands match '{self.query.strip()}'. Try other words, "
                         "or press Backspace to edit the search.", (w - 2 * PAD) // CHAR_W)
            for line in lines[:self.ROWS]:
                c.text(x + PAD, cy + TEXT_DY, line, f, T.DIM)
                cy += LIST_H
        first = self.bar.fit(self.ROWS, len(self.found))
        for n in range(first, min(len(self.found), first + self.ROWS)):
            self.draw_row(c, self.found[n], (x + 1, cy, w - 2, LIST_H), n == self.selected)
            self.rows[n] = (x + 1, cy, w - 2, LIST_H)
            cy += LIST_H
        self.bar.draw(c, x + w - 5, top, self.ROWS * LIST_H)
        self.draw_foot(c, box_foot(c, x, y, w, h, [(), ()]) + 2)

    def draw_foot(self, c, top: int) -> None:
        """The foot's two lines: how the menu bar reaches the highlighted
        command, then the keys. For a gray command, what the command needs
        takes the first line, or both lines when it is long."""
        x, _y, w, _h = self.box
        f = font()
        e = self.chosen()
        keys = [k for k in KEYS if not (e is not None and e.gray and k[0] == "Enter")]
        if e is not None and e.gray and e.why:
            lines = wrap(e.why, (w - 2 * PAD) // CHAR_W)
            if len(lines) > 1:
                keys = None
            for n, line in enumerate(lines[:2]):
                c.text(x + PAD, top + n * ROW_H, shortened(line, w - 2 * PAD) if n == 0 else
                       shortened(" ".join(lines[1:]), w - 2 * PAD), f, T.TEXT)
        elif e is not None and e.by_menu:
            hints(c, x + PAD, top, [(e.by_menu, "by menu")])
        if keys is not None:
            hints(c, x + PAD, top + ROW_H, keys)

    def draw_row(self, c, e: Command, row, lit: bool) -> None:
        """A row: the mark of an entry that has one, the menu route in a dim
        color, the label, and the shortcut at the right. A gray command is
        gray throughout."""
        x, y, w, _h = row
        f = font()
        if lit:
            c.fill_rect(x, y, w - 5, LIST_H, T.SEL)
        if e.gray:
            dim = text = T.SEL_GRAYED if lit else T.DIM
        else:
            dim, text = (T.SEL_DIM, T.SEL_TEXT) if lit else (T.DIM, T.TEXT)
        ty = y + TEXT_DY
        mx = x + PAD - 1
        if e.mark == "radio":
            for px, py in RING:
                c.put(mx + px, ty + py, dim if e.gray else T.HOT)
            if e.on:
                for px, py in RING_IN:
                    c.put(mx + px, ty + py, dim if e.gray else T.FRONT)
        elif e.mark == "check" and e.on:
            c.text(mx, ty, "✓", f, dim if e.gray else T.HOT)
        tx = mx + 7
        right = x + w - 2 * PAD - 2
        end = right
        if e.shortcut:
            end = right - text_w(e.shortcut) - 2 * CHAR_W
            c.text(right - text_w(e.shortcut), ty, e.shortcut, f, dim)
        label = shortened(e.label, end - tx)
        where = shortened(e.where, end - tx - text_w(label), "start") if e.where else ""
        c.text(tx, ty, where, f, dim)
        c.text(tx + text_w(where), ty, label, f, text)

    def regions(self):
        return [(self.box, self.help_name)]
