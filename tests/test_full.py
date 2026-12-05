"""The Full tier (./check full): large generated corpora, long undo sequences,
very large pictures and decks."""

import random

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.assets import Asset
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Rect, Text
from pixeldeck.pixels import png

from devtools.driver import Driver

pytestmark = pytest.mark.full


def test_a_long_undo_sequence():
    rng = random.Random(4)
    d = Driver().open_sample(4)
    original = d.session.deck
    steps = 0
    for _ in range(190):
        objs = d.session.deck.slides[4].objects
        d.session.select({rng.choice(objs).id})
        before = d.session.deck
        d.key(rng.choice(["Right", "Down", "]", "{", "Ctrl+d"]))
        steps += d.session.deck != before
    for _ in range(steps):
        d.key("Ctrl+z")
    assert d.session.deck == original


def test_a_very_large_picture_imports_and_draws():
    w, h = 1500, 1200
    data = png.write_rgb(w, h, bytes([10, 200, 30]) * (w * h), level=1)
    a = Asset(data, "big.png")
    assert a.frames[0].size == (w, h)
    from pixeldeck.doc.objects import Gif
    from pixeldeck.doc.render import render_slide
    s = Slide((Gif(-100, -100, w, h, a, id=1),))
    assert render_slide(s).get(5, 5) == (10, 200, 30)


def test_a_very_long_deck_saves_and_opens():
    slides = tuple(Slide((Text(4, 4, f"Slide {n}", "lcd", id=2 * n + 1), Rect(9, 9, 30, 20, id=2 * n + 2)),
                         title_id=2 * n + 1) for n in range(400))
    deck = Deck(slides)
    assert pdeck.loads(pdeck.dumps(deck)) == deck


def test_the_readme_deck_opens():
    """docs/readme.pdeck is edited in the program, and docs/readme.png is its
    first slide, exported by hand. The deck must open, so a file format
    change means converting it."""
    import os
    docs = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs").replace("\\", "/")
    deck = pdeck.loads(open(os.path.join(docs, "readme.pdeck"), "rb").read(), docs)
    assert pdeck.loads(pdeck.dumps(deck, docs), docs) == deck


def test_the_readme_pictures_and_slides_can_be_made():
    """devtools/readme.py makes the README's pictures of slides 2 to 5 of
    docs/readme.pdeck, and rebuilds slides 2 to 4 with menus and boxes
    captured from the program. Each capture must still reach its menu or
    box, and the deck must have a slide for each picture."""
    from devtools import readme
    from devtools import tutorial
    del tutorial.FAULTS[:]
    for make in (readme.shapes_slide, readme.text_slide, readme.menus_slide):
        assert make().slide().objects
    assert tutorial.FAULTS == []
    for name, slide in readme.SHOTS:
        assert len(readme.export(slide)) == readme.W * readme.H * 3, name


def test_the_showcase_deck_opens_and_shows_every_kind():
    """docs/showcase.pdeck is made and polished in the program; what it says
    and where things sit are its own. This holds it to showing everything:
    every object kind, font, dither pattern, transition and kind of
    background, and GIFs of every sort. It must also open (a file format
    change means converting it), and its tiled background is the picture
    file beside it."""
    import os
    from pixeldeck.doc.background import BACKGROUNDS, ImageBg
    from pixeldeck.doc.deck import TRANSITION_NAMES
    from pixeldeck.doc.objects import KINDS
    from pixeldeck.doc.render import render_slide
    from pixeldeck.pixels import font
    from pixeldeck.pixels.patterns import PATTERNS
    docs = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs").replace("\\", "/")
    deck = pdeck.loads(open(os.path.join(docs, "showcase.pdeck"), "rb").read(), docs)
    assert pdeck.loads(pdeck.dumps(deck, docs), docs) == deck
    pictures = [s.background for s in deck.slides if isinstance(s.background, ImageBg)]
    assert pictures and all(bg.file and bg.asset.data == open(bg.file, "rb").read() for bg in pictures)
    objs = [o for s in deck.slides for top in s.objects for o in top.walk()]
    assert {type(o) for o in objs} == set(KINDS.values())
    assert {o.font for o in objs if o.KIND == "TEXT"} == set(font.keys())
    assert {o.style.pattern for o in objs if o.style is not None} == set(PATTERNS)
    assert {s.transition for s in deck.slides} == set(TRANSITION_NAMES)
    assert {type(s.background) for s in deck.slides} == set(BACKGROUNDS.values())
    gifs = [o for o in objs if o.KIND == "GIF"]
    assert {g.mode for g in gifs} == {"loop", "once", "pingpong"} and any(g.hold for g in gifs)
    assert any(g.edited for g in gifs) and any(g.asset for g in gifs)
    for slide in deck.slides:                        # nothing is drawn off the slide by mistake
        render_slide(slide, 700)
        for o in slide.objects:
            x, y, w, h = o.box()
            assert x + w > 0 and y + h > 0 and x < 320 and y < 180, (slide.title, o)


def test_the_showcase_deck_exports_as_a_web_page_and_its_layers_are_its_slides():
    """Export HTML: every slide of the showcase, laid
    together from the page's data by the page's rule, is the slide, at times
    across its GIFs' clocks; and the whole deck makes one page."""
    import base64
    import json
    import os
    import re
    from pixeldeck.app.app import deck_page
    from pixeldeck.doc.render import render_slide
    from pixeldeck.present import web
    docs = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs").replace("\\", "/")
    deck = pdeck.loads(open(os.path.join(docs, "showcase.pdeck"), "rb").read(), docs)
    for n, slide in enumerate(deck.slides):
        layers = web.slide_layers(slide)
        for t in (0, 33, 100, 470, 1000, 2345, 7777, 60000):
            assert web.compose(layers, t).buf == render_slide(slide, t).buf, (n + 1, t)
    html = deck_page(deck, "showcase")
    data = json.loads(re.search(r'<script type="application/json" id="deck">(.*?)</script>', html, re.S).group(1))
    assert len(data["slides"]) == len(deck.slides)
    for b64 in data["pics"]:                         # every picture opens, none taller than a browser takes
        img = png.read(base64.b64decode(b64))
        assert img.h <= web.STRIP


def test_the_tutorial_deck_opens_plays_and_is_laid_out_without_a_fault():
    """docs/tutorial.pdeck is built by devtools/tutorial.py, which drives
    the program for the frames the deck shows. It must open (a file format
    change means building it again), every slide must make the web page it
    is meant to be read as, and the tool must still lay every note and line
    out on the slide. (Whether the file is what the tool builds now is the
    tool's own `--check`: an interface change means running it again.)"""
    import os
    from devtools import tutorial
    from pixeldeck.app.app import deck_page
    from pixeldeck.doc.render import render_slide
    from pixeldeck.present import web
    docs = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs").replace("\\", "/")
    deck = pdeck.loads(open(os.path.join(docs, "tutorial.pdeck"), "rb").read(), docs)
    assert pdeck.loads(pdeck.dumps(deck)) == deck
    assert all(s.title for s in deck.slides)
    for n, slide in enumerate(deck.slides):
        layers = web.slide_layers(slide)
        for t in (0, 100, 470, 1000, 2345, 60000):
            assert web.compose(layers, t).buf == render_slide(slide, t).buf, (n + 1, t)
    assert "<title>tutorial</title>" in deck_page(deck, "tutorial")
    built = tutorial.build()
    assert tutorial.FAULTS == []
    assert len(built.slides) == len(deck.slides)
    d = Driver().open(deck, 0)                       # and the program presents it, first slide to last
    d.key("F5")
    for _ in deck.slides:
        d.frame()
        d.key("Right")
    assert d.app.mode == "present"
