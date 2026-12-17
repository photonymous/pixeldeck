"""Drawing the interface's parts in pixels: labels with a hot letter, panels,
hint lines, scroll bars, tags, swatches, the status readout and the menu
bar, in the interface font. What is drawn in boxes (choosers, dialogs,
questions, help) is in `boxtext`, in Nano, built on these.

The golden tests hold every function here to the approved screens pixel
for pixel. Nothing here knows about decks.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from ..pixels.geom import Box, clamp
from ..pixels.surface import H, W, Surface
from . import theme as T
from .frost import fill

Hint = Tuple[str, str]        # (key, what it does)
HELP: Hint = ("?", "help")


class Grayed(tuple):
    """A hint for a key that does this only elsewhere in the box, drawn
    grayed out, as a menu draws a command that cannot be used. It is still a
    (key, what it does) pair, so it is measured like any other hint."""


def parse_hot(label: str) -> Tuple[str, int]:
    """'Save &as...' -> ('Save as...', 5). Index is -1 when there is no '&'."""
    i = label.find("&")
    return (label, -1) if i < 0 else (label[:i] + label[i + 1:], i)


def hot_letter(label: str) -> str:
    plain, i = parse_hot(label)
    return plain[i].upper() if i >= 0 else ""


def index_by_hot_letter(labels, char: str):
    """The first of `labels` whose hot letter is `char` (either case), or
    None. A label without a hot letter matches nothing."""
    char = char.upper()
    return next((n for n, label in enumerate(labels) if char and hot_letter(label) == char), None)


ELLIPSIS = "\u2026"


def spelled(s: str, font) -> str:
    """`s` as the interface writes it in `font`: three periods become the
    font's own ellipsis, one glyph, where it has one. Calculator 5x7 has
    (the menus' `Colors...`); Nano 3x5 has none, since three dots do not
    fit in its 4-pixel cell, so the boxes keep three periods."""
    return s.replace("...", ELLIPSIS) if "..." in s and ELLIPSIS in font.glyphs else s


def text_w(s: str, font=None) -> int:
    font = font or T.uifont()
    return font.line_width(spelled(s, font))


def label(c: Surface, x: int, y: int, text: str, color=None, hot=None, font=None) -> int:
    """Draw a '&'-marked label, in text color with the hot letter's unless
    told otherwise; returns its pixel width."""
    font = font or T.uifont()
    color = T.TEXT if color is None else color
    hot = T.HOT if hot is None else hot
    plain, i = parse_hot(text)
    before = spelled(plain[:max(i, 0)], font)        # the hot letter's place, counted as it is drawn
    plain = spelled(plain, font)
    c.text(x, y, plain, font, color)
    if i >= 0:
        c.text(x + font.line_width(before), y, plain[len(before)], font, hot)
    return font.line_width(plain)


def panel(c: Surface, x: int, y: int, w: int, h: int, *, frosted: bool) -> None:
    """A flat panel: a keyline of the color behind everything outside, then
    a 1 px border. A `frosted` panel's background is blurred over what is
    beneath it (ui/frost.py)."""
    c.frame(x - 1, y - 1, w + 2, h + 2, T.BACK)
    fill(c, x, y, w, h, T.BG, frosted)
    c.frame(x, y, w, h, T.EDGE)


HEAD_RIGHT = 12      # text at the right of a right-click menu's heading ends this far from its
                     # right edge, clear of the grip


def grip(c: Surface, x: int, y: int, w: int) -> None:
    """The grip of 3 by 4 dots at the right end of the heading of a
    right-click menu whose top-left corner is (x, y) and width w."""
    gx = x + w - 9
    for i in range(3):
        for j in range(4):
            c.put(gx + 2 * i, y + 3 + 2 * j, T.DIM)


def fit(x: int, y: int, w: int, h: int, top: int = 0) -> Tuple[int, int]:
    """Nudge a pop-up so it stays fully on the 320x180 screen."""
    x = clamp(x, 1, W - w - 1)
    y = clamp(y, top + 1, H - h - 1)
    return x, y


# ---------------------------------------------------------------------------
# Hints: always key:action, with the key in yellow
# ---------------------------------------------------------------------------
def shown_action(action: str) -> str:
    """What a hint says after its key, as drawn: its first letter a capital
    (`Esc:Cancel`), since lowercase letters are the harder to read in the
    small fonts; `ok` is `OK`. The hints themselves are written in lowercase."""
    if action == "ok":
        return "OK"
    return action[:1].upper() + action[1:]


ARROWS = "←→↑↓"


def key_gaps(key: str, font) -> List[int]:
    """The extra pixel after each character of a key: 1 between two arrows
    that would touch (in Nano, `←` and `→` each fill their cell, so `←→`
    would read as one line), else 0."""
    gaps = []
    for a, b in zip(key, key[1:] + " "):
        touch = False
        if a in ARROWS and b in ARROWS:
            adv_a, px_a = font.glyph(a)
            _adv_b, px_b = font.glyph(b)
            touch = any(x == adv_a - 1 for x, _y in px_a) and any(x == 0 for x, _y in px_b)
        gaps.append(1 if touch else 0)
    return gaps


def key_w(key: str, font=None) -> int:
    font = font or T.uifont()
    return text_w(key, font) + sum(key_gaps(key, font))


def draw_key(c: Surface, x: int, y: int, key: str, font, color) -> int:
    """A hint's key, arrows kept apart (`key_gaps`); its width."""
    gaps = key_gaps(key, font)
    if not any(gaps):
        c.text(x, y, key, font, color)
        return text_w(key, font)
    x0 = x
    for ch, gap in zip(key, gaps):
        c.text(x, y, ch, font, color)
        x += text_w(ch, font) + gap
    return x - x0


def hints_w(pairs: Sequence[Hint], gap: int = 8, font=None) -> int:
    return sum(key_w(k, font) + text_w(":" + shown_action(a), font) for k, a in pairs) + gap * (len(pairs) - 1)


def fit_hints(needed: Sequence[Hint], extra: Sequence[Hint], width: int, gap: int = 8,
              font=None) -> List[Hint]:
    """A hint line that fits in `width`: the `needed` hints, then the
    `extra` ones in order of importance, up to the first that would not fit
    (a less important one never takes the place of a more important one)."""
    out = list(needed)
    for pair in extra:
        if hints_w(out + [pair], gap, font) > width:
            break
        out.append(pair)
    return out


def hints(c: Surface, x: int, y: int, pairs: Sequence[Hint], gap: int = 8, color=None, font=None) -> int:
    font = font or T.uifont()
    color = T.DIM if color is None else color
    x0 = x
    for pair in pairs:
        key, action = pair
        grayed = isinstance(pair, Grayed)
        x += draw_key(c, x, y, key, font, T.GRAYED if grayed else T.HOT)
        said = ":" + shown_action(action)
        c.text(x, y, said, font, T.GRAYED if grayed else color)
        x += text_w(said, font) + gap
    return x - gap - x0


def hint_line_box(pairs: Sequence[Hint], gap: int = 8, corner: str = "sw", top: int = 0, lead: str = "") -> Box:
    """Where `hint_line` draws, for these hints: in the bottom-left corner
    ("sw") or the top-left ("nw", `top` pixels down)."""
    lead_w = text_w(lead, T.uifont()) + gap if lead else 0
    return (0, top if corner == "nw" else H - T.BAR_H, lead_w + hints_w(pairs, gap) + 7, T.BAR_H)


def hint_line(c: Surface, pairs: Sequence[Hint], gap: int = 8, corner: str = "sw", top: int = 0, *,
              frosted: bool, lead: str = "") -> Box:
    """A one-line prompt for multi-step tools: at home in the bottom-left
    corner, or in the top-left when that would be in the way. A `lead`
    word comes before the hints, such as PRESENTING."""
    x, y, w, h = hint_line_box(pairs, gap, corner, top, lead)
    c.frame(-1, y - 1, w + 2, h + 2, T.BACK)
    fill(c, 0, y, w, h, T.BG, frosted)
    c.hline(0, y + h - 1 if corner == "nw" else y, w, T.EDGE)
    c.vline(w - 1, y, h, T.EDGE)
    ty = y + (1 if corner == "nw" else 2)
    lead_w = 0
    if lead:
        c.text(3, ty, lead, T.uifont(), T.HOT)
        lead_w = text_w(lead, T.uifont()) + gap
    hints(c, 3 + lead_w, ty, pairs, gap)
    return (0, y, w, h)


def corner_box(w: int, h: int, corner: str = "se", top: int = 0, lift: int = 0) -> Box:
    """A box of this size in a corner of the canvas: "se" bottom-right, "sw"
    bottom-left, "ne" top-right (`top` pixels down, below the menu bar when
    it shows). `lift` moves it that far away from its own edge of the
    canvas, to sit beyond another box in the same corner."""
    x = 0 if corner == "sw" else W - w
    y = top + lift if corner == "ne" else H - h - lift
    return (x, y, w, h)


def corner_panel(c: Surface, box: Box, corner: str, *, frosted: bool) -> None:
    """The flat panel of a box in a corner: a light edge on the two sides
    that face the canvas, a keyline beyond it."""
    x, y, w, h = box
    c.frame(x - 1, y - 1, w + 2, h + 2, T.BACK)
    fill(c, x, y, w, h, T.BG, frosted)
    c.hline(x, y + h - 1 if corner == "ne" else y, w, T.EDGE)
    c.vline(x + w - 1 if corner == "sw" else x, y, h, T.EDGE)


def corner_note_box(title: str, pairs: Sequence[Hint], corner: str = "se", top: int = 0,
                    lift: int = 0) -> Box:
    """Where `corner_note` draws, for this title and these keys."""
    return corner_box(max(text_w(title), hints_w(pairs, 6)) + 7, 2 * T.ROW_H + 2, corner, top, lift)


def corner_note(c: Surface, title: str, pairs: Sequence[Hint], corner: str = "se", top: int = 0,
                lift: int = 0, *, frosted: bool) -> Box:
    """A small box saying what mode the editor is in and its keys. It sits
    with the status readout, `lift` pixels beyond it, in whichever corner
    the readout is."""
    box = x, y, w, h = corner_note_box(title, pairs, corner, top, lift)
    corner_panel(c, box, corner, frosted=frosted)
    tx = x + (3 if corner == "sw" else 4)
    ty = y + (1 if corner == "ne" else 2)
    c.text(tx, ty, title, T.uifont(), T.TEXT)
    hints(c, tx, ty + T.ROW_H, pairs, 6)
    return box


def scrollbar(c: Surface, x: int, y: int, h: int, first: int, shown: int, total: int) -> None:
    """A 3 px scroll bar. Only drawn when there is more than fits."""
    if total <= shown:
        return
    c.fill_rect(x, y, 3, h, T.SCROLL_TRACK)
    thumb = max(6, h * shown // total)
    c.fill_rect(x, y + (h - thumb) * first // (total - shown), 3, thumb, T.TEXT)


def scrolled_to(y: int, top: int, h: int, shown: int, total: int) -> int:
    """The first row shown when the middle of a scroll bar's thumb is dragged
    to canvas row `y`: what `scrollbar` draws, rotated round."""
    if total <= shown:
        return 0
    thumb = max(6, h * shown // total)
    travel = max(1, h - thumb)
    at = clamp(y - top - thumb // 2, 0, travel)
    return (at * (total - shown) + travel // 2) // travel


def tooltip(c: Surface, x: int, y: int, text: str, *, frosted: bool) -> Box:
    """The tag that follows the mouse while dragging (e.g. '44x96')."""
    w = text_w(text) + 4
    x, y = fit(x, y, w, 9)
    c.frame(x - 1, y - 1, w + 2, 11, T.BACK)
    fill(c, x, y, w, 9, T.BG, frosted)
    c.text(x + 2, y + 1, text, T.uifont(), T.HOT)
    return (x, y, w, 9)


def checker(c: Surface, x: int, y: int, w: int, h: int, cell: int = 2) -> None:
    light, dark = (150, 150, 160), (90, 90, 100)
    for j in range(h):
        for i in range(w):
            c.put(x + i, y + j, light if ((i // cell) + (j // cell)) & 1 else dark)


def swatch(c: Surface, x: int, y: int, color, size: int = 8, selected: bool = False,
           ring=None) -> None:
    """A color in a one-pixel ring: the color behind everything, or where
    `selected` `ring` (default: the strongest ink)."""
    if color is None:
        color = (0, 0, 0, 0)
    if len(color) == 4 and color[3] < 255:
        checker(c, x, y, size, size)
    c.fill_rect(x, y, size, size, color)
    c.frame(x - 1, y - 1, size + 2, size + 2, (ring or T.FRONT) if selected else T.BACK)


STATUS_WALL = 8     # between two parts of the readout: 3 blank pixels, a 1-pixel wall, 4 blank


def status_w(parts: Sequence[str]) -> int:
    """How wide the readout is for these parts, walls between them."""
    return sum(text_w(p) for p in parts) + STATUS_WALL * (len(parts) - 1) + 7


def status_box(parts: Sequence[str], corner: str = "se", top: int = 0) -> Box:
    """Where the status readout is, for these parts, in this corner."""
    return corner_box(status_w(parts), T.BAR_H, corner, top)


def status(c: Surface, parts: Sequence[str], corner: str = "se", top: int = 0, *, frosted: bool) -> Box:
    """The small readout that says what tool or object is current, and on
    which slide: its parts (`SELECT`, `5/8`) side by side, a wall between
    each two so that they read apart. Its home is the bottom-right corner
    ("se"); the editor moves it to another corner when the pointer comes
    near."""
    box = x, y, _w, h = status_box(parts, corner, top)
    corner_panel(c, box, corner, frosted=frosted)
    tx, ty = x + (3 if corner == "sw" else 4), y + (1 if corner == "ne" else 2)
    for n, part in enumerate(parts):
        if n:
            c.vline(tx + 3, y, h, T.EDGE)
            tx += STATUS_WALL
        c.text(tx, ty, part, T.uifont(), T.TEXT)
        tx += text_w(part)
    return box


def wrap(text: str, chars: int) -> List[str]:
    """`text` as lines of at most `chars` characters, broken between words.
    Each line of `text` is a paragraph, with an empty line between it and
    the next. A word longer than a line (a file name without spaces) is
    broken where the line ends, so nothing runs out of a box.
    A line that starts with "- " is an item of a list: it follows the line
    before it with no empty line between, without its "- ", and the lines
    it wraps onto are indented, so each item reads as one."""
    out: List[str] = []
    chars = max(1, chars)
    for paragraph in text.split("\n"):
        if not paragraph.strip():
            continue
        item = paragraph.startswith("- ")
        if out and not item:
            out.append("")
        if item:
            lines = _wrap_one(paragraph[2:], max(1, chars - 2))
            out += lines[:1] + ["  " + line for line in lines[1:]]
        else:
            out += _wrap_one(paragraph, chars)
    return out


def _wrap_one(paragraph: str, chars: int) -> List[str]:
    """One paragraph as lines of at most `chars` characters (`wrap`)."""
    out: List[str] = []
    line = ""
    for word in paragraph.split():
        while len(word) > chars:              # too long for any line: filled up, and on
            room = chars - len(line) - 1 if line else chars
            if room < 4:
                out.append(line)
                line, room = "", chars
            out.append(f"{line} {word[:room]}".strip())
            line, word = "", word[room:]
        if line and len(line) + 1 + len(word) > chars:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        out.append(line)
    return out


def menu_bar_layout(items: Sequence[str], after: Optional[Dict[str, str]] = None,
                    right: Optional[Tuple[str, str]] = None) -> dict:
    """Where each menu is on the menu bar: {menu name: (x, w)}. `after`:
    {menu name: a '&'-marked label drawn after its name, as part of it}
    (Help's `:?`). `right`: (name, label) of an item at the right end of
    the bar (the unsaved mark)."""
    xs = {}
    x = 2
    for item in items:
        plain, _ = parse_hot(item)
        w = text_w(plain) + text_w(parse_hot((after or {}).get(plain, ""))[0]) + 8
        xs[plain] = (x, w)
        x += w
    if right is not None:
        w = text_w(parse_hot(right[1])[0]) + 8
        xs[right[0]] = (W - w, w)
    return xs


def menu_bar(c: Surface, items: Sequence[str], active: Optional[str] = None,
             after: Optional[Dict[str, str]] = None, right: Optional[Tuple[str, str]] = None, *,
             frosted: bool, gray_letters: bool = False) -> None:
    """The top menu bar, laid out by `menu_bar_layout`. The deck's filename
    is the File menu's heading (editor/menus.py). With `gray_letters`, the
    hot letters are gray instead of in the key color, because a press of
    them goes to the open menu (`Editor.draw_bar`)."""
    xs = menu_bar_layout(items, after, right)
    fill(c, 0, 0, c.w, T.BAR_H, T.BG, frosted)
    c.hline(0, T.BAR_H, c.w, T.EDGE)
    c.hline(0, T.UNDER_BAR, c.w, T.BACK)
    labels = [(parse_hot(item)[0], item) for item in items] + ([right] if right is not None else [])
    for name, item in labels:
        x, w = xs[name]
        color = T.SEL_TEXT if name == active else T.TEXT
        hot = (T.SEL_GRAYED if name == active else T.DIM) if gray_letters else T.HOT
        if name == active:
            c.fill_rect(x, 0, w, T.BAR_H, T.SEL)
        tx = x + 4 + label(c, x + 4, 1, item, color, hot)
        if after and name in after:
            label(c, tx, 1, after[name], color, hot)
