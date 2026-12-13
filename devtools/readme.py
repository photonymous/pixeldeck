#!/usr/bin/env python3
"""Make the README's pictures of slides 2 to 5 of docs/readme.pdeck.

    python3 devtools/readme.py            # writes docs/readme-2.png to docs/readme-5.png
    python3 devtools/readme.py --out DIR  # writes them to DIR instead
    python3 devtools/readme.py --slides   # rebuilds slides 2 to 4 of docs/readme.pdeck first

Slides 2 to 4 show the program's menus and boxes:

    slide 2  lines, shapes and a pencil drawing, with the Tools menu and the
             Dither box of the rectangle
    slide 3  text objects in several fonts, with the Text style box and the
             Character map
    slide 4  the menu bar with the File menu open, the color chooser, and
             the Preferences box

The menus and boxes on these three slides are cut out of the program's own
frame. --slides drives the real program headless (devtools/driver.py) with
real keys and mouse input, cuts each menu or box out of the 320x180 frame
that the program draws, and places it on the slide as a bitmap at its
original size. Rerun --slides after the interface changes. It replaces
slides 2 to 4, so any changes made to those slides in the program are
lost. Slides 1 and 5 are not changed.

readme-2.png to readme-5.png show slides 2 to 5 at 12x (3840x2160), the
same size as docs/readme.png, exactly as File > Export > All slides as
PNGs... draws them. Slide 5 is a drawing.
"""

from __future__ import annotations

import argparse
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dataclasses import replace  # noqa: E402

from pixeldeck.doc import pdeck  # noqa: E402
from pixeldeck.doc.background import ColorBg  # noqa: E402
from pixeldeck.doc.deck import Deck  # noqa: E402
from pixeldeck.doc.objects import Bitmap, Rect, Text  # noqa: E402
from pixeldeck.doc.render import render_slide  # noqa: E402
from pixeldeck.pixels import png  # noqa: E402
from devtools import tutorial as T  # noqa: E402
from devtools.driver import Driver  # noqa: E402
from devtools.tutorial import Canvas, Page, cut, frame  # noqa: E402

DECK = os.path.join(ROOT, "docs", "readme.pdeck")
PATH = "/home/user/decks/readme.pdeck"     # the deck's path as the program sees it; the File menu's heading shows the filename
SCALE = 12
W, H = 320, 180


def load():
    with open(DECK, "rb") as fp:
        return pdeck.loads(fp.read())


def find(d: Driver, kind, test=lambda o: True):
    """The first object of this kind on the current slide that passes `test`."""
    for o in d.session.deck.slides[d.session.slide_no].objects:
        if isinstance(o, kind) and test(o):
            return o
    raise SystemExit(f"the slide has no {kind.__name__} to select")


def pixel_of(d: Driver, obj):
    """A pixel where a click selects this object, nearest the middle of its box."""
    return d.pixel_on(obj)


# ---------------------------------------------------------------------------
# Slides 2 to 4
# ---------------------------------------------------------------------------
BLACK = ColorBg((0, 0, 0))
GREEN = (72, 170, 100)
# The colors that the color chooser lists: the colors of these slides, as if they had been used.
RECENT = (T.CORAL, T.GOLD, T.SKY, T.ICE, T.ROSE, T.PLUM, GREEN, T.PEACH, T.CREAM)
CUSTOM = (T.INK, T.NAVY, T.TEAL, T.VIOLET, T.GRAY, T.WHITE)


def capture(page: Page, act, find_kind=None, test=lambda o: True, at=None):
    """Open the slide in the program with no objects on it, or with only
    the slide's first object of the kind `find_kind` that passes `test`,
    and select that object. `at` moves the object to that pixel first.
    Then run `act` on the driver. Return the program's frame and the box
    of the menu or box that is open.

    A menu or box blurs the pixels beneath it. Each capture is placed
    somewhere else on the slide, so the slide's other objects stay out of
    the capture. Use `at` to move the selected object out from under the
    menu or box."""
    kept = tuple(o for o in page.objects if isinstance(o, find_kind) and test(o))[:1] if find_kind else ()
    if at is not None:
        kept = tuple(replace(o, x=at[0], y=at[1]) for o in kept)
    slide = replace(page.slide(), objects=kept, title_id=None)
    d = Driver().open(Deck((slide,), RECENT, CUSTOM), 0, path=PATH)
    if find_kind is not None:
        d.click(*pixel_of(d, find(d, find_kind, test)))
    act(d)
    d.move(W - 1, H - 1)                             # move the pointer out of the way
    img = frame(d)
    top = d.app.stack.top
    if hasattr(top, "levels"):                       # a menu, with any submenus that are open
        boxes = [level.box() for level in top.levels]
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x1, y1 = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
        return img, (x0, y0, x1 - x0, y1 - y0)
    return img, top.box


def scribble() -> Canvas:
    """Two strokes drawn with the Pencil, the lower one with a 2x2 tip."""
    c = Canvas(64, 36)
    for x in range(0, 62):
        y = 9 + 6 * math.sin(x / 6.0) + 2 * math.sin(x / 15.0 + 1.0)
        c.set(x, y, T.GOLD)
        y = 24 + 5 * math.sin(x / 7.0 + 2.0) + 2 * math.sin(x / 11.0)
        c.rect(x, int(y), 2, 2, T.CORAL)
    return c


def shapes_slide() -> Page:
    p = Page("Draw lines and shapes", BLACK, title_at=(8, 4), title_color=T.GOLD)     # higher, for the tall Tools menu
    # shapes with a solid fill, a dithered fill and a pattern fill
    p.rect(152, 30, 40, 30, T.CREAM, T.CORAL, T.PLUM, "d8", 2)
    p.oval(199, 29, 32, 32, T.ICE, T.SKY, T.VIOLET, "diag", 1)
    cx, cy = 256, 45
    p.poly([(cx + (17 if i % 2 == 0 else 7) * math.sin(i * math.pi / 5),
             cy - (17 if i % 2 == 0 else 7) * math.cos(i * math.pi / 5)) for i in range(10)],
           T.PEACH, T.GOLD)
    p.poly([(282, 60), (298, 30), (314, 60)], T.ROSE, T.PLUM, None, "solid", 2)
    # lines: an arrow, dashes and three widths
    p.line(152, 98, 186, 66, T.CREAM, 1, end=True)
    p.line(196, 66, 238, 66, T.PEACH, 1, dash=(3, 2))
    p.line(196, 74, 238, 74, T.ICE, 1, dash=(1, 1))
    p.line(196, 82, 238, 82, T.GOLD, 2)
    p.line(196, 91, 238, 91, GREEN, 3)
    p.line(196, 98, 238, 98, T.ROSE, 1, start=True, end=True)
    p.bitmap(scribble(), 250, 64)
    # the Tools menu and the Dither box, captured from the program, each 2 pixels above the bottom
    img, box = capture(p, lambda d: d.move(160, 90).key("Alt+t"), Bitmap, at=(8, 100))     # clear of the Tools menu
    p.piece(cut(img, box), 6, H - 2 - box[3], shadow=False)
    img, box = capture(p, lambda d: d.move(160, 90).key("Alt+o", "n", "d"), Rect)
    p.piece(cut(img, box), W - 6 - box[2], H - 2 - box[3], shadow=False)
    return p


def text_slide() -> Page:
    p = Page("Text in 23 fonts", BLACK, title_color=T.CORAL)
    rows = [(32, "Serif for a classic look", "serif", T.CREAM),
            (50, "Typewriter for notes", "typewriter11", T.PEACH),
            (66, "Italic for emphasis", "italic", T.ICE),
            (83, "CONSOLE: CODE", "console16", GREEN),
            (101, "TINY CAPS FOR THE FINE PRINT", "tiny3x5", T.GRAY)]
    for y, s, font, c in rows:
        p.text(8, y, s, font, c)
    p.text(252, 122, "BIG", "display", T.GOLD, 2, 2, anchor="n")
    p.text(252, 162, "or small", "lcd", T.GRAY, anchor="n")
    # the Text style box and the Character map, captured from the program
    img, box = capture(p, lambda d: d.move(160, 150).key("Alt+o", "s"), Text, lambda o: o.font == "serif")
    p.piece(cut(img, box), W - 4 - box[2], 2, shadow=False)
    img, box = capture(p, lambda d: d.move(160, 150).key("F2"), Text, lambda o: o.font == "tiny3x5")
    p.piece(cut(img, box), 4, H - 2 - box[3], shadow=False)
    return p


def menus_slide() -> Page:
    p = Page("", BLACK, bare=True)
    p.title_id = p.text(W - 8, 140, "Menus and\nboxes", "arcade", T.SKY, 1, 2, anchor="ne", align="right").id
    # the menu bar and the File menu, with Preferences... highlighted from the keyboard
    img, box = capture(p, lambda d: d.move(160, 90).key("Alt+f", *["Down"] * 8))
    bar_h = box[1]
    p.piece(cut(img, (0, 0, W, bar_h)), 0, 0, shadow=False)
    p.piece(cut(img, box), box[0], box[1], shadow=False)
    # the color chooser for the drawing colors
    def colors(d):
        d.move(250, 60).key("Alt+t", "c")
        x, y = d.box()[:2]
        d.click(x + 14, y + 16)                      # an orange in the spectrum
    img, box = capture(p, colors)
    p.piece(cut(img, box), W - 4 - box[2], bar_h + 3, shadow=False)
    # the Preferences box, with Dark mode selected
    img, box = capture(p, lambda d: d.move(160, 90).key("Alt+f").open_at("Preferences..."))
    p.piece(cut(img, box), 4, H - 2 - box[3], shadow=False)
    return p


def build_slides() -> None:
    """Replace slides 2 to 4 of docs/readme.pdeck with new ones."""
    deck = load()
    keep = [deck.slides[0]] + list(deck.slides[4:])
    Page.next_id = 1 + max((o.id for s in keep for o in s.objects), default=0)
    slides = list(deck.slides)
    slides[1:4] = [shapes_slide().slide(), text_slide().slide(), menus_slide().slide()]
    if T.FAULTS:
        raise SystemExit("\n".join(T.FAULTS))
    with open(DECK, "wb") as fp:
        fp.write(pdeck.dumps(replace(deck, slides=tuple(slides))))
    print(DECK)


# ---------------------------------------------------------------------------
# The pictures
# ---------------------------------------------------------------------------
def export(slide: int) -> bytes:
    """The slide's pixels as 320x180 RGB, exactly as File > Export > All slides as PNGs... draws the slide."""
    return bytes(render_slide(load().slides[slide]).to_bytes())


SHOTS = tuple((f"readme-{n + 1}.png", n) for n in range(1, 5))     # (file name, slide number counted from 0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "docs"), help="the folder to write to")
    ap.add_argument("--slides", action="store_true", help="rebuild slides 2 to 4 of docs/readme.pdeck first")
    args = ap.parse_args()
    if args.slides:
        build_slides()
    for name, slide in SHOTS:
        rgb = export(slide)
        path = os.path.join(args.out, name)
        with open(path, "wb") as fp:
            fp.write(png.write_rgb(W * SCALE, H * SCALE, png.scale_rgb(W, H, rgb, SCALE), level=9))
        print(path)


if __name__ == "__main__":
    main()
