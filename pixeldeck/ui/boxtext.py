"""The words in boxes: the choosers, the dialogs, the questions and the help
boxes are written in Nano 3x5, so that they take less room over the slide.
Menus, the menu bar, the title menu, the hint line, the status readout and
the tags by the pointer keep the interface font (`widgets`).

Each name here is the one `widgets` has, for a box: a box module imports
these instead of those, and draws as it did, smaller. Nano's cell is 4x6:
capitals 5 pixels high, a row below them for descenders.
"""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from ..pixels import font as fonts
from ..pixels.surface import H, Surface
from ..pixels.surface import W as SCREEN_W
from . import theme as T
from . import widgets as W
from ..pixels.events import DOUBLE_MS, Clicks  # noqa: F401 (the boxes and the tests take them from here)
from ..pixels.events import LEFT, MouseDown, MouseMove, MouseUp, Wheel
from ..pixels.geom import clamp, inside
from .widgets import HELP, Box, Grayed, Hint, checker, fit, panel, parse_hot, scrollbar, scrolled_to, swatch, wrap  # noqa: F401 (boxes import these from here)

CHAR_W = 4               # one character to the next
ROW_H = 7                # one line of text to the next
LIST_H = 8               # one row of a list (its highlight) to the next
FIELD_H = 9              # a field, a button
HEAD_H = 7               # a box's heading band, which drags the box: a row above its capitals and a row below
HEAD_RIGHT = 10          # text at the right of a heading ends this far from the box's right edge
TITLE_Y = 2              # a heading's text, down from the box's top
KEYLINE = HEAD_H + 1     # the rule under every heading, down from the box's top
BODY = KEYLINE + 2       # the first row of what is under the heading
GAP = 6                  # between two hints
PAD = 4                  # what is in a box starts this far in from its left edge
TEXT_DY = 2              # a row's text, down from the row's top
TICK = 7                 # a check box, each way
SCROLL_ROOM = 4          # what a list's scroll bar takes from its right
GRAB_KEPT = 24           # pixels of a box's heading that stay on the screen, however it is dragged
CLOSE: Hint = ("Esc", "close")
OK_LINE: List[Hint] = [("Enter", "ok"), ("Esc", "cancel"), HELP]     # the last line of a box's keys
SCROLL: Hint = ("↑↓", "scroll")


def font():
    return fonts.font("nano")


def text_w(s: str, f=None) -> int:
    return (f or font()).line_width(s)


def label(c: Surface, x: int, y: int, text: str, color=None, hot=None, f=None) -> int:
    return W.label(c, x, y, text, color, hot, f or font())


def hints_w(pairs: Sequence[Hint], gap: int = GAP) -> int:
    return W.hints_w(pairs, gap, font())


def fit_hints(needed: Sequence[Hint], extra: Sequence[Hint], width: int, gap: int = GAP) -> List[Hint]:
    return W.fit_hints(needed, extra, width, gap, font())


def hints(c: Surface, x: int, y: int, pairs: Sequence[Hint], gap: int = GAP, color=None) -> int:
    return W.hints(c, x, y, pairs, gap, color, font())


def fit_moved(x: int, y: int, w: int, h: int, head_h: int = HEAD_H) -> Tuple[int, int]:
    """Where a box that can be dragged may be: partly off the screen, as long
    as enough of its heading stays on it to take hold of it again (all of
    the heading's height, and GRAB_KEPT pixels of its width). It opens
    wholly on the screen (`fit`, placing.box_spot); only dragging takes it
    further."""
    x = clamp(x, GRAB_KEPT - w, SCREEN_W - GRAB_KEPT)
    y = clamp(H - head_h - 2, 0, y)
    return x, y


def head_box(box: Box, head_h: int = HEAD_H) -> Box:
    """Where a box's heading is: the band its title is in, which drags it."""
    x, y, w, _h = box
    return (x + 1, y + 1, w - 2, head_h)


def grip(c: Surface, x: int, y: int, w: int) -> None:
    """The grip of 3 by 3 dots at the right end of the heading of a box whose
    top-left corner is (x, y) and width w."""
    gx = x + w - 2 * PAD
    for i in range(3):
        for j in range(3):
            c.put(gx + 2 * i, y + 2 + 2 * j, T.DIM)


def box_panel(c: Surface, x: int, y: int, w: int, h: int, title: str = "", right: str = "",
              head: Sequence[Hint] = (), mark: str = "", mark_color=None, frame=None,
              has_grip: bool = True, asleep: bool = False, *, frosted: bool) -> None:
    """Every box, drawn one way: the flat panel (its outer keyline in
    `frame`, if given: yellow for help, red for an error), and its heading.
    The heading is a band HEAD_H high with a row above its capitals and a
    row below: `mark` (`?`, `!`) and the title at the left, in the
    strongest ink; at the right, dim `right` text or `head` hints, ending
    clear of the grip of 3 by 3 dots; and under the band, always, a rule
    (KEYLINE). What is under the heading starts at BODY. `asleep`: the keys
    are not the box's (a chooser kept open while the slide has them): its
    heading has no band, and its title is dim. A `frosted` box's background
    is blurred over what is beneath it (ui/frost.py)."""
    panel(c, x, y, w, h, frosted=frosted)
    if frame is not None:
        c.frame(x - 1, y - 1, w + 2, h + 2, frame)
    if not asleep:
        c.fill_rect(*head_box((x, y, w, h)), T.TITLE_BG)
    f = font()
    tx = x + PAD
    if mark:
        c.text(tx, y + TITLE_Y, mark, f, mark_color or T.HOT)
        tx += text_w(mark) + 4
    label(c, tx, y + TITLE_Y, title, T.DIM if asleep else T.FRONT)
    end = x + w - (HEAD_RIGHT if has_grip else 4)
    if right:                                # a long path keeps its end, clear of the title
        right = shortened(right, end - (tx + text_w(parse_hot(title)[0]) + GAP), "start")
        c.text(end - text_w(right), y + TITLE_Y, right, f, T.DIM)
    if head:
        hints(c, end - hints_w(head), y + TITLE_Y, head)
    if has_grip:
        grip(c, x, y, w)
    c.hline(x + 1, y + KEYLINE, w - 2, T.EDGE)


def foot_h(lines: Sequence) -> int:
    """How tall a box's foot is, for these lines of keys: the rule, a row of
    space, the lines, a row of space under the last line's capitals."""
    return 2 + ROW_H * len(lines)


def box_foot(c: Surface, x: int, y: int, w: int, h: int, lines: Sequence[Sequence[Hint]]) -> int:
    """Every box's keys, drawn one way, at the foot of the box at (x, y, w,
    h): a rule across it, then each line of hints (an empty line leaves its
    row to the box, for words of its own). Returns the rule's row."""
    top = y + h - foot_h(lines)
    c.hline(x + 1, top, w - 2, T.EDGE)
    for n, pairs in enumerate(lines):
        if pairs:
            hints(c, x + PAD, top + 2 + ROW_H * n, pairs)
    return top


def shortened(text: str, width: int, cut: str = "end", f=None) -> str:
    """`text` if it fits in `width` pixels; else as much of it as fits, with
    `...` where the rest was: at its `end` (a title: its start says which),
    in its `middle` (a file name: its start and its ending both say which)
    or at its `start` (a path: where it ends is where one is). Nothing in a
    box is drawn over its neighbor or out of the box."""
    f = f or font()
    if f.line_width(text) <= width:
        return text
    dots = "..."
    for keep in range(len(text) - 1, 0, -1):
        if cut == "start":
            got = dots + text[-keep:]
        elif cut == "middle":
            tail = min(keep * 2 // 3, 9)             # the ending, and the version before it
            got = text[:keep - tail] + dots + text[len(text) - tail:]
        else:
            got = text[:keep] + dots
        if f.line_width(got) <= width:
            return got
    return dots if f.line_width(dots) <= width else ""


def text_field(c: Surface, x: int, y: int, w: int, value: str, suffix: str = "",
               active: bool = True, caret: bool = True, at: Optional[int] = None) -> None:
    """`widgets.text_field`, FIELD_H high: blue with a block cursor while it
    has the keys; without them, the color behind everything in a dim frame.
    Text too long for it shows the part the cursor is in, so that what is
    typed is seen and nothing is drawn beyond the field."""
    f = font()
    c.fill_rect(x, y, w, FIELD_H, T.SEL if active else T.BACK)
    c.frame(x, y, w, FIELD_H, T.EDGE if active else T.SCROLL_TRACK)
    room = max(1, (w - 4) // CHAR_W)                 # characters the field holds, the cursor's cell among them
    where = len(value) if at is None else min(at, len(value))
    whole = value + suffix
    first = 0
    if len(whole) + (1 if at is None or at >= len(value) else 0) > room:
        first = clamp(len(whole) + 1 - room, 0, where - room + 1 + min(len(suffix), room // 2))
        first = clamp(first, 0, where)
    shown_value = value[first:first + room]
    shown_suffix = suffix[max(0, first - len(value)):][:max(0, room - len(shown_value))] if first <= len(value) else ""
    c.text(x + 2, y + 2, shown_value, f, T.SEL_TEXT if active else T.TEXT)
    cx = x + 2 + text_w(shown_value)
    if shown_suffix:
        c.text(cx, y + 2, shown_suffix, f, T.SEL_DIM if active else T.DIM)
    if not (active and caret):
        return
    if at is not None and at < len(value):
        cx = x + 2 + text_w(value[first:at])
        under = value[at]
    else:
        under = shown_suffix[:1]
    c.fill_rect(cx, y + 2, CHAR_W - 1, 5, T.SEL_TEXT)
    if under:
        c.text(cx, y + 2, under, f, T.SEL)


def cursor(c: Surface, x: int, y: int) -> None:
    """A block cursor, for text drawn at (x, y)."""
    c.fill_rect(x, y, CHAR_W - 1, 5, T.SEL_TEXT)


# ---------------------------------------------------------------------------
# Lists that scroll, and double-clicks
# ---------------------------------------------------------------------------
WHEEL_ROWS = 3           # rows one notch of the wheel scrolls


class ScrollBar:
    """Every list in a box that has more rows than it shows keeps one: which
    row it shows first. The wheel scrolls it (anywhere over the box, which
    takes every event), its bar's thumb is dragged, and a press on the bar
    takes the thumb there. The keys that move a list's chosen row bring it
    back into view (`center`, `show`); a click does not, so a row stays
    under the pointer for a second click. A key that acts on the chosen row
    while it is scrolled out of sight only brings it back (`reveals`)."""

    def __init__(self):
        self.first = 0
        self.shown = 1
        self.total = 0
        self.track: Optional[Box] = None      # where the bar can be pressed, once drawn
        self.dragging = False
        self.follow: Optional[int] = None    # a row to bring into view at the next draw (`center`)

    @property
    def last(self) -> int:
        """The furthest it scrolls: 0 when it all fits."""
        return max(0, self.total - self.shown)

    def fit(self, shown: int, total: int) -> int:
        """It shows `shown` rows of `total` (as it is drawn); the first row shown."""
        self.shown, self.total = max(1, shown), total
        if self.follow is not None:
            self.first = self.follow - self.shown // 2
            self.follow = None
        self.first = clamp(self.first, 0, self.last)
        return self.first

    def center(self, row: int) -> None:
        """Row `row` is shown in the middle when the list is next drawn."""
        self.follow = row

    def show(self, row: int) -> None:
        """Scroll as little as brings `row` into view."""
        if row < self.first:
            self.first = row
        elif row >= self.first + self.shown:
            self.first = row - self.shown + 1
        self.first = clamp(self.first, 0, self.last)

    def scroll(self, rows: int) -> None:
        self.first = clamp(self.first + rows, 0, self.last)

    def reveals(self, row: int) -> bool:
        """A key is about to act on the chosen row, `row`. If the wheel or
        the bar has scrolled that row out of sight, it is brought back into
        view and that is all the key does (True): nothing is done to a row
        that cannot be seen. Pressed again, the key acts."""
        if self.follow is not None or self.first <= row < self.first + self.shown:
            return False
        self.center(row)
        return True

    def draw(self, c: Surface, x: int, y: int, h: int) -> None:
        """Its bar, 3 px wide at (x, y), `h` high; only when not everything shows."""
        scrollbar(c, x, y, h, self.first, self.shown, self.total)
        self.track = (x - 4, y, 9, h) if self.total > self.shown else None

    def mouse(self, ev) -> bool:
        """The wheel, and the bar pressed and dragged: True if `ev` was one of those."""
        if isinstance(ev, Wheel):
            self.scroll(ev.dy * WHEEL_ROWS)
            return True
        if isinstance(ev, MouseDown) and ev.button == LEFT and self.track and inside(self.track, ev.x, ev.y):
            self.dragging = True
            self.drag_to(ev.y)
            return True
        if self.dragging and isinstance(ev, MouseMove):
            self.drag_to(ev.y)
            return True
        if self.dragging and isinstance(ev, MouseUp):
            self.dragging = False
            return True
        return False

    def drag_to(self, y: int) -> None:
        """The thumb's middle goes to canvas row y."""
        _x, top, _w, h = self.track
        self.first = scrolled_to(y, top, h, self.shown, self.total)


# ---------------------------------------------------------------------------
# Help boxes and questions
# ---------------------------------------------------------------------------
HELP_W = 160             # a help box's width


def help_box_size(title: str, text: str, keys: Sequence[Hint], w: int,
                  scrolls: bool = False, close: Hint = CLOSE,
                  movable: bool = False) -> Tuple[int, list, list, int, list]:
    """How a help box is laid out: its height, the hints in its heading, its
    text as lines, how many of them show at once, and its keys as rows.

    Text too long for the screen scrolls: the box is then as tall as the
    screen, its lines stop short of a scroll bar, and ↑↓:scroll joins
    Esc:close (or `close`, the key that closes it). Hints that do not fit in
    the heading go after the keys. A `movable` box's heading hints stop
    short of its grip."""
    lines = wrap(text, (w - (14 if scrolls else 8)) // CHAR_W)
    own = [SCROLL, close] if scrolls else [close]
    head: List[Hint] = []
    for some in (own, [close]):
        if 12 + text_w(title) + GAP + hints_w(some) <= w - (HEAD_RIGHT if movable else 4):
            head = some
            break
    rows: List[List[Hint]] = [[]]
    for pair in list(keys) + [hint for hint in own if hint not in head]:
        if rows[-1] and hints_w(rows[-1] + [pair]) > w - 2 * PAD:
            rows.append([])
        rows[-1].append(pair)
    rows = [r for r in rows if r]
    fixed = BODY + (foot_h(rows) if rows else 0)
    shown = max(1, (H - 2 - fixed) // ROW_H)
    if shown < len(lines) and not scrolls:
        return help_box_size(title, text, keys, w, scrolls=True, close=close, movable=movable)
    shown = min(shown, len(lines))
    return fixed + shown * ROW_H, head, lines, shown, rows


def help_scroll_track(box: Box, shown: int) -> Box:
    """Where the scroll bar of a help box drawn at `box` can be pressed: the
    bar itself and a few pixels to its left, down the lines of text."""
    x, y, w, _h = box
    return (x + w - 10, y + BODY - 1, 9, shown * ROW_H)


def help_box(c: Surface, x: int, y: int, title: str, text: str,
             keys: Sequence[Hint] = (), w: int = HELP_W, first: int = 0, close: Hint = CLOSE,
             movable: bool = False, moved: bool = False, *, frosted: bool) -> Box:
    """What ? shows: the name of the thing, what it is, and its keys.
    `first` is the first line of text shown, when there is more than fits.
    A `movable` box (the editor's, which its heading drags) has a box's
    grip at the right end of its heading; once `moved`, it may be partly
    off the screen (`fit_moved`)."""
    h, head, lines, shown, rows = help_box_size(title, text, keys, w, close=close, movable=movable)
    first = clamp(first, 0, len(lines) - shown)
    x, y = fit_moved(x, y, w, h, HEAD_H) if moved else fit(x, y, w, h)
    f = font()
    box_panel(c, x, y, w, h, title, head=head, mark="?", frame=T.HOT, has_grip=movable, frosted=frosted)
    cy = y + BODY
    scrollbar(c, x + w - 6, cy - 1, shown * ROW_H, first, shown, len(lines))
    for line in lines[first:first + shown]:
        c.text(x + PAD, cy, line, f, T.TEXT)
        cy += ROW_H
    if rows:
        box_foot(c, x, y, w, h, rows)
    return (x, y, w, h)
