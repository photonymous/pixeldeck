"""Layers: everything that opens is one more layer on one stack.

The stack, bottom to top: the editor, then whatever is open (menu, submenu,
picker, dialog, help box, title menu). An event goes to the top layer first
and falls through until a layer uses it. A modal layer uses every event, so
nothing beneath it sees any, except the events it lets through (`passes`):
a box lets the slide be zoomed behind it. `Esc` reaching a layer closes it.

One layer can stay open beside the editor instead of in front of it: a color
chooser that is kept open (`beside`). The slide around it stays live, and
the keys are the editor's until the chooser is given them. So "what is in
front" (`Stack.front`: who has the keys, whose hints and readout show) is
not always what is on top (`Stack.top`: what was opened last).

The help pointer stays on top while it is out (`stays_on_top`), but the
keys are not its: they go to what is beneath it. A menu opened from the
keys then opens beneath the help pointer (`under_help`), so that a click
on one of its entries explains that entry. Help opens over it, and
anything else that opens closes it first.
"""

from __future__ import annotations

from typing import List, Optional


class Layer:
    modal = True
    pointer: Optional[str] = None        # pointer shape while this layer is on top
    needs_pointer = False                # it is worked by pointing (pick from screen, help's pointer):
                                         # the pointer is never hidden for being still (App.idle_pointer)
    blurs_screen = False                 # blur the entire screen beneath it, mixed into the panel color (ui/frost.py)
    help_name = ""                       # the help topic `?` opens while this layer is on top
    is_help = False                      # part of help itself: it explains what is beneath it
    holds_bar = False                    # the menu bar shows for as long as this layer is open
    blink_from: Optional[int] = None     # a blinking cursor's clock (`caret_on`), if it shows one
    kept = False                         # it stays open until it is closed itself (a chooser kept open)
    beside = False                       # kept open beside the editor now: the slide around it stays live
    in_front = True                      # is it in front of what is beneath it: do the keys come to it?
    sets_aside = False                   # while it is open, what is kept open `beside` the editor is hidden
    stays_on_top = False                 # what opens while it is open opens beneath it, or closes it (the help pointer)
    under_help = False                   # it opens beneath a layer that `stays_on_top` (a menu, under the help pointer)

    def __init__(self):
        self.closed = False

    def handle(self, ev) -> bool:
        return False

    def tick(self, now: int) -> None:
        pass

    def next_wake(self, now: int) -> Optional[int]:
        """Milliseconds until it next looks different by itself (a cursor
        blinking), or None: never."""
        return next_blink(self.blink_from, now) if self.blink_from is not None else None

    def draw(self, c, ctx=None) -> None:
        pass

    def close(self) -> None:
        self.closed = True

    def regions(self) -> list:
        """[(box, thing)]: what is where, for the help pointer."""
        return []

    def holds(self, x: int, y: int) -> bool:
        """Kept open beside the editor: is a click at (x, y) its own, and not
        the slide's?"""
        return False

    def passes(self, ev) -> bool:
        """Is `ev` for the layers beneath, although this layer is modal?"""
        return False



class Stack:
    def __init__(self):
        self.layers: List[Layer] = []

    def push(self, layer: Layer) -> Layer:
        """Open a layer on top. While a layer that `stays_on_top` is open,
        help opens over it, a layer that opens `under_help` opens just
        beneath it, and anything else closes it, and whatever is open over
        it, before opening on top."""
        self.prune()
        on_top = next((l for l in reversed(self.layers) if l.stays_on_top), None)
        if on_top is not None and not layer.is_help:
            if layer.under_help:
                self.layers.insert(self.layers.index(on_top), layer)
                return layer
            for open_layer in [on_top] + self.above(on_top):
                open_layer.close()
            self.prune()
        self.layers.append(layer)
        return layer

    def prune(self) -> None:
        self.layers = [l for l in self.layers if not l.closed]

    @property
    def top(self) -> Optional[Layer]:
        self.prune()
        return self.layers[-1] if self.layers else None

    @property
    def front(self) -> Optional[Layer]:
        """The layer in front: the top one, not counting one whose keys
        go to what is beneath it (a chooser kept open beside the editor,
        while the keys are not its; the help pointer)."""
        self.prune()
        for layer in reversed(self.layers):
            if layer.in_front:
                return layer
        return None

    def beneath(self, layer: Layer) -> List[Layer]:
        """The layers this one was opened over, the nearest first."""
        self.prune()
        return list(reversed(self.layers[:self.layers.index(layer)])) if layer in self.layers else []

    def above(self, layer: Layer) -> List[Layer]:
        """The layers opened over this one."""
        self.prune()
        return self.layers[self.layers.index(layer) + 1:] if layer in self.layers else []

    def handle(self, ev) -> bool:
        self.prune()
        for layer in reversed(list(self.layers)):
            if layer.closed or layer.passes(ev):
                continue
            used = layer.handle(ev)
            self.prune()
            if used or layer.modal:
                return True
        return False

    def close_all(self, kind) -> None:
        """Close every open layer of this kind."""
        for layer in list(self.layers):
            if isinstance(layer, kind):
                layer.close()

    def find(self, kind):
        self.prune()
        for layer in reversed(self.layers):
            if isinstance(layer, kind):
                return layer
        return None

    def __iter__(self):
        self.prune()
        return iter(list(self.layers))

    def __len__(self):
        self.prune()
        return len(self.layers)


BLINK_MS = 500           # a blinking cursor is on this long, then off this long


def caret_on(blink_from: Optional[int], now: int) -> bool:
    """Is a blinking cursor showing? BLINK_MS on, as long off, starting
    on at `blink_from` (each key typed starts it again)."""
    return blink_from is None or (now - blink_from) % (2 * BLINK_MS) < BLINK_MS


def next_blink(blink_from: int, now: int) -> int:
    """Milliseconds until a cursor blinking from `blink_from` next turns on
    or off."""
    return BLINK_MS - (now - blink_from) % BLINK_MS
