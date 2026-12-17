"""Slide backgrounds: a color, a dither, a gradient or an image."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from ..pixels.patterns import GRADIENT_BANDS, SOLID_BLACK, Color, Gradient, Paint, Ramp, check_pattern
from ..pixels.surface import H, W, Raster
from .assets import Asset
from .style import hex_color, parse_color, ramp_from_json, ramp_json, rgba



def _opt(c: Optional[Color]) -> Optional[str]:
    return None if c is None else hex_color(c)


def _second(colors: Sequence[Color]) -> Color:
    return colors[1] if len(colors) > 1 else SOLID_BLACK


class Background:
    """What every kind of background declares: how it paints, the colors it
    gives the color chooser's memory, how it is written to a file and read
    back, and how one is made from the colors of whatever was there before
    (so choosing Dither on a plain slide starts from that slide's color)."""
    TYPE = "background"

    def paint(self):
        raise NotImplementedError

    def colors(self) -> List[Color]:
        raise NotImplementedError

    def raster(self) -> Raster:
        return Raster().add_rect(0, 0, W, H, self.paint())

    def stored(self) -> tuple:
        """The files the deck keeps for it (a picture's): none for most."""
        return ()

    def source_file(self) -> str:
        """The file it was chosen from, if it is a picture and that is
        known; else ""."""
        return ""

    def choice(self) -> tuple:
        """What its picker shows and changes: the values it is made from."""
        raise NotImplementedError

    @classmethod
    def made(cls, *chosen) -> "Background":
        """One made from what its picker chose (the arguments of the
        picker's `apply` and `done`)."""
        return cls(*chosen)

    @classmethod
    def from_colors(cls, colors: Sequence[Color]) -> "Background":
        """One of this kind to start choosing from, given the colors of the
        background before it (at least one)."""
        raise NotImplementedError

    def to_json(self) -> dict:
        raise NotImplementedError

    @classmethod
    def from_json(cls, d: dict, asset) -> "Background":
        """Read back what `to_json` wrote; `asset(name)` gives a picture."""
        raise NotImplementedError


@dataclass(frozen=True)
class ColorBg(Background):
    color: Color = SOLID_BLACK
    TYPE = "color"

    def __post_init__(self):
        object.__setattr__(self, "color", rgba(self.color))

    def paint(self):
        return Paint(self.color)

    def colors(self):
        return [self.color]

    def choice(self):
        return (self.color,)

    @classmethod
    def from_colors(cls, colors):
        return cls(colors[0])

    def to_json(self):
        return {"type": self.TYPE, "color": hex_color(self.color)}

    @classmethod
    def from_json(cls, d, asset):
        return cls(parse_color(d["color"]))


@dataclass(frozen=True)
class DitherBg(Background):
    a: Color
    b: Optional[Color]
    pattern: str
    TYPE = "dither"

    def __post_init__(self):
        object.__setattr__(self, "a", rgba(self.a))
        object.__setattr__(self, "b", rgba(self.b))
        check_pattern(self.pattern)

    def paint(self):
        return Paint(self.a, self.b, self.pattern)

    def colors(self):
        return [c for c in (self.a, self.b) if c is not None]

    def choice(self):
        return (self.a, self.b, self.pattern)

    @classmethod
    def from_colors(cls, colors):
        return cls(colors[0], _second(colors), "d8")

    def to_json(self):
        return {"type": self.TYPE, "a": hex_color(self.a), "b": _opt(self.b), "pattern": self.pattern}

    @classmethod
    def from_json(cls, d, asset):
        b = d.get("b")
        return cls(parse_color(d["a"]), None if b is None else parse_color(b), str(d["pattern"]))


@dataclass(frozen=True)
class GradientBg(Background):
    """A gradient, in one of two forms. The new form, `ramp`, runs through
    its colors, spaced evenly, from one edge of the slide to the opposite
    edge, at any angle, in dither bands or smooth (patterns.Ramp). The old
    form, `stops`, runs top to bottom through color stops, each at a
    height, with `bands` dither bands between one stop and the next. A
    deck keeps the old form as it was saved, until the gradient is
    changed in the Gradient box, which makes it the new form."""
    stops: Tuple[Tuple[int, Color], ...] = ()
    bands: int = GRADIENT_BANDS
    ramp: Optional[Ramp] = None
    TYPE = "gradient"

    def __post_init__(self):
        object.__setattr__(self, "stops", tuple((int(y), rgba(c)) for y, c in self.stops))
        if self.ramp is not None:
            object.__setattr__(self, "bands", self.ramp.bands)
        elif not self.stops:
            raise ValueError("a gradient has no colors")
        if self.bands < 1:
            raise ValueError(f"a gradient needs a band or more, not {self.bands}")

    def paint(self):
        if self.ramp is not None:
            return self.ramp.across(0, 0, W, H)
        return Gradient(self.stops, self.bands)

    def colors(self):
        if self.ramp is not None:
            return list(self.ramp.colors)
        return [c for _, c in self.stops]

    def shown_ramp(self) -> Ramp:
        """The gradient as the Gradient box shows it: the old form's colors
        spaced evenly, top to bottom."""
        if self.ramp is not None:
            return self.ramp
        return Ramp(tuple(c for _, c in self.stops), self.bands)

    def choice(self):
        """The gradient the box shows, and what the box keeps until it is
        changed: this background itself, if it is of the old form."""
        return (self.shown_ramp(), None if self.ramp is not None else self)

    @classmethod
    def made(cls, ramp: Ramp, kept: Optional["GradientBg"] = None) -> "GradientBg":
        """What the Gradient box chose: `kept`, the old form as it was, if
        nothing was changed, else the gradient `ramp`."""
        return kept if kept is not None else cls(ramp=ramp)

    @classmethod
    def from_colors(cls, colors):
        return cls(ramp=Ramp((colors[0], _second(colors)), GRADIENT_BANDS))

    def to_json(self):
        if self.ramp is not None:
            return dict({"type": self.TYPE}, **ramp_json(self.ramp))
        return {"type": self.TYPE, "stops": [[y, hex_color(c)] for y, c in self.stops], "bands": self.bands}

    @classmethod
    def from_json(cls, d, asset):
        if "colors" in d:
            return cls(ramp=ramp_from_json(d))
        stops = tuple((int(y), parse_color(c)) for y, c in d["stops"])
        if not stops:
            raise ValueError("a gradient has no colors")
        return cls(stops, int(d.get("bands", GRADIENT_BANDS)))


@dataclass(frozen=True)
class ImageBg(Background):
    """A picture repeated across the slide in every direction. One of the
    repeats has its top-left corner at slide pixel (`x`, `y`), which is the
    slide's top-left corner for a picture chosen from a file, and the place
    of the selected objects for Tile as background (edit/ops.py). The deck
    keeps the picture's pixels (`asset`); `file` is the file it was chosen
    from, a whole path (written relative to the deck's folder,
    doc/pdeck.py), so choosing an image again starts at that file. Empty if
    not known."""
    asset: Asset
    file: str = ""
    x: int = 0
    y: int = 0
    TYPE = "image"

    def stored(self) -> tuple:
        return (self.asset,)

    def source_file(self) -> str:
        return self.file

    def repeats(self) -> bool:
        """Does the slide show more than one copy of the picture: is any of
        the slide outside the copy at (`x`, `y`)?"""
        img = self.asset.frames[0]
        return self.x > 0 or self.y > 0 or self.x + img.w < W or self.y + img.h < H

    def raster(self) -> Raster:
        r = Raster().add_rect(0, 0, W, H, Paint(SOLID_BLACK))
        img = self.asset.frames[0]
        for y in range(self.y % img.h - img.h, H, img.h):
            for x in range(self.x % img.w - img.w, W, img.w):
                r.add_image(img, x, y)
        return r

    def colors(self):
        return []

    def to_json(self):
        out = {"type": self.TYPE, "asset": self.asset.filename}
        if self.file:
            out["file"] = self.file
        if self.x:
            out["x"] = self.x
        if self.y:
            out["y"] = self.y
        return out

    @classmethod
    def from_json(cls, d, asset):
        file = d.get("file", "")
        return cls(asset(d["asset"]), file if isinstance(file, str) else "", int(d.get("x", 0)), int(d.get("y", 0)))


# Every kind of background, by its name in the file. A new kind is one class
# and one entry here (and, to choose it in the program, one line in
# editor/slides.py's BACKGROUND_PICKERS).
BACKGROUNDS = {cls.TYPE: cls for cls in (ColorBg, DitherBg, GradientBg, ImageBg)}
