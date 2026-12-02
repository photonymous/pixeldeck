"""Style: how an object is drawn. One frozen value shared by every object."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional, Tuple

from ..pixels.patterns import SOLID_WHITE, Color, Paint, check_pattern

NO_COLOR = (0, 0, 0, 0)         # no color: fully see-through, the one value it has everywhere

# The four dash choices of Object > Dashes, as (on, off) pixels along the
# path. Other pairs can exist in a deck; then no menu entry is checked.
DASHES = {"solid": None, "dotted": (1, 2), "dashed": (4, 3), "long": (8, 4)}


def rgba(c: Optional[Color]) -> Optional[Color]:
    """Colors are always kept as (r, g, b, a)."""
    if c is None:
        return None
    c = tuple(int(v) for v in c)
    return c if len(c) == 4 else c[:3] + (255,)


def visible(c: Optional[Color]) -> bool:
    return c is not None and (len(c) == 3 or c[3] > 0)


def hex_color(c: Color) -> str:
    c = rgba(c)
    return "#%02X%02X%02X%02X" % c


def parse_color(text: str) -> Color:
    if not (isinstance(text, str) and text.startswith("#") and len(text) in (7, 9)):
        raise ValueError(f"not a color: {text!r}")
    v = int(text[1:], 16)
    if len(text) == 7:
        return ((v >> 16) & 255, (v >> 8) & 255, v & 255, 255)
    return ((v >> 24) & 255, (v >> 16) & 255, (v >> 8) & 255, v & 255)


@dataclass(frozen=True)
class Style:
    ink: Optional[Color] = SOLID_WHITE              # outline, line, text and pencil color
    width: int = 1                            # 1 to 6 px
    fill: Optional[Color] = None              # fill color A; None = hollow
    fill2: Optional[Color] = None             # fill color B of a dither; None = see-through
    pattern: str = "solid"                    # one of patterns.PATTERNS
    dash: Optional[Tuple[int, int]] = None    # (on, off); None = solid
    arrow_start: bool = False
    arrow_end: bool = False

    def __post_init__(self):
        for name in ("ink", "fill", "fill2"):
            object.__setattr__(self, name, rgba(getattr(self, name)))
        check_pattern(self.pattern)
        if self.dash is not None:
            object.__setattr__(self, "dash", tuple(self.dash))

    def fill_paint(self) -> Optional[Paint]:
        if self.fill is None:
            return None
        return Paint(self.fill, self.fill2, self.pattern)

    def with_(self, **kw) -> "Style":
        return replace(self, **kw)

    def arrows_name(self) -> str:
        """Its arrow ends in a word: how the tests ask (the program asks the
        two fields)."""
        return {(False, False): "none", (False, True): "end", (True, False): "start",
                (True, True): "both"}[(self.arrow_start, self.arrow_end)]
