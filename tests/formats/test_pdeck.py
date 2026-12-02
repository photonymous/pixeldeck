"""The .pdeck file (PLAN.md, 4.5): save then open gives an equal deck; a deck of
another format is refused; damage gives an error, never a crash or a
half-loaded deck."""

import io
import os
import random
import zipfile

import pytest
from dataclasses import replace

from pixeldeck.doc import pdeck
from pixeldeck.doc.background import ColorBg, DitherBg, GradientBg, ImageBg
from pixeldeck.doc.deck import TRANSITION_NAMES, Deck, Slide
from pixeldeck.doc.objects import Ellipse, Gif, Line, Bitmap, Polygon, Rect, Text
from pixeldeck.doc.objects.mirroring import Mirroring
from pixeldeck.doc.style import Style
from pixeldeck.pixels import font
from pixeldeck.pixels.patterns import PATTERNS

from devtools.driver import sample_deck, sample_bytes

HERE = os.path.dirname(os.path.abspath(__file__))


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


def generated(seed: int) -> Deck:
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
                     rng.random() < .5, nid, mirror=mirror(rng)),
                 edited_gif(rng, nid)][kind]
            objs.append(o)
            nid += 1
        bg = rng.choice([ColorBg(col()), DitherBg(col(), None, "brick"),
                         GradientBg(((0, col()), (90, col())), 3), ImageBg(asset)])
        texts = [o.id for o in objs if o.TYPE == "text"]
        slides.append(Slide(tuple(objs), bg, rng.choice(TRANSITION_NAMES), texts[0] if texts else None,
                            rng.random() < .5))
    return Deck(tuple(slides))


@pytest.mark.commit                 # the generated decks hold edited GIFs: 10 ms each to write
@pytest.mark.parametrize("seed", range(4))
def test_every_kind_and_style_value_round_trips(seed):
    deck = generated(seed)
    assert pdeck.loads(pdeck.dumps(deck)) == deck


@pytest.mark.commit
def test_each_asset_is_stored_once():
    deck = generated(1)
    names = zipfile.ZipFile(io.BytesIO(pdeck.dumps(deck))).namelist()
    assert names.count("deck.json") == 1
    pictures = {a.id for s in deck.slides for o in s.objects for a in o.stored()}
    assert len([n for n in names if n.startswith("assets/")]) == len(deck.assets()) == len(pictures) + 0


@pytest.mark.parametrize("name", sorted(os.listdir(os.path.join(HERE, "decks"))))
def test_the_decks_kept_here_open_and_save_to_the_same_deck(name):
    """An aligned text, rotated shapes, an edited GIF: decks that hold what
    was once new in the format."""
    deck = pdeck.loads(open(os.path.join(HERE, "decks", name), "rb").read())
    assert deck.slides and pdeck.loads(pdeck.dumps(deck)) == deck


def at_format(fmt: int) -> bytes:
    import json
    raw = json.loads(zipfile.ZipFile(io.BytesIO(sample_bytes())).read("deck.json"))
    raw["format"] = fmt
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as w:
        w.writestr("deck.json", json.dumps(raw))
    return buf.getvalue()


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
    assert 1 <= pdeck.OLDEST <= pdeck.FORMAT
    assert sorted(pdeck.UPGRADES) == list(range(pdeck.OLDEST, pdeck.FORMAT))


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
