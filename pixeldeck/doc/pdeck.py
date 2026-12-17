"""The `.pdeck` file: a zip archive holding `deck.json` and `assets/`.

`deck.json` holds the format version, the slides, their objects and styles.
`assets/` holds the original bytes of every imported GIF and background
image, a bitmap's pixels as a PNG, and an edited GIF's frames as one PNG
holding them one under another; each is stored once, named by a hash of
its bytes.

Reading never half-loads: any problem raises `DeckError` and nothing else.
"""

from __future__ import annotations

import io
import json
import posixpath
import zipfile
from fractions import Fraction
from dataclasses import fields, replace
from functools import lru_cache
from typing import Dict, Optional, Tuple, get_type_hints

from ..pixels import font, png
from ..pixels.errors import ImageError
from ..pixels.palette import AUTO, FULL
from ..pixels.distort import convex, corner_points
from ..pixels.resample import MODES, NEAREST
from .assets import Asset
from .background import BACKGROUNDS, GradientBg, ImageBg
from .deck import TRANSITION_NAMES, Deck, Slide
from .objects import KINDS, Obj, Bitmap
from .objects import base
from .objects.base import TEXT
from .objects.gif import Frames
from .objects.mirroring import Mirroring, kept as kept_mirror
from .objects.polygon import Pivot
from .objects.rotatable import BACKDROPS, CHECKER, Pin, Quad
from .starts import tidied_deck
from .style import Style, hex_color, parse_color, ramp_from_json, ramp_json

# The format this program writes. Format 1 is the first public one. The
# number goes up whenever the file changes, so that a deck is never misread.
# While the version starts with 0 nothing older is promised: an older format
# is brought up to date by a step in UPGRADES where one is cheap, and
# refused otherwise (SPECIFICATION.md, section 5).
FORMAT = 6
OLDEST = 1                             # the oldest format read: always 1, so every deck saved opens (SPECIFICATION.md, 5)
EXTENSION = ".pdeck"


def _format_1(raw: dict) -> dict:
    """The `deck.json` of format 1 as format 2 writes it. Format 2 renamed
    three keys: a photo's `bits` of 17 (every color) or 18 (the palette
    that the picture was drawn in) became `palette` with "full" or "auto",
    a group's `children` became `members`, and a background image's
    `source` became `file`. A bitmap's `src_w` and `src_h`, which no
    format reads, are no longer written. Anything that is not where the
    format puts it is left for the reader to refuse."""
    def objects(objs):
        if not isinstance(objs, list):
            return objs
        out = []
        for o in objs:
            if isinstance(o, dict):
                o = dict(o)
                if o.get("type") == "photo" and o.get("bits") in (FULL, AUTO) and not isinstance(o["bits"], bool):
                    o["palette"] = PALETTES[o.pop("bits")]
                if o.get("type") == "group" and "children" in o:
                    o["members"] = objects(o.pop("children"))
            out.append(o)
        return out

    slides = []
    for s in raw["slides"]:
        if isinstance(s, dict):
            s = dict(s)
            if "objects" in s:
                s["objects"] = objects(s["objects"])
            bg = s.get("background")
            if isinstance(bg, dict) and bg.get("type") == "image" and "source" in bg:
                bg = dict(bg)
                bg["file"] = bg.pop("source")
                s["background"] = bg
        slides.append(s)
    return dict(raw, slides=slides)


def _format_2(raw: dict) -> dict:
    """The `deck.json` of format 2 as format 3 writes it: unchanged. Format
    3 added gradients of a new form, beside the old one: a gradient
    background's `colors`, `angle`, `smooth` and `dither`, and a style's
    `gradient`.
    A deck of format 2 has none of them and draws as it did."""
    return raw


def _format_3(raw: dict) -> dict:
    """The `deck.json` of format 3 as format 4 writes it: unchanged. Format
    4 added an object kind, the QR code (`qr`). A deck of format 3 has none
    and draws as it did."""
    return raw


def _format_4(raw: dict) -> dict:
    """The `deck.json` of format 4 as format 5 writes it: unchanged. Format
    5 added a GIF's `start`, the click that starts it in present mode. A
    deck of format 4 has none, so every GIF plays as soon as its slide
    appears, as it did. Format 5 also added a picture's `quad`, where the
    four corners of a distorted bitmap, GIF or photo are. A deck of format
    4 has none, so no picture is distorted."""
    return raw


def _format_5(raw: dict) -> dict:
    """The `deck.json` of format 5 as format 6 writes it: unchanged. Format
    6 added an image background's `x` and `y`, the slide pixel at which one
    of the repeats has its top-left corner. A deck of format 5 has neither,
    so its image repeats from the slide's top-left corner, as it did."""
    return raw


# Format n: a function from its deck.json to format n + 1's.
UPGRADES: Dict[int, object] = {1: _format_1, 2: _format_2, 3: _format_3, 4: _format_4, 5: _format_5}


class DeckError(Exception):
    """The file is not a Pixel Deck file, or it is damaged."""


class TooLarge(DeckError):
    """An object is larger than the limit for its kind (`_check`)."""


class Refused(DeckError):
    """`loads` would refuse the deck (`check`, `dumps`), so the deck is not
    written. `slide` is the slide's number, counted from 1, and `obj` is
    the object. `why` gives the reason: "large" if the object is too
    large, "id" if another object has the same id, and "value" for any
    other reason. Two reasons concern the entire deck, and for them
    `slide` is 0 and `obj` is None: "json" if deck.json would be larger
    than JSON_LIMIT, and "total" if all entries together would be larger
    than UNPACKED_LIMIT."""

    def __init__(self, message: str, slide: int, obj, why: str):
        super().__init__(message)
        self.slide, self.obj, self.why = slide, obj, why


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------
def _color(c):
    return None if c is None else hex_color(c)


def _style(s: Style) -> dict:
    out = {"ink": _color(s.ink), "width": s.width, "fill": _color(s.fill),
           "fill2": _color(s.fill2), "pattern": s.pattern,
           "dash": list(s.dash) if s.dash else None,
           "arrow_start": s.arrow_start, "arrow_end": s.arrow_end}
    if s.gradient is not None:
        out["gradient"] = ramp_json(s.gradient)
    return out


# How a field of an object is written and read back, by its declared type.
# A kind may use any of these for a new field and need nothing here; a field
# of a type that is not listed fails a rule test at once.
Points = Tuple[Tuple[int, int], ...]
Members = Tuple[Obj, ...]


def _same(v):
    return v


FIELDS = {
    # type: (as written, as read back given `asset(name)`)
    int: (_same, lambda v, asset: int(v)),
    float: (lambda v: int(v) if v == int(v) else v, lambda v, asset: float(v)),    # a whole number as one
    str: (_same, lambda v, asset: str(v)),
    bool: (_same, lambda v, asset: bool(v)),
    Style: (lambda v: _style(v), lambda v, asset: _read_style(v)),
    Asset: (lambda v: v.filename, lambda v, asset: asset(v)),
    Optional[Asset]: (lambda v: v.filename, lambda v, asset: asset(v)),
    Optional[Frames]: (lambda v: {"png": v.asset.filename, "times": list(v.times)},
                       lambda v, asset: Frames.from_png(asset(v["png"]).frames[0], v["times"])),
    Points: (lambda v: [list(p) for p in v], lambda v, asset: tuple((int(x), int(y)) for x, y in v)),
    Members: (lambda v: [_object(c) for c in v], lambda v, asset: tuple(_read_object(c, asset) for c in v)),
    Optional[Pin]: (lambda v: [_exact_out(n) for n in v.numbers()], lambda v, asset: _read_pin(v)),
    Pivot: (lambda v: [_exact_out(n) for n in v], lambda v, asset: _read_pivot(v)),
    Optional[Mirroring]: (lambda v: _mirror_out(v), lambda v, asset: _read_mirror(v)),
    Optional[Quad]: (lambda v: list(v), lambda v, asset: _read_quad(v)),
}
PIXELS = "rgba"                  # a bitmap's pixels: not in deck.json but a PNG among the assets ("png")
# Never written: a bitmap's size in pixels, which its PNG gives (`_bitmap`).
NOT_WRITTEN = ("src_w", "src_h")
# A photo's two color settings past 16 bits, as the file names them: every
# color, and the palette that the picture was drawn in. An object of any
# kind with a `bits` field at one of these settings writes `palette` and
# no `bits`, so `bits` always holds a bit depth.
PALETTES = {FULL: "full", AUTO: "auto"}
BITS_OF = {name: bits for bits, name in PALETTES.items()}
# Written only when they are not what an object starts with, to keep the
# file short: how it is rotated, a text's alignment, whether it is Soft
# and the space between its lines, a GIF's edited frames, its backdrop,
# the click that starts it. A field that is None (an edited GIF's file) is
# not written either.
WHEN_SET = ("angle", "flip", "align", "edited", "interp", "smooth", "line_gap", "backdrop", "start")


@lru_cache(maxsize=None)
def field_types(cls) -> Dict[str, object]:
    """{field name: declared type} of an object kind, in field order."""
    hints = get_type_hints(cls)
    return {f.name: hints[f.name] for f in fields(cls)}


@lru_cache(maxsize=None)
def _default(cls, name: str):
    """What a field of an object kind is when nothing sets it."""
    return next(f.default for f in fields(cls) if f.name == name)


def _object(obj) -> dict:
    out = {"type": obj.TYPE}
    for name, kind in field_types(type(obj)).items():
        v = getattr(obj, name)
        if name == PIXELS:
            out["png"] = obj.asset.filename
        elif name in NOT_WRITTEN:
            pass
        elif name == "bits" and v in PALETTES:
            out["palette"] = PALETTES[v]
        elif v is not None and not (name in WHEN_SET and v == _default(type(obj), name)):
            out[name] = FIELDS[kind][0](v)
    return out


def whole_path(path: str) -> bool:
    """Is this a path from the top of the tree (`/home/ada/sky.png`, or on
    Windows `C:/Users/ada/sky.png`), and not one relative to a folder?"""
    return posixpath.isabs(path) or (len(path) > 2 and path[1:3] == ":/" and path[0].isalpha())


def _source_out(bg: dict, folder: Optional[str]) -> dict:
    """A background picture's file, as written: relative to the deck's
    folder, so the deck and its pictures can move together. Only a file
    inside that folder is named at all: a deck passed on never tells where
    else its pictures came from (`../../Clients/Acme/logo.png`)."""
    src = bg.get("file")
    if not src:
        return bg
    rel = posixpath.relpath(src, folder) if folder and whole_path(src) else ""
    if not rel or not _inside(rel):
        bg = {k: v for k, v in bg.items() if k != "file"}
    else:
        bg = dict(bg, file=rel)
    return bg


def _inside(rel: str) -> bool:
    """Is this relative path one inside the deck's folder: not a whole path,
    not a network place (`//server/share`), no step up (`..`)?"""
    return bool(rel) and not whole_path(rel) and not rel.startswith(("/", "\\")) \
        and ".." not in rel.replace("\\", "/").split("/")


def _source_in(bg, folder: Optional[str]):
    """A background picture's file, as read: a whole path again, inside the
    deck's folder. Anything else a file says is not followed."""
    src = bg.source_file()
    if not src:
        return bg
    if folder and _inside(src):
        return replace(bg, file=posixpath.normpath(posixpath.join(folder, src)))
    return replace(bg, file="")


def to_json(deck: Deck, folder: Optional[str] = None) -> dict:
    """`folder`: the deck file's folder, which background pictures' files
    are written relative to. The color chooser's recent and custom colors
    are written only when there are some, so a deck without them reads the
    same in a program that does not know them."""
    out = {
        "format": FORMAT,
        "program": "Pixel Deck",
        "slides": [{"background": _source_out(s.background.to_json(), folder), "transition": s.transition,
                    "title": s.title_id, "title_shown": s.title_shown,
                    "objects": [_object(o) for o in s.objects]} for s in deck.slides],
    }
    for name in ("recent", "custom"):
        colors = getattr(deck, name)
        if colors:
            out[name] = ["#%02X%02X%02X" % tuple(c) if c is not None else None for c in colors]
    return out


def check(deck: Deck) -> None:
    """Raise `Refused` if `loads` would refuse this deck after it is
    written. `loads` refuses an object outside the limits of `_check`, and
    two objects of the deck with the same id. The writer and the reader
    apply the same rules, so a deck that is saved can always be opened
    again."""
    seen = set()
    for n, slide in enumerate(deck.slides):
        for top in slide.objects:
            if top.id in seen:
                raise Refused(f"two objects have the id {top.id}", n + 1, top, "id")
            seen.add(top.id)
            for obj in top.walk():
                try:
                    _check(obj)
                except DeckError as e:
                    raise Refused(str(e), n + 1, obj, "large" if isinstance(e, TooLarge) else "value") from e


def with_unique_ids(deck: Deck) -> Deck:
    """Return `deck` with every id used only once. When two objects have
    the same id, the first object keeps the id and the second object takes
    an id that no object has. The first object is the object on the
    earlier slide, or the lower object when both are on the same slide.
    Each slide's title stays the same object. The slides are drawn as
    before, with one exception: an object that had the id of a hidden
    title was hidden together with the title, and is drawn after it has
    an id of its own.

    Two objects with the same id are a fault in the program, and `loads`
    refuses a deck that holds two such objects. The editor repairs the
    open deck with this function before it saves (`FileOps.write`), so
    that the fault never prevents the author from saving the deck."""
    seen, fresh = set(), deck.next_id()
    for n, slide in enumerate(deck.slides):
        title, title_id, objects, changed = slide.title_obj, slide.title_id, [], False
        for obj in slide.objects:
            if obj.id in seen:
                if obj is title:
                    title_id = fresh
                obj, fresh, changed = obj.with_id(fresh), fresh + 1, True
            seen.add(obj.id)
            objects.append(obj)
        if changed:
            deck = deck.with_slide(n, replace(slide, objects=tuple(objects), title_id=title_id))
    return deck


def fits(obj) -> bool:
    """Is this object within the limits that `loads` applies (`_check`)?
    The editor calls this function before it makes or changes a text
    object from pasted or typed text, which can be of any length."""
    try:
        _check(obj)
    except DeckError:
        return False
    return True


def savable(obj) -> bool:
    """Can a deck that holds this object be saved? Every object inside the
    object is a kind of object that the file format knows (`KINDS`), and is
    within the limits that `fits` checks. Paste refuses any other object,
    such as the frame of a GIF whose frames are edited."""
    return all(KINDS.get(o.TYPE) is type(o) and fits(o) for o in obj.walk())


def dumps(deck: Deck, folder: Optional[str] = None, checked: bool = True) -> bytes:
    """Return the deck as the bytes of its file. A deck that `loads` would
    refuse is not written: `Refused` is raised instead. `check` tests each
    object. The sizes of deck.json and of all entries together are tested
    against JSON_LIMIT and UNPACKED_LIMIT before the zip is built, as
    `_Entries` counts them when the deck is read. When `checked` is false,
    the deck is written without these checks. Two callers pass false. The
    copy that is saved when the screen cannot be drawn is better unchecked
    than not saved. Objects on the clipboard are checked when they are
    read."""
    if checked:
        check(deck)
    text = font.mended(json.dumps(to_json(deck, folder), indent=1, ensure_ascii=False)).encode("utf-8", "replace")
    assets = sorted(deck.assets().values(), key=lambda a: a.id)
    if checked:
        if len(text) > JSON_LIMIT:
            raise Refused("deck.json is too large", 0, None, "json")
        if len(text) + sum(len(a.data) for a in assets) > UNPACKED_LIMIT:
            raise Refused("the entries are too large together", 0, None, "total")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(_entry("deck.json"), text)
        for asset in assets:
            z.writestr(_entry("assets/" + asset.filename), asset.data, zipfile.ZIP_STORED)
    return buf.getvalue()


def _entry(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    return info


# ---------------------------------------------------------------------------
# Objects on the clipboard
# ---------------------------------------------------------------------------
# Copied objects travel to another Pixel Deck inside the PNG put on the system
# clipboard (edit/clipboard.py): a chunk of its own holding them as a deck of
# one slide, in this file's form and format, read with the same checks. The
# kind is private and ancillary (`pd`: every other program passes it over),
# and not safe to copy (`B`): a program that edits the picture drops it, so it
# never carries objects the picture no longer shows.
CLIP_CHUNK = b"pdOB"
CLIP_LIMIT = 64 << 20         # bytes, packed and unpacked: a larger chunk is not read


def objects_dumps(objs) -> bytes:
    """These objects, with what they need (a bitmap's pixels, a GIF's file
    or frames, a photo's picture), as a deck of one slide."""
    return dumps(Deck((Slide(tuple(objs)),)), checked=False)     # `objects_loads` checks them as they are read


def objects_loads(data: bytes) -> Tuple[Obj, ...]:
    """The objects `objects_dumps` wrote. Anything else, damaged, made in a
    format this program does not read, or too large, raises DeckError."""
    if len(data) > CLIP_LIMIT:
        raise DeckError("too large")
    try:
        unpacked = sum(i.file_size for i in zipfile.ZipFile(io.BytesIO(data)).infolist())
    except Exception as e:                 # any kind of damaged zip, as in `_open`
        raise DeckError("not a Pixel Deck file, or it is damaged") from e
    if unpacked > CLIP_LIMIT:
        raise DeckError("too large")
    deck = loads(data)
    if len(deck.slides) != 1:
        raise DeckError("not objects")
    return deck.slides[0].objects


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
# What reading a deck may cost, whatever its file says: deck.json, and all
# its entries together, unpacked.
JSON_LIMIT = 32 << 20
UNPACKED_LIMIT = 512 << 20


class _Entries:
    """The deck's zip entries, each read only up to what is left of
    UNPACKED_LIMIT: a small file that unpacks to more is refused, whatever
    sizes its directory claims."""

    def __init__(self, z: zipfile.ZipFile):
        self.z, self.left = z, UNPACKED_LIMIT

    def read(self, name: str, limit: Optional[int] = None) -> bytes:
        most = self.left if limit is None else min(limit, self.left)
        with self.z.open(name) as fp:
            data = fp.read(most + 1)
        if len(data) > most:
            raise DeckError("too large")
        self.left -= len(data)
        return data


def _mend(v):
    """What deck.json holds, with every string's surrogates mended
    (font.mended): JSON may hold half a character, which no file can."""
    if isinstance(v, str):
        return font.mended(v)
    if isinstance(v, list):
        return [_mend(x) for x in v]
    if isinstance(v, dict):
        return {font.mended(k): _mend(x) for k, x in v.items()}
    return v


def _finite(v: float) -> float:
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError("not a number")
    return v


def _open(data: bytes) -> Tuple[_Entries, dict]:
    try:
        z = _Entries(zipfile.ZipFile(io.BytesIO(data)))
        raw = _mend(json.loads(z.read("deck.json", JSON_LIMIT).decode("utf-8"), parse_constant=_no_constant,
                                parse_float=lambda t: _finite(float(t))))
    except DeckError:
        raise
    except Exception as e:                 # a damaged zip or JSON, of any kind
        raise DeckError("not a Pixel Deck file, or it is damaged") from e
    if not isinstance(raw, dict) or not isinstance(raw.get("slides"), list):
        raise DeckError("not a Pixel Deck file, or it is damaged")
    fmt = raw.get("format")
    if not isinstance(fmt, int):
        raise DeckError("not a Pixel Deck file, or it is damaged")
    if fmt > FORMAT:
        raise DeckError("made by a newer Pixel Deck")
    if fmt < 1:
        raise DeckError("not a Pixel Deck file, or it is damaged")
    if fmt < OLDEST:
        raise DeckError(f"made by an older Pixel Deck (format {fmt})")
    try:
        for n in range(fmt, FORMAT):
            raw = UPGRADES[n](raw)
    except Exception as e:                 # an older deck damaged in a way that the upgrade trips over
        raise DeckError("not a Pixel Deck file, or it is damaged") from e
    return z, raw


def _no_constant(name: str):
    raise ValueError(f"{name} is not a number a deck holds")


def slide_count(data: bytes) -> int:
    _z, raw = _open(data)
    return len(raw["slides"])


def loads(data: bytes, folder: Optional[str] = None) -> Deck:
    """`folder`: the deck file's folder (see `to_json`). Anything wrong with
    the file, however it is wrong, raises DeckError and nothing else."""
    try:
        return _loads(data, folder)
    except DeckError:
        raise
    except Exception as e:                 # running out of memory, or too deep, too
        raise DeckError("not a Pixel Deck file, or it is damaged") from e


def _loads(data: bytes, folder: Optional[str]) -> Deck:
    z, raw = _open(data)
    assets: Dict[str, Asset] = {}

    def asset(name):
        if name not in assets:
            if not isinstance(name, str):
                raise DeckError("damaged asset reference")
            try:
                a = Asset(z.read("assets/" + name), name)
                a.decode()
            except DeckError:
                raise
            except Exception as e:
                raise DeckError("a picture in the deck is missing or damaged") from e
            assets[name] = a
        return assets[name]

    try:
        slides = [_slide(s, asset, folder) for s in raw["slides"]]
    except DeckError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise DeckError("not a Pixel Deck file, or it is damaged") from e
    if not slides:
        raise DeckError("the deck has no slides")
    deck = Deck(tuple(slides), recent=_palette(raw.get("recent")), custom=_palette(raw.get("custom")))
    ids = [o.id for s in deck.slides for o in s.objects]
    if len(ids) != len(set(ids)):
        raise DeckError("not a Pixel Deck file, or it is damaged")
    return tidied_deck(deck)         # the GIFs that start on a click numbered 1, 2, 3 on each slide


def _palette(v) -> Tuple[Tuple[int, int, int], ...]:
    """The color chooser's recent or custom colors, as read: `#RRGGBB` each,
    or null for an empty custom slot. A deck without them has none."""
    if v is None:
        return ()
    if not isinstance(v, list):
        raise DeckError("not a Pixel Deck file, or it is damaged")
    try:
        return tuple(parse_color(c)[:3] if c is not None else None for c in v)
    except ValueError as e:
        raise DeckError("not a Pixel Deck file, or it is damaged") from e


def _opt_color(v):
    return None if v is None else parse_color(v)


# What a value read may be, beyond its type: as large as the program could
# ever have made it, with room to spare. Anything outside is damage, and
# would only make drawing it slow or impossible.
COORD_LIMIT = 1 << 15            # a position, size, angle or gap, either way
AREA_LIMIT = 1 << 24             # a picture's width times height, in slide pixels
# A shape or a text object is drawn pixel by pixel, so the time and the
# memory needed to draw it grow with the number of pixels that it covers.
# The editor makes no shape larger than the area that the 50% view shows,
# which is 640 x 360 pixels. This limit is four times that area, or about
# 18 slides.
DRAWN_LIMIT = 1 << 20            # a shape's or a text object's width times height, in slide pixels
PICTURES = frozenset({base.PIXELS, base.GIF, base.PHOTO})     # the kinds that store pixels: AREA_LIMIT applies to them
TEXT_LIMIT = 100_000             # characters in one text
POINTS_LIMIT = 100_000           # a polygon's corners
WIDTH_LIMIT = 64                 # a line's width (the program sets 1 to 6)
ID_LIMIT = 1 << 31


def _within(v, low, high, what: str):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high:
        raise DeckError(f"damaged: {what} is {v!r}")
    return v


def _check(obj) -> None:
    """Raise DeckError if a value of the object is outside the limits for
    a deck, and `TooLarge` if the object is too large. The limits protect
    the code that draws the deck. Every value that the drawing code
    divides by is at least 1, and no object needs far more time or memory
    to draw than the largest object that the editor makes."""
    size = {}
    for name, kind in field_types(type(obj)).items():
        v = getattr(obj, name)
        if name in ("w", "h"):
            size[name] = v
        if name == "id":
            _within(v, 0, ID_LIMIT, name)
        elif kind is int:
            # A true or false value counts as the whole number that it is read back as.
            _within(int(v) if isinstance(v, bool) else v, -COORD_LIMIT, COORD_LIMIT, name)
        elif kind is float:
            _within(v, 1 / COORD_LIMIT, COORD_LIMIT, name)
        elif kind is str and len(v) > TEXT_LIMIT:
            raise TooLarge(f"damaged: {name} is too long")
        elif kind == Points:
            if len(v) > POINTS_LIMIT:
                raise TooLarge("damaged: too many points")
            for x, y in v:
                _within(x, -COORD_LIMIT, COORD_LIMIT, "a point")
                _within(y, -COORD_LIMIT, COORD_LIMIT, "a point")
        elif kind == Optional[Frames] and v is not None:
            _check_frames(v)
        elif kind == Optional[Pin] and v is not None:
            if v.w * v.h > AREA_LIMIT:
                raise TooLarge(f"damaged: a pin of {float(v.w):g}x{float(v.h):g}")
        elif kind == Optional[Quad] and v is not None:
            _check_quad(obj)
    props = obj.props()
    if size:                                   # the object has a box: a rectangle, a circle or a picture
        w, h = size["w"], size["h"]
        if w < 1 or h < 1:
            raise DeckError(f"damaged: a size of {w}x{h}")
        if w * h > (AREA_LIMIT if props & PICTURES else DRAWN_LIMIT):
            raise TooLarge(f"damaged: a size of {w}x{h}")
    else:
        drawn = _drawn_size(obj, props)
        if drawn is not None:
            w, h = drawn
            if w > COORD_LIMIT or h > COORD_LIMIT or w * h > DRAWN_LIMIT:
                raise TooLarge(f"damaged: a size of {w}x{h}")


def _check_quad(obj) -> None:
    """Check a distorted picture: the box that holds its four corners,
    before any rotation, is within the limits for a picture."""
    w, h = obj.size_shown()
    if w > COORD_LIMIT or h > COORD_LIMIT or w * h > AREA_LIMIT:
        raise TooLarge(f"damaged: a distorted picture of {w}x{h}")


def _drawn_size(obj, props) -> Optional[Tuple[int, int]]:
    """Return the width and height, before any rotation, of an object that
    has no `w` and `h` fields. For a text object, the size is the size of
    its lines at its scales. For a polygon, it is the size of the box
    around the polygon's points. For a line, it is the size of the box
    around the line's two ends. The result is None for a group, because
    each member of a group is checked separately."""
    if TEXT in props:
        return obj.size()
    kinds = field_types(type(obj))
    if kinds.get("points") == Points:
        if not obj.points:
            raise DeckError("damaged: a polygon with no points")
        xs, ys = [x for x, _y in obj.points], [y for _x, y in obj.points]
        return max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
    if "x0" in kinds and "x1" in kinds:
        return abs(obj.x1 - obj.x0) + 1, abs(obj.y1 - obj.y0) + 1
    return None


def _check_frames(frames: Frames) -> None:
    """Check the frames of an edited GIF. Each frame time must be within
    range, and a GIF with several frames needs at least one frame time
    above 0. The frames are saved stacked vertically in one PNG, and the
    reader refuses a PNG above `png.MAX_PIXELS`, so the frames together
    must not exceed that number of pixels."""
    for t in frames.times:
        _within(t, 0, COORD_LIMIT * 100, "a frame's time")
    if len(frames.times) > 1 and not sum(frames.times):
        raise DeckError("damaged: a GIF whose frames all show for no time")
    if frames.w * frames.h * len(frames.cels) > png.MAX_PIXELS:
        raise TooLarge(f"damaged: {len(frames.cels)} frames of {frames.w}x{frames.h}")


def _mirror_out(m: Mirroring) -> dict:
    """Mirror as a picture keeps it (objects/mirroring.py): only what is
    not what a new picture has."""
    out = {}
    if m.across:
        out["across"] = True
    if m.down:
        out["down"] = True
    if m.fx is not None:
        out["x"] = m.fx
    if m.fy is not None:
        out["y"] = m.fy
    return out


def _read_mirror(v) -> Optional[Mirroring]:
    if v is None:
        return None
    if not isinstance(v, dict):
        raise DeckError("damaged: a picture's mirror")
    fold = lambda k: None if v.get(k) is None else int(_within(v[k], -COORD_LIMIT, COORD_LIMIT, "a mirror line"))
    return kept_mirror(Mirroring(bool(v.get("across", False)), bool(v.get("down", False)), fold("x"), fold("y")))


def _read_style(d: dict) -> Style:
    dash = d.get("dash")
    if dash is not None and (not isinstance(dash, list) or len(dash) != 2):
        raise DeckError("damaged: a dash")
    for v in dash or ():
        _within(v, 1, COORD_LIMIT, "a dash")
    width = _within(d.get("width", 1), 0, WIDTH_LIMIT, "a width")
    width = int(width)
    gradient = d.get("gradient")
    if gradient is not None:
        if not isinstance(gradient, dict):
            raise DeckError("damaged: an interior gradient")
        gradient = _checked_ramp(ramp_from_json(gradient))
    return Style(ink=_opt_color(d.get("ink")), width=width, fill=_opt_color(d.get("fill")),
                 fill2=_opt_color(d.get("fill2")), pattern=str(d.get("pattern", "solid")),
                 dash=(int(dash[0]), int(dash[1])) if dash else None,
                 arrow_start=bool(d.get("arrow_start")), arrow_end=bool(d.get("arrow_end")),
                 gradient=gradient)


GRADIENT_COLORS_LIMIT = 64       # a gradient's colors (the program makes up to 9)
BANDS_LIMIT = 256                # a gradient's bands from one color to the next (the program makes up to 16)


def _checked_ramp(ramp):
    """The gradient, if its values are within a deck's limits."""
    if len(ramp.colors) > GRADIENT_COLORS_LIMIT:
        raise DeckError("damaged: too many colors in a gradient")
    _within(ramp.bands, 1, BANDS_LIMIT, "a gradient's bands")
    return ramp


def _exact_out(n):
    """A number of a pin, written so that it reads back exactly: whole, a
    float that is exactly it, or a fraction as "p/q"."""
    n = Fraction(n)
    if n.denominator == 1:
        return n.numerator
    if Fraction(float(n)) == n:
        return float(n)
    return f"{n.numerator}/{n.denominator}"


def _exact_in(n) -> Fraction:
    if isinstance(n, str):
        try:
            p, q = n.split("/")
            v = Fraction(int(p), int(q))
        except (ValueError, ZeroDivisionError):
            raise DeckError("damaged: a picture's pin")
        return v
    if isinstance(n, bool) or not isinstance(n, (int, float)) or n != n or n in (float("inf"), float("-inf")):
        raise DeckError("damaged: a picture's pin")
    return Fraction(n)


def _read_pin(v) -> Pin:
    """Where a grown picture's pixels are (doc/objects/rotatable.py): six
    numbers, its key given once the picture is read (`_pinned`)."""
    if not isinstance(v, list) or len(v) != 6:
        raise DeckError("damaged: a picture's pin")
    nums = [_exact_in(n) for n in v]
    for n in nums:
        if not -COORD_LIMIT <= n <= COORD_LIMIT:
            raise DeckError("damaged: a picture's pin")
    for n in nums[2:4]:
        if not Fraction(1, COORD_LIMIT) <= n:
            raise DeckError("damaged: a picture's pin")
    return Pin(*nums)


def _read_quad(v) -> Quad:
    """Where a distorted picture's four corners are (doc/objects/rotatable.py):
    eight numbers, each a fraction of the picture's box, that make a convex
    outline in the order of the box's own corners."""
    if not isinstance(v, list) or len(v) != 8:
        raise DeckError("damaged: a picture's corners")
    for n in v:
        _within(n, -COORD_LIMIT, COORD_LIMIT, "a picture's corner")
    quad = tuple(float(n) for n in v)
    if not convex(corner_points(quad), 1e-12, either=False):
        raise DeckError("damaged: a picture's corners")
    return quad


def _read_pivot(v) -> Tuple[float, float]:
    """The point a rotated polygon rotates about: two numbers in range."""
    if not isinstance(v, list) or len(v) != 2:
        raise DeckError("damaged: a polygon's pivot")
    for n in v:
        _within(n, -COORD_LIMIT, COORD_LIMIT, "a polygon's pivot")
    return float(v[0]), float(v[1])


def _pinned(obj):
    """A picture read with a pin, the pin made its own: it is what the file
    says the picture is, placed as it was saved."""
    if "pin" not in field_types(type(obj)) or obj.pin is None:
        return obj
    return replace(obj, pin=replace(obj.pin, key=(obj.w, obj.h, obj.angle % 360, obj.flip) + tuple(obj.source_size())))


def _read_object(d: dict, asset):
    cls = KINDS.get(d.get("type"))
    if cls is None:
        raise DeckError(f"unknown kind of object: {d.get('type')!r}")
    if cls is Bitmap:
        img = asset(d["png"]).frames[0]
        obj = _pinned(_bitmap(d, img.w, img.h, bytes(img.data)))
        _check(obj)
        return obj
    if "backdrop" in d:
        d = dict(d, backdrop=_backdrop(d["backdrop"]))
    if "bits" in field_types(cls) and d.get("palette") in BITS_OF:
        d = dict(d, bits=BITS_OF[d["palette"]])
    obj = _pinned(cls(**{name: FIELDS[kind][1](d[name], asset)
                         for name, kind in field_types(cls).items() if name in d}))
    if TEXT in obj.props() and obj.font not in font.keys():
        raise DeckError(f"unknown font: {obj.font!r}")
    _check(obj)
    return obj


def _bitmap(d: dict, sw: int, sh: int, rgba: bytes) -> Bitmap:
    """A bitmap of these pixels, placed, stretched and rotated as `d` says."""
    num = lambda k, default=0: int(d.get(k, default))
    return Bitmap(num("x"), num("y"), num("w", sw), num("h", sh), sw, sh, rgba, num("id"),
                   num("angle"), bool(d.get("flip", False)), _interp(d.get("interp")),
                   _backdrop(d.get("backdrop")), _read_pin(d["pin"]) if d.get("pin") is not None else None,
                   _read_mirror(d["mirror"]) if d.get("mirror") is not None else None,
                   _read_quad(d["quad"]) if d.get("quad") is not None else None)


def _interp(v) -> str:
    """How a picture is resized: an unknown value is nearest."""
    return v if v in MODES else NEAREST


def _backdrop(v) -> str:
    """What a GIF's frames are shown on in the frame list: an unknown value
    is the checkerboard."""
    return v if v in BACKDROPS else CHECKER


def _read_background(d: dict, asset):
    cls = BACKGROUNDS.get(d.get("type"))
    if cls is None:
        raise DeckError(f"unknown background: {d.get('type')!r}")
    bg = cls.from_json(d, asset)
    if isinstance(bg, GradientBg):
        if len(bg.stops) > GRADIENT_COLORS_LIMIT:
            raise DeckError("damaged: too many colors in a gradient")
        _within(bg.bands, 0, BANDS_LIMIT, "a gradient's bands")
        for y, _c in bg.stops:
            _within(y, -COORD_LIMIT, COORD_LIMIT, "a gradient's stop")
        if bg.ramp is not None:
            _checked_ramp(bg.ramp)
    elif isinstance(bg, ImageBg):
        _within(bg.x, -COORD_LIMIT, COORD_LIMIT, "a background's position")
        _within(bg.y, -COORD_LIMIT, COORD_LIMIT, "a background's position")
    return bg


def _slide(d: dict, asset, folder: Optional[str] = None) -> Slide:
    objects = tuple(_read_object(o, asset) for o in d.get("objects", []))
    transition = d.get("transition", "cut")
    if transition not in TRANSITION_NAMES:
        transition = "cut"
    title = d.get("title")
    if title is not None and not any(o.id == title and TEXT in o.props() for o in objects):
        title = None
    bg = _source_in(_read_background(d.get("background", {"type": "color", "color": "#000000"}), asset), folder)
    return Slide(objects, bg,
                 transition, title, bool(d.get("title_shown", True)))
