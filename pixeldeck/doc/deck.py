"""Deck and Slide: frozen values. An edit builds a new deck that shares
everything it did not change, so undo is "use the previous deck"."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Iterable, List, NamedTuple, Optional, Tuple

from .background import Background, ColorBg
from .objects import Obj, Text
from ..pixels.patterns import Color


class Transition(NamedTuple):
    """How one slide gives way to the next. What it looks like is the
    function of the same name in present/transitions.py."""
    name: str            # in the file, and in the slide list
    label: str           # in the Transition menu, with its hot letter


# In menu order. A new transition is one line here and one function there.
TRANSITIONS: Tuple[Transition, ...] = (
    Transition("cut", "&Cut"), Transition("dissolve", "&Dissolve"), Transition("fade", "&Fade"),
    Transition("wipe left", "Wipe &left"), Transition("wipe right", "Wipe &right"),
    Transition("blinds", "&Blinds"), Transition("push", "&Push"),
)
TRANSITION_NAMES = tuple(t.name for t in TRANSITIONS)


@dataclass(frozen=True)
class Slide:
    """A background, a transition and a z-ordered tuple of objects.

    A slide has no name apart from its title, and the title is a text object
    on the slide (`title_id`). A title that is not wanted on the slide is
    hidden, not removed, so it still names the slide in the slide list.
    """
    objects: Tuple[Obj, ...] = ()
    background: Background = field(default_factory=ColorBg)
    transition: str = "cut"
    title_id: Optional[int] = None
    title_shown: bool = True

    def __post_init__(self):
        object.__setattr__(self, "objects", tuple(self.objects))

    # -- the title --------------------------------------------------------------
    @property
    def title_obj(self) -> Optional[Text]:
        if self.title_id is None:
            return None
        return self.find(self.title_id)

    @property
    def title(self) -> str:
        t = self.title_obj
        return t.text if t is not None else ""

    def is_hidden(self, obj: Obj) -> bool:
        return not self.title_shown and obj.id == self.title_id

    def visible_objects(self) -> List[Obj]:
        return [o for o in self.objects if not self.is_hidden(o)]

    def animates(self) -> bool:
        """Does it change by itself as time passes (a GIF playing on it)?"""
        return any(obj.animates() for obj in self.visible_objects())

    # -- objects ----------------------------------------------------------------
    def find(self, oid: int) -> Optional[Obj]:
        for o in self.objects:
            if o.id == oid:
                return o
        return None

    def index(self, oid: int) -> int:
        for n, o in enumerate(self.objects):
            if o.id == oid:
                return n
        return -1

    def with_objects(self, objects: Iterable[Obj]) -> "Slide":
        objects = tuple(objects)
        tid = self.title_id
        if tid is not None and not any(o.id == tid for o in objects):
            tid = None
        return replace(self, objects=objects, title_id=tid)

    def replace_obj(self, obj: Obj) -> "Slide":
        return self.with_objects(obj if o.id == obj.id else o for o in self.objects)

    def add(self, *objs: Obj) -> "Slide":
        return self.with_objects(self.objects + tuple(objs))

    def remove(self, ids) -> "Slide":
        ids = set(ids)
        return self.with_objects(o for o in self.objects if o.id not in ids)


RGB = Tuple[int, int, int]
PALETTE_ROW = 16         # a row of the color chooser: the recent colors kept, the custom slots


@dataclass(frozen=True)
class Deck:
    """`recent` and `custom` are two of the color chooser's rows of swatches,
    kept with the deck (section 8.1): the colors chosen last, newest first,
    and the colors the author put in its slots, each where it was put
    (None: an empty slot; empty slots at the end are left out)."""
    slides: Tuple[Slide, ...] = (Slide(),)
    recent: Tuple[RGB, ...] = ()
    custom: Tuple[RGB, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "slides", tuple(self.slides))
        object.__setattr__(self, "recent", tuple(tuple(c[:3]) for c in self.recent))
        custom = [tuple(c[:3]) if c is not None else None for c in self.custom]
        while custom and custom[-1] is None:
            custom.pop()
        object.__setattr__(self, "custom", tuple(custom))

    def with_custom(self, other: "Deck") -> "Deck":
        """This deck with `other`'s custom colors."""
        return self if self.custom == other.custom else replace(self, custom=other.custom)

    def next_id(self) -> int:
        top = 0
        for s in self.slides:
            for obj in s.objects:
                for o in obj.walk():
                    if o.id > top:
                        top = o.id
        return top + 1

    def with_slide(self, n: int, slide: Slide) -> "Deck":
        slides = list(self.slides)
        slides[n] = slide
        return replace(self, slides=tuple(slides))

    def with_slides(self, slides) -> "Deck":
        return replace(self, slides=tuple(slides))

    def assets(self):
        found = {}
        for s in self.slides:
            for bg_asset in s.background.stored():
                found[bg_asset.id] = bg_asset
            for obj in s.objects:
                for o in obj.walk():
                    for a in o.stored():
                        found[a.id] = a
        return found


def new_deck(paper: Optional[Color] = None) -> Deck:
    """An untitled deck with one empty slide, plain `paper` (black unless
    told otherwise: a slide with no background of its own is black)."""
    return Deck((Slide() if paper is None else Slide(background=ColorBg(paper)),))
