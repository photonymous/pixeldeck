"""The seven transitions. Each is a function of the two slides and the time
since it started; every one except Cut lasts half a second. Nothing is ever
blended: each frame's pixels come from one slide or the other, or are one
slide stepped darker."""

from __future__ import annotations

import random
from typing import Callable, Dict, List

from ..pixels.surface import H, W, Surface

DURATION_MS = 500
FADE_STEPS = 4            # four steps darker to black, then four steps brighter

_dissolve_order: List[float] = []


# What each transition of doc/deck.py's TRANSITIONS looks like part way
# through: name -> (from, to, milliseconds in) -> frame.
FRAMES: Dict[str, Callable] = {}


def transition(name: str):
    def register(fn):
        FRAMES[name] = fn
        return fn
    return register


def _dissolve_thresholds() -> List[float]:
    """One fixed random number per pixel: a pixel turns over when the
    transition's progress passes it."""
    if not _dissolve_order:
        rng = random.Random(7)
        _dissolve_order.extend(rng.random() for _ in range(W * H))
    return _dissolve_order


@transition("cut")
def cut(a: Surface, b: Surface, t: int) -> Surface:
    return b


@transition("dissolve")
def dissolve(a: Surface, b: Surface, t: int) -> Surface:
    p = t / DURATION_MS
    out = a.copy()
    th = _dissolve_thresholds()
    out.take_pixels(b, [i for i, r in enumerate(th) if r < p])
    return out


@transition("fade")
def fade(a: Surface, b: Surface, t: int) -> Surface:
    k = -(-2 * FADE_STEPS * t // DURATION_MS)          # 0..8, rounded up
    if k <= FADE_STEPS:
        return a.scaled(FADE_STEPS, FADE_STEPS - k)
    return b.scaled(FADE_STEPS, k - FADE_STEPS)


def _wipe(a: Surface, b: Surface, t: int, from_left: bool) -> Surface:
    cols = -(-W * t // DURATION_MS)
    out = a.copy()
    for y in range(H):
        out.take_span(b, y, 0 if from_left else W - cols, cols)
    return out


@transition("wipe left")
def wipe_left(a, b, t):
    """The new slide comes in from the right edge, moving left."""
    return _wipe(a, b, t, from_left=False)


@transition("wipe right")
def wipe_right(a, b, t):
    """The new slide comes in from the left edge, moving right."""
    return _wipe(a, b, t, from_left=True)


BLIND = 15


@transition("blinds")
def blinds(a: Surface, b: Surface, t: int) -> Surface:
    rows = -(-BLIND * t // DURATION_MS)
    out = a.copy()
    for y in range(H):
        if y % BLIND < rows:
            out.take_span(b, y, 0, W)
    return out


@transition("push")
def push(a: Surface, b: Surface, t: int) -> Surface:
    """The new slide pushes the old one out to the left."""
    shift = -(-W * t // DURATION_MS)
    out = Surface()
    for y in range(H):
        out.take_span(a, y, 0, W - shift, from_x=shift)
        out.take_span(b, y, W - shift, shift, from_x=0)
    return out


def frame(name: str, a: Surface, b: Surface, t: int) -> Surface:
    if name == "cut" or t >= DURATION_MS:
        return b
    return FRAMES.get(name, cut)(a, b, max(0, t))
