"""Menus: drawing them and walking them.

A menu is a list of `Item`s and separators (`None`). Every item has one hot
letter, marked with '&' in its text. A menu taller than its room scrolls,
spending a row at each cut end on a "N more" indicator.

`MenuChain` is the layer for an open menu and its open submenus. It knows
nothing about what the entries do: picking one calls the item's `run`.

Entries with a mark, and the keys:

* An on/off entry (`toggle`) has a check mark while it is on. `Space`,
  `Enter`, a click or its letter switches it, and the menu stays open, so
  several can be set in one go (Mirror's Horizontal and Vertical); its
  letter also highlights it. `Esc` backs out a level, and a tap of `Alt`
  closes every menu.
* One choice of several (`choice`: a tool, a tip size, a transition) has
  a radio ring, filled on the one in use (`radio`). `Space` or a click
  picks it and the menu stays open; `Enter` or its letter picks it and
  closes the menus.
* On any other entry (a command, a submenu) `Space` does nothing.
"""

from __future__ import annotations

from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..pixels.events import Key, MouseDown, MouseMove, MouseUp, Wheel
from ..pixels.surface import H, W, Surface
from ..pixels.geom import clamp, clip, inside
from . import theme as T
from .layers import Layer
from .widgets import HEAD_RIGHT, HELP, grip, hints, hints_w, hot_letter, label, panel, parse_hot, text_w

SEP = None
# A submenu of the menu bar may not grow past the bottom of the screen, nor
# over the status readout.
SUB_MAX_H = H - 42


class Item:
    """One menu row. `sample` may draw a little preview at the right edge.
    `toggle`: an on/off switch, whose check mark says it is on and whose
    `run` flips it. `choice`: one of several, the one in use marked,
    picked by `Space` or a click with the menu left open. `radio`: the
    row has a radio ring (a choice, or a tool chosen in its submenu, as
    Select pixels is). `checked` says whether the row is on, or the one
    in use; it is asked again after a row of its menu is switched or
    picked, so the marks always show what is so."""

    def __init__(self, text: str, key: str = "", sub: bool = False,
                 toggle: bool = False, choice: bool = False, radio: bool = False,
                 sample: Optional[Callable] = None,
                 sample_w: int = 0, disabled: bool = False,
                 run: Optional[Callable] = None, submenu: Optional[Callable] = None,
                 help: str = "", name: str = "", checked: Optional[Callable[[], bool]] = None):
        self.text, self.key, self.sub = text, key, sub
        self.checked = checked
        self.check = bool(checked()) if checked is not None else False
        self.toggle = toggle
        self.choice = choice
        self.radio = radio or choice
        self.sample, self.sample_w, self.disabled = sample, sample_w, disabled
        self.run = run                # called when the entry is picked
        self.submenu = submenu        # returns the submenu's items
        self.help = help              # help topic
        self.name = name              # action name, if it is an action

    @property
    def plain(self) -> str:
        return parse_hot(self.text)[0]

    @property
    def letter(self) -> str:
        return hot_letter(self.text)

    def __repr__(self):
        return f"Item({self.text!r})"


def rows_h(items) -> int:
    return sum(T.SEP_H if i is None else T.ROW_H for i in items)


def menu_window(items: Sequence[Optional[Item]], first: int, room: int) -> Tuple[int, int]:
    """Which slice of a menu shows when it is too tall for `room` pixels."""
    if rows_h(items) <= room:
        return 0, len(items)
    room -= T.ROW_H if first > 0 else 0
    stop, used = first, 0
    while stop < len(items):
        step = T.SEP_H if items[stop] is None else T.ROW_H
        after = T.ROW_H if stop + 1 < len(items) else 0
        if used + step + after > room:
            break
        used, stop = used + step, stop + 1
    return first, stop


def rows_room(max_h: int, title: Optional[str]) -> int:
    """The height a menu `max_h` high has for its rows: less its border
    and its heading band, if it has a title."""
    return max_h - 4 - (T.TITLE_H if title else 0)


def menu_size(items: Sequence[Optional[Item]], title: Optional[str] = None,
              max_h: Optional[int] = None, first: int = 0) -> Tuple[int, int]:
    rows = [i for i in items if i is not None]
    label_w = max(text_w(i.plain) for i in rows)
    right_w = max([text_w(i.key) for i in rows] + [i.sample_w for i in rows]
                  + [(T.CHAR_W + (text_w(i.key) + 4 if i.key else 0)) if i.sub else 0 for i in rows])
    w = 10 + label_w + (10 + right_w if right_w else 0) + 5
    head = T.TITLE_H if title else 0
    if title:
        w = max(w, text_w(title) + 13 + HEAD_RIGHT + hints_w([HELP]))
    h = rows_h(items) + 4 + head
    if max_h is not None and h > max_h:
        a, b = menu_window(items, first, rows_room(max_h, title))
        h = (rows_h(items[a:b]) + 4 + head
             + (T.ROW_H if a > 0 else 0) + (T.ROW_H if b < len(items) else 0))
    return w, h


def names_w(items: Sequence[Optional[Item]]) -> int:
    """From a menu's left edge to the end of its longest entry name."""
    return 10 + max(text_w(i.plain) for i in items if i is not None) + 2


class MenuLayout(NamedTuple):
    """Where a menu's parts are, drawn with its top-left at (x, y)."""
    box: Tuple[int, int, int, int]
    first: int                         # the entries shown: items[first:stop]
    stop: int
    rows: Dict[int, Tuple[int, int, int, int]]     # {item index: its row}, of the entries shown
    up: Optional[Tuple[int, int, int, int]]        # the "N more" rows, where there are entries
    down: Optional[Tuple[int, int, int, int]]      # above or below those shown


def menu_layout(x: int, y: int, items: Sequence[Optional[Item]], title: Optional[str] = None,
                max_h: Optional[int] = None, first: int = 0) -> MenuLayout:
    """How a menu panel is laid out with its top-left at (x, y); a menu
    with a title (a right-click menu) has it in a heading band."""
    w, h = menu_size(items, title, max_h, first)
    a, b = 0, len(items)
    if max_h is not None:
        a, b = menu_window(items, first, rows_room(max_h, title))
    cy = y + 2 + (T.TITLE_H if title else 0)
    up = down = None
    if a > 0:
        up = (x, cy, w, T.ROW_H)
        cy += T.ROW_H
    rows = {}
    for n in range(a, b):
        if items[n] is None:
            cy += T.SEP_H
            continue
        rows[n] = (x, cy, w, T.ROW_H)
        cy += T.ROW_H
    if b < len(items):
        down = (x, cy, w, T.ROW_H)
    return MenuLayout((x, y, w, h), a, b, rows, up, down)


def draw_menu(c: Surface, layout: MenuLayout, items: Sequence[Optional[Item]],
              selected: Optional[int] = None, title: Optional[str] = None) -> None:
    """Draw a menu panel laid out as `layout`. A menu with a title (a
    right-click menu) has it in a heading band, which drags the menu, with
    `?:help` and the grip of a box's heading at its right end; one that
    scrolls says how many entries are above and below those shown."""
    font = T.uifont()
    x, y, w, h = layout.box
    panel(c, x, y, w, h)
    if title:
        c.fill_rect(x + 1, y + 1, w - 2, T.TITLE_H - 1, T.TITLE_BG)
        c.text(x + 5, y + 2, title, font, T.TITLE_TEXT)
        hints(c, x + w - HEAD_RIGHT - hints_w([HELP]), y + 2, [HELP])
        grip(c, x, y, w)
        c.hline(x + 1, y + T.TITLE_H, w - 2, T.EDGE)

    def more(box, arrow: str, hidden) -> None:
        cy = box[1]
        text = f"{arrow} {sum(1 for i in hidden if i is not None)} more"
        c.fill_rect(x + 1, cy, w - 2, T.ROW_H, T.TITLE_BG)
        tx = x + (w - text_w(text)) // 2
        c.text(tx, cy + 1, text, font, T.TITLE_TEXT)
        c.text(tx, cy + 1, arrow, font, T.HOT)

    if layout.up is not None:
        more(layout.up, "▴", items[:layout.first])
    cy = y + 2 + (T.TITLE_H if title else 0) + (T.ROW_H if layout.up is not None else 0)
    for n in range(layout.first, layout.stop):
        item = items[n]
        if item is None:
            c.hline(x + 3, cy + 2, w - 6, T.EDGE)
            cy += T.SEP_H
            continue
        cy = layout.rows[n][1]
        is_sel = n == selected
        # A gray entry can be highlighted, to be explained (`?`); its text
        # stays dim on the highlight.
        if item.disabled:
            color = T.SEL_GRAYED if is_sel else T.DIM
        else:
            color = T.SEL_TEXT if is_sel else T.TEXT
        if is_sel:
            c.fill_rect(x + 1, cy, w - 2, T.ROW_H, T.SEL)
        mark(c, x + 2, cy + 1, item, color if item.disabled else T.HOT)
        label(c, x + 10, cy + 1, item.text, color, color if item.disabled else T.HOT)
        right = x + w - 5
        key_color = (T.SEL_GRAYED if item.disabled else T.SEL_DIM) if is_sel else T.DIM
        if item.sub:
            c.text(right - T.CHAR_W + 1, cy + 1, "▸", font, color)
            if item.key:          # a key that changes the choice directly, like the pencil's + -
                c.text(right - T.CHAR_W - 4 - text_w(item.key), cy + 1, item.key, font,
                       key_color)
        elif item.sample:
            item.sample(c, right - item.sample_w, cy, color)
        elif item.key:
            c.text(right - text_w(item.key), cy + 1, item.key, font,
                   key_color)
        cy += T.ROW_H
    if layout.down is not None:
        more(layout.down, "▾", items[layout.stop:])


# A choice's radio ring, 5x5 like the check mark's place, and its middle,
# filled on the choice in use.
RING = ((1, 0), (2, 0), (3, 0), (0, 1), (4, 1), (0, 2), (4, 2), (0, 3), (4, 3), (1, 4), (2, 4), (3, 4))
RING_IN = tuple((x, y) for y in (1, 2, 3) for x in (1, 2, 3))


def mark(c: Surface, x: int, y: int, item: Item, color) -> None:
    """The mark at the left of a row whose text starts at (x, y): an on/off
    entry's check mark while it is on, a choice's radio ring, filled with the
    strongest ink (white in Dark, black in Light) on the one in use. A gray
    entry's mark is gray (`color`), its middle too."""
    if item.radio:
        for px, py in RING:
            c.put(x + px, y + 1 + py, color)
        if item.check:
            fill = color if item.disabled else T.FRONT
            for px, py in RING_IN:
                c.put(x + px, y + 1 + py, fill)
    elif item.check:
        c.text(x, y, "✓", T.uifont(), color)


def park_point(rows: dict, items, index: int) -> Tuple[int, int]:
    """Where a pointer resting on a row sits: just past the end of its label."""
    x, y, w, _h = rows[index]
    return (min(x + 13 + text_w(items[index].plain), x + w - 8), y + 5)


# ---------------------------------------------------------------------------
# Walking menus
# ---------------------------------------------------------------------------
class MenuLevel:
    """One open menu: its items, highlight, scroll position and place."""

    def __init__(self, items, x: int, y: int, title: Optional[str] = None,
                 max_h: Optional[int] = None):
        self.items = list(items)
        self.x, self.y = x, y
        self.title = title
        self.max_h = max_h
        self.selected: Optional[int] = None
        self.first = 0
        self.parent_index: Optional[int] = None   # in the level above

    def layout(self) -> MenuLayout:
        """Where its parts are, where it is now."""
        return menu_layout(self.x, self.y, self.items, self.title, self.max_h, self.first)

    @property
    def rows(self) -> dict:
        """{item index: its row}, of the entries shown."""
        return self.layout().rows

    def size(self) -> Tuple[int, int]:
        return menu_size(self.items, self.title, self.max_h, self.first)

    def box(self):
        w, h = self.size()
        return (self.x, self.y, w, h)

    def enabled(self, n: int) -> bool:
        item = self.items[n]
        return item is not None and not item.disabled

    def window(self) -> Tuple[int, int]:
        if self.max_h is None:
            return 0, len(self.items)
        return self.window_for(self.first)

    def scroll(self, delta: int) -> None:
        if self.max_h is None:
            return
        last = 0
        for f in range(len(self.items)):
            last = f
            if self.window_for(f)[1] >= len(self.items):
                break
        self.first = clamp(self.first + delta, 0, last)

    def window_for(self, first: int):
        return menu_window(self.items, first, rows_room(self.max_h, self.title))

    def show(self, n: int) -> None:
        """Scroll as little as possible so that row n is in view."""
        if self.max_h is None:
            return
        while n < self.window()[0]:
            self.first -= 1
        while n >= self.window()[1] and self.first < len(self.items) - 1:
            self.first += 1

    def move(self, step: int, gray: bool = True) -> None:
        """Highlight the next entry up or down, gray ones too (`gray`): a
        gray entry can be highlighted to be explained, not run."""
        n = self.selected
        count = len(self.items)
        if n is None:
            n = -1 if step > 0 else count
        for _ in range(count):
            n = (n + step) % count
            if self.enabled(n) or (gray and self.items[n] is not None):
                self.selected = n
                self.show(n)
                return

    def select_first(self) -> None:
        """Highlight the first entry that can be used (else the first)."""
        self.move(1, gray=False)
        if self.selected is None:
            self.move(1)

    def row_at(self, x: int, y: int) -> Optional[int]:
        for k, box in self.rows.items():
            if inside(box, x, y):
                return k
        return None

    def by_letter(self, letter: str) -> Optional[int]:
        for n, item in enumerate(self.items):
            if item is not None and item.letter == letter.upper():
                return n
        return None

    def draw(self, c: Surface) -> None:
        draw_menu(c, self.layout(), self.items, self.selected, self.title)


class MenuChain(Layer):
    """An open menu with its open submenus, as one layer.

    `place_sub(level, index, items)` decides where a submenu opens.
    `on_close` is called when the whole chain closes. `root_items()`, if
    given, makes the first menu's items again, as things are now
    (`refresh`). `keep_clear()`, if
    given, is what the menu is about, on the screen (the selection): a
    submenu opens where it covers none of it, nor `clear_margin` pixels
    around it, if it can.
    """

    modal = True
    under_help = True     # opened while the help pointer is out, it opens beneath it: a click explains an entry
    clear_margin = 0
    top_y = 0             # no submenu goes above this row (a bar menu's: the menu bar stays in sight)
    name: Optional[str] = None    # a bar menu's name ("File"), which is its help topic

    def __init__(self, root: MenuLevel, sub_max_h: Optional[int] = None,
                 on_close: Optional[Callable] = None, on_help: Optional[Callable] = None,
                 keep_clear: Optional[Callable] = None, root_items: Optional[Callable] = None):
        super().__init__()
        self.levels: List[MenuLevel] = [root]
        self.sub_max_h = sub_max_h
        self.on_close = on_close
        self.on_help = on_help
        self.keep_clear = keep_clear
        self.root_items = root_items
        self.stale = False        # an entry was switched or picked since the menus were last drawn
        # The menu whose highlighted entry `?` explains: the one the pointer
        # last moved in, until a key moves the highlight in the last menu.
        self.focus = 0

    @property
    def top(self) -> MenuLevel:
        return self.levels[-1]

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            if self.on_close:
                self.on_close()

    # -- submenus ----------------------------------------------------------------
    def open_sub(self, level_no: int, index: int, select_first: bool = False) -> None:
        del self.levels[level_no + 1:]
        level = self.levels[level_no]
        item = level.items[index]
        items = item.submenu() if item.submenu else []
        if not items:
            return
        level.show(index)                 # a menu that scrolls shows the entry the submenu is beside
        x, y = self.place_sub(level, index, items)
        sub = MenuLevel(items, x, y, max_h=self.sub_max_h)
        sub.parent_index = index
        if select_first:
            sub.select_first()
        self.levels.append(sub)
        self.focus = len(self.levels) - 1

    def place_sub(self, level: MenuLevel, index: int, items) -> Tuple[int, int]:
        """Where a submenu opens. These places, in this order, where each fits:

        * right of its parent, beside its entry;
        * left of its parent;
        * against the right edge of the screen, if it covers only the
          parent's shortcuts there and none of the names of its entries;
        * below its entry, or else above it, so the entry stays in sight
          (or there and against the right edge of the screen, when that
          hides less of its parent's names: a wide submenu of a wide menu);
        * as high as it goes, over its parent, when each of the others
          would cover what the menu is about and this covers none of it.

        None of them above `top_y`: a bar menu's submenus leave the menu
        bar in sight.

        The first of them that covers nothing of what the menu is about
        (`keep_clear`), nor the names of its parent's entries, nor the
        margin around what the menu is about. Failing that, what it is about
        is kept clearest, then the parent's names, then the margin."""
        bx, _by, bw, _bh = level.box()
        ry = level.rows[index][1] if index in level.rows else level.y
        w, h = menu_size(items, max_h=self.sub_max_h)
        top = self.top_y
        beside = clamp(ry - 2, top, H - h - 12)
        x = clamp(bx, 1, W - 1 - w)
        spots = []
        if bx + bw - 1 + w <= W - 1:
            spots.append((bx + bw - 1, beside))
        if bx - w + 1 >= 1:
            spots.append((bx - w + 1, beside))
        if W - 1 - w >= bx + names_w(level.items):
            spots.append((W - 1 - w, beside))
        edge = None
        if not spots and W - 1 - w > bx:          # too wide for those: against the right edge all the same,
            if ry + T.ROW_H + h <= H - 12:        # below its entry (or above), which stays whole and under
                edge = (W - 1 - w, ry + T.ROW_H)  # the pointer; it hides the ends of a few names at most
            elif ry - h >= top:
                edge = (W - 1 - w, ry - h)
        if ry + T.ROW_H + h <= H - 12:
            spots.append((x, ry + T.ROW_H))
        if ry - h >= top:
            spots.append((x, ry - h))
        fallback = (x, max(top, ry - h))
        if not spots:
            return fallback
        about = self.keep_clear() if self.keep_clear else []
        m = self.clear_margin
        margins = [(k[0] - m, k[1] - m, k[2] + 2 * m, k[3] + 2 * m) for k in about]
        names = [(bx, level.y, names_w(level.items), level.box()[3])]

        def covers(p, boxes) -> int:
            parts = [clip((p[0], p[1], w, h), k) for k in boxes]
            return sum(b[2] * b[3] for b in parts if b)

        if fallback not in spots and not covers(fallback, about) and all(covers(p, about) for p in spots):
            spots.append(fallback)                # over its parent, rather than over what it is about

        def cost(p) -> tuple:
            return (covers(p, about), covers(p, names), covers(p, margins))

        best = min(spots, key=lambda p: (*cost(p), spots.index(p)))
        if edge is not None and best != fallback and cost(edge) < cost(best):
            return edge                           # below or above its entry it would hide more of the names
        return best

    # -- entries with a check mark ----------------------------------------------
    def switch_entry(self, level: MenuLevel, n: Optional[int]) -> None:
        """Space, a click, or for an on/off entry `Enter` and its letter: an
        on/off entry is switched at once, and a choice is picked, the mark
        moving to it from the other choices of its menu. The menus stay
        open, and show what is so now (`refresh`). Any other entry: nothing."""
        if n is None or not level.enabled(n):
            return
        item = level.items[n]
        if not (item.toggle or item.choice):
            return
        if item.run:
            item.run()
        self.refresh()
        self.stale = True                         # and again when next drawn, once the editor has settled

    def refresh(self) -> None:
        """Every open menu as things are now, after an entry was switched or
        picked with the menus left open: its check marks, and which entries
        are gray (the Pencil picked, Swap colors is no longer). A menu is
        made again from where it came from (`root_items`, its entry's
        `submenu`) when that gives the same entries in the same places, so
        the highlight stays on its row; otherwise only its check marks are
        asked again."""
        for n, level in enumerate(self.levels):
            made = None
            if n == 0:
                made = self.root_items() if self.root_items else None
            else:
                parent = self.levels[n - 1].items[level.parent_index]
                made = parent.submenu() if parent is not None and parent.submenu else None
            if made is not None and [i and i.name for i in made] == [i and i.name for i in level.items]:
                level.items = list(made)
                continue
            for item in level.items:
                if item is not None and item.checked is not None:
                    item.check = bool(item.checked())

    def activate(self, level_no: int, index: int, by_key: bool = False) -> None:
        """Run an entry, or open its submenu. A gray entry does nothing
        (picked by its letter, it is highlighted, so `?` explains it).
        A click on an on/off entry or a choice switches or picks it and
        leaves the menus open; so does an on/off entry's letter (or
        `Enter`, `key`), which highlights it. A choice's letter or `Enter`
        picks it and closes the menus."""
        level = self.levels[level_no]
        item = level.items[index]
        if item is not None and item.disabled and by_key:
            level.selected = index
            level.show(index)
            self.focus = level_no
        if item is None or item.disabled:
            return
        level.selected = index
        level.show(index)
        if item.sub:
            already = len(self.levels) > level_no + 1 and self.levels[level_no + 1].parent_index == index
            if already and not by_key:
                del self.levels[level_no + 1:]     # a second click on its entry closes it
                return
            self.open_sub(level_no, index, select_first=by_key)
            return
        if item.toggle or (item.choice and not by_key):
            self.switch_entry(level, index)             # switched, or picked by a click: the menu stays
            return
        self.closed = True
        if item.run:
            item.run()
        if self.on_close:
            self.on_close()

    # -- events --------------------------------------------------------------------
    def handle(self, ev) -> bool:
        if isinstance(ev, Key):
            return self.key(ev)
        if isinstance(ev, MouseMove):
            self.hover(ev.x, ev.y)
            return True
        if isinstance(ev, Wheel):
            for level in reversed(self.levels):
                if inside(level.box(), ev.x, ev.y):
                    level.scroll(ev.dy)
                    return True
            return True
        if isinstance(ev, MouseDown):
            for n in range(len(self.levels) - 1, -1, -1):
                level = self.levels[n]
                if inside(level.box(), ev.x, ev.y):
                    row = level.row_at(ev.x, ev.y)
                    if row is not None:
                        self.activate(n, row)
                    else:
                        layout = level.layout()
                        if layout.up is not None and inside(layout.up, ev.x, ev.y):
                            level.scroll(-1)
                        elif layout.down is not None and inside(layout.down, ev.x, ev.y):
                            level.scroll(1)
                    return True
            self.close()
            return True
        if isinstance(ev, MouseUp):
            return True
        return False

    def hover(self, x: int, y: int) -> None:
        """The pointer only highlights the row it is on, a gray one too
        (which `?` then explains). A submenu opens when its entry is clicked
        (or by the keys), never by the pointer passing over it, so it covers
        nothing it was not asked to; one that is open stays open until
        another entry is clicked."""
        for n in range(len(self.levels) - 1, -1, -1):
            level = self.levels[n]
            if not inside(level.box(), x, y):
                continue
            row = level.row_at(x, y)
            if row is None:
                return
            level.selected = row
            self.focus = n
            return

    def help_focus(self):
        """(the menu, its highlighted entry or None) that `?` explains."""
        level = self.levels[min(self.focus, len(self.levels) - 1)]
        return level, (level.items[level.selected] if level.selected is not None else None)

    def key(self, ev: Key) -> bool:
        level = self.top
        k = ev.key
        if k == "?":
            if self.on_help:
                self.on_help(self, self.help_focus()[1])
            return True
        self.focus = len(self.levels) - 1        # a key gives the highlight back to the keys
        if k == "Esc":
            if len(self.levels) > 1:
                self.levels.pop()
            else:
                self.close()
            self.focus = len(self.levels) - 1
            return True
        if k == "Up":
            level.move(-1)
        elif k == "Down":
            level.move(1)
        elif k in ("Home", "End"):                  # the first or last entry, as the arrows reach it
            level.selected = None
            level.move(1 if k == "Home" else -1)
        elif k == "Right":
            if level.selected is not None and level.items[level.selected].sub and level.enabled(level.selected):
                self.open_sub(len(self.levels) - 1, level.selected, select_first=True)
        elif k == "Space" or ev.char == " ":
            self.switch_entry(level, level.selected)
        elif k == "Left":
            if len(self.levels) > 1:
                self.levels.pop()
                self.focus = len(self.levels) - 1
        elif k == "Enter":
            n = level.selected
            if n is not None:
                self.activate(len(self.levels) - 1, n, by_key=True)
        elif k in ("PgDn", "PgUp"):
            level.scroll(5 if k == "PgDn" else -5)
        elif ev.char and not ev.ctrl:
            n = level.by_letter(ev.char)
            if n is not None:
                self.activate(len(self.levels) - 1, n, by_key=True)
        return True

    def draw(self, c: Surface, ctx=None) -> None:
        if self.stale:
            self.stale = False
            self.refresh()
        for level in self.levels:
            level.draw(c)

    def regions(self):
        out = []
        for level in self.levels:
            for k, box in level.rows.items():
                out.append((box, level.items[k]))
        return out
