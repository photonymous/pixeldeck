"""Help: `?` explains whatever is in front of the user.

A menu is open: the highlighted entry (or the menu). No menu is open,
whether or not something is selected: the pointer becomes the help
pointer, and a left click explains what it is on. While the help pointer
is out, the keys work as usual (`HelpPointer`).

The words are in one plain text file, `pixeldeck/data/help/help.txt`:

    == topic.name
    title: SHOWN TITLE            (optional)
    keys: Drag:move | Del:delete  (optional)
    gray: Select a GIF to ...     (optional: what a gray menu entry needs)
    name: Outline box             (optional: what search lists it as)
    also: eraser, rubber          (optional: everyday words search finds it by)
    The text, as one or more lines.

`/` in help (the help pointer, or a box of help) searches it (`HelpSearch`,
search.py).
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

from ..pixels.events import LEFT, RIGHT, Key, MouseDown, MouseMove, MouseUp
from ..pixels.geom import inside
from ..pixels.surface import H, W
from ..ui import theme as T
from ..ui.layers import Layer, caret_on
from ..ui.listview import ListView
from ..ui.boxtext import (BODY, CHAR_W, FIELD_H, HEAD_H, HELP_W, LIST_H, PAD, ScrollBar, box_foot,
                          box_panel, font, foot_h, help_box, help_box_size, help_scroll_track, text_field,
                          text_w, wrap)
from ..ui.widgets import hot_letter, parse_hot
from . import menus, search
from .actions import ACTIONS
from .boxes import Movable

HELP_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "data", "help", "help.txt")
PLACEHOLDER = "No help has been written for this yet."

_topics: Optional[Dict[str, dict]] = None


def topics() -> Dict[str, dict]:
    global _topics
    if _topics is None:
        _topics = parse(open(HELP_FILE, encoding="utf-8").read()) if os.path.exists(HELP_FILE) else {}
    return _topics


def _keys(text: str) -> List[Tuple[str, str]]:
    """`Esc:close | Enter:ok`: (key, what it does) for each."""
    pairs = []
    for part in text.split(" | "):
        part = part.strip()
        if ":" in part:
            k, a = part.split(":", 1)
            pairs.append((k.strip(), a.strip()))
    return pairs


FIELDS = {                       # a topic's lines `field: ...`, and how each is read
    "title": str.strip,
    "gray": str.strip,
    "name": str.strip,
    "also": lambda text: [w.strip() for w in text.split(",") if w.strip()],
    "keys": _keys,
}


def empty_topic() -> dict:
    return {"text": [], **{field: None for field in FIELDS}}


def parse(text: str) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    cur = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("#"):          # a comment, anywhere in the file
            continue
        if line.startswith("== "):
            cur = out.setdefault(line[3:].strip(), empty_topic())
            continue
        if cur is None:
            continue
        field = line.split(":", 1)[0]
        if field in FIELDS and ":" in line:
            cur[field] = FIELDS[field](line[len(field) + 1:])
        elif line.strip():
            cur["text"].append(line.strip())
    for t in out.values():
        t["text"] = "\n".join(t["text"])        # each line of the file a paragraph (ui/widgets.py, `wrap`)
    return out


def topic(name: str) -> dict:
    return topics().get(name) or dict(empty_topic(), text=PLACEHOLDER)


def action_title(name: str) -> str:
    plain = parse_hot(ACTIONS[name].label)[0]
    return plain.rstrip(".").upper()


def menu_path(name: str) -> Optional[str]:
    """'Alt+O L W': how to reach an action from the menu bar, through its
    submenus, if it is there (the shortest way, if there are several)."""
    r = menus.menu_route(name)
    return None if r is None else " ".join([f"Alt+{menus.bar_letter(r[0])}"] +
                                           [hot_letter(ACTIONS[n].label) for n in r[1:]])


def action_keys(name: str) -> List[Tuple[str, str]]:
    t = topic(ACTIONS[name].topic)
    if t["keys"] is not None:
        return t["keys"]
    a = ACTIONS[name]
    keys = []
    if a.shortcut:
        keys.append((a.shortcut, "shortcut"))
    path = menu_path(name)
    if path:
        keys.append((path, "by menu"))
    return keys


SEARCH = ("/", "search help")     # in every box of help, and on the help pointer's hint line


class HelpBox(Movable, Layer):
    """A yellow-framed box: `?` and the thing's name, a few lines, its keys.
    Text too long for the screen scrolls, by the wheel, the keys or its
    scroll bar. A click in the box is a click on the box: it stays open, and
    nothing beneath it is clicked. A click anywhere else closes it. Its
    heading drags it out of the way of what it explains; it always opens by
    what it explains, though (`remembers` off), as a right-click menu does."""

    is_help = True
    head_h = HEAD_H              # its heading band, above its keyline
    remembers = False

    def __init__(self, x: int, y: int, title: str, text: str, keys, w: int = HELP_W,
                 pointer: str = "arrow"):
        super().__init__()
        keys = list(keys) + [SEARCH]             # `/` searches help, from any box of it
        self.x, self.y, self.title, self.text, self.keys, self.w = x, y, title, text, keys, w
        self.rest_pointer = pointer              # the pointer while it is not over the heading
        self.box = (x, y, w, 0)
        self.start_moving()
        _h, _head, lines, shown, _rows = help_box_size(title, text, keys, w)
        self.bar = ScrollBar()                   # its lines of text, as every list in a box
        self.bar.fit(shown, len(lines))

    first = property(lambda self: self.bar.first, lambda self, n: setattr(self.bar, "first", n),
                     doc="The first line of text shown.")
    last = property(lambda self: self.bar.last, doc="The furthest it scrolls; 0 when it all fits.")
    shown = property(lambda self: self.bar.shown, doc="How many lines of text show at once.")

    def scroll(self, lines: int) -> None:
        self.bar.scroll(lines)

    @property
    def ed(self):
        return self.ed_help.ed

    def handle(self, ev) -> bool:
        if not isinstance(ev, Key) and self.ed_help is not None and self.drag(ev):
            return True
        if isinstance(ev, Key):
            k = ev.key
            if k in ("Esc", "Enter", "?"):
                self.close()
            elif k == "/":
                if isinstance(self.under, HelpSearch):
                    self.close()                 # read from a search: back to it
                else:
                    self.ed_help.search()
            elif k in ("Up", "Down"):
                self.scroll(1 if k == "Down" else -1)
            elif k in ("PgUp", "PgDn"):
                self.scroll((self.shown - 1) * (1 if k == "PgDn" else -1))
            elif k in ("Home", "End"):
                self.scroll(self.last if k == "End" else -self.last)
            return True
        if self.bar.mouse(ev):                   # the wheel, or the bar dragged
            return True
        if isinstance(ev, MouseDown):
            if inside(self.box, ev.x, ev.y):
                return True
            self.close()
            if isinstance(self.under, HelpPointer) and ev.button == LEFT:
                self.under.help.explain_at(ev.x, ev.y, under=self.under)
            return True
        return isinstance(ev, (MouseMove, MouseUp))

    under = None
    ed_help = None                               # the Help that opened it

    def draw(self, c, ctx=None) -> None:
        x, y = self.spot or (self.x, self.y)
        self.box = help_box(c, x, y, self.title, self.text, self.keys, self.w, self.first, movable=True, frosted=True,
                            moved=self.spot is not None)
        self.bar.track = help_scroll_track(self.box, self.shown) if self.last else None


POINTER_HINT = [("Click", "explain"), SEARCH, ("Esc", "cancel")]


class HelpPointer(Layer):
    """The mouse as a question mark: a left click explains whatever it is
    on. The keys are not its (`in_front` off): every key does what it
    always does, so the menu bar and the menus work as usual, and a click
    on a menu's entry explains that entry (menus open beneath it,
    ui/layers.py). It keeps three keys: `/` searches help, and `Esc` and
    `?` put it away, unless a menu has the keys. A right-click opens the
    right-click menu, whatever the tool; with a menu open, it explains,
    as a left click does. The wheel works as usual."""
    needs_pointer = True
    modal = False
    in_front = False
    stays_on_top = True

    pointer = "help"
    is_help = True

    def __init__(self, help_):
        super().__init__()
        self.help = help_
        self.box_open = False

    @property
    def ed(self):
        return self.help.ed

    def handle(self, ev) -> bool:
        stack = self.ed.app.stack
        if isinstance(ev, Key):
            if ev.key == "/":
                self.help.search()
                return True
            if ev.key in ("Esc", "?") and stack.front is self.ed:
                self.close()
                return True
            return False                         # the key goes to what is beneath: the editor, or a menu
        if isinstance(ev, MouseDown):
            if ev.button == RIGHT and stack.front is self.ed:
                self.ed.open_context_menu(ev.x, ev.y)
            elif ev.button in (LEFT, RIGHT):
                self.help.explain_at(ev.x, ev.y, under=self)
            return True
        if isinstance(ev, MouseMove):
            # A menu beneath follows the pointer (its highlight, the bar's
            # menus); the slide does not: nothing on it is hovered or drawn.
            for layer in stack.beneath(self):
                if layer is self.ed or layer.handle(ev) or layer.modal:
                    break
            return True
        return isinstance(ev, MouseUp)           # the wheel goes on, to a menu or the slide

    def draw(self, c, ctx=None) -> None:
        """Nothing of its own: its hint line is the editor's (Readout.hint),
        which puts it where it is in nothing's way."""


BOX_W = HELP_W


def below_pointer(px: int, py: int, w: int = BOX_W):
    """A help box hangs below the pointer, clear of the 16 px help pointer,
    its right edge just past the pointer, so it never covers what it explains."""
    return px + 8 - w, py + 28


class Help:
    def __init__(self, ed):
        self.ed = ed

    def active_pointer(self) -> Optional[HelpPointer]:
        """The help pointer, if it is out."""
        return self.ed.app.stack.find(HelpPointer)

    def open_box(self, x, y, title, text, keys, w=HELP_W, pointer="arrow", under=None):
        """A box of help. While the help pointer is out, the box is over
        it: a click away from the box explains what it is on."""
        out = self.active_pointer()
        if out is not None:
            under, pointer = under or out, "help"
        box = HelpBox(x, y, title, text, keys, w, pointer)
        box.under = under
        box.ed_help = self
        self.ed.app.stack.push(box)
        return box

    def about(self, name: str, title: str, x: int, y: int) -> None:
        """`?` in a picker or dialog: its help topic in a box at (x, y)."""
        t = topic(name)
        self.open_box(x, y, title, t["text"], t["keys"] or [])

    def keys_page(self) -> None:
        """Help > Keyboard shortcuts: the topic `keys` in a box of help."""
        self.about("keys", topic("keys")["title"] or "KEYBOARD SHORTCUTS", (W - HELP_W) // 2, T.UNDER_BAR + 2)

    def pointer(self) -> None:
        """The mouse becomes the help pointer."""
        self.ed.app.stack.push(HelpPointer(self))

    def search(self) -> None:
        """`/` in help: the search box, over what help was showing, which it
        goes back to (Esc)."""
        self.ed.app.stack.push(HelpSearch(self, self.ed.app.now))

    def read(self, entry, under) -> None:
        """A topic found by searching, in a box of help over the search."""
        t = topic(entry.topic)
        keys = t["keys"]
        title = t["title"] or entry.name.upper()
        if entry.action is not None:
            title = t["title"] or action_title(entry.action)
            if keys is None:
                keys = action_keys(entry.action)
        x, y, _w, _h = under.box
        self.open_box(x + (under.w - BOX_W) // 2, y, title, t["text"], keys or [], under=under)

    # -- the three situations -------------------------------------------------------
    def key(self) -> None:
        """`?` with no menu open: the mouse becomes the help pointer, also
        with something selected (a newly drawn object always is), which a
        click with it explains."""
        self.ed.app.stack.push(HelpPointer(self))

    def menu_item(self, chain, item) -> None:
        """`?` with a menu open: the highlighted entry (a gray one first
        says what it needs), or with none the menu itself: a bar menu its
        own topic, any other the way menus work, under its own heading.
        With the highlight on the File menu's heading band: the deck's
        filename (`region.deck_name`)."""
        level = chain.help_focus()[0]
        for lv in chain.levels:
            if item is not None and item in lv.items:
                level = lv
        bx, by, bw, bh = level.box()
        if item is None and level.heading_lit:
            t = topic("region.deck_name")
            title, text, keys, ry = t["title"] or "DECK NAME", t["text"], t["keys"] or [], by + 2
        elif item is None:
            name = chain.name
            t = topic(f"menu.{name}") if name else topic("menu")
            heading = chain.levels[0].title or "MENU"
            title = t["title"] or (f"{name.upper()} MENU" if name else heading)
            text, keys, ry = t["text"], t["keys"] or [], by + 2
        else:
            ry = level.rows.get(level.items.index(item), (0, by + 2, 0, 0))[1]
            if item.name:
                title, keys = action_title(item.name), action_keys(item.name)
                t = topic(item.help or item.name)
                text = t["text"]
                if t["title"]:
                    title = t["title"]
            else:
                t = topic(item.help)
                title, text, keys = item.plain.upper(), t["text"], t["keys"] or []
            if item.disabled and t["gray"]:
                text = f"{t['gray']}\n{text}"
            elif item.cells and item.cells[level.cell].disabled:
                gray = topic(item.cells[level.cell].help)["gray"]     # a gray target of the pan row
                text = f"{gray}\n{text}" if gray else text
        w = min(HELP_W, W - bx - bw - 6)
        x = bx + bw + 3
        if w < 100:
            w = min(HELP_W, bx - 6)
            x = bx - w - 3
        self.open_box(x, ry - 2, title, text, keys, w)

    def explain_at(self, x: int, y: int, under=None) -> None:
        """The help pointer clicked at (x, y): explain what is there."""
        name, title = self.ed.app.thing_at(x, y)
        t = topic(name)
        keys = t["keys"]
        if name in ACTIONS:
            title = title or action_title(name)
            if keys is None:
                keys = action_keys(name)
        self.ed.app.stack.close_all(HelpBox)
        self.open_box(*below_pointer(x, y), t["title"] or title or name.upper(), t["text"], keys or [],
                      pointer="help", under=under)


_index = None


def index():
    """The search index (search.py), made once."""
    global _index
    if _index is None:
        _index = search.build(topics())
    return _index


class HelpSearch(Movable, Layer):
    """`/` in help: type, and the topics that match are listed, best first.
    Up and Down choose one, Enter (or a click) reads it in a box of help,
    and Esc there comes back to the list as it was. Esc here goes back to
    the help that was showing, and to whatever was beneath it, as it was.
    It opens in the middle; its heading drags it, and it then opens where it
    was put, as a dialog does."""

    is_help = True
    head_h = HEAD_H
    spot_key = "help.search"
    W = 176
    ROWS = 11

    def __init__(self, help_, now: int):
        super().__init__()
        self.help = help_
        self.ed = help_.ed
        self.start_moving()
        self.query = ""
        self.found = search.search(index(), "")
        self.list = ListView(lambda: len(self.found), show_least=True, shown=self.ROWS, buttons=None,
                             centered=False)                                   # the topics found
        self.blink_from = now
        self.w = self.W
        self.h = self.height()
        self.box = (*(self.put() or ((W - self.w) // 2, (H - self.h) // 2)), self.w, self.h)

    selected = property(lambda self: self.list.chosen, lambda self, n: setattr(self.list, "chosen", n),
                        doc="The topic chosen.")
    rows = property(lambda self: self.list.rows, lambda self, rows: setattr(self.list, "rows", rows),
                    doc="{topic: its row's box}, where they were drawn.")
    bar = property(lambda self: self.list.bar, doc="Its scroll bar.")
    first = property(lambda self: self.bar.first, doc="The first topic shown.")

    @staticmethod
    def height() -> int:
        return BODY + FIELD_H + 1 + HelpSearch.ROWS * LIST_H + 1 + foot_h([(), ()])

    def size(self):
        return self.W, self.height()

    def retype(self, query: str, now: int) -> None:
        self.query = query
        self.found = search.search(index(), query)
        self.selected, self.bar.first = 0, 0
        self.blink_from = now

    def move(self, step: int) -> None:
        self.list.choose(self.selected + step)

    def read(self) -> None:
        if self.found:
            self.help.read(self.found[self.selected], under=self)

    def enter(self) -> None:
        """Enter reads the topic chosen; one the wheel scrolled out of sight
        is brought back into view first (`ScrollBar.reveals`)."""
        if self.found and not self.bar.reveals(self.selected):
            self.read()

    def handle(self, ev) -> bool:
        now = self.help.ed.app.now
        if not isinstance(ev, Key) and self.drag(ev):
            return True
        if isinstance(ev, Key):
            k = ev.key
            if k == "Esc":
                self.close()
            elif k == "Enter":
                self.enter()
            elif self.list.key(ev):
                pass
            elif k == "Backspace":
                self.retype(self.query[:-1], now)
            elif ev.char:
                self.retype(self.query + ev.char, now)
            return True
        if self.bar.mouse(ev):                   # the wheel, or the bar dragged
            return True
        if isinstance(ev, MouseDown):
            if not inside(self.box, ev.x, ev.y):
                self.close()
                return True
            hit = self.list.press_at(ev.x, ev.y, now)      # a click chooses a topic, a double-click reads it
            if hit is not None and hit[1]:
                self.read()
            return True
        return isinstance(ev, (MouseMove, MouseUp))

    def draw(self, c, ctx=None) -> None:
        now = ctx.now if ctx is not None else 0
        x, y, w, h = self.box
        f = font()
        box_panel(c, x, y, w, h, "SEARCH HELP", head=[("Esc", "back")], mark="?", frame=T.HOT, frosted=True)
        cy = y + BODY
        room = (w - 2 * PAD - 4 - 4) // CHAR_W               # characters that fit beside the cursor
        shown = self.query[-room:] if len(self.query) > room else self.query
        text_field(c, x + PAD, cy, w - 2 * PAD, shown, caret=caret_on(self.blink_from, now))
        cy += FIELD_H + 1
        top = cy
        self.rows = {}
        if not self.found:
            lines = wrap(f"No topics match '{self.query.strip()}'. Try other words, "
                         "or press Backspace to edit the search.", (w - 2 * PAD) // CHAR_W)
            for line in lines[:self.ROWS]:
                c.text(x + PAD, cy + 2, line, f, T.DIM)
                cy += LIST_H
        first = self.bar.fit(self.ROWS, len(self.found))
        for n in range(first, min(len(self.found), first + self.ROWS)):
            e = self.found[n]
            lit = n == self.selected
            if lit:
                c.fill_rect(x + 1, cy, w - 2 - 5, LIST_H, T.SEL)
            name = e.name if text_w(e.name) <= w - 44 else e.name[:(w - 44) // CHAR_W - 3] + "..."
            c.text(x + PAD, cy + 2, name, f, T.SEL_TEXT if lit else T.TEXT)
            if e.shortcut:
                c.text(x + w - 2 * PAD - text_w(e.shortcut), cy + 2, e.shortcut, f, T.SEL_DIM if lit else T.DIM)
            self.rows[n] = (x + 1, cy, w - 2, LIST_H)
            cy += LIST_H
        self.bar.draw(c, x + w - 5, top, self.ROWS * LIST_H)
        cy = box_foot(c, x, y, w, h, [(), [("\u2191\u2193", "choose"), ("Enter", "read"), ("Esc", "back")]]) + 2
        e = self.found[self.selected] if self.found else None
        if e is not None and e.route:                  # where the topic chosen is, on the foot's first line
            where = e.route if text_w(e.route) <= w - 2 * PAD else "..." + e.route[-((w - 2 * PAD) // CHAR_W - 3):]
            c.text(x + PAD, cy, where, f, T.TEXT)

    def regions(self):
        return []
