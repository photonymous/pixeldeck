"""GIFs that start on a click: each slide's numbers, kept in order.

A GIF's `start` is 0 when it plays as soon as its slide appears, and n when
it waits in present mode until the slide's nth click (objects/gif.py). On
each slide, the GIFs that start on a click are numbered 1, 2, 3 and so on,
with no repeats and no gaps. The count covers every GIF on the slide,
including GIFs inside groups. A GIF whose Hold is on never plays, so it has
no number: its `start` is 0.

`set_start` gives one GIF a number as an item is moved in a list: the GIFs
between its old place and its new place move along by one. `tidied` puts
a slide's numbers back in order after any other change (edit/session.py
calls it on every change to the deck, and doc/pdeck.py on every deck read).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .deck import Deck, Slide
from .objects import Obj
from .objects.base import GIF


def gifs(slide: Slide) -> List[Tuple[int, Obj]]:
    """Every GIF on the slide in stacking order, bottom first, including the
    GIFs inside groups and a GIF whose frames are being edited: (the index
    of the top-level object that holds it, the GIF)."""
    out = []
    for n, top in enumerate(slide.objects):
        out.extend((n, o) for o in top.walk() if GIF in o.props())
    return out


def is_click(gif: Obj) -> bool:
    """Does the GIF start on a click? Not if its Hold is on."""
    return gif.start > 0 and gif.hold <= 0


def highest(slide: Slide) -> int:
    """The slide's highest click number: how many GIFs on it start on a click."""
    return sum(1 for _n, g in gifs(slide) if is_click(g))


def numbered(slide: Slide) -> bool:
    """Are the slide's click numbers 1 to n, with no repeats and no gaps, and
    is every other GIF's `start` 0?"""
    got = []
    for _n, g in gifs(slide):
        if is_click(g):
            got.append(g.start)
        elif g.start != 0:
            return False
    return sorted(got) == list(range(1, len(got) + 1))


def with_numbers(slide: Slide, numbers: Sequence[int]) -> Slide:
    """The slide with each GIF given its number from `numbers`, in the order
    of `gifs`. The slide itself if no number changes."""
    it = iter(numbers)

    def renumbered(o: Obj) -> Obj:
        if GIF in o.props():
            return o.with_start(next(it))
        if o.members is not None:
            members = tuple(renumbered(m) for m in o.members)
            return o if all(a is b for a, b in zip(members, o.members)) else replace(o, members=members)
        return o

    objects = tuple(renumbered(o) for o in slide.objects)
    if all(a is b for a, b in zip(objects, slide.objects)):
        return slide
    return replace(slide, objects=objects)


def _assign(count: int, order: Iterable[int]) -> List[int]:
    """Numbers for `count` GIFs: the GIFs at the indices of `order` get 1,
    2, 3 and so on, in that order, and every other GIF gets 0."""
    out = [0] * count
    for k, i in enumerate(order):
        out[i] = k + 1
    return out


def tidied(slide: Slide, before: Optional[Slide] = None) -> Slide:
    """The slide with its click numbers put back in order after a change.
    `before` is the slide as it was before the change, or None for a slide
    read from a file.

    A GIF whose Hold is on gets 0. The GIFs that were on the slide before
    keep their order, and a gap that a removed GIF leaves closes. A GIF that
    is new on the slide (pasted, duplicated or moved there) goes to the end
    of the order, and several new GIFs keep their own order among
    themselves. A GIF is new when no GIF of the slide before had its number
    under the same top-level object. Grouping and ungrouping change the
    top-level object, so a number that no GIF claims that way goes to the
    GIF that has it and is lowest in the stacking order. Without `before`, every GIF counts as being on
    the slide before, and GIFs with the same number go in stacking order,
    bottom first."""
    if numbered(slide):
        return slide
    gs = gifs(slide)
    clicks = [(g.start, i, slide.objects[n].id) for i, (n, g) in enumerate(gs) if is_click(g)]
    if before is None:
        return with_numbers(slide, _assign(len(gs), (i for _s, i, _t in sorted(clicks))))
    had: Dict[int, Set[int]] = {}
    for n, g in gifs(before):
        if is_click(g):
            had.setdefault(g.start, set()).add(before.objects[n].id)
    claimed, kept = set(), set()
    for s, i, top in clicks:                       # the same number under the same object
        if s not in claimed and top in had.get(s, ()):
            claimed.add(s)
            kept.add(i)
    for s, i, _top in clicks:                      # a number that grouping or ungrouping moved
        if s not in claimed and s in had:
            claimed.add(s)
            kept.add(i)
    old = sorted((s, i) for s, i, _t in clicks if i in kept)
    new = sorted((s, i) for s, i, _t in clicks if i not in kept)
    return with_numbers(slide, _assign(len(gs), (i for _s, i in old + new)))


def tidied_deck(deck: Deck, before: Optional[Deck] = None) -> Deck:
    """`tidied` for every slide of the deck. A slide that is the very slide
    `before` had at its place is skipped, since it is in order already. The
    deck itself if nothing changes."""
    slides = []
    for n, slide in enumerate(deck.slides):
        was = before.slides[n] if before is not None and n < len(before.slides) else None
        slides.append(slide if slide is was else tidied(slide, was))
    if all(a is b for a, b in zip(slides, deck.slides)):
        return deck
    return deck.with_slides(slides)


def set_start(slide: Slide, ids: Iterable[int], start: int) -> Slide:
    """The top-level GIFs with these ids set to start on click `start`, or
    immediately for 0. Several GIFs can only be set to start immediately.
    The other GIFs move along as items in a list: moving a GIF from Click 3
    to Click 1 makes Click 1 Click 2 and Click 2 Click 3, and a GIF set to
    start immediately closes its gap. A number past the end joins the end
    of the order. A GIF whose Hold is on keeps 0."""
    slide = tidied(slide)
    ids = set(ids)
    gs = gifs(slide)
    targets = [i for i, (n, g) in enumerate(gs) if slide.objects[n] is g and g.id in ids]
    order = [i for _s, i in sorted((g.start, i) for i, (_n, g) in enumerate(gs)
                                   if is_click(g) and i not in targets)]
    if start > 0 and len(targets) == 1 and gs[targets[0]][1].hold <= 0:
        order.insert(min(start, len(order) + 1) - 1, targets[0])
    return with_numbers(slide, _assign(len(gs), order))


def animates(slide: Slide, started) -> bool:
    """Does the slide change by itself in present mode, where a GIF that
    starts on a click waits on its first frame until it starts? `started`:
    the click numbers that have started. A slide whose only playing GIFs
    are waiting does not animate, so the program can stay idle."""
    for top in slide.visible_objects():
        for o in top.walk():
            if GIF in o.props() and o.animates() and (not is_click(o) or o.start in started):
                return True
    return False
