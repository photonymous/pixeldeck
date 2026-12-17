"""The title menu (Esc): the logo, a short list of actions, the keys worth
knowing, the tools, and the display size and scale."""

from __future__ import annotations

from ..pixels import font as fonts
from ..pixels.events import LEFT, Key, MouseDown, MouseMove
from ..pixels.geom import inside
from ..pixels.surface import H, W
from ..ui import theme as T
from ..ui.layers import Layer
from ..ui.widgets import hints, index_by_hot_letter, label, panel, parse_hot, text_w
from .actions import ACTIONS
from .tools import TOOLS

ENTRIES = ["title.resume", "title.new", "title.open", "title.save", "title.present", "title.quit"]

KEYS = [
    [("Esc", "this menu"), ("Alt", "menu bar")],
    [("F11", "fullscreen"), ("F5", "present")],
    [("?", "help"), ("Tab", "slide list")],
    [("PgUp/PgDn", "previous/next slide")],
    [("Right-click", "context menu")],
]
# What each key that KEYS lists does while the title menu is open: the
# action that runs. Each of these keys closes the title menu first, except
# F11, which changes only the window and leaves the title menu open.
LISTED_KEYS = {("F5", False): "slide.present", ("F5", True): "slide.present_here", ("Tab", False): "slide.list",
               ("PgUp", False): "slide.previous", ("PgDn", False): "slide.next"}
STAYS_OPEN = {("F11", False): "file.fullscreen"}
PANEL = (12, 50, 296, 120)    # the box under the logo; its height has room for three rows of tools
PANEL_X, PANEL_Y, _, PANEL_H = PANEL
RULE_X = 118              # the rule between the entries and the keys
KEYS_X = RULE_X + 8       # where the keys, the tools and the order keys start, right of the rule
ENTRY = (PANEL_X + 1, RULE_X - PANEL_X - 1, 14)    # an entry's highlight: its left, width and height
ENTRY_Y, ENTRY_STEP = PANEL_Y + 12, 15             # the first entry's text, down; one entry to the next
KEYS_Y = PANEL_Y + 4      # the heading KEYS, down
TOOLS_RIGHT = PANEL[0] + PANEL[2] - 4     # the tools' names end here at the latest, clear of the border
ORDER = [[("]", "raise object"), ("[", "lower object")], [("}", "to top"), ("{", "to bottom")]]


def tool_rows(labels=None, room: int = TOOLS_RIGHT - KEYS_X) -> list:
    """The tools' names in rows, in their order: each row takes as many as
    fit in `room` pixels, a character's width between them, and a name that
    does not fit goes whole to the next row, never cut and never broken at
    a space (`Floodfill`)."""
    rows, used = [[]], 0
    for text in (labels if labels is not None else [t.label for t in TOOLS]):
        w = text_w(parse_hot(text)[0])
        if rows[-1] and used + T.CHAR_W + w > room:
            rows.append([])
            used = 0
        used += (T.CHAR_W if rows[-1] else 0) + w
        rows[-1].append(text)
    return rows


def draw_title_menu(c, entries, selected, scale_note):
    """`entries`: (label, enabled) pairs. Returns the box of each entry."""
    arcade, micro = fonts.font("arcade"), fonts.font("micro")
    gold, cream, shadow = T.LOGO
    for dx, col_l, col_p in ((2, shadow, shadow), (0, gold, cream)):
        c.text(52 + dx, 12 + dx, "PIXEL", arcade, col_l, 3, 3)
        c.text(172 + dx, 12 + dx, "DECK", arcade, col_p, 3, 3)
    panel(c, *PANEL, frosted=True)
    c.vline(RULE_X, PANEL_Y + 1, PANEL_H - 2, T.EDGE)
    boxes = []
    for n, (text, enabled) in enumerate(entries):
        ry = ENTRY_Y + n * ENTRY_STEP
        is_sel = n == selected
        if is_sel:
            c.fill_rect(ENTRY[0], ry - 3, ENTRY[1], ENTRY[2], T.SEL)
            c.text(19, ry, "►", fonts.font("console8"), T.HOT)
        color = T.GRAYED if not enabled else (T.SEL_TEXT if is_sel else T.TEXT)
        label(c, 32, ry, text, color, T.HOT if enabled else color, font=micro)
        boxes.append((ENTRY[0], ry - 3, ENTRY[1], ENTRY[2]))
    col_a, col_b = KEYS_X, 216
    c.text(col_a, KEYS_Y, "KEYS", T.uifont(), T.DIM)
    ry = KEYS_Y + 9
    for row in KEYS:
        for cx, pair in zip((col_a, col_b), row):
            hints(c, cx, ry, [pair], color=T.TEXT)
        ry += T.ROW_H
    c.text(col_a, ry + 3, "TOOLS", T.uifont(), T.DIM)
    ry += 12
    for row in tool_rows():
        cx = col_a
        for name in row:
            cx += label(c, cx, ry, name) + T.CHAR_W
        ry += T.ROW_H
    ry += 3
    for row in ORDER:
        for cx, pair in zip((col_a, col_b), row):
            hints(c, cx, ry, [pair], color=T.TEXT)
        ry += T.ROW_H
    nano = T.tiny()
    c.text((c.w - text_w(scale_note, nano)) // 2, PANEL_Y + PANEL_H + 3, scale_note, nano, T.DIM)
    return boxes


class TitleMenu(Layer):
    blurs_screen = True
    sets_aside = True
    help_name = "title.menu"

    def __init__(self, ed):
        super().__init__()
        self.ed = ed
        self.selected = 0 if self.enabled(0) else 1
        self.boxes = []

    def enabled(self, n: int) -> bool:
        return bool(ACTIONS[ENTRIES[n]].applies(self.ed))

    def pick(self, n: int) -> None:
        if not self.enabled(n):
            return
        self.close()
        self.ed.run(ENTRIES[n])

    def handle(self, ev) -> bool:
        if isinstance(ev, Key):
            k = ev.key
            listed = (k, ev.shift) if not ev.ctrl and not ev.alt else None
            if listed in LISTED_KEYS:
                self.close()
                self.ed.run(LISTED_KEYS[listed])
            elif listed in STAYS_OPEN:
                self.ed.run(STAYS_OPEN[listed])
            elif k == "Esc":
                self.close()
            elif k in ("Up", "Down", "Home", "End"):
                # Home and End: the first or last entry that can be chosen, as the arrows reach it.
                n = {"Home": -1, "End": len(ENTRIES)}.get(k, self.selected)
                for _ in ENTRIES:
                    n = (n + (1 if k in ("Down", "Home") else -1)) % len(ENTRIES)
                    if self.enabled(n):
                        self.selected = n
                        break
            elif k == "Enter":
                self.pick(self.selected)
            elif k == "?":
                self.ed.help.about(self.help_name, "TITLE MENU", KEYS_X, KEYS_Y)
            elif ev.char and not ev.ctrl:
                n = index_by_hot_letter([ACTIONS[name].label for name in ENTRIES], ev.char)
                if n is not None:
                    self.pick(n)
            return True
        if isinstance(ev, MouseMove):
            for n, box in enumerate(self.boxes):
                if inside(box, ev.x, ev.y) and self.enabled(n):
                    self.selected = n
            return True
        if isinstance(ev, MouseDown) and ev.button == LEFT:
            for n, box in enumerate(self.boxes):
                if inside(box, ev.x, ev.y):
                    self.pick(n)
            return True
        return True

    def draw(self, c, ctx=None) -> None:
        entries = [(ACTIONS[n].label, self.enabled(i)) for i, n in enumerate(ENTRIES)]
        self.boxes = draw_title_menu(c, entries, self.selected, self.ed.app.scale_note())

    def regions(self):
        return [(box, ENTRIES[n]) for n, box in enumerate(self.boxes)] + [((0, 0, W, H), self.help_name)]
