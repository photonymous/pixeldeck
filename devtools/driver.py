"""Driving the real program by script: keys, mouse, time, files.

A scenario says "this display, these files, this deck open, press Alt, O, W,
time is 0.4 s" and gets the exact frame. Set-up helpers (opening a deck,
choosing the current style) stand in for steps that are not the point of a
scenario; everything shown on screen is reached by real input.
"""

from __future__ import annotations

import json
import os
from typing import Dict, Iterable, List, Optional

from pixeldeck.app.app import App
from pixeldeck.doc import pdeck
from pixeldeck.doc.deck import Deck
from pixeldeck.editor import marks
from pixeldeck.pixels.events import RELEASED, Key, KeyUp, Leave, MouseDown, MouseMove, MouseUp, Wheel
from pixeldeck.pixels.surface import Surface
from pixeldeck.platform.headless import Headless
from pixeldeck.ui.menu import MenuChain, park_point

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")     # the sample deck, and what it holds
HOME = "/home/user"
DECKS = HOME + "/decks"

_sample = None


def noise_over(under, toss: int, inks=None):
    """What a twinkling outline makes of a pixel of the color `under`, as
    it was tossed (`marks._toss`): blended halfway to white (0), halfway to
    black (1), or left as it is (2). `inks`: other inks than the noise's."""
    if toss == 2:
        return tuple(under)
    s = Surface(1, 1, under)
    s.put(0, 0, (marks.NOISE_INKS if inks is None else inks)[toss])
    return s.get(0, 0)


def strobe_over(under, state: int):
    """The color that the hover strobe makes of a pixel of the color
    `under`: blended a quarter of the way to white (0) or to black (1), or
    left as it is (2)."""
    white, _, black, _ = marks.STROBE_INKS
    return noise_over(under, state, (white, black))


def sample_deck():
    """(deck, tags) of the sample deck in tests/fixtures: `tags` gives, per
    slide, the ids of its objects by name (`star`, `arrow`, ...)."""
    global _sample
    if _sample is None:
        with open(os.path.join(FIXTURES, "pitch.pdeck"), "rb") as fp:
            data = fp.read()
        with open(os.path.join(FIXTURES, "pitch.tags.json"), encoding="utf-8") as fp:
            tags = json.load(fp)
        _sample = (pdeck.loads(data), tags, data)
    return _sample[0], _sample[1]


def sample_bytes() -> bytes:
    sample_deck()
    return _sample[2]


_sample_data = []


def sample_deck_data() -> dict:
    """The sample deck as an exported page's data (present/web.py), made
    once per run for the tests of the page. Not to be changed."""
    if not _sample_data:
        from pixeldeck.present import web
        _sample_data.append(web.deck_data(sample_deck()[0]))
    return _sample_data[0]


# Keys whose release matters that `key` presses and does not let go of: Space
# is held for the preview, and a scenario that presses it shows the preview.
HELD_KEYS = {"Space"}

NAMED = {"esc": "Esc", "enter": "Enter", "tab": "Tab", "backspace": "Backspace", "del": "Del",
         "up": "Up", "down": "Down", "left": "Left", "right": "Right", "pgup": "PgUp",
         "pgdn": "PgDn", "home": "Home", "end": "End", "alt": "Alt", "space": "Space"}


def menu_names(items) -> list:
    """The action names of these menu items and of everything in their
    submenus, all the way down."""
    out = []
    for i in items:
        if i is None:
            continue
        out.append(i.name)
        if i.submenu is not None:
            out += menu_names(i.submenu())
    return out


def mods(shift: bool = False, ctrl: bool = False) -> frozenset:
    return frozenset(m for m, on in (("shift", shift), ("ctrl", ctrl)) if on)


class Driver:
    # The preferences a platform starts with when a driver is not given any:
    # none, so every default holds (Dark). `starting_with` changes them for
    # the drivers a scenario makes.
    default_prefs: Optional[dict] = None

    def __init__(self, display=(1920, 1080), files: Optional[Dict[str, bytes]] = None,
                 recent: Iterable[str] = (), dirs: Iterable[str] = (), prefs: Optional[dict] = None,
                 start: str = DECKS, home: str = HOME, drives: Iterable[str] = ()):
        """`start`: the folder the program is started from, where Import...
        starts while no folder is remembered: the sample deck's. `drives`
        (`C:`, `D:`) makes the files a Windows machine's, with `home` on one
        of them."""
        prefs = self.default_prefs if prefs is None else prefs
        self.platform = Headless(display, files, home, recent, dirs, prefs=prefs, start=start, drives=drives)
        self.now = 0
        self.app = App(self.platform, 0)
        self.tags: List[dict] = []

    # -- set-up ------------------------------------------------------------------------
    def open_sample(self, slide: int = 0, modified: bool = False, without: Iterable[str] = (),
                    path: Optional[str] = DECKS + "/pitch.pdeck") -> "Driver":
        deck, tags = sample_deck()
        self.tags = tags
        gone = set()
        for tag in without:
            gone.update(tags[slide][tag])
        if gone:
            deck = deck.with_slide(slide, deck.slides[slide].remove(gone))
        self.open(deck, slide, modified, path)
        return self

    def open(self, deck: Deck, slide: int = 0, modified: bool = False,
             path: Optional[str] = DECKS + "/pitch.pdeck") -> "Driver":
        self.app.open_deck(deck, path, slide)
        if modified:
            self.app.session.saved = None
        return self

    def ids(self, tag: str, slide: Optional[int] = None) -> List[int]:
        n = self.app.session.slide_no if slide is None else slide
        return self.tags[n][tag]

    def obj(self, tag: str):
        return self.app.session.deck.slides[self.app.session.slide_no].find(self.ids(tag)[0])

    @property
    def top(self):
        """The top layer of the program's stack."""
        return self.app.stack.top

    @property
    def top_name(self) -> str:
        """The class name of the top layer."""
        return type(self.top).__name__

    def opened(self):
        """Draws one frame, so that the top layer has its place, and returns
        the top layer."""
        self.app.frame()
        return self.top

    def box(self):
        """The box of the top layer, after one frame is drawn."""
        return self.opened().box

    def move_in_box(self, dx: int, dy: int) -> "Driver":
        """Moves the pointer to (dx, dy) relative to the top-left corner of
        the top layer's box."""
        x, y = self.box()[:2]
        return self.move(x + dx, y + dy)

    def style_of(self, tag: str, slide: int):
        deck, tags = sample_deck()
        return deck.slides[slide].find(tags[slide][tag][0]).style

    def pixel_on(self, obj):
        """A pixel where clicking hits this object."""
        x, y, w, h = obj.box()
        cx, cy = x + w // 2, y + h // 2
        hit = self.app.editor.hit(cx, cy) if w > 0 and h > 0 else None   # the nearest of all, and nearly always it
        if hit is not None and hit.id == obj.id:
            return cx, cy
        pts = sorted(((px, py) for py in range(y, y + h) for px in range(x, x + w)),
                     key=lambda p: (abs(p[0] - cx) + abs(p[1] - cy), p))
        for px, py in pts:
            hit = self.app.editor.hit(px, py)
            if hit is not None and hit.id == obj.id:
                return px, py
        raise AssertionError(f"no pixel of object {obj.id} can be clicked")

    def pixel_of(self, tag: str):
        """A pixel where clicking hits the tagged object."""
        return self.pixel_on(self.obj(tag))

    def click_on(self, tag: str, **kw) -> "Driver":
        """Clicks a pixel where the click hits the tagged object."""
        return self.click(*self.pixel_of(tag), **kw)

    # -- time --------------------------------------------------------------------------
    def at(self, ms: int) -> "Driver":
        self.now = ms
        self.app.tick(ms)
        return self

    # -- keys ----------------------------------------------------------------------------
    def key(self, *names: str, times: int = 1) -> "Driver":
        """Press keys: 'Alt+f', 'Ctrl+s', 'Shift+F5', 'Down', '?'. An Alt chord
        presses Alt, the key, and releases Alt, as a keyboard does; 'Alt' on
        its own is pressed and released. Keys pressed while Alt is held (see
        `hold`) carry it. `times` presses the keys that many times."""
        for name in names * times:
            mods = set(self.held)
            parts = name.split("+") if len(name) > 1 and "+" in name[1:] else [name]
            if len(name) > 2 and name.endswith("++"):          # 'Ctrl++': Ctrl with +
                parts = name[:-2].split("+") + ["+"]
            *ms, k = parts
            for m in ms:
                mods.add(m.lower())
            k = NAMED.get(k.lower(), k) if len(k) > 1 else k
            chord = "alt" in mods and "alt" not in self.held
            if chord:
                self.app.handle(Key("Alt"))
            self.app.handle(Key(k, frozenset(mods)))
            if k in RELEASED and k not in HELD_KEYS:
                self.app.handle(KeyUp(k))          # tapped: pressed and let go
            if chord or (k == "Alt" and "alt" not in self.held):
                self.app.handle(KeyUp("Alt"))
        return self

    def press(self, name: str, repeats: int = 0) -> "Driver":
        """Press a key and keep it down ('Ctrl+-'), the keyboard repeating
        it `repeats` times; `let_go` releases it."""
        *ms, k = name.split("+") if len(name) > 1 and "+" in name[1:] else [name]
        if name.endswith("++"):
            ms, k = name[:-2].split("+"), "+"
        mods = frozenset(m.lower() for m in ms) | self.held
        for _ in range(1 + repeats):
            self.app.handle(Key(k, mods))
        return self

    def let_go(self, key: str) -> "Driver":
        self.app.handle(KeyUp(key))
        return self

    held: frozenset = frozenset()

    def hold(self, key: str = "Alt") -> "Driver":
        """Press a modifier and keep it down."""
        self.app.handle(Key(key))
        self.held = self.held | {key.lower()}
        return self

    def release(self, key: str = "Alt") -> "Driver":
        self.app.handle(KeyUp(key))
        self.held = self.held - {key.lower()}
        return self

    def type(self, text: str) -> "Driver":
        for ch in text:
            k = "Space" if ch == " " else ch
            self.app.handle(Key(k))
            if k in RELEASED and k not in HELD_KEYS:
                self.app.handle(KeyUp(k))          # each key typed is let go before the next
        return self

    # -- the mouse -------------------------------------------------------------------------
    def move(self, x: int, y: int, shift: bool = False, ctrl: bool = False) -> "Driver":
        self.app.handle(MouseMove(x, y, mods(shift, ctrl)))
        return self

    def down(self, x: int, y: int, button: int = 1, shift: bool = False, ctrl: bool = False) -> "Driver":
        self.app.handle(MouseMove(x, y))
        self.app.handle(MouseDown(x, y, button, mods(shift, ctrl)))
        return self

    def up(self, x: int, y: int, button: int = 1) -> "Driver":
        self.app.handle(MouseUp(x, y, button))
        return self

    def click(self, x: int, y: int, button: int = 1, shift: bool = False) -> "Driver":
        return self.down(x, y, button, shift).up(x, y, button)

    def right_click(self, x: int, y: int) -> "Driver":
        return self.click(x, y, 3)

    def drag(self, a, b, release: bool = True, shift: bool = False, ctrl: bool = False) -> "Driver":
        """Press at a, move to b and let go. `shift`, `ctrl`: held from the
        first move on (not at the press, where Shift means add to the selection)."""
        self.down(*a)
        self.move(*b, shift=shift, ctrl=ctrl)
        if release:
            self.up(*b)
        return self

    def stroke(self, points, release: bool = False) -> "Driver":
        """Presses at the first point and moves through the other points.
        With `release`, it releases the button at the last point."""
        self.down(*points[0])
        for p in points[1:]:
            self.move(*p)
        if release:
            self.up(*points[-1])
        return self

    def wheel(self, x: int, y: int, dy: int, times: int = 1) -> "Driver":
        for _ in range(times):
            self.app.handle(Wheel(x, y, dy))
        return self

    def leave(self) -> "Driver":
        self.app.handle(Leave())
        return self

    # -- menus -----------------------------------------------------------------------------
    def row_point(self, label: str):
        """The point where a pointer rests on the open menu row with this
        label, after one frame lays the menus out."""
        self.app.frame()
        chain = self.app.stack.find(MenuChain)
        for level in reversed(chain.levels):
            for n, item in enumerate(level.items):
                if item is not None and item.plain == label and n in level.rows:
                    return park_point(level.rows, level.items, n)
        raise AssertionError(f"no open menu row {label!r}")

    def point_at(self, label: str) -> "Driver":
        """Rest the pointer on the open menu row with this label."""
        return self.move(*self.row_point(label))

    def explain_selected(self) -> "Driver":
        """`?`, then a click with the help pointer in the middle of the first
        selected object (a selected object is hit anywhere in its box)."""
        self.key("?")
        x, y, w, h = self.app.editor.view.box(self.session.selected()[0].box())
        return self.click(x + w // 2, y + h // 2)

    def open_at(self, label: str) -> "Driver":
        """Point at the open menu row with this label and click it: what
        opens a submenu with the mouse (the pointer alone does not)."""
        self.point_at(label)
        x, y = self.app.pointer_pos
        self.down(x, y)
        return self.up(x, y)

    # -- results ------------------------------------------------------------------------------
    def frame(self) -> bytes:
        return self.app.frame().to_bytes()

    @property
    def session(self):
        return self.app.session


def starting_with(prefs: dict, scenario):
    """Run `scenario` (a function that makes and drives a Driver) with every
    driver it makes on a platform that starts with these preferences."""
    before = Driver.default_prefs
    Driver.default_prefs = prefs
    try:
        return scenario()
    finally:
        Driver.default_prefs = before
