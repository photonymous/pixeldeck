#!/usr/bin/env python3
"""Build the tutorial deck: what Pixel Deck is for, and how to use it.

    python3 devtools/tutorial.py                 # writes docs/tutorial.pdeck
    python3 devtools/tutorial.py --check         # exit 1 if the file is not what this builds
    python3 devtools/tutorial.py --pictures DIR  # every slide as a PNG in DIR, and a contact sheet
    python3 devtools/tutorial.py --only 5,6      # with --pictures: those slides alone

    python3 -m pixeldeck docs/tutorial.pdeck

The deck opens with the idea behind the program (one constraint, 320x180,
that the interface obeys as the slides do), then shows every part of it,
and ends on a recap. It shows and does not tell: a slide is a picture of
the program doing the thing, under a headline of a few words, with the key
that does it. It is meant to be exported as a web page (File > Export >
Deck as HTML...) and read there.

Where a slide shows the program, it shows the program: this tool drives
the real thing headless (devtools/driver.py), takes the 320x180 frame it
draws, and puts all of it, or a piece cut out of it, on the slide as an
ordinary bitmap, at one pixel for one pixel. Nothing is drawn here to look
like the interface, so a change to the interface shows up in the deck the
next time this is run. The headline on a capture is gold and its notes
are cream; nothing in the program is either.

Everything else is what an author would put on a slide: texts, shapes,
bitmaps, and GIFs of the kind one draws in the program (a character, a
coin, a flame).
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from dataclasses import replace
from typing import Callable, List, Optional, Sequence, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pixeldeck.doc import pdeck  # noqa: E402
from pixeldeck.doc.assets import Asset  # noqa: E402
from pixeldeck.doc.background import ColorBg, GradientBg  # noqa: E402
from pixeldeck.doc.deck import Deck, Slide  # noqa: E402
from pixeldeck.doc.objects import Bitmap, Ellipse, Gif, Line, Polygon, Rect, Text  # noqa: E402
from pixeldeck.doc.render import render_slide  # noqa: E402
from pixeldeck.doc.style import Style  # noqa: E402
from pixeldeck.pixels import font as fonts  # noqa: E402
from pixeldeck.pixels import gif as gif_file  # noqa: E402
from pixeldeck.pixels import png, shapes  # noqa: E402
from pixeldeck.pixels.surface import Image, Surface  # noqa: E402
from devtools.runs import runs  # noqa: E402
from devtools.driver import Driver  # noqa: E402

OUT = os.path.join(ROOT, "docs", "tutorial.pdeck")
W, H = 320, 180

# -- the palette: the sample deck's, and the logo's ----------------------------------------------
INK = (20, 16, 36)
NAVY = (38, 43, 80)
PLUM = (92, 50, 110)
ROSE = (214, 72, 104)
CORAL = (255, 124, 92)
PEACH = (255, 200, 120)
GOLD = (255, 214, 64)
CREAM = (255, 241, 214)
SKY = (80, 170, 230)
ICE = (170, 225, 255)
GRAY = (122, 128, 150)
TEAL = (38, 128, 132)
DTEAL = (22, 58, 70)
VIOLET = (120, 105, 196)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
WINE = (150, 30, 70)       # a key named in a note, on cream

TITLE_FONT = "arcade"
BODY = "lcd"               # 6 px a character, 53 across the slide
SMALL = "nano"             # 4 px a character; capitals read best
LEAD = 10                  # from one line of body text to the next


# ---------------------------------------------------------------------------
# A small canvas to draw the pixel art on
# ---------------------------------------------------------------------------
class Canvas:
    def __init__(self, w: int, h: int, fill=None):
        self.w, self.h = w, h
        self.px = [[fill] * w for _ in range(h)]

    def set(self, x, y, c):
        x, y = int(x), int(y)
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y][x] = c

    def get(self, x, y):
        return self.px[y][x] if 0 <= x < self.w and 0 <= y < self.h else None

    def rect(self, x, y, w, h, c):
        for j in range(int(y), int(y + h)):
            for i in range(int(x), int(x + w)):
                self.set(i, j, c)

    def frame(self, x, y, w, h, c):
        for i in range(w):
            self.set(x + i, y, c)
            self.set(x + i, y + h - 1, c)
        for j in range(h):
            self.set(x, y + j, c)
            self.set(x + w - 1, y + j, c)

    def oval(self, cx, cy, rx, ry, c):
        """A filled ellipse about (cx, cy), which may be half pixels."""
        for j in range(int(cy - ry - 1), int(cy + ry + 2)):
            for i in range(int(cx - rx - 1), int(cx + rx + 2)):
                dx, dy = (i + .5 - cx) / max(rx, .01), (j + .5 - cy) / max(ry, .01)
                if dx * dx + dy * dy <= 1.0:
                    self.set(i, j, c)

    def line(self, x0, y0, x1, y1, c):
        for x, y in shapes.polyline_points([(int(x0), int(y0)), (int(x1), int(y1))]):
            self.set(x, y, c)

    def outline(self, c):
        """Every clear pixel that touches a drawn one becomes c."""
        edge = [(x, y) for y in range(self.h) for x in range(self.w) if self.px[y][x] is None
                and any(self.get(x + i, y + j) not in (None, c) for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
        for x, y in edge:
            self.px[y][x] = c
        return self

    def art(self, rows: Sequence[str], colors: dict, x=0, y=0):
        """Pixels from rows of letters; `.` and space are clear."""
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch in colors:
                    self.set(x + i, y + j, colors[ch])
        return self

    def image(self) -> Image:
        data = bytearray()
        for row in self.px:
            for c in row:
                data += bytes(4) if c is None else bytes(tuple(c)[:3]) + bytes((c[3] if len(c) > 3 else 255,))
        return Image(self.w, self.h, bytes(data))


def gif_asset(frames: Sequence[Canvas], times: Sequence[int], name: str) -> Asset:
    """A GIF file of these frames, as one would be imported."""
    return Asset(gif_file.write([f.image() for f in frames], list(times)), name)


# ---------------------------------------------------------------------------
# The pixel art: what an author would draw
# ---------------------------------------------------------------------------
def slime_frames(body=CORAL, foot=ROSE) -> List[Canvas]:
    """A slime that squashes and stretches, 16x16, four frames."""
    out = []
    for rx, ry in ((6, 5), (7, 4), (6.5, 4.5), (5, 6.5)):
        c = Canvas(16, 16)
        c.oval(8, 15, rx, 2 * ry, body)
        c.rect(0, 15, 16, 1, None)
        for x in range(16):
            if c.get(x, 14) is not None:
                c.set(x, 14, foot)
        top = 15 - int(2 * ry)
        c.set(6, top + 2, PEACH)
        c.set(5, top + 3, PEACH)
        ey = int(15 - ry * 1.1)
        for ex in (5, 9):
            c.rect(ex, ey, 2, 2, CREAM)
            c.set(ex + 1, ey + 1, INK)
        out.append(c.outline(INK))
    return out


def slime(body=CORAL, foot=ROSE) -> Asset:
    return gif_asset(slime_frames(body, foot), [180, 120, 120, 180], "slime.gif")


def coin() -> Asset:
    frames = []
    for rx in (5, 4, 2, 0.6, 2, 4):
        c = Canvas(12, 12)
        c.oval(6, 6, rx, 5, GOLD)
        if rx >= 2:
            c.oval(6, 6, rx - 1.6, 3.2, PEACH)
            c.rect(5 if rx > 2 else 6, 4, 1, 4, GOLD)
        frames.append(c.outline(INK))
    return gif_asset(frames, [110] * 6, "coin.gif")


def flame() -> Asset:
    frames = []
    for f in range(4):
        c = Canvas(14, 18)
        for layer, col, r in ((0, ROSE, 5.2), (1, CORAL, 4.0), (2, GOLD, 2.6), (3, CREAM, 1.2)):
            for y in range(4, 16):
                t = (15 - y) / 11.0
                sway = math.sin(y * 0.9 + f * 1.6 + layer) * 1.3 * t
                half = r * (1 - t) ** 0.7 + 0.2
                for x in range(14):
                    if abs(x + .5 - 7 - sway) <= half and t <= 1 - layer * 0.17:
                        c.set(x, y, col)
        c.rect(3, 16, 8, 2, PLUM)
        c.rect(2, 17, 10, 1, INK)
        frames.append(c)
    return gif_asset(frames, [90] * 4, "flame.gif")


def robot_canvas(phase: int, color=TEAL) -> Canvas:
    """A little robot walking, 14x18."""
    c = Canvas(14, 18)
    bob = 1 if phase % 2 else 0
    c.rect(6, 0 + bob, 2, 2, GOLD)
    c.rect(3, 2 + bob, 8, 6, color)
    c.rect(4, 4 + bob, 2, 2, CREAM)
    c.rect(8, 4 + bob, 2, 2, CREAM)
    c.set(5, 5 + bob, INK)
    c.set(9, 5 + bob, INK)
    c.rect(2, 8 + bob, 10, 6 - bob, ICE)
    c.rect(5, 10 + bob, 4, 2, ROSE)
    arm = (0, 1, 0, -1)[phase % 4]
    c.rect(0, 9 + bob + arm, 2, 4, color)
    c.rect(12, 9 + bob - arm, 2, 4, color)
    legs = ((3, 8), (2, 9), (3, 8), (4, 7))[phase % 4]
    for n, x in enumerate(legs):
        lift = 1 if (phase % 4 == 1 and n == 0) or (phase % 4 == 3 and n == 1) else 0
        c.rect(x, 14, 3, 3 - lift, color)
    return c.outline(INK)


def robot(color=TEAL) -> Asset:
    return gif_asset([robot_canvas(p, color) for p in range(4)], [140] * 4, "robot.gif")


def twinkle() -> Asset:
    frames = []
    for arm, col in ((1, GRAY), (2, CREAM), (3, WHITE), (2, CREAM)):
        c = Canvas(7, 7)
        for d in range(-arm, arm + 1):
            c.set(3 + d, 3, col)
            c.set(3, 3 + d, col)
        frames.append(c)
    return gif_asset(frames, [260, 160, 220, 160], "twinkle.gif")


def stars(w: int, h: int, n: int, seed: int = 7) -> Canvas:
    import random
    rng = random.Random(seed)
    c = Canvas(w, h)
    for _ in range(n):
        c.set(rng.randrange(w), rng.randrange(h), rng.choice([CREAM, ICE, GRAY, GRAY, VIOLET]))
    return c


def doodle() -> Canvas:
    """A pencil sketch, as the Pencil makes one: three strokes, each with
    its own square tip."""
    c = Canvas(100, 48)

    def wave(base, amp, per, phase=0.0):
        return [(x, int(round(base + amp * math.sin(x / per + phase)))) for x in range(4, 96, 2)]
    for pts, color, tip in ((wave(8, 3, 6), ICE, 1), (wave(22, 4, 8, 1.0), SKY, 3), (wave(38, 4, 10, 2.0), CORAL, 5)):
        for x, y in shapes.stroke_mask(shapes.polyline_points(pts), tip, square=True):
            c.set(x, y, color)
    return c


def hills(w: int, h: int, color, seed: float, rough: float = 1.0) -> Canvas:
    """A ridge of hills along the bottom of a w x h picture."""
    c = Canvas(w, h)
    for x in range(w):
        top = h * 0.45 + rough * (7 * math.sin(x / 23.0 + seed) + 4 * math.sin(x / 9.0 + seed * 2.1)
                                  + 2 * math.sin(x / 4.0 + seed * 0.7))
        c.rect(x, int(top), 1, h - int(top), color)
    return c


# ---------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------
def plain(text: str) -> str:
    """The words without their marks (two asterisks are one, meant)."""
    return text.replace("**", "\0").replace("*", "").replace("\0", "*")


def width(text: str, font: str = BODY, sx: int = 1) -> int:
    return max(fonts.font(font).line_width(plain(line)) for line in text.split("\n")) * sx


def wrap(text: str, chars: int, indent: int = 0) -> str:
    """`text` broken into lines of at most `chars` characters (marks not
    counted). A line break in it is kept. `indent`: the first line starts
    that many spaces in."""
    out = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            trial = f"{line} {word}" if line else word
            room = chars - (indent if not out else 0)
            if len(plain(trial)) > room and line:
                out.append(line)
                line = word
            else:
                line = trial
        out.append(line)
    out[0] = " " * indent + out[0]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# The program, driven, and its frames
# ---------------------------------------------------------------------------
def frame(d: Driver) -> Image:
    """What the program shows now: its whole 320x180 frame."""
    rgb = bytes(d.app.frame().buf)
    out = bytearray(b"\xff" * (W * H * 4))
    out[0::4], out[1::4], out[2::4] = rgb[0::3], rgb[1::3], rgb[2::3]
    return Image(W, H, bytes(out))


def cut(img: Image, box) -> Image:
    """The part of a picture inside `box` (x, y, w, h), kept to the picture."""
    x, y, w, h = box
    x0, y0, x1, y1 = max(0, x), max(0, y), min(img.w, x + w), min(img.h, y + h)
    rows = [img.data[4 * (j * img.w + x0):4 * (j * img.w + x1)] for j in range(y0, y1)]
    return Image(x1 - x0, y1 - y0, b"".join(rows))


def top_box(d: Driver, grow: int = 0):
    """The box of what the program has open in front (a picker, a dialog, a
    help box), `grow` pixels more on every side."""
    d.app.frame()
    x, y, w, h = d.app.stack.top.box
    return (x - grow, y - grow, w + 2 * grow, h + 2 * grow)


# ---------------------------------------------------------------------------
# A slide being made
# ---------------------------------------------------------------------------
FAULTS: List[str] = []       # what is wrong with the layout, found while the slides are made


class Page:
    """Objects get the next id of the deck. Positions are slide pixels; a
    text is placed by the top-left of its lit pixels."""

    next_id = 1

    def __init__(self, title: str, bg=None, transition: str = "dissolve", shown: bool = True,
                 big: bool = False, title_at=(8, 7), title_color=GOLD, bare: bool = False):
        self.objects: list = []
        self.notes: list = []                 # the boxes of its headline and notes, to keep them apart
        self.title = title
        self.bg = bg if bg is not None else ColorBg(NAVY)
        self.transition = transition
        self.title_shown = shown
        self.title_id = None                  # bare: its headline, put on later, is its title
        if not bare:
            self.title_id = self.text(*title_at, title, TITLE_FONT, title_color, 2 if big else 1, 2).id

    # -- objects -----------------------------------------------------------------------
    def add(self, obj):
        obj = replace(obj, id=Page.next_id)
        Page.next_id += 1
        self.objects.append(obj)
        return obj

    def text(self, x, y, s, font=BODY, color=CREAM, sx=1, sy=1, anchor="nw", align="left"):
        """A text whose lit pixels start at (x, y): their top-left ("nw"),
        top-middle ("n") or top-right ("ne")."""
        t = Text(0, 0, s, font, sx, sy, Style(ink=color), 0, 0, False, align)
        bx, by, bw, _bh = t.box()
        ox = {"nw": 0, "n": bw // 2, "ne": bw}[anchor]
        return self.add(replace(t, x=x - bx - ox, y=y - by))

    def say(self, x, y, s, font=BODY, color=CREAM, key=GOLD, lead=LEAD, chars: Optional[int] = None,
            margin: int = 6):
        """Lines of words from (x, y) down, `*marked*` parts in the color
        of a key. Each run is a text of its own, since a text has one color.
        `chars`: wrap at that many characters. Returns the y after the last line."""
        if chars:
            s = wrap(s, chars)
        f = fonts.font(font)
        top = f.ink_box("X")[1]               # every line sits on the same grid, whatever it holds
        for line in s.split("\n"):
            cx = x
            for part, hot in runs(line):
                if part.strip():
                    lead_sp = len(part) - len(part.lstrip(" "))
                    px = cx + f.line_width(part[:lead_sp])
                    self.add(Text(px, y - top, part.strip(" "), font, 1, 1, Style(ink=key if hot else color)))
                cx += f.line_width(part)
            if cx > W - margin:
                FAULTS.append(f"{self.title!r}: the line {plain(line)!r} ends {W - cx} px from the edge")
            y += lead
        return y

    def line(self, x0, y0, x1, y1, color=CREAM, width=1, dash=None, start=False, end=False):
        return self.add(Line(x0, y0, x1, y1, Style(ink=color, width=width, dash=dash, arrow_start=start,
                                                   arrow_end=end)))

    def rect(self, x, y, w, h, ink=CREAM, fill=None, fill2=None, pattern="solid", width=1, dash=None,
             angle=0):
        return self.add(Rect(x, y, w, h, Style(ink=ink, width=width, fill=fill, fill2=fill2, pattern=pattern,
                                               dash=dash), 0, angle))

    def oval(self, x, y, w, h, ink=CREAM, fill=None, fill2=None, pattern="solid", width=1, dash=None,
             angle=0):
        return self.add(Ellipse(x, y, w, h, Style(ink=ink, width=width, fill=fill, fill2=fill2,
                                                  pattern=pattern, dash=dash), 0, angle))

    def poly(self, points, ink=CREAM, fill=None, fill2=None, pattern="solid", width=1, closed=True,
             dash=None, end=False):
        pts = tuple((int(round(x)), int(round(y))) for x, y in points)
        return self.add(Polygon(pts, Style(ink=ink, width=width, fill=fill, fill2=fill2, pattern=pattern,
                                           dash=dash, arrow_end=end), closed))

    def bitmap(self, img, x, y, scale=1, flip=False, interp="nearest"):
        """A picture (an Image, or a Canvas) as a bitmap, at `scale`."""
        if isinstance(img, Canvas):
            img = img.image()
        b = Bitmap.from_image(img, x, y)
        return self.add(replace(b, w=img.w * scale, h=img.h * scale, flip=flip, interp=interp))

    def gif(self, asset: Asset, x, y, scale=1, mode="loop", speed=0, hold=False, flip=False):
        w, h = asset.size
        return self.add(Gif(x, y, w * scale, h * scale, asset, mode, speed, hold, id=0, angle=0, flip=flip))

    # -- what the slides are made of -----------------------------------------------------
    def key(self, x, y, name, w: Optional[int] = None, color=GOLD):
        """A key cap: its name in a frame. Returns the x after it."""
        w = w or width(name) + 8
        self.rect(x, y, w, 11, color, INK)
        self.text(x + w // 2, y + 2, name, BODY, color, anchor="n")
        return x + w

    def keys(self, x, y, rows, key_w: int = 38, lead: int = 14, color=GOLD, text=CREAM):
        """Rows of (key, what it does), one under another."""
        for name, does in rows:
            self.key(x, y, name, key_w, color)
            self.say(x + key_w + 5, y + 2, does, color=text)
            y += lead
        return y

    def screen(self, img: Image):
        """The program's whole frame as the slide: a bitmap that covers it."""
        return self.bitmap(img, 0, 0)

    def piece(self, img: Image, x, y, shadow=True):
        """A piece cut out of the program's frame, at one pixel for one,
        on a shadow that lifts it off the slide."""
        if shadow:
            self.rect(x + 2, y + 2, img.w, img.h, None, INK)
        return self.bitmap(img, x, y)

    def claim(self, what: str, x, y, w, h) -> None:
        """Room for a headline or a note: it has to be on the slide, and
        clear of the others."""
        if x < 0 or y < 0 or x + w > W or y + h > H:
            FAULTS.append(f"{self.title!r}: {what} leaves the slide ({x}, {y}, {w}, {h})")
        for bx, by, bw, bh in self.notes:
            if x < bx + bw and bx < x + w and y < by + bh and by < y + h:
                FAULTS.append(f"{self.title!r}: {what} is over another")
        self.notes.append((x, y, w, h))

    def headline(self, x, y, words: str, key: str = ""):
        """A capture's headline, which is the slide's title: the words on
        gold, and before them the key that does it, as a key cap. Returns
        its box."""
        kw = width(key, TITLE_FONT) + 7 if key else 0
        ww = width(words, TITLE_FONT) + 7
        w = kw + ww - (1 if key else 0)
        self.claim(f"the headline {words!r}", x - 1, y - 1, w + 2, 22)
        self.rect(x - 1, y - 1, w + 2, 22, INK, INK)
        if key:
            self.rect(x, y, kw, 20, GOLD, INK)
            self.text(x + 4, y + 3, key, TITLE_FONT, GOLD, 1, 2)
            x += kw - 1
        self.rect(x, y, ww, 20, GOLD, GOLD)
        self.title_id = self.text(x + 4, y + 3, words, TITLE_FONT, INK, 1, 2).id
        return (x, y, ww, 20)

    def note(self, x, y, s, to: Optional[Tuple[int, int]] = None, chars: Optional[int] = None,
             fill=CREAM, ink=INK, key=WINE, font=BODY, lead=9):
        """A note on a capture: a few words on cream, with a line to what
        they are about. Returns its box."""
        if chars:
            s = wrap(s, chars)
        lines = s.split("\n")
        w = width(s, font) + 7
        h = len(lines) * lead + 4
        self.claim(f"the note {lines[0]!r}", x, y, w, h)
        if to is not None:
            self.pointer((x, y, w, h), to)
        self.rect(x, y, w, h, ink, fill)
        self.say(x + 4, y + 3, s, font, ink, key, lead, margin=0)
        return (x, y, w, h)

    def pointer(self, box, to, color=CREAM):
        """A line from the nearest edge of `box` to the point `to`, with an
        arrowhead there, dark underneath so that it shows on anything."""
        x, y, w, h = box
        tx, ty = to
        sx = min(max(tx, x + 3), x + w - 4)
        sy = min(max(ty, y + 3), y + h - 4)
        if ty < y:
            sy = y
        elif ty >= y + h:
            sy = y + h - 1
        elif tx < x:
            sx = x
        else:
            sx = x + w - 1
        self.line(sx, sy, tx, ty, INK, 3)
        self.line(sx, sy, tx, ty, color, 1, end=True)

    def magnify(self, img: Image, box, x, y, scale: int = 4):
        """The part of a capture inside `box`, shown again at (x, y), each
        of its pixels `scale` across, to the right of where it came from
        and joined to it."""
        bx, by, bw, bh = box
        w, h = bw * scale, bh * scale
        self.claim("the magnified piece", x - 1, y - 1, w + 2, h + 2)
        for sx, sy, tx, ty in ((bx + bw, by - 1, x - 1, y - 1), (bx + bw, by + bh, x - 1, y + h)):
            self.line(sx, sy, tx, ty, CREAM)
        self.rect(bx - 1, by - 1, bw + 2, bh + 2, CREAM)
        self.rect(x - 2, y - 2, w + 4, h + 4, INK, INK)
        self.rect(x - 1, y - 1, w + 2, h + 2, CREAM, INK)
        return self.bitmap(cut(img, box), x, y, scale)

    def slide(self) -> Slide:
        return Slide(tuple(self.objects), self.bg, self.transition, self.title_id, self.title_shown)


# ---------------------------------------------------------------------------
# The slides, in order
# ---------------------------------------------------------------------------
SLIDES: List[Callable[[], Page]] = []


def slide(fn):
    SLIDES.append(fn)
    return fn


NIGHT = GradientBg(((0, INK), (70, NAVY), (150, PLUM)), 6)


def scene(p: Page, ground: int = 150, sky: int = 100, twinkles=((22, 16), (296, 12), (304, 58), (12, 66))) -> None:
    """A night landscape along the foot of a slide: hills, and above them
    stars down to `sky` (0: none)."""
    if sky:
        p.bitmap(stars(W, sky, sky * 6 // 10), 0, 0)
    p.bitmap(hills(W, 70, PLUM, 0.4), 0, ground - 44)
    p.bitmap(hills(W, H - ground + 22, INK, 2.2, 0.6), 0, ground - 22)
    for x, y in twinkles:
        p.gif(twinkle(), x, y)


# -- the idea -----------------------------------------------------------------------------
@slide
def title() -> Page:
    p = Page("Pixel Deck: a tutorial", NIGHT, "dissolve", shown=False)
    scene(p)
    for dx, dy, color in ((2, 2, PLUM), (0, 0, GOLD)):
        p.text(160 + dx, 34 + dy, "PIXEL", TITLE_FONT, color, 4, 4, anchor="ne")
    for dx, dy, color in ((2, 2, PLUM), (0, 0, CREAM)):
        p.text(164 + dx, 34 + dy, "DECK", TITLE_FONT, color, 4, 4)
    p.text(160, 70, "A TUTORIAL", "micro", PEACH, 2, 1, anchor="n")
    p.text(160, 88, "Slides made of pixels, in a program made of pixels.", BODY, CREAM, anchor="n")
    p.gif(slime(), 96, 128, 2)
    p.gif(flame(), 150, 142)
    p.gif(robot(), 196, 138, 1)
    p.gif(coin(), 232, 132)
    p.say(8, 168, "*→*:Next  *←*:Back", BODY, GRAY, GOLD)
    return p


@slide
def immersion() -> Page:
    p = Page("Pixel immersion", NIGHT, "fade")
    scene(p, 156, 0, ((262, 14), (300, 52), (236, 84)))
    p.say(8, 34, "Open Pixel Deck and the desktop is gone.\n"
                 "Slides, menus, pointer, help: all pixels.")
    p.text(8, 66, "NOTHING BREAKS THE FOURTH WALL.", "micro", GOLD)
    p.gif(slime(), 34, 108, 3)
    p.gif(slime(SKY, VIOLET), 96, 124, 2)
    p.gif(flame(), 150, 138)
    p.gif(walker(), 186, 116, 2)
    p.gif(coin(), 250, 126)
    return p


@slide
def constraint() -> Page:
    p = Page("One driving constraint", ColorBg(INK), "wipe right")
    p.say(8, 30, "By design, the canvas is always")
    p.text(8, 44, "320X180", TITLE_FONT, GOLD, 3, 3)
    p.say(186, 46, "57,600 pixels,\nno more and no less.")
    # The screens pixel art grew up on, each at a fifth of its size, standing on one line.
    base, x = 150, 8
    p.text(8, 84, "THE GOLDEN AGE OF PIXEL ART", SMALL, GRAY)
    p.text(W - 7, 84, "THE SHAPE OF YOUR SCREEN", SMALL, GRAY, anchor="ne")
    for name, year, w, h, color in (("8-BIT", "1983", 256, 240, PLUM), ("PC", "1987", 320, 200, PLUM),
                                    ("16-BIT", "1990", 256, 224, PLUM), ("HANDHELD", "2001", 240, 160, PLUM),
                                    ("PIXEL DECK", "16:9", 320, 180, GOLD)):
        sw, sh = round(w / 5), round(h / 5)
        mine = color == GOLD
        p.rect(x, base - sh, sw, sh, GOLD if mine else GRAY, color, INK, "solid" if mine else "d8")
        p.text(x + sw // 2, base - sh // 2 - 2, f"{w}X{h}", SMALL, INK if mine else CREAM, anchor="n")
        p.text(x + sw // 2, base + 3, name, SMALL, GOLD if mine else ICE, anchor="n")
        p.text(x + sw // 2, base + 10, year, SMALL, GOLD if mine else GRAY, anchor="n")
        if mine:
            p.gif(slime(), x + sw // 2 - 8, base - sh - 16)
        x += sw + (10 if name == "HANDHELD" else 6)
    return p


@slide
def scaling() -> Page:
    p = Page("Screen pixel scaling", ColorBg(INK), "wipe right")
    p.say(8, 30, "Each pixel here covers a block of screen pixels.")
    x = 8
    for screen, factor in (("1280x720", "4x"), ("1920x1080", "6x"), ("2560x1440", "8x"), ("3840x2160", "12x")):
        p.rect(x, 44, 58, 26, GOLD, NAVY)
        p.text(x + 29, 48, factor, TITLE_FONT, GOLD, 1, 1, anchor="n")
        p.text(x + 29, 60, screen, SMALL, ICE, anchor="n")
        x += 62
    art = slime_frames()[0]
    p.text(8, 96, "ONE 16X16 DRAWING,", SMALL, GRAY)
    p.text(8, 103, "EMBIGGENED TWO WAYS", SMALL, GRAY)
    p.bitmap(art, 8, 116, 1)
    p.line(30, 124, 92, 124, GRAY, end=True)
    p.bitmap(art, 104, 80, 4)
    p.text(136, 150, "Nearest-neighbor", BODY, GOLD, anchor="n")
    p.text(136, 161, "(default)", BODY, CREAM, anchor="n")
    p.bitmap(art, 216, 80, 4, interp="linear")
    p.text(248, 150, "Interpolation", BODY, GRAY, anchor="n")
    p.text(248, 161, "(discouraged)", BODY, GRAY, anchor="n")
    return p


# ---------------------------------------------------------------------------
# The deck the program is shown working on
# ---------------------------------------------------------------------------
# One slide of a small deck, as an author might have it half made: a chart
# with a title, three bars, a moon and a slime. Its objects keep to the left
# and the middle, so the captures have room for a headline. `spot` finds a
# pixel of each that a click hits.
DEMO_PATH = "/home/user/decks/slimes.pdeck"
DEMO_IDS: dict = {}          # the ids of the slide's objects, by name, as it was last made
DEMO_COLORS = (CORAL, GOLD, ROSE, CREAM, PEACH, SKY, ICE, DTEAL)


def demo_slide(without: Sequence[str] = (), sketch: bool = False, bg=None, wings: bool = False) -> Slide:
    p = Page("Slime sightings", bg or ColorBg(DTEAL), title_at=(12, 16), title_color=CREAM)
    parts = {
        "axis": lambda: p.line(20, 132, 186, 132, CREAM),
        "bar1": lambda: p.rect(28, 104, 24, 28, CREAM, ROSE),
        "bar2": lambda: p.rect(62, 88, 24, 44, CREAM, CORAL),
        "bar3": lambda: p.rect(96, 66, 24, 66, CREAM, GOLD, CORAL, "d8"),
        "may": lambda: p.text(40, 137, "MAY", BODY, ICE, anchor="n"),
        "jun": lambda: p.text(74, 137, "JUN", BODY, ICE, anchor="n"),
        "jul": lambda: p.text(108, 137, "JUL", BODY, ICE, anchor="n"),
        "moon": lambda: p.oval(156, 30, 28, 28, CREAM, PEACH),
        "slime": lambda: p.gif(slime(), 136, 100, 2),
        "sketch": lambda: p.bitmap(doodle(), 196, 60),
        "walker": lambda: p.gif(walker(), -84, 92, 2),            # off the slide, to walk in on a later one
        "blue": lambda: p.gif(slime(SKY, VIOLET), 372, 100, 2),
    }
    DEMO_IDS.clear()
    DEMO_IDS["title"] = p.title_id
    for name, make in parts.items():
        if name not in without and (name != "sketch" or sketch) and (name not in ("walker", "blue") or wings):
            DEMO_IDS[name] = make().id
    return p.slide()


def demo(without: Sequence[str] = (), slides: int = 1, sketch: bool = False, bg=None, wings: bool = False,
         **kw) -> Driver:
    """The program with that deck open, nothing selected, unsaved changes
    in it (so the bar shows its `*`)."""
    more = [Page(t, ColorBg(c), title_at=(12, 16), title_color=CREAM).slide()
            for t, c in (("Where they live", NAVY), ("What they eat", PLUM), ("Thanks", INK))][:slides - 1]
    d = Driver(**kw)
    d.open(Deck((demo_slide(without, sketch, bg, wings),) + tuple(more), recent=DEMO_COLORS, custom=(GOLD, CORAL, ROSE, PLUM, NAVY)),
           0, True, DEMO_PATH)
    return d


def spot(d: Driver, name: str) -> Tuple[int, int]:
    """A pixel of the demo slide's object `name` that a click hits, as
    near its middle as there is one."""
    obj = d.session.deck.slides[d.session.slide_no].find(DEMO_IDS[name])
    x, y, w, h = obj.box()
    cx, cy = x + w // 2, y + h // 2
    for px, py in sorted(((px, py) for py in range(y, y + h) for px in range(x, x + w)),
                         key=lambda q: (abs(q[0] - cx) + abs(q[1] - cy), q)):
        hit = d.app.editor.hit(px, py)
        if hit is not None and hit.id == obj.id:
            return px, py
    raise ValueError(f"no pixel of {name} can be clicked")


def shot(d: Driver, at: Tuple[int, int], words: str, key: str = "", transition: str = "dissolve") -> Page:
    """A slide that is the program's whole screen, as `d` shows it, under
    one headline: the words, and the key that does it."""
    p = Page(words, ColorBg(BLACK), transition, bare=True)
    p.screen(frame(d))
    p.headline(*at, words, key)
    return p


@slide
def same_pixels() -> Page:
    d = demo(without=("moon",))
    d.key("Alt+f").point_at("Save")
    p = shot(d, (8, 152), "THE UI IS PIXELS TOO")
    x, y = d.app.pointer_pos
    p.magnify(frame(d), (10, y - 10, 44, 20), 176, 46, scale=3)   # the word Save, and the pointer on it, clear of the menu
    p.text(311, 111, "3X", SMALL, CREAM, anchor="ne")
    return p


@slide
def decisions() -> Page:
    p = Page("320x180 shaped every decision", ColorBg(INK), "wipe left")
    p.say(8, 30, "57,600 pixels, for your slide and the program.")
    p.text(8, 52, "NO ROOM FOR", SMALL, GRAY)
    p.text(132, 52, "THEREFORE", SMALL, GRAY)
    y = 64
    for no, so in (("A toolbar", "every tool is *one keypress*"),
                   ("A menu bar", "it appears on demand"),
                   ("Labels", "*?* explains what you hover over"),
                   ("A preview pane", "you work on the slide itself")):
        p.say(8, y, no, color=ICE)
        p.line(6, y + 3, 10 + width(no), y + 3, ROSE)
        p.line(110, y + 3, 122, y + 3, GRAY, end=True)
        p.say(132, y, so)
        y += 20
    p.gif(walker(), 270, 136, 2)
    return p


# -- finding your way ---------------------------------------------------------------------
@slide
def launch() -> Page:
    d = Driver().move(214, 118)
    p = shot(d, (64, 56), "NO TOOLBARS. NO PANELS.", transition="fade")
    p.note(8, 146, "Two keys to start with", to=(40, 168))
    return p


@slide
def title_menu() -> Page:
    p = Page("Esc: the title menu", transition="wipe right")
    img = frame(demo().key("Esc"))
    p.piece(cut(img, (12, 50, 296, 120)), 12, 40)
    return p


@slide
def menu_bar() -> Page:
    d = demo(without=("moon",))
    d.key("Alt+f").point_at("Save")
    p = shot(d, (146, 30), "THE MENU BAR", "ALT", "push")
    p.note(146, 62, "Yellow letters: hotkeys")
    return p


@slide
def right_click() -> Page:
    d = demo(without=("moon",))
    d.right_click(*spot(d, "bar3"))
    return shot(d, (146, 34), "RIGHT-CLICK ANYTHING")


@slide
def help_pointer() -> Page:
    d = demo(without=("moon",))
    d.key("?").click(*spot(d, "bar3"))
    return shot(d, (140, 44), "THEN CLICK ANYTHING", "?")


@slide
def gray_help() -> Page:
    d = demo().key("Alt+o")
    d.point_at("Order")
    x, y = d.app.pointer_pos
    d.key("?").move(x + 1, y).move(x, y)
    return shot(d, (8, 150), "SAYS WHY IT IS GRAY", "?", "cut")


@slide
def search_help() -> Page:
    d = demo().move(236, 136)
    d.key("?", "/")
    x, y, _w, _h = d.app.stack.top.box
    d.drag((x + 60, y + 4), (66, 22))
    d.type("eraser").move(120, 60)
    return shot(d, (190, 24), "SEARCH HELP", "? /")


# -- objects ------------------------------------------------------------------------------
def tool_pointer(key: str) -> Image:
    """The pointer the program draws with that tool in hand, cut out of its
    frame: over a plain slide, or (the tools that work in a bitmap) over a
    plain bitmap, both the color of the slide it will be shown on."""
    in_bitmap = key in "qpf"
    d = Driver()
    patch = Canvas(40, 40, NAVY)
    page = Page("", ColorBg(NAVY), shown=False)
    page.bitmap(patch, 80, 60)
    d.open(Deck((page.slide(),)), 0)
    if in_bitmap:
        d.click(100, 80)
    at = (100, 80) if in_bitmap else (220, 120)
    d.key(key).move(*at)
    off = 4 if key == "s" else 0          # the arrow points up and left from its body: the body in the middle
    return cut(frame(d), (at[0] - 7 + off, at[1] - 7 + off, 15, 15))


@slide
def tools() -> Page:
    p = Page("Nine tools, nine keys", transition="push")
    p.say(8, 30, "The pointer shows the active tool.")
    names = (("S", "Select objects"), ("Q", "Select pixels"), ("L", "Line"),
             ("R", "Rectangle"), ("I", "Circle"), ("G", "Polygon"),
             ("P", "Pencil"), ("F", "Floodfill"), ("T", "Text"))
    for n, (k, name) in enumerate(names):
        x, yy = 8 + (n % 3) * 106, 50 + (n // 3) * 38
        two = len(name) > 9
        p.key(x, yy + 10, k, 15)
        p.bitmap(tool_pointer(k.lower()), x + 18, yy, 2)
        p.say(x + 49, yy + (8 if two else 12), name.replace(" ", "\n") if two else name, lead=8, color=ICE)
    p.text(W - 8, 166, "POINTERS SHOWN AT 2X", SMALL, GRAY, anchor="ne")
    return p


@slide
def shapes_() -> Page:
    d = demo(without=("moon", "slime"))
    d.session.style = Style(ink=CREAM, fill=PEACH)
    d.key("r").drag((150, 34), (206, 78), release=False)
    p = shot(d, (146, 100), "DRAG A RECTANGLE", "R", "wipe right")
    p.note(8, 150, "Hints follow what you do", to=(30, 172))
    return p


@slide
def selecting() -> Page:
    d = demo(without=("moon",))
    d.click(*spot(d, "bar3"))
    d.at(600).drag((119, 90), (150, 90), release=False)
    p = shot(d, (186, 14), "CLICK TO SELECT")
    p.note(196, 50, "Rotate", to=(128, 58))
    p.note(196, 84, "Resize", to=(153, 90))
    return p


@slide
def outline_box() -> Page:
    d = demo()
    d.click(*spot(d, "axis")).move(200, 60)
    d.key("Alt+o", "l", *["Right"] * 3, "a", "Right", "Right").move(170, 104)    # 1 px to 4 px
    return shot(d, (8, 152), "THE SLIDE IS THE PREVIEW")


@slide
def colors() -> Page:
    d = demo()
    d.click(*spot(d, "bar2")).move(170, 40)
    d.key("c").move(314, 172)
    return shot(d, (8, 152), "ANY COLOR", "C")


@slide
def dither() -> Page:
    d = demo()
    d.click(*spot(d, "bar3")).move(150, 30)
    d.key("Alt+o", "n", "d").move(300, 20)
    return shot(d, (192, 106), "DITHER FILLS")


@slide
def fonts_() -> Page:
    d = demo()
    d.click(*spot(d, "title")).move(150, 60)
    d.key("Alt+o", "s", "f").move(236, 173)
    return shot(d, (8, 150), "23 FONTS", "T")


# -- pixels -------------------------------------------------------------------------------
def squiggle(x0: int, x1: int, base: int, amp: float, period: float, wobble: float = 0.0):
    """A hand-drawn looking stroke: one sine plus a slower, smaller one."""
    return [(x, int(round(base + amp * math.sin((x - x0) / period)
                          + wobble * math.sin((x - x0) / (period * 2.7) + 1.3))))
            for x in range(x0, x1 + 1, 2)]


@slide
def pencil() -> Page:
    d = demo(without=("moon", "slime"))
    d.session.style = Style(ink=GOLD)
    d.session.tip = 2
    pts = squiggle(196, 290, 70, 8, 7.0, 2.0)
    d.key("p", "+").down(*pts[0])
    for q in pts[1:]:
        d.move(*q)
    p = shot(d, (190, 14), "THE PENCIL", "P", "blinds")
    p.note(196, 100, "*+ -*: the tip's size")
    p.note(196, 118, "Right button: erase")
    return p


@slide
def zoom() -> Page:
    d = demo()
    d.click(*spot(d, "slime"))
    d.wheel(168, 116, -1, 3)
    d.move(150, 30)
    return shot(d, (190, 14), "ZOOM", "WHEEL")


@slide
def around() -> Page:
    # The 50% view (two ticks of the wheel out from 1x, after a rest): the
    # slide at half size and all there is around it, where a robot and a
    # slime wait to come in. The robot is being dragged toward the slide.
    d = demo(wings=True)
    d.at(d.app.now + 1000).wheel(150, 100, 1).at(d.app.now + 100).wheel(150, 100, 1)
    x, y, w, h = d.app.editor.view.box(d.session.current.find(DEMO_IDS["walker"]).box())
    d.at(d.app.now + 1000).down(x + w // 2, y + h // 2)
    d.move(x + w // 2 + 14, y + h // 2 + 2)
    p = shot(d, (49, 10), "OUT: AROUND THE SLIDE", "WHEEL")
    p.note(80, 142, "Off the slide: kept, never presented", to=(274, 115))
    return p


@slide
def select_pixels() -> Page:
    d = demo(without=("moon", "slime"), sketch=True)
    d.click(*spot(d, "sketch"))
    d.key("q").drag((204, 76), (250, 92))
    d.drag((226, 84), (240, 74)).move(180, 50)
    p = shot(d, (146, 14), "SELECT PIXELS", "Q")
    p.note(128, 152, "Box, lasso, brush, or by color")
    return p


@slide
def mirror_tiled() -> Page:
    # A 24x24 sketch on a new deck, drawn in with Tools > Mirror > Horizontal
    # and Vertical and Tools > Tiled on, zoomed in: one curve comes four
    # times, and its copies all round show the tile.
    d = Driver()
    d.session.style = Style(ink=GOLD)
    d.key("p").drag((100, 60), (123, 83))
    d.key("Alt+t", "m", "h", "v", "Esc", "e", "Alt")
    d.wheel(112, 72, -1, 2)
    d.session.style = Style(ink=CORAL)
    view = d.app.editor.view
    d.down(*view.pt(103, 70))
    for q in ((104, 66), (106, 63), (109, 62), (111, 61)):
        d.move(*view.pt(*q))
    d.up(*view.pt(111, 61)).at(3000).move(300, 12)
    p = shot(d, (180, 150), "MIRROR AND TILED")
    p.note(180, 128, "Hold *M*, press *H* or *V*")
    return p


@slide
def photos() -> Page:
    from tests.golden.scenarios import landscape
    d = demo(without=("moon", "slime"))
    d.move(296, 160)
    d.app.editor.files.import_photo(landscape(140, 84))
    d.key("4").leave()
    return shot(d, (4, 150), "PHOTOS, IN YOUR PALETTE")


@slide
def gifs_play() -> Page:
    p = Page("GIFs just play", ColorBg(INK), "dissolve")
    ways = (("LOOP", {}), ("ONCE", {"mode": "once"}), ("PING-PONG", {"mode": "pingpong"}),
            ("FASTER", {"speed": 2}), ("SLOWER", {"speed": -2}), ("HOLD FRAME 1", {"hold": True}))
    for n, (label, kw) in enumerate(ways):
        x, y = 12 + (n % 3) * 56, 40 + (n // 3) * 62
        p.gif(walker(), x, y, 2, **kw)
        p.text(x + 20, y + 44, label, SMALL, ICE, anchor="n")
    d = demo()
    d.click(*spot(d, "slime")).move(196, 40)
    d.key("Alt+o", "i", "p", "p", "Right", "Right").leave()
    p.piece(cut(frame(d), top_box(d)), 184, 56)
    return p


def walker() -> Asset:
    """A robot that walks a few steps to the right, eight frames: Once
    stops it at the end, Ping-pong walks it back."""
    frames = []
    for n in range(8):
        c = Canvas(20, 20)
        body = robot_canvas(n)
        for yy in range(body.h):
            for xx in range(body.w):
                if body.px[yy][xx] is not None:
                    c.set(xx + (n * 6) // 7, yy + 1, body.px[yy][xx])
        c.rect(0, 19, 20, 1, PLUM)
        frames.append(c)
    return gif_asset(frames, [130] * 8, "walker.gif")


@slide
def frames() -> Page:
    d = demo()
    x, y = spot(d, "slime")
    d.click(x, y).at(1200)
    d.key("Enter", ".")
    d.wheel(x, y, -1, 2)
    d.key("Right", "Right", "Down")              # the view moved: the slime to the left, with room beside it
    d.key("k").move(150, 60)
    p = shot(d, (150, 14), "A GIF'S FRAMES", "ENTER")
    p.note(200, 60, "*K*: onion skin")
    return p


# -- the deck -----------------------------------------------------------------------------
@slide
def slide_list() -> Page:
    d = demo(slides=4).key("Tab")
    return shot(d, (8, 150), "THE SLIDE LIST", "TAB", "push")


@slide
def backgrounds() -> Page:
    d = demo(bg=GradientBg(((0, INK), (60, DTEAL), (120, TEAL), (179, PEACH)), 5))
    d.move(200, 13).key("Alt+s", "b", "g", "Down", "Down").move(176, 84)
    return shot(d, (8, 152), "DITHERED GRADIENTS")


@slide
def presenting() -> Page:
    d = demo(slides=4).key("F5", "?")
    return shot(d, (186, 14), "PRESENT", "F5", "blinds")


@slide
def sharing() -> Page:
    d = demo()
    d.key("Alt+f").open_at("Export").point_at("Deck as HTML...")
    return shot(d, (146, 142), "SHARE IT ANYWHERE")


@slide
def light_mode() -> Page:
    d = demo(prefs={"mode": "light"})
    d.click(*spot(d, "bar3"))
    d.right_click(*spot(d, "bar3"))
    return shot(d, (4, 150), "DARK, OR LIGHT")


# -- the recap ----------------------------------------------------------------------------
@slide
def recap() -> Page:
    p = Page("One constraint shaped every decision.", ColorBg(INK), "fade")
    y = 36
    for n, head in enumerate(("A world of its own.",
                              "One driving constraint: 320x180.",
                              "The program lives inside it too.",
                              "So every decision follows from it.",
                              "And you stay immersed.")):
        p.rect(8, y, 15, 15, GOLD, GOLD)
        p.text(16, y + 4, str(n + 1), TITLE_FONT, INK, anchor="n")
        p.text(30, y + 4, head, "micro", CREAM)
        y += 26
    p.gif(slime(), 284, 136, 2)
    return p


@slide
def keys_worth_knowing() -> Page:
    p = Page("The keys worth knowing", transition="wipe right")
    for x, name, does in ((8, "ALT", "every command"), (164, "?", "explains it")):
        kw = width(name, TITLE_FONT, 2) + 12
        p.rect(x, 32, kw, 26, GOLD, INK)
        p.text(x + kw // 2, 38, name, TITLE_FONT, GOLD, 2, 2, anchor="n")
        p.say(x + kw + 6, 41, does)
    p.line(8, 68, W - 9, 68, PLUM)
    left = (("Esc", "go back"), ("Right-click", "its menu"), ("Ctrl+Z", "undo"),
            ("Wheel", "zoom"), ("? /", "search help"))
    right = (("S Q L R I", "tools"), ("G P F T", "more tools"), ("Tab", "slides"),
             ("F5", "present"), ("Ctrl+S", "save"))
    p.keys(8, 78, left, 74, 17)
    p.keys(176, 78, right, 62, 17)
    return p


@slide
def the_end() -> Page:
    p = Page("Stay in the pixels", NIGHT, "fade", shown=False)
    scene(p)
    for dx, dy, color in ((2, 2, PLUM), (0, 0, GOLD)):
        p.text(160 + dx, 24 + dy, "STAY IN", TITLE_FONT, color, 3, 3, anchor="n")
    for dx, dy, color in ((2, 2, PLUM), (0, 0, CREAM)):
        p.text(160 + dx, 50 + dy, "THE PIXELS", TITLE_FONT, color, 3, 3, anchor="n")
    p.rect(74, 88, 172, 15, GOLD, INK)
    p.text(160, 92, "python3 -m pixeldeck", BODY, GOLD, anchor="n")
    p.say(86, 110, "Then press *?* and click anything.", color=CREAM)
    p.gif(slime(), 96, 128, 2)
    p.gif(flame(), 150, 142)
    p.gif(walker(), 190, 136)
    p.gif(coin(), 232, 132)
    return p


def build() -> Deck:
    Page.next_id = 1
    del FAULTS[:]
    return Deck(tuple(fn().slide() for fn in SLIDES))


# ---------------------------------------------------------------------------
# Running it
# ---------------------------------------------------------------------------
def pictures(deck: Deck, folder: str, only: Optional[List[int]] = None, scale: int = 3) -> None:
    """Every slide (or `only` those, counted from 1) as a PNG, and all of
    them on one sheet, to look the deck over without opening it."""
    os.makedirs(folder, exist_ok=True)
    numbers = only or list(range(1, len(deck.slides) + 1))
    shots = []
    for n in numbers:
        s = render_slide(deck.slides[n - 1], 700)
        shots.append(s)
        with open(os.path.join(folder, f"{n:02d}.png"), "wb") as fp:
            fp.write(png.write_rgb(W * scale, H * scale, png.scale_rgb(W, H, bytes(s.buf), scale)))
    cols, gap = 4, 4
    rows = -(-len(shots) // cols)
    sheet = Surface(cols * (W + gap) + gap, rows * (H + gap) + gap, (90, 90, 90))
    for i, s in enumerate(shots):
        sheet.blit_surface(s, gap + (i % cols) * (W + gap), gap + (i // cols) * (H + gap))
    with open(os.path.join(folder, "sheet.png"), "wb") as fp:
        fp.write(png.write_rgb(sheet.w, sheet.h, bytes(sheet.buf)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build docs/tutorial.pdeck, the tutorial deck.")
    ap.add_argument("--check", action="store_true", help="exit 1 if the file is not what this builds")
    ap.add_argument("--pictures", metavar="DIR", help="write every slide as a PNG there, and a contact sheet")
    ap.add_argument("--only", metavar="N,N", help="with --pictures: only these slides, counted from 1")
    args = ap.parse_args(argv)
    deck = build()
    for fault in FAULTS:
        print("FAULT", fault)
    if args.pictures:
        only = [int(n) for n in args.only.split(",")] if args.only else None
        pictures(deck, args.pictures, only)
        print(f"{len(deck.slides)} slides; pictures in {args.pictures}")
        return 0
    if FAULTS:
        return 1
    data = pdeck.dumps(deck)
    if args.check:
        same = os.path.exists(OUT) and open(OUT, "rb").read() == data
        print("docs/tutorial.pdeck is what this builds" if same else "docs/tutorial.pdeck is NOT what this builds")
        return 0 if same else 1
    with open(OUT, "wb") as fp:
        fp.write(data)
    print(f"wrote {os.path.relpath(OUT, ROOT)}: {len(deck.slides)} slides, {len(data) // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
