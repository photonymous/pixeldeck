"""What can be done to the frames of a GIF, as plain functions: a GIF in, a
new GIF out (as slides.py does for a deck's slides). A GIF that holds one
of its frames (`Gif.held`) goes on holding that frame wherever it goes, and
plays again if it goes away or the GIF is left with one frame."""

from __future__ import annotations

from typing import Optional


def held_after(new, old, where):
    """`new` (frames changed from `old`) holding the frame `old` held, where
    `where(k)` says it went (counted from 0), or playing if it went away
    (None) or no longer is one of several."""
    k = old.held()
    if k is None or new.frame_count() < 2:
        return new.with_hold(0)
    to = where(k)
    return new.with_hold(0 if to is None else to + 1)


def copied(g, n: int):
    """A copy of frame n, after it."""
    f = g.frames()
    return held_after(g.with_frames(f.cels[:n + 1] + f.cels[n:], f.times[:n + 1] + f.times[n:]), g,
                      lambda k: k + 1 if k > n else k)


def removed(g, n: int):
    """Frame n gone; None if it is the only one (a GIF keeps at least one)."""
    f = g.frames()
    if len(f.cels) < 2:
        return None
    return held_after(g.with_frames(f.cels[:n] + f.cels[n + 1:], f.times[:n] + f.times[n + 1:]), g,
                      lambda k: None if k == n else k - 1 if k > n else k)


def swapped(g, n: int, m: int):
    """Frames n and m change places; None if m is not one of its frames."""
    f = g.frames()
    if not 0 <= m < len(f.cels):
        return None
    cels, times = list(f.cels), list(f.times)
    cels[n], cels[m] = cels[m], cels[n]
    times[n], times[m] = times[m], times[n]
    return held_after(g.with_frames(cels, times), g, lambda k: m if k == n else n if k == m else k)


def timed(g, ms: int, n: Optional[int]):
    """Frame n's time (every frame's, for None) set to `ms`."""
    f = g.frames()
    return g.with_frames(f.cels, [ms if n is None or k == n else t for k, t in enumerate(f.times)])


def hold_toggled(g, n: int):
    """Holding frame n; already holding it, playing again."""
    return g.with_hold(0 if g.held() == n else n + 1)
