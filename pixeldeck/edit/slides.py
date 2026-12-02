"""What can be done to the slides of a deck, as plain functions: a deck in,
a new deck out. (What is done to the objects of one slide is in ops.py.)
"""

from __future__ import annotations

from dataclasses import replace
from typing import Callable, Optional, Tuple

from ..doc.deck import Deck, Slide
from ..doc.objects import Text
from ..doc.style import Style

TITLE_AT = (12, 8)        # where a slide's title starts out


def new_title(new_id: int, font: str, sx, sy, ink, smooth: bool = False, line_gap: int = 0) -> Text:
    """An empty title, for a slide that has none to take after."""
    return Text(*TITLE_AT, "", font, sx, sy, Style(ink=ink), new_id, smooth=smooth, line_gap=line_gap)


def blank_after(deck: Deck, n: int, title_for: Callable[[int], Text]) -> Slide:
    """A new slide takes its title's font, color, scale and position, and
    its background, from the slide before it."""
    prev = deck.slides[n]
    nid = deck.next_id()
    t = prev.title_obj
    title = replace(t, text="", id=nid) if t is not None else title_for(nid)
    return Slide((title,), prev.background, "cut", nid, True)


def copy_of(deck: Deck, n: int) -> Slide:
    """Slide n again, its objects under fresh ids."""
    src = deck.slides[n]
    nid = deck.next_id()
    ids = {}
    objs = []
    for o in src.objects:
        ids[o.id] = nid
        objs.append(o.with_id(nid))
        nid += 1
    return replace(src, objects=tuple(objs), title_id=ids.get(src.title_id))


def insert_after(deck: Deck, n: int, slide: Slide) -> Deck:
    slides = list(deck.slides)
    slides.insert(n + 1, slide)
    return deck.with_slides(slides)


def remove(deck: Deck, n: int) -> Deck:
    """Without slide n; a deck keeps at least one slide."""
    if len(deck.slides) < 2:
        return deck
    slides = list(deck.slides)
    del slides[n]
    return deck.with_slides(slides)


def swap(deck: Deck, n: int, step: int) -> Tuple[Deck, int]:
    """Slide n one place earlier (-1) or later (+1): (the deck, where it is now)."""
    m = n + step
    if not 0 <= m < len(deck.slides):
        return deck, n
    slides = list(deck.slides)
    slides[n], slides[m] = slides[m], slides[n]
    return deck.with_slides(slides), m


def followed(current: int, n: int, m: int) -> int:
    """Where the current slide is after slides n and m changed places."""
    return m if current == n else n if current == m else current


# -- titles -----------------------------------------------------------------------------------
def with_title(deck: Deck, n: int, title_for: Callable[[int], Text]) -> Deck:
    """The deck, with slide n given an empty title if it has none."""
    slide = deck.slides[n]
    if slide.title_obj is not None:
        return deck
    title = title_for(deck.next_id())
    return deck.with_slide(n, replace(slide.add(title), title_id=title.id))


def retitled(deck: Deck, n: int, text: str, shown: Optional[bool] = None) -> Deck:
    """Slide n's title says `text`, and, given `shown`, is shown on the
    slide or hidden (it names the slide in the slide list either way)."""
    slide = deck.slides[n]
    slide = slide.replace_obj(slide.title_obj.with_text(text))
    if shown is not None:
        slide = replace(slide, title_shown=shown)
    return deck.with_slide(n, slide)


# -- backgrounds and transitions --------------------------------------------------------------
def set_background(deck: Deck, n: int, bg) -> Deck:
    return deck.with_slide(n, replace(deck.slides[n], background=bg))


def background_to_all(deck: Deck, n: int) -> Deck:
    bg = deck.slides[n].background
    return deck.with_slides(replace(sl, background=bg) for sl in deck.slides)


def set_transition(deck: Deck, n: int, name: str) -> Deck:
    return deck.with_slide(n, replace(deck.slides[n], transition=name))


def transition_to_all(deck: Deck, n: int) -> Deck:
    name = deck.slides[n].transition
    return deck.with_slides(replace(sl, transition=name) for sl in deck.slides)
