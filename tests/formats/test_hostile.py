"""Damaged and hostile files (PLAN.md, 4.5): whatever bytes a deck, PNG or
GIF holds, reading it raises DeckError or ImageError and nothing else,
soon, without exhausting memory; and a deck that opens can be drawn."""

import io
import json
import random
import struct
import time
import zipfile
import zlib

import pytest

from dataclasses import replace
from fractions import Fraction

from devtools.driver import sample_bytes
from tests.decks import with_deck_json
from pixeldeck.doc import pdeck
from pixeldeck.doc.assets import Asset
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Bitmap, Group, Line, Text
from pixeldeck.doc.objects.ellipse import Ellipse
from pixeldeck.doc.objects.gif import Frames, Gif
from pixeldeck.doc.objects.photo import Photo
from pixeldeck.doc.objects.polygon import Polygon
from pixeldeck.doc.objects.rect import Rect
from pixeldeck.doc.objects.rotatable import Pin
from pixeldeck.doc.render import render_slide
from pixeldeck.doc.style import Style
from pixeldeck.pixels import gif, png
from pixeldeck.pixels.errors import ImageError
from pixeldeck.pixels.surface import Image

READ = (pdeck.DeckError, ImageError)


def opens_or_refuses(data: bytes) -> None:
    """Read as a deck: refused with DeckError, or opened and drawn."""
    try:
        deck = pdeck.loads(data)
    except pdeck.DeckError:
        return
    for slide in deck.slides:
        render_slide(slide, 0)


def reads_or_refuses(data: bytes) -> None:
    for read in (png.read, gif.read, lambda d: Asset(d).decode()):
        try:
            read(data)
        except ImageError:
            pass


def first(raw, kind):
    for s in raw["slides"]:
        for o in s["objects"]:
            if o["type"] == kind:
                return o
    raise AssertionError(kind)


def image_background(raw, x) -> None:
    """Give the first slide an image background at column `x`."""
    raw["slides"][0].update(background={"type": "image", "asset": first(raw, "gif")["asset"], "x": x})


def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def png_of(w: int, h: int, idat: bytes, header_len: int = 13) -> bytes:
    head = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)[:header_len]
    return png.SIGNATURE + chunk(b"IHDR", head) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def gif_of(sw: int, sh: int, frames: int, fw: int = 1, fh: int = 1, min_code: int = 2) -> bytes:
    out = b"GIF89a" + struct.pack("<HHBBB", sw, sh, 0x80, 0, 0) + bytes(6)
    for _ in range(frames):
        out += b"\x2c" + struct.pack("<HHHHB", 0, 0, fw, fh, 0) + bytes((min_code, 2, 0x4c, 0x01, 0))
    return out + b"\x3b"


@pytest.mark.parametrize("name, change", [
    ("Infinity", lambda r: json.dumps(r).replace('"x": ', '"x": Infinity, "_": ', 1)),
    ("a huge exponent", lambda r: json.dumps(r).replace('"x": ', '"x": 1e400, "_": ', 1)),
    ("a dash of one number", lambda r: first(r, "line")["style"].update(dash=[3])),
    ("a width of 1e308", lambda r: first(r, "line")["style"].update(width=1e308)),
    ("deep nesting", lambda r: json.dumps(r)[:-1] + ', "deep": ' + "[" * 100000 + "]" * 100000 + "}"),
    ("a negative bitmap", lambda r: first(r, "bitmap").update(w=-5)),
    ("a negative height", lambda r: first(r, "rect").update(h=-10 ** 6)),
    ("a vast width", lambda r: first(r, "rect").update(w=1000000000000)),
    ("a vast text scale", lambda r: first(r, "text").update(sx=1e300)),
    ("text of a million letters", lambda r: first(r, "text").update(text="A" * (10 ** 6 + 1))),
    ("a mirror that is not a mapping", lambda r: first(r, "bitmap").update(mirror="on")),
    ("a mirror line far off", lambda r: first(r, "bitmap").update(mirror={"across": True, "x": 10 ** 9})),
    ("a GIF's mirror line of text", lambda r: first(r, "gif").update(mirror={"down": True, "y": "middle"})),
    ("a gradient of a thousand stops",
     lambda r: r["slides"][0].update(background={"type": "gradient", "stops": [[0, "#000000"]] * 1000})),
    ("a gradient of a thousand colors",
     lambda r: r["slides"][0].update(background={"type": "gradient", "colors": ["#000000"] * 1000})),
    ("a gradient of no colors", lambda r: r["slides"][0].update(background={"type": "gradient", "colors": []})),
    ("a gradient of a billion bands",
     lambda r: r["slides"][0].update(background={"type": "gradient", "colors": ["#000000"], "bands": 10 ** 9})),
    ("a background image far off", lambda r: image_background(r, 10 ** 12)),
    ("a background image at text", lambda r: image_background(r, "left")),
    ("a background image at infinity",
     lambda r: image_background(r, 77) or json.dumps(r).replace('"x": 77', '"x": 1e999')),
    ("an interior gradient of a thousand colors",
     lambda r: first(r, "rect")["style"].update(gradient={"colors": ["#FF0000"] * 1000})),
    ("an interior gradient of no bands",
     lambda r: first(r, "rect")["style"].update(gradient={"colors": ["#FF0000"], "bands": 0})),
    ("an interior gradient that is a list", lambda r: first(r, "rect")["style"].update(gradient=["#FF0000"])),
    ("a picture's corners of NaN",
     lambda r: json.dumps(r).replace('"type": "bitmap", ', '"type": "bitmap", "quad": [0, 0, 1, 0, NaN, 1, 0, 1], ', 1)),
    ("a GIF's corners almost in a line",
     lambda r: first(r, "gif").update(quad=[0, 0, 1, 0, 1, 1, 0.5 - 1e-9, 0.5 + 1e-9], interp="linear")),
    ("an interior gradient at an angle of text",
     lambda r: first(r, "rect")["style"].update(gradient={"colors": ["#FF0000"], "angle": "up"})),
])
def test_a_hostile_deck_json_is_refused_or_drawn(name, change):
    start = time.monotonic()
    opens_or_refuses(with_deck_json(sample_bytes(), change))
    assert time.monotonic() - start < 3, name


# -- values of the right type that cannot be drawn ------------------------------------------------
# Each of these objects holds only values of the types and ranges that a
# deck's fields have, and each stops the code that draws it: a division by
# zero, a missing point, or more memory than the machine has. The reader
# refuses every one of these objects, and so does the writer, which applies
# the same rules.
STYLE = Style(ink=(255, 255, 255, 255), fill=(255, 0, 0, 128))
RED = bytes((255, 0, 0, 255))
SMALL = Image(2, 2, RED * 4)


def frames(*times) -> Frames:
    return Frames(2, 2, tuple(RED * 4 for _ in times), tuple(times))


def pinned(w, h) -> Bitmap:
    return Bitmap(0, 0, 1, 1, 1, 1, RED, 1, pin=Pin(0, 0, Fraction(w), Fraction(h), 0, 0))


UNDRAWABLE = {
    "a polygon with no points": lambda: Polygon((), STYLE, True, 1),
    "a rotated circle with no width": lambda: Ellipse(0, 0, 0, 10, STYLE, 1, 30),
    "a rectangle with no height": lambda: Rect(0, 0, 10, 0, STYLE, 1),
    "a Linear bitmap with no width": lambda: Bitmap(0, 0, 0, 5, 2, 2, RED * 4, 1, interp="linear"),
    "a bitmap with no width": lambda: Bitmap(0, 0, 0, 5, 2, 2, RED * 4, 1),
    "a photo with no width": lambda: Photo(0, 0, 0, 2, Asset.of_image(SMALL, "p.png"), 1),
    "a Linear GIF with no width": lambda: Gif(0, 0, 0, 2, None, id=1, edited=frames(50, 50), interp="linear"),
    "a GIF whose frames all show for no time": lambda: Gif(0, 0, 2, 2, None, id=1, edited=frames(0, 0)),
    "a rectangle of 4096x4096": lambda: Rect(0, 0, 4096, 4096, STYLE, 1),
    "a rotated circle of 4096x4096": lambda: Ellipse(0, 0, 4096, 4096, STYLE, 1, 30),
    "a line across the whole range": lambda: Line(-32768, -32768, 32768, 32768, replace(STYLE, width=64), 1),
    "a polygon across the whole range":
        lambda: Polygon(((-32768, -32768), (32768, -32768), (32768, 32768), (-32768, 32768)), STYLE, True, 1),
    "10,000 characters at 16x": lambda: Text(0, 0, "W" * 10000, "calculator", 16, 16, STYLE, 1),
    "200 rotated characters at 16x": lambda: Text(0, 0, "W" * 200, "calculator", 16, 16, STYLE, 1, 30),
    "one line of 12,000 characters": lambda: Text(0, 0, "W" * 12000, "calculator", 1, 1, STYLE, 1),
    "50,000 lines": lambda: Text(0, 0, "W\n" * 50000, "calculator", 1, 1, STYLE, 1),
    "a 1x1 bitmap pinned to 32768x32768": lambda: pinned(32768, 32768),
    "a bitmap whose corners are 6000 pixels apart each way":
        lambda: Bitmap(0, 0, 100, 100, 2, 2, RED * 4, 1, quad=(-30.0, -30.0, 30.0, -30.0, 30.0, 30.0, -30.0, 30.0)),
    "a group that holds a polygon with no points":
        lambda: Group((Rect(0, 0, 5, 5, STYLE, 1), Polygon((), STYLE, True, 2)), 3),
}


@pytest.mark.parametrize("name", UNDRAWABLE)
def test_an_object_that_cannot_be_drawn_is_refused_by_the_reader_and_by_the_writer(name):
    deck = Deck((Slide((Rect(0, 0, 5, 5, STYLE, 100),)), Slide((UNDRAWABLE[name](),))))     # on a later slide
    with pytest.raises(pdeck.Refused) as refused:
        pdeck.dumps(deck)
    assert refused.value.slide == 2
    data = pdeck.dumps(deck, checked=False)
    start = time.monotonic()
    with pytest.raises(pdeck.DeckError):
        pdeck.loads(data)
    with pytest.raises(pdeck.DeckError):
        pdeck.objects_loads(pdeck.objects_dumps(deck.slides[1].objects))      # pasted from another Pixel Deck
    assert time.monotonic() - start < 1, name


# The largest objects that the editor makes, and unusual values that are
# drawn without harm. The limits allow all of them.
DRAWABLE = {
    "a 640x360 rectangle, the area that the 50% view shows": lambda: Rect(-160, -90, 640, 360, STYLE, 1),
    "a 640x360 rectangle rotated by 45 degrees": lambda: Rect(-160, -90, 640, 360, STYLE, 1, 45),
    "a 640x360 circle rotated by 30 degrees": lambda: Ellipse(-160, -90, 640, 360, STYLE, 1, 30),
    "a line from corner to corner of the 50% view": lambda: Line(-160, -90, 479, 269, replace(STYLE, width=6), 1),
    "a polygon of one point": lambda: Polygon(((5, 5),), STYLE, True, 1),
    "2,000 characters in 50 lines at 2x": lambda: Text(0, 0, ("W" * 39 + "\n") * 50, "calculator", 2, 2, STYLE, 1),
    "three characters at 16x": lambda: Text(0, 0, "WWW", "calculator", 16, 16, STYLE, 1, 30),
    "a GIF with one frame that shows for no time": lambda: Gif(0, 0, 2, 2, None, id=1, edited=frames(0)),
    "a GIF with one frame of no time and one frame of 50 ms": lambda: Gif(0, 0, 2, 2, None, id=1, edited=frames(0, 50)),
    "a GIF held at a frame number that it does not have": lambda: Gif(0, 0, 2, 2, None, id=1, edited=frames(50, 50), hold=9),
    "a bitmap of one pixel": lambda: Bitmap(0, 0, 1, 1, 1, 1, RED, 1),
    "a bitmap stretched to 640x360": lambda: Bitmap(-160, -90, 640, 360, 2, 2, RED * 4, 1, interp="linear"),
    "a Linear bitmap with its corners at the corners of the 50% view":
        lambda: Bitmap(0, 0, 320, 180, 2, 2, RED * 4, 1, interp="linear",
                       quad=(-0.5, -0.5, 1.5, -0.25, 1.5, 1.5, -0.25, 1.25)),

}


@pytest.mark.parametrize("name", DRAWABLE)
def test_the_largest_objects_the_editor_makes_are_saved_opened_and_drawn(name):
    deck = Deck((Slide((DRAWABLE[name](),)),))
    back = pdeck.loads(pdeck.dumps(deck))
    assert back == deck, name
    start = time.monotonic()
    for ms in (0, 30, 5000):
        render_slide(back.slides[0], ms)
    assert time.monotonic() - start < 3, name


def test_two_objects_with_the_same_id_are_refused_by_the_reader_and_by_the_writer():
    deck = Deck((Slide((Rect(0, 0, 5, 5, STYLE, 7),)), Slide((Rect(9, 9, 5, 5, STYLE, 7),))))
    with pytest.raises(pdeck.Refused) as refused:
        pdeck.dumps(deck)
    assert (refused.value.slide, refused.value.why) == (2, "id")
    with pytest.raises(pdeck.DeckError):
        pdeck.loads(pdeck.dumps(deck, checked=False))


def test_a_deck_given_unique_ids_keeps_the_first_object_of_each_id_and_every_title():
    title = Text(1, 1, "Two", "calculator", 1, 1, STYLE, 7)
    deck = Deck((Slide((Rect(0, 0, 5, 5, STYLE, 7), Rect(9, 9, 5, 5, STYLE, 7), Rect(0, 9, 2, 2, STYLE, 8))),
                 Slide((Rect(3, 3, 4, 4, STYLE, 8), title), title_id=7)))
    mended = pdeck.with_unique_ids(deck)
    ids = [o.id for s in mended.slides for o in s.objects]
    assert ids[:3] == [7, 9, 8] and len(set(ids)) == 5 and min(ids[3:]) > 8
    assert mended.slides[1].title_obj == title.with_id(mended.slides[1].title_id) and mended.slides[1].title == "Two"
    assert pdeck.loads(pdeck.dumps(mended)) == mended
    assert pdeck.with_unique_ids(mended) is mended                 # nothing to change: the same deck


def test_an_edited_gif_whose_frames_would_not_fit_in_one_png_is_refused_before_it_is_written(monkeypatch):
    """The frames of an edited GIF are saved stacked vertically in one PNG,
    and the reader refuses a PNG of more than `png.MAX_PIXELS` pixels. The
    test lowers that limit, because at the real limit it would need 256 MB."""
    gif_object = Gif(0, 0, 2, 2, None, id=1, edited=frames(50, 50, 50))          # 12 pixels in the PNG
    deck = Deck((Slide((gif_object,)),))
    assert pdeck.loads(pdeck.dumps(deck)) == deck
    monkeypatch.setattr(png, "MAX_PIXELS", 11)
    with pytest.raises(pdeck.Refused) as refused:
        pdeck.dumps(deck)
    assert refused.value.why == "large"


def test_objects_on_the_clipboard_in_a_zip_of_an_unknown_version_are_a_deck_error():
    """`zipfile` raises NotImplementedError for a zip that needs a newer
    version to unpack. The clipboard's reader reports that error as it
    reports any other damage, so Paste pastes the picture instead."""
    from pixeldeck.edit import clipboard
    data = bytearray(pdeck.objects_dumps((Rect(0, 0, 5, 5, STYLE, 1),)))
    at = data.index(b"PK\x01\x02")
    data[at + 6:at + 8] = struct.pack("<H", 990)         # the version needed to extract: 99.0
    with pytest.raises(pdeck.DeckError):
        pdeck.objects_loads(bytes(data))
    carrier = png.write_rgba(SMALL, extra=[(pdeck.CLIP_CHUNK, bytes(data))])
    assert png.chunk(carrier, pdeck.CLIP_CHUNK) == bytes(data)
    assert clipboard.objects_in(carrier) is None


def test_a_corrupt_compressed_entry_is_a_deck_error():
    data = bytearray(sample_bytes())
    z = zipfile.ZipFile(io.BytesIO(bytes(data)))
    info = z.getinfo("deck.json")
    at = info.header_offset + 30 + len(info.filename) + 10
    data[at:at + 8] = b"\xff" * 8
    with pytest.raises(pdeck.DeckError):
        pdeck.loads(bytes(data))


def test_an_entry_in_an_unknown_compression_is_a_deck_error():
    data = bytearray(sample_bytes())
    z = zipfile.ZipFile(io.BytesIO(bytes(data)))
    info = z.getinfo("deck.json")
    data[info.header_offset + 8:info.header_offset + 10] = struct.pack("<H", 99)
    for at in range(len(data) - 4):                      # every central record of deck.json
        if data[at:at + 4] == b"PK\x01\x02" and data[at + 46:at + 46 + 9] == b"deck.json":
            data[at + 10:at + 12] = struct.pack("<H", 99)
    with pytest.raises(pdeck.DeckError):
        pdeck.loads(bytes(data))


def test_a_deck_whose_entries_unpack_to_too_much_is_refused(monkeypatch):
    monkeypatch.setattr(pdeck, "UNPACKED_LIMIT", 1 << 20)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("deck.json", b'{"format": %d, "slides": [], "pad": "' % pdeck.FORMAT + b" " * (2 << 20) + b'"}')
    with pytest.raises(pdeck.DeckError, match="too large"):
        pdeck.loads(out.getvalue())


def entry_sizes(data: bytes) -> tuple:
    """The unpacked size of deck.json, and of all entries together."""
    infos = zipfile.ZipFile(io.BytesIO(data)).infolist()
    return next(i.file_size for i in infos if i.filename == "deck.json"), sum(i.file_size for i in infos)


@pytest.mark.parametrize("limit, why", [("JSON_LIMIT", "json"), ("UNPACKED_LIMIT", "total")])
def test_the_writer_refuses_a_deck_exactly_when_the_reader_would_find_it_too_large(monkeypatch, limit, why):
    """The writer counts deck.json and the entries as the reader counts
    them. A deck at the limit is written and opens again. A deck one byte
    larger is refused, and the reader refuses the same deck written
    unchecked. The test lowers the limits, because the real limits would
    need decks of 32 MB and 512 MB."""
    deck = pdeck.loads(sample_bytes())
    assert deck.assets()                                 # the total counts pictures and GIFs too
    unchecked = pdeck.dumps(deck, checked=False)
    json_size, total = entry_sizes(unchecked)
    size = json_size if why == "json" else total
    monkeypatch.setattr(pdeck, limit, size)
    assert pdeck.dumps(deck) == unchecked and pdeck.loads(unchecked) == deck
    monkeypatch.setattr(pdeck, limit, size - 1)
    with pytest.raises(pdeck.Refused) as refused:
        pdeck.dumps(deck)
    assert (refused.value.why, refused.value.slide, refused.value.obj) == (why, 0, None)
    with pytest.raises(pdeck.DeckError, match="too large"):
        pdeck.loads(unchecked)
    assert pdeck.dumps(deck, checked=False) == unchecked          # the recovery copy is still written


def test_a_png_header_of_the_wrong_length_is_an_image_error():
    with pytest.raises(ImageError):
        png.read(png_of(1, 1, zlib.compress(b"\0" * 5), header_len=12))


def test_a_png_that_inflates_past_its_size_is_refused_at_once():
    bomb = zlib.compress(bytes(200 << 20), 9)            # 200 MB of zeros, for a 1x1 picture
    start = time.monotonic()
    with pytest.raises(ImageError):
        png.read(png_of(1, 1, bomb))
    assert time.monotonic() - start < 1


@pytest.mark.parametrize("code", [9, 10, 11, 12, 0, 1])
def test_a_gif_of_any_code_size_is_read_or_refused(code):
    reads_or_refuses(gif_of(4, 4, 1, 4, 4, min_code=code))


def test_a_gif_whose_frames_would_need_too_much_memory_is_refused(monkeypatch):
    monkeypatch.setattr(gif, "MAX_BYTES", 16 << 20)
    data = gif_of(1024, 1024, 40)                        # a few hundred bytes, 4 MB a frame
    with pytest.raises(ImageError, match="too large"):
        gif.read(data)


def test_a_gif_frame_larger_than_any_screen_is_refused():
    with pytest.raises(ImageError):
        gif.read(gif_of(16, 16, 1, 65535, 65535))


def test_every_reader_raises_only_its_own_error_on_damaged_bytes():
    """Fixed seed: the same few hundred damaged files every run."""
    rng = random.Random(4)
    good_deck = sample_bytes()
    good_png = png.write_rgba(Image(5, 4, bytes(range(80))))
    good_gif = gif.write([Image(3, 3, bytes(36)), Image(3, 3, bytes([255]) * 36)], [100, 100])
    for _ in range(300):
        for good in (good_deck, good_png, good_gif):
            data = bytearray(good)
            if rng.random() < 0.3:
                data = data[:rng.randrange(len(data))]
            else:
                for _ in range(rng.randint(1, 8)):
                    data[rng.randrange(len(data))] = rng.randrange(256)
            data = bytes(data)
            if good is good_deck:
                opens_or_refuses(data)
                try:
                    pdeck.slide_count(data)
                except pdeck.DeckError:
                    pass
            else:
                reads_or_refuses(data)


pytestmark = pytest.mark.commit
