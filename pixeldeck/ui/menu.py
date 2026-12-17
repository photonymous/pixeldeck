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
* A row of targets (`cells`: the View menu's pan row) has a label, then a
  character for each target. The highlight lands on one target at a time,
  and only that target's character cell takes the highlight color. Left
  and Right move the highlight between the targets, stopping at the first
  and the last. `Space`, `Enter` or a click runs the highlighted target,
  and the menu stays open. Shift with a target's arrow key runs that
  target and moves the highlight to it. A target is clicked on its own
  character cell alone.

The File menu's heading band, which shows the deck's filename, can take the
highlight (`lands_on_heading`). The arrow keys reach the heading band
before the first entry, and the pointer highlights the heading band when
the pointer hovers over it. `Enter`, `Space` and a click on the heading
band do nothing.

A highlighted heading band, or a highlighted entry of Open recent, shows a
full path (`title_path`, `Item.path`). The text waits `REVEAL_HOLD_MS`
after the highlight lands. Then the text moves right, one screen pixel
every `REVEAL_STEP_MS`, until the left end of the path shows. The text
waits again and moves back to the file name. The motion repeats while the
highlight stays. The text stays inside the space that it has, and the menu
does not grow wider (`reveal_offset`).
"""

from __future__ import annotations

from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..pixels.events import Key, MouseDown, MouseMove, MouseUp, Wheel
from ..pixels.surface import H, W, Surface
from ..pixels.geom import clamp, clip, inside
from . import theme as T
from .layers import Layer
from .widgets import HEAD_RIGHT, HELP, hints, hints_w, hot_letter, label, panel, parse_hot, text_w
from .widgets import grip as draw_grip

SEP = None
# A submenu of the menu bar may not grow past the bottom of the screen, nor
# over the status readout.
SUB_MAX_H = H - 42
# A submenu that overlaps its parent menu keeps its left edge at least this
# many pixels from the parent menu's left edge, so the two menus look separate.
SUB_OFFSET = 8
# A highlighted full path waits this long before it moves, and at each end.
REVEAL_HOLD_MS = 1000
# A full path that moves moves one screen pixel each step of this length.
REVEAL_STEP_MS = 30


class Cell(NamedTuple):
    """One target of a row of targets: its character, what it runs, whether
    it is gray, the arrow key that runs it with Shift, and its help topic."""
    glyph: str
    run: Callable
    disabled: bool = False
    key: str = ""
    help: str = ""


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
                 help: str = "", name: str = "", checked: Optional[Callable[[], bool]] = None,
                 cells: Sequence[Cell] = (), path: str = ""):
        self.text, self.key, self.sub = text, key, sub
        # The full path that a highlighted row reveals (Open recent). The
        # row's text ends with the file name, which is the last part of `path`.
        self.path = path
        self.cells = tuple(cells)     # a row of targets after the label (`cell_boxes`)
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


def label_w(item: "Item") -> int:
    """The width of a row's label, with a space and its targets if it has any."""
    return text_w(item.plain) + (T.CHAR_W * (1 + len(item.cells)) if item.cells else 0)


def cell_boxes(row: Tuple[int, int, int, int], item: "Item") -> List[Tuple[int, int, int, int]]:
    """The character cell of each target of a row of targets, after its
    label and a space: what takes the highlight, and what a click hits."""
    x, y, _w, _h = row
    x0 = x + 10 + text_w(item.plain) + T.CHAR_W
    return [(x0 + T.CHAR_W * n, y + 1, T.CHAR_W, T.uifont().line_h) for n in range(len(item.cells))]


def reveal_offset(t: int, distance: int) -> int:
    """How far a full path has moved right, in screen pixels, `t`
    milliseconds after the highlight landed. The path waits at 0, moves
    right to `distance`, waits there and moves back to 0. Each wait lasts
    REVEAL_HOLD_MS, and each step of one screen pixel lasts REVEAL_STEP_MS.
    The motion repeats. A path that is no wider than the shown text never
    moves."""
    if distance <= 0:
        return 0
    move = distance * REVEAL_STEP_MS
    p = t % (2 * (REVEAL_HOLD_MS + move))
    if p < REVEAL_HOLD_MS:
        return 0
    if p < REVEAL_HOLD_MS + move:
        return (p - REVEAL_HOLD_MS) // REVEAL_STEP_MS
    if p < 2 * REVEAL_HOLD_MS + move:
        return distance
    return distance - (p - 2 * REVEAL_HOLD_MS - move) // REVEAL_STEP_MS


def reveal_wait(t: int, distance: int) -> Optional[int]:
    """Milliseconds from `t` until `reveal_offset` next changes, or until
    the full path first replaces the shown text. The result is None for a
    path that never moves."""
    if distance <= 0:
        return None
    move = distance * REVEAL_STEP_MS
    p = t % (2 * (REVEAL_HOLD_MS + move))
    if p < REVEAL_HOLD_MS:
        return REVEAL_HOLD_MS - p
    if p < REVEAL_HOLD_MS + move:
        return REVEAL_STEP_MS - (p - REVEAL_HOLD_MS) % REVEAL_STEP_MS
    if p < 2 * REVEAL_HOLD_MS + move:
        return 2 * REVEAL_HOLD_MS + move - p
    return REVEAL_STEP_MS - (p - 2 * REVEAL_HOLD_MS - move) % REVEAL_STEP_MS


def path_name(path: str) -> str:
    """The last part of a path: the file name."""
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def draw_reveal(c: Surface, area: Tuple[int, int, int, int], end: int, y: int,
                shown: str, full: str, t: Optional[int], color) -> None:
    """Text that reveals a full path. `shown` ends at `end`. From
    REVEAL_HOLD_MS after the highlight landed (`t`), `full` is drawn in its
    place instead, with its right end at `end` moved right by
    `reveal_offset`. The full path is clipped to `area`, an (x0, y0, x1, y1)
    box. While `t` is None, the highlight is elsewhere, and `shown` is drawn."""
    font = T.uifont()
    distance = text_w(full) - text_w(shown)
    if t is None or t < REVEAL_HOLD_MS or distance <= 0:
        c.text(end - text_w(shown), y, shown, font, color)
        return
    keep = c.clip
    x0, y0, x1, y1 = keep
    left, top = max(x0, area[0]), max(y0, area[1])
    c.clip = (left, top, max(left, min(x1, area[2])), max(top, min(y1, area[3])))
    try:
        c.text(end - text_w(full) + reveal_offset(t, distance), y, full, font, color)
    finally:
        c.clip = keep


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


def head_h(title: Optional[str], grip: bool = True) -> int:
    """The height of a menu's heading band, with the keyline under it: 0
    for a menu without a title. The deck's filename, in a heading band
    without a grip, has one more row of pixels under it."""
    if not title:
        return 0
    return T.TITLE_H + (0 if grip else 1)


def rows_room(max_h: int, title: Optional[str], grip: bool = True) -> int:
    """The height a menu `max_h` high has for its rows: less its border
    and its heading band, if it has a title."""
    return max_h - 4 - head_h(title, grip)


def menu_size(items: Sequence[Optional[Item]], title: Optional[str] = None,
              max_h: Optional[int] = None, first: int = 0, grip: bool = True) -> Tuple[int, int]:
    """The width and height of a menu. A heading band with a `grip` (a
    right-click menu's) also has room for `?:help` and the grip at its
    right end; one without (the File menu's) has room for its text alone."""
    rows = [i for i in items if i is not None]
    labels_w = max(label_w(i) for i in rows)
    right_w = max([text_w(i.key) for i in rows] + [i.sample_w for i in rows]
                  + [(T.CHAR_W + (text_w(i.key) + 4 if i.key else 0)) if i.sub else 0 for i in rows])
    w = 10 + labels_w + (10 + right_w if right_w else 0) + 5
    head = head_h(title, grip)
    if title:
        w = max(w, text_w(title) + (13 + HEAD_RIGHT + hints_w([HELP]) if grip else 10))
    h = rows_h(items) + 4 + head
    if max_h is not None and h > max_h:
        a, b = menu_window(items, first, rows_room(max_h, title, grip))
        h = (rows_h(items[a:b]) + 4 + head
             + (T.ROW_H if a > 0 else 0) + (T.ROW_H if b < len(items) else 0))
    return w, h


def names_w(items: Sequence[Optional[Item]]) -> int:
    """From a menu's left edge to the end of its longest entry name."""
    return 10 + max(label_w(i) for i in items if i is not None) + 2


class MenuLayout(NamedTuple):
    """Where a menu's parts are, drawn with its top-left at (x, y)."""
    box: Tuple[int, int, int, int]
    first: int                         # the entries shown: items[first:stop]
    stop: int
    rows: Dict[int, Tuple[int, int, int, int]]     # {item index: its row}, of the entries shown
    up: Optional[Tuple[int, int, int, int]]        # the "N more" rows, where there are entries
    down: Optional[Tuple[int, int, int, int]]      # above or below those shown


def menu_layout(x: int, y: int, items: Sequence[Optional[Item]], title: Optional[str] = None,
                max_h: Optional[int] = None, first: int = 0, grip: bool = True) -> MenuLayout:
    """How a menu panel is laid out with its top-left at (x, y); a menu
    with a title (a right-click menu, the File menu) has it in a heading
    band (`menu_size` for `grip`)."""
    w, h = menu_size(items, title, max_h, first, grip)
    a, b = 0, len(items)
    if max_h is not None:
        a, b = menu_window(items, first, rows_room(max_h, title, grip))
    cy = y + 2 + head_h(title, grip)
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
              selected: Optional[int] = None, title: Optional[str] = None, grip: bool = True,
              cell: int = 0, heading_lit: bool = False, title_path: str = "",
              t: Optional[int] = None, gray_letters: frozenset = frozenset(), *,
              frosted: bool) -> None:
    """Draw a menu panel laid out as `layout`. A menu with a title has it
    in a heading band. A right-click menu's heading band drags the menu,
    and has `?:help` and the grip of a box's heading at its right end
    (`grip`). The File menu's heading band, the deck's filename, has
    neither. A menu that scrolls says how many entries are above and below
    those shown. On a row of targets, the highlight is on target `cell`.

    The highlight is on the heading band while `heading_lit` is true. A
    highlighted heading band reveals `title_path`, and a highlighted row
    reveals its `path` (`draw_reveal`). `t` is the time in milliseconds
    since the highlight landed.

    An entry whose hot letter is in `gray_letters` draws that letter gray
    instead of in the key color, because a press of that letter goes
    elsewhere (`BarMenu.draw`)."""
    font = T.uifont()
    x, y, w, h = layout.box
    panel(c, x, y, w, h, frosted=frosted)
    if title:
        band = head_h(title, grip)
        c.fill_rect(x + 1, y + 1, w - 2, band - 1, T.SEL if heading_lit else T.TITLE_BG)
        ink = T.SEL_TEXT if heading_lit else T.TITLE_TEXT
        if heading_lit and title_path:
            draw_reveal(c, (x + 5, y + 1, x + w - 5, y + band), x + 5 + text_w(title), y + 2,
                        title, title_path, t, ink)
        else:
            c.text(x + 5, y + 2, title, font, ink)
        if grip:
            hints(c, x + w - HEAD_RIGHT - hints_w([HELP]), y + 2, [HELP])
            draw_grip(c, x, y, w)
        c.hline(x + 1, y + band, w - 2, T.EDGE)

    def more(box, arrow: str, hidden) -> None:
        draw_band(c, x, box[1], w, arrow, sum(1 for i in hidden if i is not None))

    if layout.up is not None:
        more(layout.up, "▴", items[:layout.first])
    cy = y + 2 + head_h(title, grip) + (T.ROW_H if layout.up is not None else 0)
    for n in range(layout.first, layout.stop):
        item = items[n]
        if item is None:
            c.hline(x + 3, cy + 2, w - 6, T.EDGE)
            cy += T.SEP_H
            continue
        cy = layout.rows[n][1]
        is_sel = n == selected
        if item.cells:
            draw_cells(c, layout.rows[n], item, cell if is_sel else None, gray_letters)
            cy += T.ROW_H
            continue
        # A gray entry can be highlighted, to be explained (`?`); its text
        # stays dim on the highlight.
        if item.disabled:
            color = T.SEL_GRAYED if is_sel else T.DIM
        else:
            color = T.SEL_TEXT if is_sel else T.TEXT
        if is_sel:
            c.fill_rect(x + 1, cy, w - 2, T.ROW_H, T.SEL)
        hot = color if item.disabled else T.HOT
        mark(c, x + 2, cy + 1, item, hot)
        if item.letter in gray_letters and not item.disabled:
            hot = T.SEL_GRAYED if is_sel else T.DIM
        name = path_name(item.path) if is_sel and item.path else ""
        if name and item.text.endswith(name):
            # The entry's key, such as 2, stays in place while the path moves.
            lead = item.text[:-len(name)]
            label(c, x + 10, cy + 1, lead, color, hot)
            left = x + 10 + text_w(parse_hot(lead)[0])
            draw_reveal(c, (left, cy, x + w - 5, cy + T.ROW_H), left + text_w(name), cy + 1,
                        name, item.path, t, color)
        else:
            label(c, x + 10, cy + 1, item.text, color, hot)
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


def draw_band(c: Surface, x: int, y: int, w: int, arrow: str, count: int) -> None:
    """The band that says how many entries are above (`▴`) or below (`▾`)
    the entries shown, in the row at `y` of a menu panel at `x`, `w` wide."""
    text = f"{arrow} {count} more"
    c.fill_rect(x + 1, y, w - 2, T.ROW_H, T.TITLE_BG)
    tx = x + (w - text_w(text)) // 2
    c.text(tx, y + 1, text, T.uifont(), T.TITLE_TEXT)
    c.text(tx, y + 1, arrow, T.uifont(), T.HOT)


def draw_cells(c: Surface, row, item: Item, cell: Optional[int],
               gray_letters: frozenset = frozenset()) -> None:
    """A row of targets: its label and shortcut as on any row, never
    highlighted itself, then its targets, the highlight on target `cell`.
    Its hot letter is gray if it is in `gray_letters` (`draw_menu`)."""
    x, y, w, _h = row
    font = T.uifont()
    color = T.DIM if item.disabled else T.TEXT
    gray = item.disabled or item.letter in gray_letters
    label(c, x + 10, y + 1, item.text, color, T.DIM if gray else T.HOT)
    if item.key:
        c.text(x + w - 5 - text_w(item.key), y + 1, item.key, font, T.DIM)
    for n, (box, target) in enumerate(zip(cell_boxes(row, item), item.cells)):
        gray = item.disabled or target.disabled
        if n == cell:
            c.fill_rect(*box, T.SEL)
            ink = T.SEL_GRAYED if gray else T.SEL_TEXT
        else:
            ink = T.DIM if gray else T.TEXT
        c.text(box[0], box[1], target.glyph, font, ink)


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
    """One open menu: its items, highlight, scroll position and place.

    The highlight can be on the heading band, when `lands_on_heading` is
    set (the File menu). While `heading_lit` is true, `selected` is None,
    so `Enter`, `Space` and `Right` do nothing on the heading band. Setting
    `selected` moves the highlight off the heading band."""

    def __init__(self, items, x: int, y: int, title: Optional[str] = None,
                 max_h: Optional[int] = None, grip: bool = True, frosted: bool = True):
        self.items = list(items)
        self.frosted = frosted    # its background is blurred over what is beneath it (ui/frost.py)
        self.x, self.y = x, y
        self.title = title
        self.grip = grip          # its heading band has `?:help` and the grip (`draw_menu`)
        self.max_h = max_h
        self.lands_on_heading = False
        self.title_path = ""      # the full path that the highlighted heading band reveals
        self.heading_lit = False
        self.selected = None
        # The highlight that the clock of a revealed path counts from, as
        # (selected, heading_lit), and the time it landed (`MenuChain.tick`).
        self.lit: Optional[Tuple[Optional[int], bool]] = None
        self.lit_since = 0
        self.cell = 0             # the target highlighted on a row of targets, kept while the highlight is away
        self.first = 0
        self.parent_index: Optional[int] = None   # in the level above
        self.gray_letters: frozenset = frozenset()   # hot letters drawn gray (`draw_menu`)

    @property
    def selected(self) -> Optional[int]:
        """The index of the highlighted row, or None."""
        return self._selected

    @selected.setter
    def selected(self, n: Optional[int]) -> None:
        self._selected = n
        self.heading_lit = False

    def light_heading(self) -> None:
        """Put the highlight on the heading band."""
        self.selected = None
        self.heading_lit = True

    def heading_box(self) -> Tuple[int, int, int, int]:
        """The heading band, as drawn. The box is empty for a menu without a title."""
        w, _h = self.size()
        return (self.x, self.y, w, head_h(self.title, self.grip))

    def reveal(self) -> Optional[Tuple[str, str]]:
        """(the shown text, the full path) that the highlight reveals, if any."""
        if self.heading_lit:
            return (self.title, self.title_path) if self.title and self.title_path else None
        n = self.selected
        item = self.items[n] if n is not None and n < len(self.items) else None
        if item is None or not item.path:
            return None
        return path_name(item.path), item.path

    def clock(self, now: Optional[int]) -> Optional[int]:
        """Milliseconds since the highlight landed. The result is None
        before `MenuChain.tick` has seen the highlight."""
        if now is None or self.lit != (self.selected, self.heading_lit):
            return None
        return now - self.lit_since

    def layout(self) -> MenuLayout:
        """Where its parts are, where it is now."""
        return menu_layout(self.x, self.y, self.items, self.title, self.max_h, self.first, self.grip)

    @property
    def rows(self) -> dict:
        """{item index: its row}, of the entries shown."""
        return self.layout().rows

    def size(self) -> Tuple[int, int]:
        return menu_size(self.items, self.title, self.max_h, self.first, self.grip)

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
        return menu_window(self.items, first, rows_room(self.max_h, self.title, self.grip))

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
        gray entry can be highlighted to be explained, not run. In a menu
        whose highlight lands on the heading band, the heading band comes
        before the first entry. A step up from the first entry, or down
        from the last entry, highlights the heading band."""
        n = self.selected
        count = len(self.items)
        from_heading = self.heading_lit
        if n is None:
            n = -1 if step > 0 else count
        for _ in range(count):
            n += step
            if not 0 <= n < count and self.lands_on_heading and not from_heading:
                self.light_heading()
                return
            n %= count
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

    def cell_at(self, n: int, x: int, y: int) -> Optional[int]:
        """The target of row `n` whose character cell is at (x, y), if any."""
        if n not in self.rows:
            return None
        for k, box in enumerate(cell_boxes(self.rows[n], self.items[n])):
            if inside(box, x, y):
                return k
        return None

    def on_cells(self) -> bool:
        """Is the highlight on a row of targets?"""
        n = self.selected
        return n is not None and self.items[n] is not None and bool(self.items[n].cells)

    def by_letter(self, letter: str) -> Optional[int]:
        for n, item in enumerate(self.items):
            if item is not None and item.letter == letter.upper():
                return n
        return None

    def draw(self, c: Surface, now: Optional[int] = None) -> None:
        draw_menu(c, self.layout(), self.items, self.selected, self.title, self.grip, self.cell,
                  self.heading_lit, self.title_path, self.clock(now), self.gray_letters,
                  frosted=self.frosted)


class MenuChain(Layer):
    """An open menu with its open submenus, as one layer.

    `place_sub(level, index, items)` decides where a submenu opens.
    `on_close` is called when the whole chain closes. `root_items()`, if
    given, makes the first menu's items again, as things are now
    (`refresh`). `keep_clear()`, if given, is what the menu is about, on
    the screen (the selection). A submenu opens where it covers none of
    the selection, if it can.
    """

    modal = True
    under_help = True     # opened while the help pointer is out, it opens beneath it: a click explains an entry
    top_y = 0            # no submenu goes above this row (a bar menu's: the menu bar stays in sight)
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
        self.now: Optional[int] = None      # the time of the last `tick`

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

        * right of its parent menu, beside its entry;
        * left of its parent menu, beside its entry;
        * over its parent menu, beside its entry, when it hides none of the
          parent's entry names there;
        * over its parent menu, below its entry, or else above its entry,
          so that the entry stays in sight;
        * over its parent menu, as high as it goes, when this covers none
          of what the menu is about and each of the other places covers
          some of it.

        Below or above its entry, a submenu over its parent menu is against
        the right edge of the screen when it fits on neither side of the
        parent menu, so that it hides the fewest names. Otherwise, and as
        high as it goes, it is SUB_OFFSET pixels right of the parent's left
        edge. Either way, its left edge is SUB_OFFSET pixels or more from
        the parent's left edge. No place is above
        `top_y`: a bar menu's submenus leave the menu bar in sight.

        The submenu takes the first place that covers none of what the menu
        is about (`keep_clear`) and none of the parent's entry names. When
        no place does, it takes the place that covers the least of what the
        menu is about, then the least of the names."""
        bx, _by, bw, bh = level.box()
        ry = level.rows[index][1] if index in level.rows else level.y
        w, h = menu_size(items, max_h=self.sub_max_h)
        top = self.top_y
        beside = clamp(ry - 2, top, H - h - 12)
        spots = []
        if bx + bw - 1 + w <= W - 1:
            spots.append((bx + bw - 1, beside))
        if bx - w + 1 >= 1:
            spots.append((bx - w + 1, beside))

        def apart(x: int) -> int:
            return x if abs(x - bx) >= SUB_OFFSET else max(1, bx - SUB_OFFSET)

        cascade = apart(clamp(bx + SUB_OFFSET, 1, W - 1 - w))
        over = cascade if spots else apart(W - 1 - w)
        if over >= bx + names_w(level.items):
            spots.append((over, beside))
        if ry + T.ROW_H + h <= H - 12:
            spots.append((over, ry + T.ROW_H))
        if ry - h >= top:
            spots.append((over, ry - h))
        high = (cascade, max(top, ry - h))
        if not spots:
            return high
        about = self.keep_clear() if self.keep_clear else []
        names = [(bx, level.y, names_w(level.items), bh)]

        def covers(p, boxes) -> int:
            parts = [clip((p[0], p[1], w, h), k) for k in boxes]
            return sum(b[2] * b[3] for b in parts if b)

        if high not in spots and not covers(high, about) and all(covers(p, about) for p in spots):
            spots.append(high)                    # over its parent menu, rather than over what the menu is about
        return min(spots, key=lambda p: (covers(p, about), covers(p, names), spots.index(p)))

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

    def press_cell(self, level: MenuLevel) -> None:
        """Run the highlighted target of a row of targets, unless it or its
        row is gray. The menus stay open and show what is so now."""
        item = level.items[level.selected]
        target = item.cells[level.cell]
        if item.disabled or target.disabled:
            return
        target.run()
        self.refresh()
        self.stale = True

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
        if item is not None and item.cells:          # its letter only highlights it: a target is run by itself
            level.selected = index
            level.show(index)
            self.focus = level_no
            return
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
                    if row is not None and level.items[row].cells:
                        cell = level.cell_at(row, ev.x, ev.y)
                        level.selected, self.focus = row, n
                        if cell is not None:          # a target is clicked on its own cell alone
                            level.cell = cell
                            self.press_cell(level)
                    elif row is not None:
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
        (which `?` then explains), and the heading band of a menu whose
        highlight lands there. A submenu opens when its entry is clicked
        (or by the keys), never by the pointer passing over it, so it covers
        nothing it was not asked to; one that is open stays open until
        another entry is clicked."""
        for n in range(len(self.levels) - 1, -1, -1):
            level = self.levels[n]
            if not inside(level.box(), x, y):
                continue
            row = level.row_at(x, y)
            if row is None:
                if level.lands_on_heading and inside(level.heading_box(), x, y):
                    level.light_heading()
                    self.focus = n
                return
            level.selected = row
            self.focus = n
            cell = level.cell_at(row, x, y) if level.items[row].cells else None
            if cell is not None:
                level.cell = cell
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
        if level.on_cells() and self.cells_key(level, ev):
            return True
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

    def cells_key(self, level: MenuLevel, ev: Key) -> bool:
        """A key on a row of targets: Left and Right move the highlight
        between the targets, stopping at the ends; Space and Enter run the
        highlighted target; Shift with a target's arrow key runs that
        target, the highlight moving to it."""
        cells = level.items[level.selected].cells
        k = ev.key
        if k in ("Left", "Right") and not ev.mods:
            level.cell = clamp(level.cell + (1 if k == "Right" else -1), 0, len(cells) - 1)
            return True
        if (k in ("Space", "Enter") or ev.char == " ") and not ev.mods:
            self.press_cell(level)
            return True
        keys = [cell.key for cell in cells]
        if ev.mods == {"shift"} and k in keys:
            level.cell = keys.index(k)
            self.press_cell(level)
            return True
        return False

    # -- time ----------------------------------------------------------------------
    def tick(self, now: int) -> None:
        """Start the clock of each highlight that has moved since the last tick."""
        self.now = now
        for level in self.levels:
            lit = (level.selected, level.heading_lit)
            if lit != level.lit:
                level.lit, level.lit_since = lit, now

    def next_wake(self, now: int) -> Optional[int]:
        """The time until a highlighted full path next moves. The result
        is None while no highlighted text reveals a full path."""
        waits = []
        base = super().next_wake(now)
        if base is not None:
            waits.append(base)
        for level in self.levels:
            texts = level.reveal()
            if texts is None:
                continue
            distance = text_w(texts[1]) - text_w(texts[0])
            t = level.clock(now)
            if distance <= 0:
                continue
            waits.append(1 if t is None else reveal_wait(t, distance))   # the next tick starts the clock
        return min(waits) if waits else None

    def draw(self, c: Surface, ctx=None) -> None:
        if self.stale:
            self.stale = False
            self.refresh()
        for level in self.levels:
            level.draw(c, self.now)

    def regions(self):
        out = []
        for level in self.levels:
            for k, box in level.rows.items():
                out.append((box, level.items[k]))
        return out
