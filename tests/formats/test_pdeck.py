"""The .pdeck file (PLAN.md, 4.5): save then open gives an equal deck; a deck of
another format is refused; damage gives an error, never a crash or a
half-loaded deck."""

import io
import json
import random
import zipfile

import pytest
from dataclasses import replace

from pixeldeck.doc import pdeck
from pixeldeck.doc.assets import Asset
from pixeldeck.doc.background import ColorBg, DitherBg, GradientBg, ImageBg
from pixeldeck.doc.deck import TRANSITION_NAMES, Deck, Slide
from pixeldeck.doc.objects import Ellipse, Gif, Group, Line, Bitmap, Photo, Polygon, QrCode, Rect, Text
from pixeldeck.doc.objects.gif import Frames
from pixeldeck.doc.objects.mirroring import Mirroring
from pixeldeck.doc.objects.rotatable import regrown, upright_at
from pixeldeck.doc.style import Style
from pixeldeck.pixels import font
from pixeldeck.pixels.palette import AUTO, FULL
from pixeldeck.pixels.patterns import PATTERNS, Ramp
from pixeldeck.pixels.surface import Image

from devtools.driver import sample_deck, sample_bytes


def test_the_sample_deck_round_trips():
    deck, _ = sample_deck()
    assert pdeck.loads(pdeck.dumps(deck)) == deck
    assert pdeck.dumps(deck) == pdeck.dumps(pdeck.loads(pdeck.dumps(deck)))   # stable bytes


def edited_gif(rng, nid):
    """A GIF whose frames were edited: they are its own, of any colors."""
    sample, tags = sample_deck()
    g = sample.slides[6].find(tags[6]["slime1"][0])
    cels = [bytes(rng.randrange(256) for _ in range(16 * 16 * 4)) for _ in range(rng.randint(2, 5))]
    return replace(g, id=nid, angle=rng.choice([0, 90, 33]), mirror=mirror(rng)).with_frames(
        cels, [rng.choice([20, 100, 1230]) for _ in cels])


def mirror(rng):
    """Mirror as a picture may keep it: none, or a direction or two with a
    line in the middle or dragged (objects/mirroring.py)."""
    return rng.choice([None, Mirroring(True), Mirroring(False, True, None, 7), Mirroring(True, True, -3, 40),
                       Mirroring(False, False, 5)])


# The folder that a generated deck is saved in and opened from. A
# background picture's file is written relative to the deck's folder, and
# only when the file is inside that folder (pdeck.to_json).
FOLDER = "/decks/generated"


def grown(pic, cels):
    """`pic` after its canvas grew by a column at the left and a row at the
    bottom, as the Pencil grows it: its old pixels stay where they were on
    the slide (rotatable.regrown), so a stretched, mirrored or rotated
    picture is placed by a pin. `cels` holds the new pixels: one bytes
    object for a bitmap, and one bytes object for each frame of a GIF."""
    sw, sh = pic.source_size()
    ux, uy = upright_at(pic)
    x, y, w, h, pin = regrown(pic, (ux - 1, uy), (sw + 1, sh + 1))
    if isinstance(pic, Bitmap):
        out = replace(pic, x=x, y=y, w=w, h=h, src_w=sw + 1, src_h=sh + 1, rgba=cels[0], pin=pin)
    else:
        out = replace(pic, x=x, y=y, w=w, h=h, asset=None, pin=pin,
                      edited=Frames(sw + 1, sh + 1, tuple(cels), tuple(100 * (n + 1) for n in range(len(cels)))))
    assert out.pinned()
    return out


def every_option(asset, nid: int):
    """Slides that hold every object kind, every background kind and every
    key that the file can hold, each set to a value other than its default:
    a group within a group, photos at every color setting, pictures that
    are placed by a pin (grown, stretched, mirrored and rotated), and
    pictures of each kind that are distorted. Return the slides and the
    next free id."""
    def ids():
        nonlocal nid
        nid += 1
        return nid - 1

    st = Style(ink=(10, 20, 30, 255), width=3, fill=(200, 100, 0, 99), fill2=(1, 2, 3, 255),
               pattern="brick", dash=(2, 3), arrow_start=True, arrow_end=True)
    cel = lambda w, h, n: bytes((n * 40 + i) % 256 for i in range(w * h * 4))
    own = Image(12, 8, bytes(v for y in range(8) for x in range(12) for v in (20 * x, 30 * y, 99, 255)))
    drawn = Image(12, 8, bytes(v for y in range(8) for x in range(12) for v in
                              ((255, 0, 0, 255) if (x + y) % 3 else (0, 0, 255, 255))))
    pictures = [
        Bitmap(40, 10, 9, 6, 3, 2, cel(3, 2, 1), ids(), 33, True, "linear", "white",
               mirror=Mirroring(True, True, -3, 40)),                           # stretched 3x, mirrored and rotated
        Bitmap(60, 10, 7, 2, 3, 2, cel(3, 2, 2), ids(), 90, False, backdrop="black"),  # stretched 7/3 and rotated
        Gif(80, 20, 32, 8, asset, "pingpong", -2, 3, id=ids(), angle=270, flip=True, interp="linear", backdrop="white",
            mirror=Mirroring(False, True, None, 7)),
        Gif(80, 40, 16, 16, asset, "once", 3, 0, 1, id=ids(), angle=33, flip=False).with_frames(
            [cel(16, 16, n) for n in range(3)], [100, 0, 1230]),
    ]
    pinned = [replace(grown(pic, cels), id=ids()) for pic, cels in (
        (pictures[0], [cel(4, 3, 3)]), (pictures[1], [cel(4, 3, 4)]),
        (pictures[3], [cel(17, 17, n) for n in range(3)]))]
    pinned[2] = replace(pinned[2], start=2)          # the GIF above starts on the first click, this one on the second
    photos = [
        Photo.from_image(own, 100, 10, ids(), "own.png", bits=3, gray=True, dither=False).rotated(33, 106, 14, True),
        replace(Photo.from_image(own, 120, 10, ids(), "own.png", bits=FULL), w=36, h=24, interp="linear"),
        replace(Photo.from_image(own, 160, 10, ids(), "own.png", bits=AUTO), auto=Asset.of_image(drawn, "drawn.png")),
    ]
    quad = (0.125, 0.25, 1.0, 0.0, 1.5, 1.25, -0.25, 1.0)      # Object > Transform > Distort: the four corners apart
    distorted = [replace(pic, id=ids(), quad=quad) for pic in (
        pictures[0], pictures[1], pictures[2], pinned[0], replace(pinned[2], start=0), photos[0])]
    ramp = Ramp(((1, 2, 3, 255), (4, 5, 6, 99), (7, 8, 9, 255)), 7, 30, True)
    shapes = [
        Line(1, 2, 30, 40, st, ids()), Rect(3, 4, 5, 6, st, ids()), Ellipse(-5, 9, 40, 2, st, ids()),
        Polygon(((0, 0), (9, 3), (4, 8)), st, False, ids()).rotated(30, 4, 4),
        Rect(20, 4, 9, 6, st.with_(gradient=ramp), ids()),
    ]
    codes = [                                       # resized freely (as with Ctrl), and at 1x
        QrCode(200, 10, 58, 87, "Hé ♥ https://example.com", "H", ids(), Style(ink=(0, 0, 90, 255), fill=None), 90, True),
        QrCode(260, 10, 29, 29, "plain", id=ids()),
    ]
    title = Text(5, 60, "Two\nlines", "lcd", 2, 3, st, ids(), 33, True, "center", True, 2)
    inner = Group((Text(0, 90, "Inner", "tiny4x6", id=ids()), Rect(0, 100, 9, 9, st, ids())), ids())
    group = Group((Line(0, 80, 9, 89, st, ids()), inner, replace(pinned[0], id=ids())), ids())
    first = Slide(tuple(pictures + pinned + photos + distorted + shapes + codes) + (title, group),
                  ImageBg(asset, FOLDER + "/pictures/slime.gif"), "wipe left", title.id, False)
    others = (Slide((), DitherBg((1, 2, 3), (4, 5, 6), "d8"), "dissolve"),
              Slide((), GradientBg(((0, (9, 9, 9)), (90, (200, 0, 0)), (179, (0, 0, 0))), 5)),
              Slide((), GradientBg(ramp=Ramp(((9, 9, 9), (200, 0, 0)), 4, 45, True, False))),
              Slide((), ColorBg((40, 50, 60))))
    return (first,) + others, nid


def generated(seed: int) -> Deck:
    """A deck of random slides, followed by the slides of `every_option`."""
    rng = random.Random(seed)
    sample, tags = sample_deck()
    asset = sample.slides[6].find(tags[6]["slime1"][0]).asset
    col = lambda: (rng.randrange(256), rng.randrange(256), rng.randrange(256), rng.choice([0, 99, 255]))
    slides, nid = [], 1
    for s in range(4):
        objs = []
        for _ in range(8):
            st = Style(ink=rng.choice([col(), None]), width=rng.randint(1, 6), fill=rng.choice([col(), None]),
                       fill2=rng.choice([col(), None]), pattern=rng.choice(PATTERNS),
                       dash=rng.choice([None, (1, 2), (3, 3)]), arrow_start=rng.random() < .5,
                       arrow_end=rng.random() < .5)
            kind = rng.randrange(8)
            o = [Line(1, 2, 30, 40, st, nid), Rect(3, 4, 5, 6, st, nid), Ellipse(-5, 9, 40, 2, st, nid),
                 Polygon(((0, 0), (9, 3), (4, 8)), st, rng.random() < .5, nid),
                 Text(5, 5, "Hé ╔ ♥", rng.choice(font.keys()), 2, 3, st, nid),
                 Bitmap(1, 1, 6, 4, 3, 2, bytes(col()) * 3 + bytes(4) * 3, nid,
                         rng.choice([0, 90, 33]), rng.random() < .5, mirror=mirror(rng)),
                 Gif(9, 9, 32, 8, asset, rng.choice(["loop", "once", "pingpong"]), rng.randint(-4, 4),
                     rng.random() < .5, id=nid, mirror=mirror(rng)),
                 edited_gif(rng, nid)][kind]
            objs.append(o)
            nid += 1
        bg = rng.choice([ColorBg(col()), DitherBg(col(), None, "brick"),
                         GradientBg(((0, col()), (90, col())), 3), ImageBg(asset)])
        texts = [o.id for o in objs if o.TYPE == "text"]
        slides.append(Slide(tuple(objs), bg, rng.choice(TRANSITION_NAMES), texts[0] if texts else None,
                            rng.random() < .5))
    fixed, nid = every_option(asset, nid)
    return Deck(tuple(slides) + fixed, recent=((1, 2, 3), (250, 0, 7)), custom=(None, (0, 128, 255)))


@pytest.mark.commit                 # the generated decks hold edited GIFs: 10 ms each to write
@pytest.mark.parametrize("seed", range(4))
def test_every_kind_and_style_value_round_trips(seed):
    deck = generated(seed)
    assert pdeck.loads(pdeck.dumps(deck, FOLDER), FOLDER) == deck


@pytest.mark.commit
def test_each_asset_is_stored_once():
    deck = generated(1)
    names = zipfile.ZipFile(io.BytesIO(pdeck.dumps(deck))).namelist()
    assert names.count("deck.json") == 1
    pictures = {a.id for s in deck.slides for o in s.objects for a in o.stored()}
    assert len([n for n in names if n.startswith("assets/")]) == len(deck.assets()) == len(pictures) + 0


def at_format(fmt: int) -> bytes:
    import json
    raw = json.loads(zipfile.ZipFile(io.BytesIO(sample_bytes())).read("deck.json"))
    raw["format"] = fmt
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as w:
        w.writestr("deck.json", json.dumps(raw))
    return buf.getvalue()


@pytest.mark.commit
def test_a_gifs_start_is_written_only_when_it_is_set_and_reads_back():
    """Format 5 added a GIF's `start`. A GIF that plays at once writes no
    `start`, so its deck.json is what format 4 wrote."""
    import json
    deck = generated(0)
    raw = json.loads(zipfile.ZipFile(io.BytesIO(pdeck.dumps(deck, FOLDER))).read("deck.json"))
    assert raw["format"] == pdeck.FORMAT == 5
    gifs = [o for s in raw["slides"] for o in s["objects"] if o["type"] == "gif"]
    assert sorted(o["start"] for o in gifs if "start" in o) == [1, 2]
    assert all(o.get("start", 0) != 0 for o in gifs if "start" in o)
    back = pdeck.loads(pdeck.dumps(deck, FOLDER), FOLDER)
    assert [o.start for s in back.slides for o in s.objects if o.TYPE == "gif"] == \
        [o.start for s in deck.slides for o in s.objects if o.TYPE == "gif"]


@pytest.mark.commit
def test_a_pictures_corners_are_written_only_when_it_is_distorted_and_bad_corners_are_damage():
    """Format 5 added a picture's `quad`. A picture that is not distorted
    writes no `quad`, so its deck.json is what format 4 wrote."""
    import json
    quad = [0.125, 0.25, 1.0, 0.0, 1.5, 1.25, -0.25, 1.0]
    deck = generated(0)
    data = pdeck.dumps(deck, FOLDER)
    raw = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("deck.json"))
    pictures = [o for s in raw["slides"] for o in s["objects"] if o["type"] in ("bitmap", "gif", "photo")]
    with_quad = [o for o in pictures if "quad" in o]
    assert {o["type"] for o in with_quad} == {"bitmap", "gif", "photo"} and all(o["quad"] == quad for o in with_quad)
    assert len(with_quad) == 6 < len(pictures)
    quads = lambda d: [o.quad for s in d.slides for o in s.objects if o.TYPE in ("bitmap", "gif", "photo")]
    assert quads(pdeck.loads(data, FOLDER)) == quads(deck)

    def with_corners(value) -> bytes:
        """A deck of one bitmap whose `quad` is `value`, whatever that is."""
        one_bitmap = pdeck.dumps(Deck((Slide((Bitmap(10, 10, 6, 4, 3, 2, bytes(24), 1),)),)))
        src, out = zipfile.ZipFile(io.BytesIO(one_bitmap)), io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for name in src.namelist():
                body = src.read(name)
                if name == "deck.json":
                    one = json.loads(body)
                    one["slides"][0]["objects"][0]["quad"] = value
                    body = json.dumps(one).encode()
                z.writestr(name, body)
        return out.getvalue()

    whole = [0, 0, 1, 0, 2, 2, 0, 1]                              # whole numbers are numbers too
    assert pdeck.loads(with_corners(whole)).slides[0].objects[0].quad == tuple(float(n) for n in whole)
    assert pdeck.loads(with_corners(None)).slides[0].objects[0].quad is None
    damage = {
        "not a list": "corners", "seven numbers": quad[:7], "ten numbers": quad + [0.5, 0.5],
        "text for a number": quad[:7] + ["1"], "true for a number": quad[:7] + [True],
        "out of range": quad[:7] + [1e9],
        "a corner dented in": [0, 0, 1, 0, 0.4, 0.4, 0, 1], "three corners in a line": [0, 0, 1, 0, 0.5, 0.5, 0, 1],
        "two sides crossing": [0, 0, 1, 1, 1, 0, 0, 1], "the other way around": [1, 0, 0, 0, 0, 1, 1, 1],
        "one point": [0.5, 0.5] * 4,
    }
    for name, value in damage.items():
        with pytest.raises(pdeck.DeckError):
            pdeck.loads(with_corners(value))
            pytest.fail(name)


def test_a_newer_format_is_refused_and_one_below_the_first_is_damage():
    """A newer deck is refused, and says so; format 1 is the first."""
    for fmt, why in ((pdeck.FORMAT + 1, "newer"), (0, "damaged"), (-3, "damaged")):
        with pytest.raises(pdeck.DeckError, match=why):
            pdeck.loads(at_format(fmt))


def test_a_format_no_longer_read_is_refused_as_older(monkeypatch):
    monkeypatch.setattr(pdeck, "OLDEST", pdeck.FORMAT + 1)
    with pytest.raises(pdeck.DeckError, match="older Pixel Deck"):
        pdeck.loads(at_format(pdeck.FORMAT))


def test_every_format_still_read_has_its_upgrade_step():
    assert pdeck.OLDEST == 1                        # every deck that any version saved opens
    assert sorted(pdeck.UPGRADES) == list(range(pdeck.OLDEST, pdeck.FORMAT))


def deck_json(raw: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as w:
        w.writestr("deck.json", json.dumps(raw))
    return buf.getvalue()


@pytest.mark.parametrize("slides", [[5], ["slide"], [{"objects": 5}], [{"objects": [7, None]}],
                                    [{"objects": [{"type": "group", "children": "abc"}]}],
                                    [{"objects": [{"type": "photo", "bits": [17]}]}],
                                    [{"background": {"type": "image", "source": 5}}]])
def test_a_damaged_deck_of_format_1_gives_an_error_and_nothing_else(slides):
    with pytest.raises(pdeck.DeckError):
        pdeck.loads(deck_json({"format": 1, "slides": slides}))


def test_an_upgrade_that_fails_gives_an_error_and_nothing_else(monkeypatch):
    def fails(raw):
        raise KeyError("slides")
    monkeypatch.setitem(pdeck.UPGRADES, 1, fails)
    with pytest.raises(pdeck.DeckError, match="damaged"):
        pdeck.loads(deck_json({"format": 1, "slides": [{}]}))


def test_format_1_photo_colors_groups_and_background_files_open_in_format_2():
    """The upgrade from format 1 (pdeck.UPGRADES[1]). The kept deck of
    0.1.0 tests it fully (test_released.py)."""
    photo = {"type": "photo", "x": 0, "y": 0, "w": 12, "h": 8, "id": 1}
    raw = pdeck.UPGRADES[1]({"format": 1, "slides": [{
        "objects": [dict(photo, bits=17), dict(photo, bits=18), dict(photo, bits=5),
                    {"type": "group", "children": [{"type": "group", "children": []}]}],
        "background": {"type": "image", "asset": "a.png", "source": "sky.png"}}]})
    objs = raw["slides"][0]["objects"]
    assert [(o.get("bits"), o.get("palette")) for o in objs[:3]] == [(None, "full"), (None, "auto"), (5, None)]
    assert objs[3] == {"type": "group", "members": [{"type": "group", "members": []}]}
    assert raw["slides"][0]["background"] == {"type": "image", "asset": "a.png", "file": "sky.png"}


@pytest.mark.commit
def test_a_photo_writes_a_bit_depth_or_a_palette_and_never_both():
    raw = pdeck.to_json(generated(0))
    photos = [o for s in raw["slides"] for o in s["objects"] if o["type"] == "photo"]
    assert sorted((o.get("bits"), o.get("palette")) for o in photos if "palette" in o) == \
        [(None, "auto"), (None, "full")]
    assert all(1 <= o["bits"] <= 16 for o in photos if "palette" not in o)


def test_a_still_is_a_bitmap_and_a_gif_a_gif_in_the_file():
    import json
    raw = json.loads(zipfile.ZipFile(io.BytesIO(pdeck.dumps(sample_deck()[0]))).read("deck.json"))
    types = {o["type"] for s in raw["slides"] for o in s["objects"]}
    assert raw["format"] == pdeck.FORMAT and {"bitmap", "gif"} <= types and "picture" not in types


def damaged_variants():
    good = sample_bytes()
    out = [b"", b"PK", b"hello", good[:len(good) // 2], good[:-30], b"PK\x03\x04" + good[4:20]]
    z = zipfile.ZipFile(io.BytesIO(good))
    import json
    raw = json.loads(z.read("deck.json"))
    def rebuild(mutate, drop_assets=False):
        r = json.loads(json.dumps(raw))
        mutate(r)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as w:
            w.writestr("deck.json", json.dumps(r))
            if not drop_assets:
                for n in z.namelist():
                    if n.startswith("assets/"):
                        w.writestr(n, z.read(n))
        return buf.getvalue()
    out.append(rebuild(lambda r: r.update(slides="no")))
    out.append(rebuild(lambda r: r.update(format="1")))
    out.append(rebuild(lambda r: r.update(format=99)))
    out.append(rebuild(lambda r: r["slides"][0]["objects"][0].update(type="teapot")))
    out.append(rebuild(lambda r: r["slides"][0]["objects"][0].update(style={"ink": "red"})))
    out.append(rebuild(lambda r: r["slides"][3]["objects"][1].update(font="comic")))
    out.append(rebuild(lambda r: r.update(slides=[])))
    out.append(rebuild(lambda r: None, drop_assets=True))
    out.append(rebuild(lambda r: r["slides"][0]["objects"][1].update(id=r["slides"][0]["objects"][2]["id"])))
    out.append(rebuild(lambda r: r["slides"][0].update(background={"type": "plaid"})))
    # Values that read and could not be drawn: a pattern there is not, a
    # gradient of no bands, a way of resizing there is not.
    out.append(rebuild(lambda r: r["slides"][0]["objects"][1]["style"].update(pattern="zigzag")))
    out.append(rebuild(lambda r: r["slides"][7]["background"].update(pattern="zigzag")))
    out.append(rebuild(lambda r: r["slides"][0]["background"].update(bands=0)))
    out.append(rebuild(lambda r: r["slides"][6]["objects"][4].update(interp="cubic")))
    return out


@pytest.mark.parametrize("n", range(len(damaged_variants())))
def test_damaged_files_give_an_error_and_nothing_else(n):
    with pytest.raises(pdeck.DeckError):
        pdeck.loads(damaged_variants()[n])


def test_every_field_of_every_kind_has_a_way_into_the_file_and_back():
    """A field is written and read by its declared type (pdeck.FIELDS), so a
    new field of a new type cannot be silently read as a number."""
    from pixeldeck.doc.objects import KINDS
    for cls in KINDS.values():
        for name, kind in pdeck.field_types(cls).items():
            assert kind in pdeck.FIELDS or name == pdeck.PIXELS, (cls.__name__, name, kind)
    assert set(pdeck.WHEN_SET) <= {n for cls in KINDS.values() for n in pdeck.field_types(cls)}


def test_opening_a_newer_deck_says_so_and_leaves_the_open_deck_alone():
    from devtools.driver import DECKS, Driver
    d = Driver(files={DECKS + "/new.pdeck": at_format(pdeck.FORMAT + 1)}).open_sample(2)
    before = d.session.deck
    d.app.editor.files.open_path(DECKS + "/new.pdeck")
    box = d.app.stack.top
    assert box.title == "CANNOT OPEN" and "made by a newer version of Pixel Deck" in box.text
    assert d.session.deck is before



def test_opening_a_deck_no_longer_read_says_which_version_can(monkeypatch):
    from devtools.driver import DECKS, Driver
    d = Driver(files={DECKS + "/old.pdeck": at_format(pdeck.FORMAT)}).open_sample(2)
    monkeypatch.setattr(pdeck, "OLDEST", pdeck.FORMAT + 1)
    before = d.session.deck
    d.app.editor.files.open_path(DECKS + "/old.pdeck")
    box = d.app.stack.top
    assert box.title == "CANNOT OPEN" and "can still open it" in box.text
    assert d.session.deck is before
