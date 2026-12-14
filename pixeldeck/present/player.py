"""Present mode: the slide and nothing else, no interface. The mouse
pointer shows while the mouse moves (app/app.py).

A slide's transition plays when the deck moves on from that slide to the
next one (and, going back, the transition between the two plays again).
Jumps to the first or last slide cut. Going forward from the last slide
does nothing, and going back from the first slide does nothing. The
exception is a deck that has only one slide: there, every key and button
that would change slides restarts the slide instead, so that a presenter
can show the slide's GIFs again from a remote. The restart is a cut,
without a transition.

A GIF that starts on a click (doc/starts.py) waits on its first frame. On
a slide with a waiting GIF, an advance starts the GIF with the lowest
number and stays on the slide; once every such GIF has started, the next
advance goes to the next slide. A started GIF plays from its first frame,
timed from the moment it started. Whenever a slide appears, from either
direction, its GIFs are all waiting again. Going back always goes to the
previous slide.

`?` shows a card of the keys over the slide, and `?` takes it away. While it
shows, the keys and buttons that move between slides do nothing, so that
reading it loses no place; `Esc` still returns to the editor. The slide
goes on playing under it.
"""

from __future__ import annotations

from typing import Optional

from ..doc.deck import Deck
from ..doc.render import render_slide
from ..doc.starts import animates, highest
from ..pixels.events import LEFT, RIGHT, Key, MouseDown
from ..pixels.geom import clamp
from ..pixels.surface import Surface
from . import transitions

NEXT_KEYS = {"PgDn", "Right", "Down", "Space", "Enter", " "}
PREVIOUS_KEYS = {"PgUp", "Left", "Up", "Backspace"}

# Every key that present mode uses. Any other key, apart from Shift and
# Ctrl on their own, shows the PRESENTING hint (app/app.py).
KEYS = NEXT_KEYS | PREVIOUS_KEYS | {"Home", "End", "Esc", "?", "F11"}
# The hint that an editing key, a drag or the wheel shows while presenting.
HINT_TITLE = "PRESENTING"
HINT_KEYS = [("Esc", "edit"), ("?", "keys")]

# The card `?` shows: every key and button of present mode (the app draws
# it over the frame, as a help box).
CARD_TITLE = "PRESENTING"
CARD_TEXT = "The keys and mouse buttons:"
CARD_KEYS = [("PgDn → ↓ Space Enter", "next"), ("PgUp ← ↑ Backspace", "back"),
             ("Home End", "first, last slide"), ("Click", "next"), ("Right-click", "back"),
             ("Esc", "back to editing")]
CARD_CLOSE = ("?", "close")
CARD_W = 160


class Player:
    def __init__(self, deck: Deck, start: int, now: int):
        self.deck = deck
        self.n = clamp(start, 0, len(deck.slides) - 1)
        self.shown_at = now
        self.transition: Optional[tuple] = None    # (name, from slide, from frame, started)
        self.finished = False
        self.card = False                          # the keys' card (`?`) is showing
        self.started = {}                          # click number -> the slide's time when that GIF started

    def go(self, n: int, now: int, transition: str) -> None:
        """Show slide n. In a deck that has only one slide, going to that
        slide restarts the slide."""
        if not 0 <= n < len(self.deck.slides):
            return
        if n == self.n:
            if len(self.deck.slides) == 1:
                self.restart(now)
            return
        before = self.frame_of(self.n, now)
        self.n = n
        self.shown_at = now
        self.started = {}                          # its GIFs that start on a click wait again
        self.transition = (transition, before, now) if transition != "cut" else None

    def restart(self, now: int) -> None:
        """Restart the current slide: every GIF starts again from its first
        frame, and every GIF that starts on a click waits again."""
        self.shown_at = now
        self.started = {}
        self.transition = None

    def handle(self, ev, now: int) -> bool:
        """False when present mode should end."""
        if isinstance(ev, Key):
            k = ev.key
            if k == "Esc":
                return False
            if k == "?":
                self.card = not self.card
            elif self.card:
                pass                               # the card keeps the place: nothing moves
            elif k in NEXT_KEYS:
                self.next(now)
            elif k in PREVIOUS_KEYS:
                self.previous(now)
            elif k == "Home":
                self.go(0, now, "cut")
            elif k == "End":
                self.go(len(self.deck.slides) - 1, now, "cut")
        elif isinstance(ev, MouseDown) and not self.card:
            if ev.button == LEFT:
                self.next(now)
            elif ev.button == RIGHT:
                self.previous(now)
        return True

    def next(self, now: int) -> None:
        """Start the slide's next waiting GIF, or else go to the next slide.
        In a deck that has only one slide, `go` restarts the slide."""
        step = len(self.started) + 1
        if step <= highest(self.deck.slides[self.n]):
            self.started[step] = now - self.shown_at
        else:
            self.go(min(self.n + 1, len(self.deck.slides) - 1), now, self.deck.slides[self.n].transition)

    def previous(self, now: int) -> None:
        self.go(max(self.n - 1, 0), now, self.deck.slides[max(self.n - 1, 0)].transition)

    def frame_of(self, n: int, now: int) -> Surface:
        return render_slide(self.deck.slides[n], now - self.shown_at, starts=self.started)

    def frame(self, now: int) -> Surface:
        """The slide as it is now, mid-transition if one is playing."""
        current = self.frame_of(self.n, now)
        if self.transition is not None:
            name, before, started = self.transition
            t = now - started
            if t >= transitions.DURATION_MS:
                self.transition = None
            else:
                return transitions.frame(name, before, current, t)
        return current

    def animating(self) -> bool:
        return self.transition is not None

    def playing(self) -> bool:
        """Does a GIF on the current slide play: one that starts at once, or
        one that has started on a click? A slide whose GIFs are all waiting
        stays as it is until the next key or click."""
        return animates(self.deck.slides[self.n], self.started)
