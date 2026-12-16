"""Zero to hero: a first-time user of Pixel Deck, from a black
screen to a finished, presented, saved and exported deck, with a meeting
nine minutes away and nothing to show in it. Everything we hear is their
inner monologue, shown as thought bubbles; nothing else is put over the
program (no key tags: their thoughts say what they press).

The words are in notes.txt, beside this file; this file is what happens
and when. A scene names a thought (t.say("sky.hex")), it never holds the
words.

The deck they make, "Q3 REVIEW", three slides, each with a title made by
Slide > Title, so that the second and third take the first's font,
size, color and place by themselves:
  1. a dusk sky in dither bands; a photograph of the moon, imported, cut
     to one bit, shrunk and lifted out of its black square; two mountain
     ranges, one a flipped copy of the other; stars
  2. GROWTH: three bars, drawn falling and labeled Q1, Q2, Q3; the bars
     alone grouped and flipped, to rise over the same labels; an arrow; a
     disclaimer in the smallest font there is
  3. AI STRATEGY and a copyright sign from the character map, on graph
     paper: a 16x16 tile drawn with Tiled on, exported and made the
     slide's background image; a robot drawn with the pencil, zoomed in,
     one half mirrored into the other, flooded with color, given a second
     frame (so it is a GIF, and blinks), its teal replaced in both frames,
     enlarged by whole pixels, and slowed and set to start on a click
     in the GIF playback box
then a transition for each, presenting (and the card of its keys), saving,
and the deck as a web page.

Along the way it shows the right-click menu of the
empty slide, slide titles, photos and their palette, Select pixels by
color, Duplicate and Flip, a selection box and a group, the Line box,
text scaled while it is typed, the wheel's zoom, Tiled and a tile as a
background, Export selection as image, Mirror, the Floodfill tool, taking a
color with Ctrl+click, Search help, a bitmap becoming a GIF, frame times,
Replace color, whole-number resizing, the GIF playback box, a GIF that
starts on a click, the character map, the slide list's transitions, the
card of present mode's keys, and Export as HTML.

Three things are timed to the movie's own length, and want another look
if it gets much longer or shorter: the meeting is nine minutes away when
it starts, six when the title slide is done (hills.done), and fifty
seconds when it ends (end.next); `make script` gives the times.

The movie is chained (settings below): one program runs through every
scene, each carrying on from the one before, as a person's afternoon
does. Rendering one scene alone first plays the scenes before it unseen,
so `make scene MOVIE=zero2hero SCENE=robot` still works.

How a thought is placed: t.say(name) and t.note(name) put it where it is
farthest from the pointer and clear of open menus, boxes and the
selection; at="tl" (and tc tr ml mc mr bl bc br) or at=(x, y) put it
somewhere in particular. say waits while it is read, note does not.

Positions are program pixels (320x180). The moon is made here, by
arithmetic, and handed to the program as a JPEG file, so the movie needs
Pillow, as importing a JPEG does.
"""

from __future__ import annotations

import io
import math
import random

from engine import STORY, Recorder, scene, settings
from devtools.driver import Driver
from devtools.files import png_of_size

settings(look="thought", tags=False, max_lines=4, chained=True)     # its pace is in notes.txt

HOME = "/home/user"
PICTURES = HOME + "/Pictures"

# The deck's colors, typed as hex codes, as the person types them.
NIGHT, INDIGO, ROSE, GLOW = "0B1030", "3A2A6B", "B8447A", "F08A5D"    # the sky, top to bottom
CREAM, GOLD, STAR = "FFE9B0", "FFD447", "FFF4C8"
HAZE_A, HAZE_B, ROCK = "2A1D52", "4A2F74", "150E2B"                   # the far range's two colors, the near one's
TEAL = "2E8B9A"


def go(sink) -> Recorder:
    """The scene's Recorder, on the program as the scene before left it."""
    return Recorder(STORY["d"], sink)


def hex_color(t: Recorder, code: str, oks: int = 2, first: bool = False) -> Recorder:
    """In a color chooser that is open: # and the code, then Enter to end
    the code and Enter (`oks` in all) to close the chooser and what opened it.
    `first`: in the chooser of the two drawing colors, a click on the
    foreground's square first if the background color is selected (the
    chooser selects the color that was selected last)."""
    chooser = t.d.app.stack.layers[-1]
    if first and chooser.which != 0:
        x0, y0, w, h = chooser.box
        front = [(x, y) for y in range(y0, y0 + h) for x in range(x0, x0 + w) if chooser.sample_part(x, y) == 0]
        xs, ys = sorted(x for x, _ in front), sorted(y for _, y in front)
        t.glide(xs[len(xs) // 2], ys[len(ys) // 2], 500).click().beat(0.5)
    t.key("#").wait(220).type(code, cps=10).beat(0.6)
    return t.key(*["Enter"] * oks, gap=320)


def selected(t: Recorder):
    return t.d.session.selected()[0]


def on(t: Recorder, obj):
    """A pixel of `obj` that a click takes, the nearest to its middle."""
    x, y, w, h = obj.box()
    cx, cy = x + w // 2, y + h // 2
    spots = sorted(((px, py) for py in range(max(0, y), min(180, y + h)) for px in range(max(0, x), min(320, x + w))),
                   key=lambda p: (abs(p[0] - cx) + abs(p[1] - cy), p))
    for px, py in spots:
        hit = t.d.app.editor.hit(px, py)
        if hit is not None and hit.id == obj.id:
            return px, py
    raise AssertionError("no pixel of it can be clicked")


def fill_color(t: Recorder, at, code: str) -> Recorder:
    """Right-click a shape at `at`, Interior > Color..., and the code."""
    t.right_click(*at).beat(0.5)
    t.choose("Interior").beat(0.4)
    t.choose("Color...", across=True).beat(0.8)
    return hex_color(t, code)


def moon_jpeg(size: int = 150) -> bytes:
    """A photograph of the full moon, made up: a lit ball with seas and
    craters, in grays, as a JPEG file."""
    from PIL import Image
    rnd = random.Random(7)
    radius, mid = size * 0.46, size / 2
    seas = [(-0.30, -0.25, 0.34), (0.12, -0.38, 0.26), (-0.42, 0.12, 0.22), (0.30, 0.02, 0.20), (-0.08, 0.22, 0.18)]
    craters = [(rnd.uniform(-0.8, 0.8), rnd.uniform(-0.8, 0.8), rnd.uniform(0.03, 0.09)) for _ in range(26)]
    lx, ly, lz = -0.45, -0.35, 0.82                  # where the sun is
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            u, v = (x + 0.5 - mid) / radius, (y + 0.5 - mid) / radius
            if u * u + v * v >= 1:
                continue
            lit = max(0.0, u * lx + v * ly + math.sqrt(1 - u * u - v * v) * lz)
            a = 0.86
            for sx, sy, sr in seas:
                d = math.hypot(u - sx, v - sy) / (sr * 1.5)
                if d < 1:
                    a -= 0.36 * (1 - d * d)
            for kx, ky, kr in craters:
                d = math.hypot(u - kx, v - ky) / kr
                if d < 1:
                    a += 0.16 * d * d - 0.10 + 0.08 * (u - kx) / kr
                elif d < 1.35:
                    a += 0.10
            a += 0.05 * math.sin(u * 23 + v * 11) * math.sin(v * 17 - u * 7)
            g = int(255 * max(0.0, min(1.0, a * (0.22 + 0.9 * lit))) ** 0.9)
            px[x, y] = (g, g, int(g * 0.97))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92)
    return out.getvalue()


# ---------------------------------------------------------------------------
@scene("dark", "A black screen, a hint, and a right-click")
def dark(sink):
    files = {f"{PICTURES}/moon.jpg": moon_jpeg(),
             f"{PICTURES}/badge.png": png_of_size(48, 64, (70, 90, 120)),
             f"{PICTURES}/lunch.png": png_of_size(160, 120, (150, 110, 60)),
             f"{PICTURES}/whiteboard.png": png_of_size(320, 180, (210, 210, 200))}
    STORY["d"] = Driver(files=files, dirs=[PICTURES, HOME + "/Documents", HOME + "/Downloads"],
                        start=HOME)                             # started from the home folder
    t = go(sink)
    t.note("dark.black", at="mc", more=700)
    t.black(4600)                                   # before the program draws
    t.beat(1.5)                                     # the empty slide and its hint line
    t.glide(170, 100).glide(150, 112, 900)
    t.say("dark.hint", at=(76, 50))
    t.glide(126, 30, 700).right_click().beat(1.5)
    t.say("dark.rightclick", at=(3, 62))          # beside the menu, which opens to the pointer's right
    gx, gy = t.row("Background gradient...")
    t.glide(gx, gy, 700).beat(0.8)
    t.click().beat()


@scene("sky", "A gradient, stop by stop")
def sky(sink):
    t = go(sink)
    t.say("sky.plan")
    t.key("c").beat()
    t.note("sky.hex")
    hex_color(t, NIGHT).beat(2)
    t.key("Down").beat(0.5).key("c").beat(0.5)            # stop 2
    hex_color(t, GLOW).beat(2.5)
    t.key("Up").beat(0.4).key("a").beat(0.4).key("c").beat(0.4)     # a stop after stop 1
    t.note("sky.more")
    hex_color(t, INDIGO).beat(0.5)
    t.key("a").beat(0.4).key("c").beat(0.4)
    hex_color(t, ROSE).beat(2)
    t.key("Enter").beat()
    t.glide(250, 150, 900)
    t.say("sky.done")


@scene("title", "A slide title: typed, then restyled")
def title(sink):
    t = go(sink)
    t.right_click(200, 110).beat()
    t.choose("Title...").beat()
    t.type("Q3 REVIEW", cps=7).beat(0.8)
    t.key("Enter").beat()
    t.glide(150, 60, 600)
    t.say("title.tiny")
    words = t.d.session.deck.slides[0].objects[0]
    t.glide(*on(t, words), 700).right_click().beat()
    t.choose("Text style...").beat()
    t.key("f").beat(1.5)
    t.key("9").beat(0.7)
    t.say("title.font")
    t.key("Enter").beat(0.6)
    t.note("title.big", at=(154, 44))
    t.key("Ctrl+Shift+Right", "Ctrl+Shift+Up", gap=450).beat(0.8)
    t.key("Ctrl+Shift+Right", "Ctrl+Shift+Up", gap=450).beat(5)
    t.key("c").beat()
    hex_color(t, CREAM, oks=3).beat(0.5)
    t.key("Esc").glide(200, 120, 700).beat(2).pause("title.styled")


MOON = 66                  # how big the moon ends up, and where
MOON_AT = (236, 40)


@scene("moon", "A photograph: one bit, shrunk, cut out of its square")
def moon(sink):
    t = go(sink)
    t.glide(36, 150, 700)
    t.key("Ctrl+i").beat()
    t.note("moon.import")
    t.type("P", cps=4).beat(0.6).key("Enter").beat()
    t.type("m", cps=4).beat(2.5).key("Enter").beat(2.5)
    t.key("b").beat(0.5).key("Space").beat()
    t.key("8").beat()                               # 8 bits: 256 grays, to step down from
    t.note("moon.bits")
    for _ in range(7):
        t.key("-").wait(520)
    t.beat(3)
    t.say("moon.dots", at="br")
    t.key("Enter").beat()
    x, y, w, h = selected(t).box()
    t.glide(x + w + 8, y + h + 6, 800).beat(0.5)
    t.note("moon.shrink")
    t.drag((x + w - 1, y + h - 1), (x + MOON - 1, y + MOON - 1), 2600).beat(3.5)
    t.glide(x + 150, y + 22, 600)
    t.key("u").beat(1.2)                            # Select pixels, by color: a photo asks first
    t.say("moon.convert")
    t.key("Enter").beat(1.5)
    t.glide(x + 3, y + 3, 600).click().beat(2)      # the black round the moon
    t.key("Del").beat(1.5)
    t.note("moon.cut")
    t.key("Esc").beat(0.5).key("s").beat(0.5)
    t.drag((x + MOON // 2, y + MOON // 2), (MOON_AT[0] + MOON // 2, MOON_AT[1] + MOON // 2), 1500).beat()
    t.key("Esc").glide(120, 120, 800).beat(3.5).pause("moon.placed")


# The near range, clicked point by point; the far one is its copy, flipped, dithered and moved up.
RANGE = [(0, 150), (34, 132), (72, 148), (112, 124), (146, 144), (190, 118), (226, 146), (270, 130),
         (300, 142), (319, 128), (319, 179), (0, 179)]
FAR = 22                   # how much higher the far range stands
STARS = [(18, 44), (44, 70), (86, 38), (128, 58), (150, 84), (196, 42), (214, 72), (306, 26), (10, 92),
         (228, 24), (70, 98), (176, 66), (312, 84), (108, 82)]


@scene("hills", "Mountains: a polygon, its flipped copy; stars")
def hills(sink):
    t = go(sink)
    t.key("g").beat(0.5)
    t.note("hills.poly", at=(60, 36))
    for p in RANGE:
        t.glide(*p, 260).click().wait(60)
    t.key("Enter").beat()
    t.key("c").beat()                               # its outline: a rim of light
    hex_color(t, HAZE_B).beat(0.5)
    fill_color(t, (60, 164), ROCK).beat(1.5)
    t.key("Ctrl+d").beat()
    t.note("hills.dup", at="bl")
    t.key("Alt+o").beat(0.5)
    t.choose("Transform").beat(0.4)
    t.choose("Flip horizontal", across=True).beat(1.2)
    t.right_click(60, 168).beat(0.5)
    t.choose("Interior").beat(0.4)
    t.choose("Dither...", across=True).beat()
    t.note("hills.dither", at="bl")
    t.key("4").beat(0.8)
    t.key("g").beat(0.5)
    hex_color(t, HAZE_A, oks=2)
    t.key("h").beat(0.5)
    hex_color(t, HAZE_B, oks=2).beat(1.2)
    t.key("Enter").beat()
    t.key("s").beat(0.3)                            # up (and back from where Duplicate put it), then behind
    t.drag((150, 166), (146, 162 - FAR), 1100).beat(0.8)
    t.key("[").beat(1.5).pause("hills.ranges")
    t.key("Esc").glide(170, 60, 700).beat(1.5)
    t.key("p").beat(0.5).key("c").beat()
    hex_color(t, STAR, first=True).beat(0.5)
    t.note("hills.stars", at="bl")
    for p in STARS:
        t.glide(*p, 280).click().wait(80)
    t.key("Esc").key("s").glide(134, 74, 700).beat(3)
    t.say("hills.done", at="bl")


BARS = [(62, 140, 104, 54), (128, 140, 170, 92), (194, 140, 236, 120)]     # each: left, bottom, right, top; falling
LABELS = ["Q1", "Q2", "Q3"]                    # under them, at 2x: 30 pixels wide under 42
SMALL_PRINT = "*BARS ARRANGED FOR MORALE"


@scene("chart", "Slide 2: three bars, falling, labeled; flipped, they rise")
def chart(sink):
    t = go(sink)
    t.key("Ctrl+m").beat()
    t.say("chart.add")
    t.right_click(250, 96).beat(0.6)
    t.choose("Title...").beat(0.6)
    t.type("GROWTH", cps=7).beat(0.6)
    t.key("Enter").beat()
    t.note("chart.title", at="br")
    t.key("r").beat(0.4)
    x0, y0, x1, y1 = BARS[0]
    t.drag((x0, y0), (x1, y1), 1000).beat(0.6)
    middle = ((x0 + x1) // 2, (y0 + y1) // 2)
    fill_color(t, middle, GOLD).beat(0.5)
    t.right_click(*middle).beat(0.5)                # the mountains' dither came along: solid instead
    t.choose("Interior").beat(0.4)
    t.choose("Dither...", across=True).beat(0.8)
    t.key("1").beat(0.5).key("Enter").beat(0.5)
    t.note("chart.q1", at="tr")
    t.beat(2.5)
    t.key("r").beat(0.4)                            # the Rectangle tool returns to Select after each rectangle
    x0, y0, x1, y1 = BARS[1]
    t.drag((x0, y0), (x1, y1), 900)
    t.note("chart.q2", at="tr")
    t.beat(3)
    t.key("r").beat(0.4)
    x0, y0, x1, y1 = BARS[2]
    t.drag((x0, y0), (x1, y1), 900)
    t.note("chart.q3", at="tr")
    t.beat(4)
    t.key("Esc").beat(0.3).key("c").beat(0.8)       # the labels in the title's cream, not the mountains' purple
    hex_color(t, CREAM, first=True).beat(0.4)
    t.key("t").beat(0.3)                            # their labels, under them
    for n, (label, bar) in enumerate(zip(LABELS, BARS)):
        t.glide(bar[0] + 6, bar[1] + 4, 500).click().beat(0.3)
        t.type(label, cps=6).beat(0.4)
        if n == 0:                                  # the title's size is too big for a label: one size down
            t.note("chart.labels", at="tr")
            t.key("Ctrl+Shift+Left", "Ctrl+Shift+Down", gap=400).beat(0.8)
    t.key("Esc").key("Esc").glide(276, 96, 700).beat(1.5)
    t.say("chart.stairs", at="tr")
    t.key("s").beat(0.4)
    t.drag((50, 46), (248, 142), 1300).beat()       # a box round the bars, and not their labels
    t.key("Ctrl+g").beat(1.5)
    t.say("chart.flip", at="tr")
    t.right_click(150, 128).beat(0.6)
    t.choose("Transform").beat(0.5)
    t.choose("Flip horizontal", across=True).beat(2.5).pause("chart.flipped")
    t.key("Esc").glide(280, 100, 600)
    t.say("chart.growth", at="tr")
    t.key("l").beat(0.4)
    t.drag((46, 84), (256, 33), 1300).beat(0.5)
    t.right_click(151, 58).beat(0.6)
    t.choose("Line...").beat()
    t.note("chart.arrow")
    t.key("Right", "Right", gap=350).beat(0.7)       # width 3
    t.key("Down", "Down", gap=350).beat(0.4).key("Right").beat(1.2)
    t.key("Enter").beat(2.5).pause("chart.arrowed")
    t.key("t").glide(8, 165, 800).click().beat(0.4)
    t.type(SMALL_PRINT[:5], cps=6).beat(0.6)
    t.say("chart.confess")
    t.key("Ctrl+Shift+Left", "Ctrl+Shift+Down", gap=380).beat(0.8)
    t.type(SMALL_PRINT[5:], cps=11).beat(0.6)
    t.key("Esc").beat(0.5)
    t.glide(*on(t, selected(t)), 500).right_click().beat(0.6)
    t.choose("Text style...").beat(0.6)
    t.key("f").beat(0.8).key("1").beat(0.8).key("Enter").beat(0.5).key("Enter").beat(0.5)
    t.key("Esc").key("s").glide(280, 110, 700).beat(1.5)
    t.say("chart.legal", at="tr")


# What is drawn zoomed in is given in pixels of its own, from a corner on the slide: the tile from
# TILE, in the plain navy at the top of the sky, and the robot from ROBOT, where it is to stay.
TILE = (152, 1)            # the tile's top-left corner: 16x16, a line down its left and along its foot
ROBOT = (112, 57)          # column 0 is the robot's left ear, row 0 the top of its head's box less the antenna
HEAD = [(2, 3), (13, 3), (14, 4), (14, 11), (13, 12), (2, 12), (1, 11), (1, 4)]
ZOOM = 8
GROWN = 6                  # how many times its size the robot ends up
UNDER = (3, 148)           # where a thought of two lines is clear of the robot and its frame bar
GRID_INK, GRID_PAPER = "2A3A7A", "101840"
BRAND = ROSE               # what the robot's teal becomes


def spot(t: Recorder, x: int, y: int, of=None):
    """The screen pixel in the middle of pixel (x, y) of the robot (or of
    what starts at `of`), at the zoom in force."""
    ox, oy = of or ROBOT
    return t.d.app.editor.view.pt(ox + x, oy + y)


def pen(t: Recorder, pixels, ms: int = 95, of=None) -> Recorder:
    """A stroke through these pixels of the robot, `ms` a pixel."""
    way = [spot(t, *p, of=of) for p in pixels]
    t.glide(*way[0]).wait(120)
    t.d.down(*way[0])
    t.wait(90)
    for (ax, ay), (bx, by), p in zip(pixels, pixels[1:], way[1:]):
        t.glide(*p, ms * max(abs(bx - ax), abs(by - ay)))
    t.wait(90)
    t.d.up(*way[-1])
    return t.wait(120)


def dab(t: Recorder, x: int, y: int, ctrl: bool = False, of=None) -> Recorder:
    """A click on the robot's pixel (x, y); with Ctrl, it takes the color there."""
    p = spot(t, x, y, of=of)
    t.glide(*p).wait(150)
    if ctrl:
        t.d.move(*p, ctrl=True)
        t.wait(450)
    t.d.down(*p, ctrl=ctrl)
    t.d.up(*p)
    return t.wait(200)


def wheel(t: Recorder, notches: int, every: int = 170) -> Recorder:
    x, y = t.pointer
    for _ in range(abs(notches)):
        t.d.wheel(x, y, -1 if notches < 0 else 1)
        t.wait(every)
    return t


def tiled(t: Recorder) -> Recorder:
    """Tools > Tiled, on or off. A click on an on/off entry leaves the menu
    open, so a tap of Alt closes it."""
    t.key("Alt+t").beat(0.7)
    return t.choose("Tiled").beat(0.3).key("Alt")


@scene("grid", "Slide 3: a tile, drawn Tiled, becomes its background")
def grid(sink):
    t = go(sink)
    t.key("Ctrl+m").beat()
    t.say("robot.add")
    t.key("p").beat(0.4)
    t.glide(160, 2, 800).beat(0.5)
    t.note("robot.zoom")
    wheel(t, -(ZOOM - 1)).beat(2.5)
    t.key("c").beat(0.8)
    hex_color(t, GRID_INK, first=True).beat(0.5)
    t.note("grid.plan", at="bl")
    pen(t, [(0, 0), (0, 15), (15, 15)], ms=70, of=TILE).beat(2)     # down its left side and along its foot
    tiled(t).beat(2).pause("grid.tiled")            # it shows repeated all round itself
    t.note("grid.wrap", at="bl")
    t.key("+", "+").beat(0.5)                       # a 3x3 tip
    dab(t, 0, 15, of=TILE).beat(2.5)                # one dot on its corner is a dot on all four
    t.key("-", "-").beat(0.4)
    t.key("f").beat(0.5).key("c").beat(0.8)
    hex_color(t, GRID_PAPER, first=True).beat(0.4)
    dab(t, 8, 7, of=TILE).beat(2)
    t.key("Alt+f").beat(0.7)
    t.choose("Export").beat(0.5)
    t.choose("Selection as image...", across=True).beat(1.2)
    t.key(*["Backspace"] * len("untitled-image"), gap=50).beat(0.3)
    t.type("grid", cps=6).beat()
    t.key("Enter").beat()
    tiled(t).beat(0.5)                              # off again: the robot is no tile
    t.key("s").beat(0.4).key("Del").beat(0.6)
    wheel(t, ZOOM - 1).beat(0.6)
    t.glide(150, 100, 600).right_click().beat(0.8)
    t.choose("Background image...").beat(2)         # the list opens where the moon was: up a folder
    t.key("Enter").beat(1.5)
    t.type("g", cps=4).beat(2.5).key("Enter").beat(1.5)
    t.glide(250, 60, 700)
    t.say("grid.done")


@scene("robot", "A robot: mirrored, filled, made to blink, recolored, slowed")
def robot(sink):
    t = go(sink)
    t.key("p").beat(0.4)
    t.glide(114, 61, 700).beat(0.4)
    wheel(t, -(ZOOM - 1)).beat()
    t.key("c").beat(0.8)
    hex_color(t, STAR, first=True).beat(0.5)
    pen(t, HEAD).beat(0.6)
    t.key("+", "+").beat(0.5)                       # a 3x3 tip: one click makes one eye
    dab(t, 4, 7).beat(0.3)
    dab(t, 11, 8).beat(0.6)                         # the other one, a row low
    t.glide(*spot(t, 8, 15), 500)
    t.say("robot.eyes")
    t.key("Ctrl+z", "Ctrl+z", gap=450).beat()
    t.key("?").beat(1.5).key("/").beat()
    t.note("robot.search", at=(7, 156), ms=3900)    # under the search box
    t.type("symmetry", cps=5).beat(4.5)
    t.unsay().key("Enter").beat(7).pause("robot.help")    # the topic it found: Mirror
    t.key("Esc", "Esc", "Esc", gap=380).beat(0.5)
    t.key("Alt+t").beat(0.7)
    t.choose("Mirror").beat(0.5)
    t.choose("Horizontal", across=True).beat(0.5)
    t.key("Alt").beat(1)                            # the menu stays open after a click on Horizontal
    dab(t, 4, 7).beat(0.8)                          # both eyes at once
    t.note("robot.mirror", at="bl")
    dab(t, 7, -1).beat(0.4)                         # the antenna's ball
    t.key("-", "-").beat(0.4)
    pen(t, [(7, 1), (7, 2)]).beat(0.2)              # its stem
    pen(t, [(0, 7), (0, 8)]).beat(0.2)              # ears
    pen(t, [(5, 10), (7, 10)]).beat(2.5)            # a mouth
    t.key("f").beat(0.5).key("c").beat(0.8)
    hex_color(t, TEAL, first=True).beat(0.4)
    dab(t, 3, 5).beat(0.5)
    t.note("robot.fill", at="bl")
    t.key("c").beat(0.8)
    hex_color(t, GOLD, first=True).beat(0.4)
    dab(t, 4, 7).beat(0.3)
    dab(t, 7, -1).beat(3).pause("robot.colored")
    t.key("Alt+o").beat(0.7)
    t.choose("Image").beat(0.5)
    t.choose("Add frame", across=True).beat(1.5)
    t.glide(*spot(t, 18, 6), 500)
    t.say("robot.frame", at=UNDER)
    t.key("p").beat(0.4)
    dab(t, 3, 5, ctrl=True)                         # take the teal
    t.note("robot.shut", at=UNDER)
    pen(t, [(3, 6), (5, 6)]).beat(0.2)              # and draw the eyes nearly shut
    pen(t, [(3, 7), (5, 7)]).beat(5)
    t.glide(*spot(t, 19, 4), 500)
    t.hold("Space").wait(900)
    t.note("robot.strobe", at="bl")
    t.wait(4700)
    t.release("Space").beat()
    t.key(",").beat(0.8)                            # back to frame 1
    t.key("Alt+o").beat(0.6)
    t.choose("Image").beat(0.4)
    t.choose("Frames", across=True).beat(0.4)
    t.choose("Frame time...", across=True).beat(0.8)
    t.key("Backspace", "Backspace", "Backspace", gap=90).beat(0.3)
    t.type("1400", cps=6).beat(0.6)
    t.key("Enter").beat(0.8)
    t.hold("Space").wait(700)
    t.note("robot.time", at="bl")
    t.wait(5200)
    t.release("Space").beat()
    t.key("Alt+o").beat(0.6)                        # his teal, in both frames, for another color
    t.choose("Image").beat(0.4)
    t.choose("Replace color...", across=True).beat(1.5)
    t.note("robot.brand", at=UNDER)
    t.key("p", "t", "Space").beat(0.8)              # Preview, then the chooser for To
    hex_color(t, BRAND).beat(2.5)
    t.key("Enter").beat(2.5).pause("robot.branded")
    t.key("Esc").beat(0.6)
    wheel(t, ZOOM - 1).beat()
    t.key("s").beat(0.4)
    x, y, w, h = selected(t).box()
    t.note("robot.grow")
    t.drag((x + w - 1, y + h - 1), (x + GROWN * w - 1, y + GROWN * h - 1), 2800).beat(3.5)
    x, y, w, h = selected(t).box()
    t.right_click(x + w // 2, y + h // 3).beat(0.6)    # how the slide plays him
    t.choose("Image").beat(0.5)
    t.choose("GIF playback...", across=True).beat(1.5)
    t.key("p").beat(0.5).key("Right").beat(1.5)     # Once
    t.say("robot.once")
    t.key("Left").beat(0.8)                         # Loop again
    t.key("-").beat(1.2)                            # and half the speed
    t.say("robot.slow", more=1500)
    t.key("t").beat(0.5).key("Right").beat(1.2)     # Start: Click 1, in present mode
    t.say("robot.cue")
    t.key("Enter").beat(0.8)
    t.key("Esc").beat(0.3)
    t.right_click(40, 100).beat(0.6)
    t.choose("Title...").beat(0.6)
    t.type("AI STRATEGY", cps=7).beat(0.6)
    t.key("Enter").beat()
    t.glide(266, 150, 700).beat(2)
    t.say("robot.title", at=UNDER)
    words = [o for o in t.d.session.deck.slides[2].objects if o.KIND == "TEXT"][0]
    t.glide(*on(t, words), 700).click().beat(0.6)
    t.key("Enter").beat(0.8)                        # typing in it again, at its end
    t.key("F2").beat(1.5)                           # every character its font has
    t.note("robot.copy", at=UNDER)
    t.key("Right", "Right", gap=500).beat()         # to the copyright sign
    t.key("Enter").beat(1.2)
    t.key("Esc").beat(0.5).key("Esc").beat(0.5).key("Esc")
    t.glide(266, 150, 700).beat(6).pause("robot.done")


@scene("show", "A transition each, the slide list, and presenting")
def show(sink):
    t = go(sink)
    t.key("Tab").beat(1.5)
    t.say("show.list")
    t.key("Home").beat(0.6).key("n").beat().key("p").beat()      # slide 1 leaves by Push (N: Transition)
    t.key("Down").beat(0.5).key("n").beat().key("b").beat(1.5)   # slide 2 by Blinds
    t.pause("show.transitions")
    t.key("Esc").beat(0.5)
    t.key("F5").beat(2.5)
    t.say("show.present")
    t.key("?").beat(2)                              # the card of present mode's keys
    t.say("show.card", at=(3, 124))
    t.key("?").beat()
    t.key("Right").beat(2.5)
    t.say("show.chart", at=(4, 36))           # clear of the bars, their labels and the small print
    t.key("Right").beat(2.5)                        # the robot waits on his first frame
    t.key("Right").beat(1.5)                        # his cue: he starts blinking
    t.say("show.robot", at=UNDER, more=2500)
    t.beat()


@scene("end", "Saved, exported; the hero")
def end(sink):
    t = go(sink)
    t.key("Esc").beat()
    t.key("Ctrl+s").beat()
    t.key(*["Backspace"] * len("untitled"), gap=60).beat(0.3)
    t.type("q3-review-final-v2", cps=7).beat(0.5)
    t.note("end.save", at=UNDER)
    t.wait(3600).key("Enter").beat(1.5)
    t.key("Alt+f").beat(0.7)
    t.choose("Export").beat(0.5)
    t.choose("Deck as HTML...", across=True).beat(1.2)
    t.note("end.html", at=UNDER)
    t.wait(5200).key("Enter").beat(1.5)
    t.glide(250, 130, 900)
    t.say("end.hero", at=UNDER)
    t.say("end.next", at=UNDER, more=1500)
    t.beat(2).pause("end.last")
