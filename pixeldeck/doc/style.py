"""Style: how an object is drawn. One frozen value shared by every object."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable, Optional, Tuple

from ..pixels.patterns import GRADIENT_ANGLE, GRADIENT_BANDS, SOLID_WHITE, Color, Paint, Ramp, check_pattern

NO_COLOR = (0, 0, 0, 0)         # no color: fully transparent, the one value it has everywhere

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


def ramp_json(ramp: Ramp) -> dict:
    """A gradient as a deck writes it: its colors, its bands and its angle,
    `smooth` only when it is smooth, and `dither` only when it is not
    dithered."""
    out = {"colors": [hex_color(c) for c in ramp.colors], "bands": ramp.bands, "angle": ramp.angle}
    if ramp.smooth:
        out["smooth"] = True
    if not ramp.dither:
        out["dither"] = False
    return out


def ramp_from_json(d: dict) -> Ramp:
    """Read back what `ramp_json` wrote. ValueError if it is not a gradient."""
    colors = d.get("colors")
    if not isinstance(colors, list) or not colors:
        raise ValueError("a gradient has no colors")
    for name in ("bands", "angle"):
        if isinstance(d.get(name), bool) or not isinstance(d.get(name, 0), int):
            raise ValueError(f"a gradient's {name} is not a whole number")
    return Ramp(tuple(parse_color(c) for c in colors), d.get("bands", GRADIENT_BANDS),
                d.get("angle", GRADIENT_ANGLE), d.get("smooth") is True, d.get("dither") is not False)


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
    gradient: Optional[Ramp] = None           # an interior gradient, in place of fill, fill2 and pattern

    def __post_init__(self):
        for name in ("ink", "fill", "fill2"):
            object.__setattr__(self, name, rgba(getattr(self, name)))
        check_pattern(self.pattern)
        if self.dash is not None:
            object.__setattr__(self, "dash", tuple(self.dash))

    def fill_paint(self, area: Iterable[Tuple[int, int]] = ()):
        """The interior's paint. `area`: the pixels it fills (a rectangle's
        corners will do), which a gradient runs from edge to edge of."""
        if self.gradient is not None:
            return self.gradient.over(area)
        if self.fill is None:
            return None
        return Paint(self.fill, self.fill2, self.pattern)

    def with_(self, **kw) -> "Style":
        """With these values. A new interior color or dither (`fill`,
        `fill2` or `pattern`) replaces a gradient, unless a gradient is
        given too."""
        if "gradient" not in kw and kw.keys() & {"fill", "fill2", "pattern"}:
            kw["gradient"] = None
        return replace(self, **kw)

    def rotated(self, angle: int, flip: bool = False) -> "Style":
        """As the object's style after the object was mirrored left to right
        (`flip`) and rotated clockwise by `angle` degrees: its gradient
        rotates and mirrors with it."""
        if self.gradient is None or (not angle and not flip):
            return self
        return replace(self, gradient=self.gradient.rotated(angle, flip))

    def colors(self) -> list:
        """Its colors that are set: the color chooser's memory takes these."""
        out = [c for c in (self.ink, self.fill, self.fill2) if c is not None]
        if self.gradient is not None:
            out += [c for c in self.gradient.colors if c not in out]
        return out

    def arrows_name(self) -> str:
        """Its arrow ends in a word: how the tests ask (the program asks the
        two fields)."""
        return {(False, False): "none", (False, True): "end", (True, False): "start",
                (True, True): "both"}[(self.arrow_start, self.arrow_end)]
