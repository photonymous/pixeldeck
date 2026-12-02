#!/usr/bin/env python3
"""The engine that renders the movies of Pixel Deck: the real program,
driven by real input, with notes over it drawn the way Pixel Deck draws.

A movie is a folder beside this file holding two files:

    <movie>/scenes.py   what happens: scenes registered with @scene, each
                        driving the program through a Recorder
    <movie>/notes.txt   what the notes say, each under its name; scenes
                        refer to a note by name, never by its words. It
                        also holds the movie's pacing (below): the one
                        file to edit to change the words or the timing

The Makefile here runs everything (`make help`); underneath it is

    python3 movies/engine.py <movie>                     the whole movie: out/<movie>.mp4
    python3 movies/engine.py <movie> <scene>             one scene: a video and a contact sheet
    python3 movies/engine.py <movie> <scene> --at 1000,2500   stills, side by side at 3x
    python3 movies/engine.py <movie> --list              its scenes, in order
    python3 movies/engine.py <movie> --check             its notes and scenes agree, and fit
    python3 movies/engine.py <movie> --notes             every note in place: out/<movie>-notes.png
    python3 movies/engine.py <movie> --script            the movie as a script to read: out/<movie>-script.txt

The program runs headless (devtools/driver.py) on its own clock, 30 frames a
second. Every frame of the video is a 320x180 frame: what the program
draws, pointer included, and on it the movie's own marks, drawn with the
program's own widgets, font and colors, at the program's own pixels:

- a note: a panel framed in the yellow of a help box, its words in the
  interface's font with keys in yellow (as every hint line writes them),
  and a stepped tail toward what it is about;
- a tag beside the pointer naming the keys just pressed, or a right-click
  or a notch of the wheel: the tag the program shows while dragging.

Nothing moves by itself: a note or a tag is there or it is not, as a menu
is. Scenes are joined by the program's own Dissolve, or by a cut when the
next one starts on the same picture. ffmpeg enlarges each frame six times,
nearest neighbor, to 1920x1080.

Pacing is set in notes.txt, without touching a scene:

    reading: 17 characters a second     before the first note: how long a
    beat: 0.45s                         note stays up, and how long a beat
                                        is (every pause in the scenes is
                                        counted in beats)

    == moon.dots
    # On screen: ...
    +3.1s                    before the words: wait 3.1 s, then show the note
    Black dots, white dots,
    still the moon.
    +1.5s                    after the words: the note stays up 1.5 s longer,
                             and everything waits meanwhile

    == sky.built             a pause: a name with no words, at a moment a
    # On screen: ...         scene marks with t.pause("sky.built"), where
    +2s                      something has just finished and nothing is said

Times add to what is there; a time is `+` and seconds (`+2s`, `+0.5s`).
`make script` lists every note and pause with when it comes and the time
added to it, to find the name of a moment seen in the video.

Each scene starts from its own set-up, so one scene can be rendered,
looked at and changed without the others. Needs ffmpeg; Pillow only for
the contact sheets and stills.
"""

from __future__ import annotations

import importlib.util
import math
import os
import re
import subprocess
import sys
import textwrap
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from pixeldeck.pixels.surface import Surface  # noqa: E402
from pixeldeck.present import transitions  # noqa: E402
from pixeldeck.ui import theme as T  # noqa: E402
from pixeldeck.ui import widgets  # noqa: E402
from pixeldeck.ui.menu import park_point  # noqa: E402
from devtools.driver import Driver  # noqa: E402
from devtools.runs import runs  # noqa: E402

OUT = os.path.join(HERE, "out")
FPS = 30
W, H = 320, 180
SCALE = 6                  # 320x180 -> 1920x1080
JOIN = "dissolve"          # how one scene gives way to the next
TAG_MS = 1000              # how long a tag stays after the keys are let go
MAX_LINES = 3              # the most lines a note may have


def ease(u: float) -> float:
    """Slow, fast, slow: how a hand moves a mouse."""
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def reading_ms(text: str, cps: float = 15.4) -> int:
    """Time to read a note: a second to notice it, then `cps` characters
    a second (about 15 unless the movie says otherwise)."""
    return 1000 + int(1000 / cps * len(text.replace("*", "").replace("\n", " ")))


# ---------------------------------------------------------------------------
# A movie: its scenes and its notes
# ---------------------------------------------------------------------------
@dataclass
class Scene:
    name: str
    title: str
    run: Callable[[Callable], None]       # makes a driver, a Recorder on it, and plays


@dataclass
class Movie:
    name: str
    scenes: List[Scene] = field(default_factory=list)
    notes: Dict[str, str] = field(default_factory=dict)     # name -> text
    comments: Dict[str, str] = field(default_factory=dict)  # name -> its comment lines, joined
    look: str = "note"         # how its notes are drawn: "note" (a yellow panel) or "thought" (a bubble)
    tags: bool = True          # whether a tag by the pointer names the keys pressed
    max_lines: int = MAX_LINES
    chained: bool = False      # whether each scene carries on from the one before
    beat_ms: int = 600         # a beat, the pause for the eye after something happens
    read_cps: float = 15.4     # how fast its notes are read, in characters a second
    before: Dict[str, int] = field(default_factory=dict)    # name -> ms to wait before the note shows
    hold: Dict[str, int] = field(default_factory=dict)      # name -> ms more the note stays up, all waiting
    pace: Dict[str, float] = field(default_factory=dict)    # "reading", "beat": as notes.txt gives them
    faults: List[str] = field(default_factory=list)         # what is wrong in notes.txt's timing lines


MOVIE = Movie("")          # the movie being made; its scenes.py registers here

# What a chained movie's scenes share: its scenes.py keeps the driver here
# (STORY["d"] = Driver(...)) in its first scene, and the later scenes take
# it up again. Emptied whenever a movie is loaded or played from its start.
STORY: Dict[str, object] = {}


def settings(look: str = "note", tags: bool = True, max_lines: int = MAX_LINES,
             chained: bool = False, beat_ms: int = 600, read_cps: float = 15.4) -> None:
    """How this movie differs from the tour, called once at the top of its
    scenes.py:

    look      "note": a yellow panel with a tail (the tour); "thought": a
              thought bubble whose trail of dots leads to the pointer, the
              person whose thoughts they are
    tags      False: no tag by the pointer naming keys, right-clicks or the
              wheel; nothing over the program but the notes
    max_lines the most lines a note may have
    chained   True: each scene carries on from where the one before left
              the program, with the same driver (see `story` below);
              rendering one scene alone first plays the ones before it,
              unseen
    beat_ms   how long a beat is (t.beat()): the movie's pace
    read_cps  how fast a note is read: it stays a second, then this many
              characters a second

    The last two are better given in the movie's notes.txt (`beat: 0.45s`,
    `reading: 17 characters a second`), where they can be changed without
    opening the scenes; what notes.txt says wins."""
    if look not in ("note", "thought"):
        raise SystemExit(f"settings: look is 'note' or 'thought', not {look!r}")
    MOVIE.look, MOVIE.tags, MOVIE.max_lines, MOVIE.chained = look, tags, max_lines, chained
    MOVIE.beat_ms, MOVIE.read_cps = beat_ms, read_cps


def scene(name: str, title: str = ""):
    def wrap(fn):
        MOVIE.scenes.append(Scene(name, title or name, fn))
        return fn
    return wrap


TIME_LINE = re.compile(r"^\+\s*(\d+(?:\.\d+)?)\s*(?:s|sec|secs|seconds?)?$")
TIME_LIKE = re.compile(r"^[+-]\s*\.?\d")      # meant as a time, whether or not it can be read as one
PACE_LINE = re.compile(r"^(reading|beat)\s*:\s*(\d+(?:\.\d+)?)(?![\d.])")


def read_notes(path: str, comments: Optional[Dict[str, str]] = None, movie: Optional["Movie"] = None
               ) -> Dict[str, str]:
    """A notes file: each note is a line `== name`, then comment lines
    starting with #, then its text, up to the next `== `. Lines starting
    with # before the first note are the file's own comments. Each note's
    comment lines go into `comments`, if given.

    Its pacing goes into `movie`, if given. A line that is only a time
    (`+2s`, `+0.5s`) is no text: before a note's text it is time to wait
    before the note shows (movie.before), after its text it is time the
    note stays up longer (movie.hold); a note with times and no text is a
    pause, and its times are one wait. Before the first note, `reading: 17
    characters a second` and `beat: 0.45s` set the movie's pace
    (movie.pace). What cannot be read is told in movie.faults."""
    notes: Dict[str, str] = {}
    name, lines = None, []           # the note being read: its lines, each (text, ms or None)

    def fault(text: str) -> None:
        if movie is not None:
            movie.faults.append(text)

    def done():
        if name is None:
            return
        while lines and not lines[-1][0].strip():
            lines.pop()
        while lines and not lines[0][0].strip():
            lines.pop(0)
        words = [n for n, (text, ms) in enumerate(lines) if ms is None and text.strip()]
        before = hold = 0
        for n, (text, ms) in enumerate(lines):
            if ms is None:
                continue
            if not words or n < words[0]:
                before += ms
            elif n > words[-1]:
                hold += ms
            else:
                fault(f"{name}: the time {text.strip()!r} is in the middle of the words; put it "
                      f"before them (a wait before the note) or after them (the note stays longer)")
        kept = [text for text, ms in lines if ms is None]
        while kept and not kept[-1].strip():
            kept.pop()
        while kept and not kept[0].strip():
            kept.pop(0)
        notes[name] = "\n".join(line.rstrip() for line in kept)
        if movie is not None:
            movie.before[name], movie.hold[name] = before, hold

    with open(path, encoding="utf-8") as fp:
        for raw in fp:
            line = raw.rstrip("\n")
            if line.startswith("== "):
                done()
                name, lines = line[3:].strip(), []
                if name in notes:
                    raise SystemExit(f"{path}: the note {name!r} is there twice")
            elif line.startswith("#"):
                if name is not None and comments is not None:
                    said = line[1:].strip()
                    comments[name] = f"{comments[name]} {said}".strip() if name in comments else said
            elif name is None:
                found = PACE_LINE.match(line.strip())
                if found and movie is not None:
                    movie.pace[found.group(1)] = float(found.group(2))
                elif line.strip():
                    fault(f"before the first note, {line.strip()!r} is neither a comment (#), "
                          f"`reading: 17 characters a second` nor `beat: 0.45s`")
            else:
                timed = TIME_LINE.match(line.strip())
                if timed:
                    lines.append((line, int(round(float(timed.group(1)) * 1000))))
                else:
                    if TIME_LIKE.match(line.strip()):
                        fault(f"{name}: {line.strip()!r} looks like a time but is not one; "
                              f"a time is + and seconds, as +2s or +0.5s (times only add)")
                    lines.append((line, None))
    done()
    return notes


def load(name: str) -> Movie:
    """The movie in the folder `name`: its notes read, its scenes registered."""
    folder = os.path.join(HERE, name)
    scenes_py = os.path.join(folder, "scenes.py")
    if not os.path.exists(scenes_py):
        found = ", ".join(movies()) or "none"
        raise SystemExit(f"no movie {name!r} (a movie is a folder with scenes.py); movies: {found}")
    MOVIE.name = name
    MOVIE.scenes.clear()
    MOVIE.comments = {}
    MOVIE.look, MOVIE.tags, MOVIE.max_lines, MOVIE.chained = "note", True, MAX_LINES, False
    MOVIE.beat_ms, MOVIE.read_cps = 600, 15.4
    MOVIE.before, MOVIE.hold, MOVIE.pace, MOVIE.faults = {}, {}, {}, []
    STORY.clear()
    notes_txt = os.path.join(folder, "notes.txt")
    MOVIE.notes = read_notes(notes_txt, MOVIE.comments, MOVIE) if os.path.exists(notes_txt) else {}
    spec = importlib.util.spec_from_file_location(f"movie_{name}", scenes_py)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if "beat" in MOVIE.pace:              # notes.txt wins over settings() in scenes.py
        MOVIE.beat_ms = int(round(MOVIE.pace["beat"] * 1000))
        if MOVIE.beat_ms <= 0:
            raise SystemExit(f"{notes_txt}: beat: needs seconds, more than 0 (as `beat: 0.45s`)")
    if "reading" in MOVIE.pace:
        MOVIE.read_cps = MOVIE.pace["reading"]
        if MOVIE.read_cps <= 0:
            raise SystemExit(f"{notes_txt}: reading: needs characters a second, more than 0")
    return MOVIE


def movies() -> List[str]:
    return sorted(d for d in os.listdir(HERE) if os.path.exists(os.path.join(HERE, d, "scenes.py")))


# ---------------------------------------------------------------------------
# Notes on the screen
# ---------------------------------------------------------------------------
def note_size(text: str, look: str = "note") -> Tuple[int, int]:
    """The size of a note saying `text`: a panel's, or a whole thought
    bubble's with its bumps (not its trail)."""
    lines = text.split("\n")
    w = max(widgets.text_w(line.replace("*", "")) for line in lines)
    if look == "thought":
        return w + 2 * (BUBBLE_PAD_X + BUMP), len(lines) * T.ROW_H + 2 * (BUBBLE_PAD_Y + BUMP) - 1
    return w + 9, len(lines) * T.ROW_H + 3


@dataclass
class Note:
    """The note `name` saying `text`, at `at` (its top-left corner), with a
    tail to `to` if given, from `start` ms to `end` ms. A thought (`look`
    "thought") has no tail but a trail of dots to the pointer."""
    name: str
    text: str
    at: Tuple[int, int]
    to: Optional[Tuple[int, int]]
    start: int
    end: int
    look: str = "note"

    def box(self):
        """Where it is drawn: at `at`, nudged onto the screen as the
        program nudges its pop-ups."""
        w, h = note_size(self.text, self.look)
        x, y = widgets.fit(self.at[0], self.at[1], w, h)
        return (x, y, w, h)

    def overflow(self) -> int:
        """How many pixels it would stick out past the screen's edge at
        `at`, and be pushed back by: 0 when it fits where it was put."""
        w, h = note_size(self.text, self.look)
        x, y = self.at
        return max(0, x + w + 1 - W, y + h + 1 - H, -x, -y)

    def draw(self, c: Surface, now: int, pointer: Optional[Tuple[int, int]] = None) -> None:
        if not self.start <= now < self.end:
            return
        if self.look == "thought":
            thought(c, self.box(), self.text, pointer)
            return
        x, y, w, h = self.box()
        font = T.uifont()
        widgets.panel(c, x, y, w, h)
        c.frame(x - 1, y - 1, w + 2, h + 2, T.HOT)
        if self.to is not None:
            tail(c, (x, y, w, h), self.to)
        ty = y + 2
        for line in self.text.split("\n"):
            tx = x + 5
            for part, hot in runs(line):
                c.text(tx, ty, part, font, T.HOT if hot else T.TEXT)
                tx += widgets.text_w(part)
            ty += T.ROW_H


# ---------------------------------------------------------------------------
# Thought bubbles
# ---------------------------------------------------------------------------
# A thought is a white cloud with a dark outline, its words dark, *marked*
# words blue (emphasis: a thought has no keys to mark), and a trail of
# three shrinking dots from the cloud toward the pointer, which stands for
# the person thinking: the trail follows it, as eyes follow a hand.
PAPER = (250, 248, 240)
INK = (24, 20, 40)
STRESS = (36, 92, 196)
BUMP = 5                   # how far the cloud's bumps stand out from its body
BUMP_GAP = 10              # how far apart the bumps are, along each side
BUBBLE_PAD_X, BUBBLE_PAD_Y = 4, 2     # the body's margin round the words
TRAIL = ((6, 3.4), (15, 2.4), (22, 1.4))   # each dot: (distance from the cloud, radius)


def disc(cx: float, cy: float, r: float):
    """The pixels of a filled circle of radius r about (cx, cy)."""
    out = set()
    for y in range(math.floor(cy - r), math.ceil(cy + r) + 1):
        for x in range(math.floor(cx - r), math.ceil(cx + r) + 1):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r + 0.5:
                out.add((x, y))
    return out


def blob(c: Surface, mask) -> None:
    """Paint a shape: paper inside, a 1 px outline of ink just outside."""
    for x, y in mask:
        c.put(x, y, PAPER)
    for x, y in mask:
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) not in mask:
                c.put(nx, ny, INK)


def cloud_mask(box):
    """The cloud filling `box`: a body inset by BUMP, with round bumps
    standing out of it along every side and at the corners."""
    x, y, w, h = box
    bx, by, bw, bh = x + BUMP, y + BUMP, w - 2 * BUMP, h - 2 * BUMP
    mask = {(px, py) for py in range(by, by + bh) for px in range(bx, bx + bw)}
    r = BUMP + 0.6

    def along(a0, length):
        n = max(1, round((length - 1) / BUMP_GAP))
        return [a0 + (length - 1) * k / n for k in range(n + 1)]
    for px in along(bx + 1, bw - 2):
        mask |= disc(px, by + 1, r) | disc(px, by + bh - 2, r)
    for py in along(by + 1, bh - 2):
        mask |= disc(bx + 1, py, r) | disc(bx + bw - 2, py, r)
    return {(px, py) for px, py in mask if x <= px < x + w and y <= py < y + h}


def thought(c: Surface, box, text: str, pointer: Optional[Tuple[int, int]]) -> None:
    x, y, w, h = box
    if pointer is not None:
        px, py = pointer
        cx, cy = x + w / 2, y + h / 2
        # where the line from the cloud's middle to the pointer leaves the cloud's box
        dx, dy = px - cx, py - cy
        dist = math.hypot(dx, dy)
        if dist > 0:
            ux, uy = dx / dist, dy / dist
            exit_t = min((w / 2) / abs(ux) if ux else 1e9, (h / 2) / abs(uy) if uy else 1e9)
            ex, ey = cx + ux * exit_t, cy + uy * exit_t
            room = math.hypot(px - ex, py - ey)
            for gap, radius in TRAIL:
                if gap + radius + 7 <= room:      # never on top of the pointer
                    blob(c, disc(ex + ux * gap, ey + uy * gap, radius))
    blob(c, cloud_mask(box))
    font = T.uifont()
    ty = y + BUMP + BUBBLE_PAD_Y
    for line in text.split("\n"):
        tx = x + BUMP + BUBBLE_PAD_X
        for part, stressed in runs(line):
            c.text(tx, ty, part, font, STRESS if stressed else INK)
            tx += widgets.text_w(part)
        ty += T.ROW_H


def tail(c: Surface, box, to) -> None:
    """A stepped tail from the note's nearest edge to the point `to`: the
    panel's color inside, the note's yellow at its edges, narrowing from 7
    pixels at the note to 1 at the point."""
    x, y, w, h = box
    tx, ty = to
    if ty >= y + h + 1:
        side = "s"
    elif ty < y - 1:
        side = "n"
    elif tx >= x + w:
        side = "e"
    else:
        side = "w"
    if side in "ns":
        edge = y + h if side == "s" else y - 1
        base = min(max(tx, x + 6), x + w - 7)
        length = abs(ty - edge)
        step = 1 if side == "s" else -1

        def put(along, away, color):
            c.put(along, edge + step * away, color)
        target = tx
    else:
        edge = x + w if side == "e" else x - 1
        base = min(max(ty, y + 5), y + h - 6)
        length = abs(tx - edge)
        step = 1 if side == "e" else -1

        def put(along, away, color):
            c.put(edge + step * away, along, color)
        target = ty
    half0 = 3
    for r in range(-1, length):
        u = max(0, r) / max(1, length)
        mid = round(base + (target - base) * u)
        half = round(half0 * (1 - u))
        if r == -1:      # the note's own border, opened where the tail joins it
            for a in range(mid - half + 1, mid + half):
                put(a, -1, T.BG)
                put(a, -2, T.BG)
            continue
        for a in range(mid - half, mid + half + 1):
            put(a, r, T.BG)
        put(mid - half - 1, r, T.HOT)
        put(mid + half + 1, r, T.HOT)
    put(target, length, T.HOT)


# ---------------------------------------------------------------------------
# The Recorder: the program, a clock, and what is drawn over it
# ---------------------------------------------------------------------------
class Recorder:
    """What a scene drives: it gives the program input as a hand would,
    puts notes and tags over its frames, and hands every frame to `sink`."""

    # Where the pointer was at the end of the scene before, when scenes are
    # rendered one after another: a scene's first move starts there, so the
    # pointer does not jump from one scene to the next.
    handoff: Optional[Tuple[int, int]] = None
    # Told of each note as it is put up, and of each frame (for --check and
    # --notes): an object with note(scene, note) and frame(scene, surface,
    # notes showing), or None.
    watcher = None
    scene_name = ""

    def __init__(self, driver: Driver, sink: Callable[[Surface, int], None]):
        self.d = driver
        self.sink = sink
        self.frame_no = 0
        self.notes: List[Note] = []
        self.tag: Optional[Tuple[str, int, int]] = None     # (text, from, until)
        self.pointer: Optional[Tuple[int, int]] = None
        self.entry = Recorder.handoff
        self.t0 = driver.now           # the program's clock goes on from where it was (chained scenes)

    # -- the clock --------------------------------------------------------------------
    @property
    def now(self) -> int:
        """ms since the scene began."""
        return self.frame_no * 1000 // FPS

    def _frame(self, picture: Optional[Surface] = None) -> None:
        self.d.at(self.t0 + self.now)
        c = (picture or self.d.app.frame()).copy()
        showing = [n for n in self.notes if n.start <= self.now < n.end]
        for n in showing:
            n.draw(c, self.now, self.pointer)
        self._draw_tag(c)
        if Recorder.watcher is not None:
            Recorder.watcher.frame(Recorder.scene_name, c, showing)
        self.sink(c, self.now)
        self.frame_no += 1
        Recorder.handoff = self.pointer

    def wait(self, ms: int) -> "Recorder":
        end = self.now + ms
        while self.now < end:
            self._frame()
        return self

    def black(self, ms: int) -> "Recorder":
        """A black screen for `ms`, the program's clock running beneath it
        (and any note showing over it)."""
        end = self.now + ms
        while self.now < end:
            self._frame(Surface(W, H))
        return self

    def beat(self, n: float = 1) -> "Recorder":
        """A pause for the eye: to see what just happened."""
        return self.wait(int(MOVIE.beat_ms * n))

    # -- notes ------------------------------------------------------------------------
    def note(self, name: str, at=None, to: Optional[Tuple[int, int]] = None,
             ms: Optional[int] = None, after: int = 0, more: int = 0) -> "Recorder":
        """The note `name` (its words are in the movie's notes.txt), from
        `after` ms from now, for `ms` (without, a time to read it, and `more`
        ms on top). Takes no time: what happens next happens under it. A
        note it would overlap goes when it comes.

        `at` is its top-left corner (x, y); or a place by name: "tl", "tc",
        "tr" along the top, "ml", "mc", "mr" across the middle, "bl", "bc",
        "br" along the bottom; or None, the place of those farthest from the
        pointer and clear of what the program has open (menus, boxes) and of
        what is selected.

        The pacing notes.txt gives it: a time before its words is waited
        first, and a time after them is added to how long it stays, while
        everything waits (so what was to happen under it happens as much
        later)."""
        text = MOVIE.notes.get(name)
        if text is None:
            if Recorder.watcher is None:
                raise SystemExit(f"{MOVIE.name}/notes.txt has no note {name!r}")
            text = f"<{name}?>"
        elif not text.strip():
            if Recorder.watcher is None:
                raise SystemExit(f"{MOVIE.name}/notes.txt: {name!r} has no words (it is used as a note)")
            text = f"<{name}: no words>"
        self.wait(MOVIE.before.get(name, 0))
        hold = MOVIE.hold.get(name, 0)
        s = self.now + after
        if not isinstance(at, tuple):
            at = self.place(note_size(text, MOVIE.look), at)
        n = Note(name, text, at, to, s, s + (ms or reading_ms(text, MOVIE.read_cps) + more) + hold, MOVIE.look)
        for o in self.notes:
            # a thought goes when the next comes (one at a time, as thoughts are);
            # a note only when the next would overlap it
            if o.start <= s < o.end and (MOVIE.look == "thought" or overlaps(o.box(), n.box())):
                o.end = s
        self.notes.append(n)
        if Recorder.watcher is not None:
            Recorder.watcher.note(Recorder.scene_name, n)
        return self.wait(hold)

    def say(self, name: str, at=None, to=None, ms: Optional[int] = None, more: int = 0) -> "Recorder":
        """A note, and wait while it is read."""
        self.note(name, at, to, ms, more=more)
        n = self.notes[-1]
        return self.wait(n.end - self.now)

    def pause(self, name: str) -> "Recorder":
        """A moment that can be given time in notes.txt: there `name` is a
        note with no words, only times (`+2s`), which are waited here. With
        no time given it takes none. Put one where something has just
        finished and nothing is said, so that the movie's pace can be set
        there without changing a scene."""
        ms = MOVIE.before.get(name, 0) + MOVIE.hold.get(name, 0)
        if Recorder.watcher is not None:
            Recorder.watcher.pause(Recorder.scene_name, name, self.now, ms)
        elif name not in MOVIE.notes:
            raise SystemExit(f"{MOVIE.name}/notes.txt has no pause {name!r} (a name with no words)")
        return self.wait(ms)

    PLACES = {"tl": (0, 0), "tc": (1, 0), "tr": (2, 0), "ml": (0, 1), "mc": (1, 1), "mr": (2, 1),
              "bl": (0, 2), "bc": (1, 2), "br": (2, 2)}

    def place(self, size: Tuple[int, int], name: Optional[str] = None) -> Tuple[int, int]:
        """The top-left corner for a note of `size` at the place `name`, or
        (None) at the best of the nine places: clear of what the program has
        open over the slide, of the selection and of the notes showing, and
        then as far from the pointer as it can be."""
        w, h = size
        margin = 3

        def corner(key, flush=False):
            col, row = Recorder.PLACES[key]
            x = (margin, (W - w) // 2, W - w - margin)[col]
            if flush:                   # right at the edge, over the menu bar's or hint line's place
                y = (1, (H - h) // 2, H - h - 1)[row]
            else:                       # clear of the menu bar and the hint lines
                y = (margin + 11, (H - h) // 2, H - h - margin - 11)[row]
            return (x, y)
        if name is not None:
            if name not in Recorder.PLACES:
                raise SystemExit(f"a note's place is (x, y) or one of {' '.join(Recorder.PLACES)}, not {name!r}")
            return corner(name)
        busy = self.busy()
        px, py = self.pointer or (W // 2, H // 2)
        best = None
        keys = ("tl", "tr", "bl", "br", "tc", "bc", "ml", "mr", "mc")
        spots = [corner(k) for k in keys] + [corner(k, True) for k in keys if k[0] != "m"]
        for n, (x, y) in enumerate(spots):
            covered = sum(weight * area((x, y, w, h), b) for b, weight in busy)
            gap = math.hypot(max(x - px, 0, px - (x + w)), max(y - py, 0, py - (y + h)))
            score = covered * 10 - min(gap, 90) + n * 2
            if best is None or score < best[0]:
                best = (score, (x, y))
        return best[1]

    def busy(self) -> List[Tuple[Tuple[int, int, int, int], int]]:
        """What a note placed by itself keeps clear of, each box with how
        much covering it matters: the boxes and menus open over the slide
        most, then the selection and the notes showing, then the slide's
        other objects (in present mode, the whole slide is the show)."""
        app = self.d.app
        app.frame()
        out = []
        for layer in list(app.stack.layers)[1:]:
            boxes = [getattr(layer, "box", None)] + [region[0] for region in layer.regions()]
            for level in getattr(layer, "levels", ()):      # a menu, and its submenus
                rows = [r for r in getattr(level, "rows", {}).values() if len(r) == 4]
                if rows:
                    x0, y0 = min(r[0] for r in rows), min(r[1] for r in rows)
                    x1, y1 = max(r[0] + r[2] for r in rows), max(r[1] + r[3] for r in rows)
                    boxes.append((x0 - 2, y0 - 2, x1 - x0 + 4, y1 - y0 + 4))
            for box in boxes:
                if box is not None and len(box) == 4 and box[2] > 0 and box[3] > 0:
                    out.append((tuple(box), 10))
        session, view = self.d.session, app.editor.view
        selected = {o.id for o in session.selected()}
        for obj in session.deck.slides[session.slide_no].objects:
            box = view.box(obj.box())
            if box[2] > 0 and box[3] > 0:
                out.append((tuple(box), 5 if obj.id in selected else 4 if obj.KIND == "TEXT" else 2))
        out += [(n.box(), 5) for n in self.notes if n.start <= self.now < n.end]
        return out

    def unsay(self) -> "Recorder":
        """Take down every note now."""
        for o in self.notes:
            o.end = min(o.end, self.now)
        return self

    # -- the tag beside the pointer ------------------------------------------------------
    def _show(self, text: str, held: bool = False) -> None:
        if not MOVIE.tags:
            return
        self.tag = (text, self.now, 10 ** 9 if held else self.now + TAG_MS)

    def _draw_tag(self, c: Surface) -> None:
        if self.tag is None or self.pointer is None:
            return
        text, start, end = self.tag
        if start <= self.now < end:
            px, py = self.pointer
            widgets.tooltip(c, px + 8, py + 9, text)

    # -- input ---------------------------------------------------------------------
    def key(self, *names: str, show: bool = True, gap: int = 450) -> "Recorder":
        """Press keys, naming each in the tag ('Alt+s' shows Alt+S), `gap`
        ms apart."""
        for n, name in enumerate(names):
            if show:
                self._show("+".join(cap_name(p) for p in split_keys(name)))
            self.d.key(name)
            if n < len(names) - 1:
                self.wait(gap)
        return self

    def hold(self, key: str = "Alt") -> "Recorder":
        self._show(cap_name(key), held=True)
        self.d.hold(key)
        return self

    def release(self, key: str = "Alt") -> "Recorder":
        if self.tag is not None:
            self.tag = (self.tag[0], self.tag[1], self.now)
        self.d.release(key)
        return self

    def type(self, text: str, cps: float = 8) -> "Recorder":
        for ch in text:
            self.d.type(ch)
            self.wait(int(1000 / cps))
        return self

    def glide(self, x: int, y: int, ms: Optional[int] = None, shift: bool = False) -> "Recorder":
        """Move the pointer to (x, y), one move a frame, as a hand does.
        Without `ms`, a time that suits the distance. `shift`: with Shift
        held all the way."""
        if self.pointer is None:
            self.pointer = self.entry or (x, y)
            self.d.move(*self.pointer)
            if self.entry is None:
                return self
        x0, y0 = self.pointer
        dist = math.hypot(x - x0, y - y0)
        if ms is None:
            ms = int(min(900, max(300, 250 + dist * 4)))
        frames = max(1, round(ms * FPS / 1000))
        last = None
        for f in range(1, frames + 1):
            u = ease(f / frames)
            p = (round(x0 + (x - x0) * u), round(y0 + (y - y0) * u))
            if p != last:
                self.d.move(*p, shift=shift)
                last = p
            self.pointer = p
            self._frame()
        return self

    def click(self, x: Optional[int] = None, y: Optional[int] = None, button: int = 1) -> "Recorder":
        if x is not None:
            self.glide(x, y)
        if button == 3:
            self._show("Right-click")
        px, py = self.pointer
        self.d.click(px, py, button)
        return self.wait(150)

    def right_click(self, x: Optional[int] = None, y: Optional[int] = None) -> "Recorder":
        return self.click(x, y, 3)

    def drag(self, a, b, ms: Optional[int] = None, shift: bool = False) -> "Recorder":
        """Press at a, glide to b holding the button, let go. `shift`: Shift
        held from the first move on (at the press it would add to the
        selection)."""
        self.glide(*a).wait(150)
        self.d.down(*a)
        self.wait(100)
        self.glide(*b, ms, shift=shift)
        self.wait(100)
        self.d.up(*b)
        return self.wait(100)

    def stroke(self, points, ms_per_point: int = 33) -> "Recorder":
        """A freehand stroke through these points."""
        self.glide(*points[0]).wait(150)
        self.d.down(*points[0])
        for p in points[1:]:
            self.d.move(*p)
            self.pointer = p
            self.wait(ms_per_point)
        self.d.up(*points[-1])
        return self

    def wheel(self, notches: int, every: int = 160) -> "Recorder":
        """Roll the mouse wheel at the pointer: up (negative) zooms in."""
        self._show("Wheel " + ("↑" if notches < 0 else "↓"))
        x, y = self.pointer
        for _ in range(abs(notches)):
            self.d.wheel(x, y, -1 if notches < 0 else 1)
            self.wait(every)
        return self

    # -- where things are -----------------------------------------------------------
    def row(self, label: str) -> Tuple[int, int]:
        """Where the pointer rests on the open menu row with this label."""
        self.d.app.frame()
        chain = self.d.app.stack.top
        for level in reversed(chain.levels):
            for n, item in enumerate(level.items):
                if item is not None and item.plain == label and n in level.rows:
                    return park_point(level.rows, level.items, n)
        raise AssertionError(f"no open menu row {label!r}")

    def choose(self, label: str, across: bool = False) -> "Recorder":
        """Glide to the open menu row with this label and click it. `across`:
        into a submenu that just opened, across first and then down, as a
        hand does, not cutting over the rows of the menu it came from."""
        x, y = self.row(label)
        if across and self.pointer is not None and self.pointer[1] != y:
            self.glide(x, self.pointer[1])
        return self.glide(x, y).wait(150).click()

    def box(self) -> Tuple[int, int, int, int]:
        """The open box's (x, y, w, h)."""
        self.d.app.frame()
        return self.d.app.stack.top.box


def area(a, b) -> int:
    """How many pixels two boxes share."""
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def overlaps(a, b) -> bool:
    return (a[0] < b[0] + b[2] + 2 and b[0] < a[0] + a[2] + 2
            and a[1] < b[1] + b[3] + 2 and b[1] < a[1] + a[3] + 2)


def split_keys(name: str) -> List[str]:
    return name.split("+") if len(name) > 1 and "+" in name[1:] else [name]


def cap_name(k: str) -> str:
    names = {"esc": "Esc", "enter": "Enter", "tab": "Tab", "space": "Space", "alt": "Alt",
             "ctrl": "Ctrl", "shift": "Shift", "up": "↑", "down": "↓", "left": "←", "right": "→",
             "pgup": "PgUp", "pgdn": "PgDn", "del": "Del"}
    return names.get(k.lower(), k.upper() if len(k) == 1 else k)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
class Video:
    """320x180 frames into ffmpeg, 1920x1080 out, pixels kept square."""

    def __init__(self, path: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.proc = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
             "-vf", f"scale={W * SCALE}:{H * SCALE}:flags=neighbor",
             "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-tune", "animation",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", path],
            stdin=subprocess.PIPE)
        self.count = 0

    def add(self, c: Surface) -> None:
        self.proc.stdin.write(c.buf)
        self.count += 1

    def close(self) -> None:
        self.proc.stdin.close()
        self.proc.wait()


def to_image(c: Surface, scale: int):
    from PIL import Image
    return Image.frombytes("RGB", (W, H), bytes(c.buf)).resize((W * scale, H * scale), Image.NEAREST)


def labeled_grid(items, path: str, scale: int = 2, cols: int = 3) -> None:
    """Frames side by side at `scale`, each with its label above it."""
    from PIL import Image, ImageDraw
    gap, cw, ch = 6, W * scale, H * scale
    rows = -(-len(items) // cols)
    sheet = Image.new("RGB", (cols * (cw + gap) + gap, rows * (ch + gap + 14) + gap), (40, 40, 40))
    d = ImageDraw.Draw(sheet)
    for n, (label, c) in enumerate(items):
        x = gap + (n % cols) * (cw + gap)
        y = gap + (n // cols) * (ch + gap + 14)
        d.text((x, y), label, fill=(255, 255, 255))
        sheet.paste(to_image(c, scale), (x, y + 14))
    sheet.save(path)


def run(sc: Scene, sink) -> None:
    Recorder.scene_name = sc.name
    sc.run(sink)


def from_the_start() -> None:
    """Before a movie is played from its first scene."""
    STORY.clear()
    Recorder.handoff = None


def lead_up(movie: Movie, sc: Scene) -> None:
    """In a chained movie, play the scenes before `sc`, unseen, so that it
    starts where they leave the program."""
    if not movie.chained:
        return
    for before in movie.scenes:
        if before is sc:
            break
        run(before, lambda c, ms: None)


def render_scene(movie: Movie, sc: Scene, number: int, still_at: Optional[List[int]] = None,
                 every: int = 500) -> None:
    os.makedirs(OUT, exist_ok=True)
    from_the_start()
    lead_up(movie, sc)
    stem = os.path.join(OUT, f"{movie.name}-{number:02d}-{sc.name}")
    if still_at is not None:
        times = sorted(still_at)
        got = {}

        def sink(c, ms):
            for t in times:
                if ms <= t:
                    got[t] = c
        run(sc, sink)
        name = f"{stem}-at-{'-'.join(map(str, times))}.png"
        if len(times) == 1:
            to_image(got[times[0]], SCALE).save(name)
        else:
            labeled_grid([(f"{t / 1000:.1f}s", got[t]) for t in times], name, scale=3, cols=2)
        print(name)
        return
    video = Video(stem + ".mp4")
    picks = []

    def sink(c, ms):
        video.add(c)
        if ms // every != (ms - 1000 // FPS) // every or ms == 0:
            picks.append((f"{ms / 1000:.1f}s", c))
    run(sc, sink)
    video.close()
    labeled_grid(picks, stem + "-sheet.png")
    print(f"{stem}.mp4  {video.count / FPS:.1f}s  (sheet: {stem}-sheet.png)")


def render_all(movie: Movie) -> None:
    """Every scene, each joined to the one before by the program's own
    transition: the last frame of one gives way to the first frames of the
    next, as one slide gives way to another."""
    path = os.path.join(OUT, f"{movie.name}.mp4")
    from_the_start()
    video = Video(path)
    prev: List[Surface] = []          # the last frame of the scene before
    for n, sc in enumerate(movie.scenes):
        last: List[Surface] = []
        join = [JOIN]

        def sink(c, ms):
            if prev and ms == 0 and same_picture(prev[0], c):
                join[0] = "cut"         # the same slide goes on: nothing to dissolve
            if prev and ms < transitions.DURATION_MS:
                c = transitions.frame(join[0], prev[0], c, ms)
            video.add(c)
            last[:] = [c]
        run(sc, sink)
        prev[:] = last
        print(f"  {n + 1:2d} {sc.name:<12} ends at {video.count / FPS:5.1f}s")
    video.close()
    print(f"{path}  {video.count / FPS:.1f}s")


def same_picture(a: Surface, b: Surface) -> bool:
    """Whether two frames show the same thing, but for a few pixels (the
    pointer, a note)."""
    diff = sum(1 for i in range(0, len(a.buf), 3) if a.buf[i:i + 3] != b.buf[i:i + 3])
    return diff < W * H // 50


# ---------------------------------------------------------------------------
# Checking the notes, and showing them in place
# ---------------------------------------------------------------------------
class Watcher:
    """Plays every scene without a video, noting each note as it is put
    up and the first frame that shows it."""

    def __init__(self, movie: Movie):
        self.movie = movie
        self.used: List[Tuple[str, Note]] = []        # (scene, note), in order
        self.first: Dict[int, Tuple[str, Surface]] = {}   # id(note) -> (scene, frame)
        self.offset = 0                                # ms of the movie before this scene
        self.at: Dict[int, int] = {}                   # id(note) -> ms into the whole movie
        self.pauses: List[Tuple[str, str, int, int]] = []   # (scene, name, ms into the movie, ms it takes)
        self.cues: List[Tuple[str, str, object]] = []  # every note and pause, in order: (scene, kind, it)

    def note(self, scene_name: str, n: Note) -> None:
        self.used.append((scene_name, n))
        self.at[id(n)] = self.offset + n.start
        self.cues.append((scene_name, "note", n))

    def pause(self, scene_name: str, name: str, at: int, ms: int) -> None:
        self.pauses.append((scene_name, name, self.offset + at, ms))
        self.cues.append((scene_name, "pause", self.pauses[-1]))

    def frame(self, scene_name: str, c: Surface, showing: List[Note]) -> None:
        for n in showing:
            self.first.setdefault(id(n), (scene_name, c))

    def play(self) -> None:
        Recorder.watcher = self
        from_the_start()
        length = [0]

        def sink(c, ms):
            length[0] = ms + 1000 // FPS
        try:
            for sc in self.movie.scenes:
                length[0] = 0
                run(sc, sink)
                self.offset += length[0]
        finally:
            Recorder.watcher = None


def check(movie: Movie) -> int:
    """Every problem with the movie's notes: names, markup, characters the
    interface font lacks, length, and notes too big for where they are put."""
    problems: List[str] = list(movie.faults)
    font = T.uifont()
    for name, text in movie.notes.items():
        lines = text.split("\n")
        if not text.strip():
            continue                      # a pause, if a scene pauses there (looked at below)
        if len(lines) > movie.max_lines:
            problems.append(f"{name}: {len(lines)} lines; at most {movie.max_lines}")
        for line in lines:
            if line.count("*") % 2:
                problems.append(f"{name}: an odd number of * in {line!r}")
        missing = sorted({ch for ch in text if ch not in "*\n" and not font.has(ch)})
        if missing:
            problems.append(f"{name}: the font has no {' '.join(repr(ch) for ch in missing)}")
    w = Watcher(movie)
    w.play()
    used = set()
    for scene_name, n in w.used:
        used.add(n.name)
        if n.name not in movie.notes:
            problems.append(f"{n.name}: used in scene {scene_name}, missing from notes.txt")
        elif n.overflow():
            problems.append(f"{n.name}: {n.overflow()} px too big for its place in scene "
                            f"{scene_name}; shorten it (or move it in scenes.py)")
    paused = set()
    for scene_name, name, _at, _ms in w.pauses:
        paused.add(name)
        if name not in movie.notes:
            problems.append(f"{name}: a pause in scene {scene_name}, missing from notes.txt "
                            f"(add `== {name}` with a comment saying what is on screen)")
        elif movie.notes[name].strip():
            problems.append(f"{name}: a pause in scene {scene_name}, but it has words; "
                            f"a pause has only times")
    for name, text in movie.notes.items():
        if name not in used and name not in paused:
            problems.append(f"{name}: in notes.txt but used by no scene")
        elif name in used and not text.strip():
            problems.append(f"{name}: no words")
    for p in problems:
        print(f"{movie.name}/notes.txt: {p}")
    print(f"{movie.name}: {len(used)} notes, {len(paused)} pauses, {len(movie.scenes)} scenes, "
          f"{len(problems)} problem{'s' if len(problems) != 1 else ''}")
    return 1 if problems else 0


def seconds(ms: int) -> str:
    return f"{ms / 1000:g}s"


def write_script(movie: Movie) -> None:
    """The movie as a script to read: every scene, and in it every note and
    pause in the order it comes, with when, the time notes.txt adds to it,
    what its comment in notes.txt says is on screen, and its words.
    out/<movie>-script.txt"""
    w = Watcher(movie)
    w.play()
    titles = {sc.name: sc.title for sc in movie.scenes}
    out, scene_now = [], None

    def clock(ms):
        return f"{ms // 60000}:{ms // 1000 % 60:02d}"

    def comment_of(name):
        comment = movie.comments.get(name, "")
        if not comment:
            return []
        wrapped = textwrap.wrap(f"({comment})", 66)
        return ["        " + wrapped[0]] + ["         " + line for line in wrapped[1:]]
    out.append(f"{movie.name.upper()}: the script, {clock(w.offset)} long")
    out.append("(made by `make script`; the words and the pacing are in notes.txt: a line")
    out.append("`+2s` before a note's words waits before it shows, after them it stays")
    out.append("longer; what happens and when is in scenes.py)")
    out.append(f"pace: reading {movie.read_cps:g} characters a second, a beat {seconds(movie.beat_ms)}")
    for scene_name, kind, it in w.cues:
        if scene_name != scene_now:
            scene_now = scene_name
            out += ["", "", f"== {scene_name.upper()}: {titles.get(scene_name, '')}"]
        out.append("")
        if kind == "pause":
            _scene, name, at, ms = it
            out.append(f"{clock(at)}  [{name}]  a pause: +{seconds(ms)}")
            out += comment_of(name)
            continue
        n = it
        added = [f"+{seconds(ms)} {word}" for ms, word in
                 ((movie.before.get(n.name, 0), "before"), (movie.hold.get(n.name, 0), "after")) if ms]
        out.append(f"{clock(w.at[id(n)])}  [{n.name}]" + (f"  ({', '.join(added)})" if added else ""))
        out += comment_of(n.name)
        out += ["        " + line.replace("*", "") for line in n.text.split("\n")]
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{movie.name}-script.txt")
    with open(path, "w", encoding="utf-8") as fp:
        fp.write("\n".join(out) + "\n")
    print(path)


def show_notes(movie: Movie) -> None:
    """Every note in place, at the first frame that shows it."""
    w = Watcher(movie)
    w.play()
    items = [(f"{n.name}   ({scene_name})", w.first[id(n)][1])
             for scene_name, n in w.used if id(n) in w.first]
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{movie.name}-notes.png")
    labeled_grid(items, path)
    print(path)


# ---------------------------------------------------------------------------
def main() -> int:
    args = sys.argv[1:]
    if not args or args[0].startswith("-"):
        print(__doc__.split("\n\n")[2], file=sys.stderr)
        return 2
    movie, args = load(args[0]), args[1:]
    if args[:1] == ["--list"]:
        for n, sc in enumerate(movie.scenes):
            print(f"{n + 1:2d} {sc.name:<12} {sc.title}")
        return 0
    if args[:1] == ["--check"]:
        return check(movie)
    if args[:1] == ["--notes"]:
        show_notes(movie)
        return 0
    if args[:1] == ["--script"]:
        write_script(movie)
        return 0
    if not args:
        render_all(movie)
        return 0
    want = args[0]
    still = [int(v) for v in args[args.index("--at") + 1].split(",")] if "--at" in args else None
    for n, sc in enumerate(movie.scenes):
        if sc.name == want or str(n + 1) == want:
            render_scene(movie, sc, n + 1, still)
            return 0
    print(f"no scene {want!r} in {movie.name}; --list lists them", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.modules["engine"] = sys.modules["__main__"]     # scenes.py imports this module, not a second copy
    sys.exit(main())
