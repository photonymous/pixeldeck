"""Export HTML: a deck as one web page that plays it (specification,
sections 9 and 10). Tests are named by the stage that built them (s1 to
s5).

The page's script is checked by `tests/behavior/test_html_player.py`,
which runs it under Node."""

import json
import re

import pytest

from pixeldeck.doc.background import ColorBg
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.objects import Gif, Group, Rect, Text, raster_of
from pixeldeck.doc.objects.gif import Frames
from pixeldeck.doc.render import render_slide
from pixeldeck.doc.style import Style
from pixeldeck.app import app
from pixeldeck.editor.dialogs.files import FileDialog
from pixeldeck.editor.dialogs.message import MessageBox
from pixeldeck.present import player, web

from devtools import files as F
from devtools.driver import DECKS, Driver, sample_deck, sample_deck_data

TIMES = (0, 99, 100, 250, 1234, 9999)

_layers = {}


def layers(n):
    """The sample deck's slide n as layers, made once per run."""
    if n not in _layers:
        _layers[n] = web.slide_layers(sample_deck()[0].slides[n])
    return _layers[n]


@pytest.fixture(scope="module", autouse=True)
def the_sample_as_layers():
    for n in range(len(sample_deck()[0].slides)):
        layers(n)


def gif_of(w, h, colors, times, **kw):
    cels = tuple(bytes(c) * (w * h) for c in colors)
    return Gif(kw.pop("x", 10), kw.pop("y", 10), w, h, edited=Frames(w, h, cels, tuple(times)), **kw)


def same_at_all_times(slide, times=TIMES):
    got = web.slide_layers(slide)
    return [t for t in times if web.compose(got, t).buf != render_slide(slide, t).buf]


# -- stage 1: the data ----------------------------------------------------------------
@pytest.mark.parametrize("n", range(8))
def test_s1_the_layers_of_each_sample_slide_laid_over_each_other_are_the_slide(n):
    slide = sample_deck()[0].slides[n]
    for t in TIMES:
        assert web.compose(layers(n), t).buf == render_slide(slide, t).buf, (n, t)


def test_s1_a_slide_without_an_animated_gif_is_one_solid_picture():
    deck = sample_deck()[0]
    for n, slide in enumerate(deck.slides):
        if not any(o.animates() for o in slide.objects):
            (only,) = layers(n)
            assert (only["x"], only["y"], only["image"].size) == (0, 0, (320, 180))
            assert only["image"].data[3::4] == b"\xff" * (320 * 180)


def test_s1_a_gif_layer_has_every_frame_as_placed_and_how_it_plays():
    slide = sample_deck()[0].slides[6]
    gifs = [o for o in web.leaves(slide) if o.animates()]
    got = [layer for layer in layers(6) if "times" in layer]
    assert gifs and len(got) == len(gifs)
    for g, layer in zip(gifs, got):
        assert (layer["times"], layer["mode"], layer["speed"]) == (g.times(), g.mode, g.speed)
        box = (layer["x"], layer["y"], layer["image"].w, layer["h"])
        assert layer["image"].h == layer["h"] * g.frame_count()
        size = 4 * box[2] * box[3]
        for k in range(g.frame_count()):
            assert layer["image"].data[k * size:(k + 1) * size] == raster_of(g, k).to_image(box).data


def test_s1_every_way_of_playing_keeps_the_gifs_clock():
    for mode in ("loop", "once", "pingpong"):
        for speed in (-2, 0, 3):
            g = gif_of(4, 4, [(255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255)], (70, 130, 40),
                       mode=mode, speed=speed, id=1)
            for t in range(0, 2000, 17):
                assert web.frame_playing(g.times(), mode, speed, t) == g.frame_playing(t), (mode, speed, t)


def test_s1_a_held_or_one_frame_gif_is_still_and_joins_the_picture():
    held = gif_of(4, 4, [(255, 0, 0, 255), (0, 255, 0, 255)], (100, 100), hold=True, id=1)
    single = gif_of(4, 4, [(0, 0, 255, 255)], (100,), x=20, id=2)
    slide = Slide((held, single))
    assert len(web.slide_layers(slide)) == 1
    assert same_at_all_times(slide) == []


def test_s1_a_gif_inside_a_group_plays_and_what_is_over_it_stays_over_it():
    g = gif_of(8, 8, [(255, 0, 0, 255), (0, 255, 0, 255)], (100, 50), id=2)
    over = Rect(12, 12, 10, 10, Style(fill=(0, 0, 255)), id=3)
    slide = Slide((Group((g, over), id=1), Text(0, 0, "Hello", "lcd", id=4)))
    kinds = ["times" in layer for layer in web.slide_layers(slide)]
    assert kinds == [False, True, False]
    assert same_at_all_times(slide, range(0, 400, 25)) == []


def test_s1_partly_see_through_things_over_a_gif_round_as_the_program_rounds():
    """Two partly see-through fills over each other above a GIF would round
    once if they shared a picture, where the program rounds twice: the
    second starts a layer of its own."""
    g = gif_of(40, 40, [(200, 10, 90, 255), (10, 200, 90, 128)], (100, 100), x=0, y=0, id=1)
    a = Rect(5, 5, 30, 30, Style(ink=None, fill=(255, 255, 0, 77)), id=2)
    b = Rect(15, 15, 30, 30, Style(ink=None, fill=(0, 128, 255, 140)), id=3)
    c = Rect(60, 5, 10, 10, Style(ink=None, fill=(9, 9, 9, 200)), id=4)
    slide = Slide((g, a, b, c))
    assert len(web.slide_layers(slide)) == 4             # base, GIF, a, then b and c
    assert same_at_all_times(slide, (0, 100)) == []


def test_s1_a_hidden_title_is_left_out_and_off_the_canvas_is_cut_off():
    title = Text(4, 4, "The title", "lcd", id=1)
    g = gif_of(30, 30, [(255, 0, 0, 255), (0, 255, 0, 255)], (100, 100), x=-10, y=160, id=2)
    slide = Slide((title, g), title_id=1, title_shown=False)
    layer = web.slide_layers(slide)[1]
    assert (layer["x"], layer["y"], layer["image"].w, layer["h"]) == (0, 160, 20, 20)
    assert same_at_all_times(slide) == []
    assert web.texts_of(slide) == ["The title"]


def test_s1_a_picture_used_twice_is_in_the_data_once():
    g = gif_of(6, 6, [(255, 0, 0, 255), (0, 255, 0, 255)], (100, 100), id=1)
    slide = Slide((g,), transition="push")
    data = web.deck_data(Deck((slide, slide, Slide((g,), background=ColorBg((0, 0, 80))))))
    assert [layer.get("pic", layer.get("pics")) for s in data["slides"] for layer in s["layers"]] \
        == [0, [1], 0, [1], 2, [1]]
    assert len(data["pics"]) == 3
    assert [s["transition"] for s in data["slides"]] == ["push", "push", "cut"]


def test_s1_each_slide_carries_its_title_and_texts():
    deck = sample_deck()[0]
    data = web.deck_data(Deck(deck.slides[:2]))
    for s, slide in zip(data["slides"], deck.slides):
        assert s["title"] == slide.title
        assert s["texts"][0] == slide.title
        said = {o.text for o in web.leaves(slide) if isinstance(o, Text) and o.text.strip()} - {slide.title}
        assert len(s["texts"]) == 1 + len(said)          # the title even when it is hidden: it names the slide
    assert web.texts_of(deck.slides[0]).count("PIXEL") == 1        # its shadow is not said again


# -- stage 2: the page ------------------------------------------------------------------
_page = []


def sample_page():
    if not _page:
        _page.append(web.page(sample_deck()[0], "pitch <&> deck"))
    return _page[0]


@pytest.fixture(scope="module", autouse=True)
def the_sample_as_a_page():
    sample_page()


def test_s2_the_page_is_one_file_that_fetches_nothing():
    html = sample_page()
    assert html.startswith("<!DOCTYPE html>")
    assert "http:" not in html and "https:" not in html and "//" + "cdn" not in html
    script = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
    markup = html.replace(script, "")
    assert not re.search(r"""\b(src|href|action|srcset|poster|data)\s*=""", markup, re.I)
    # The script opens its pictures from the page itself, and nothing else.
    assert re.findall(r"""\.src\s*=\s*(.*);$""", script, re.M) == ['"data:image/png;base64," + deck.pics[i]']
    assert not re.search(r"""url\(|@import|\bfetch\(|XMLHttpRequest|WebSocket|sendBeacon|EventSource|"""
                         r"""\bimport\(|Worker\(|window\.open|location\.(href|assign)""", html)


def test_s2_a_policy_lets_in_its_own_style_and_script_and_nothing_else():
    html = sample_page()
    policy = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', html).group(1)
    rules = dict(r.strip().split(" ", 1) for r in policy.split(";"))
    assert rules["default-src"] == "'none'" and rules["img-src"] == "data:"
    assert rules["base-uri"] == "'none'" and rules["form-action"] == "'none'"
    style = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
    script = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
    assert rules["style-src"] == f"'{web._hash(style)}'"
    assert rules["script-src"] == f"'{web._hash(script)}'"
    assert len(re.findall(r"<script\b", html)) == 2           # the player, and the deck as data


@pytest.mark.commit
def test_s2_the_title_is_the_decks_name_and_the_data_cannot_break_out():
    html = sample_page()
    assert "<title>pitch &lt;&amp;&gt; deck</title>" in html
    data = re.search(r'<script type="application/json" id="deck">(.*?)</script>', html, re.S).group(1)
    assert "<" not in data
    assert json.loads(data) == json.loads(json.dumps(sample_deck_data()))


# -- stage 4: the command ----------------------------------------------------------------------
EXPORT = DECKS + "/export"


def exported(files, dirs, *keys):
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.key("Alt+f", "e", "h").type("e").key("Enter", *keys)        # into export/, then "export here"
    return d


@pytest.mark.commit
def test_s4_export_html_from_the_menu_writes_one_page_named_after_the_deck():
    files, dirs = F.everything(export=True)
    d = exported(files, dirs)
    assert isinstance(d.app.stack.top, FileDialog) and d.app.stack.top.current() == "./"
    d.key("Enter")
    html = d.platform.files[EXPORT + "/pitch.html"].decode("utf-8")
    assert type(d.app.stack.top).__name__ == "Editor"
    assert html.startswith("<!DOCTYPE html>") and "<title>pitch</title>" in html
    data = json.loads(re.search(r'<script type="application/json" id="deck">(.*?)</script>', html, re.S).group(1))
    assert len(data["slides"]) == 8 and set(data["extras"]) == {"card", "hint"}


@pytest.mark.commit
def test_s4_export_html_asks_before_replacing_a_file():
    files, dirs = F.everything(export=True)
    files[EXPORT + "/pitch.html"] = b"an older one"
    d = exported(files, dirs, "Enter")
    assert isinstance(d.app.stack.top, MessageBox) and "pitch.html already exists. Replace it?" in d.app.stack.top.text
    d.key("c")
    assert d.platform.files[EXPORT + "/pitch.html"] == b"an older one"
    assert isinstance(d.app.stack.top, FileDialog)
    d.key("Enter", "r")
    assert d.platform.files[EXPORT + "/pitch.html"].startswith(b"<!DOCTYPE html>")


@pytest.mark.commit
def test_s4_a_folder_that_cannot_be_written_gives_an_error_and_writes_nothing():
    files, dirs = F.everything(export=True)
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.platform.read_only.add(EXPORT)
    d.key("Alt+f", "e", "h").type("e").key("Enter", "Enter")
    assert d.app.stack.top.title == "CANNOT EXPORT" and EXPORT + "/pitch.html" not in d.platform.files


def test_s4_the_dialog_lists_the_pages_there_and_asks_no_scale():
    files, dirs = F.everything(export=True)
    files[EXPORT + "/old.html"] = b"<!DOCTYPE html>"
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.key("Alt+f", "e", "h").type("e").key("Enter")
    dialog = d.app.stack.top
    assert dialog.kind == "export_html" and dialog.stepper is None and dialog.focus == "list"
    assert "old.html" in [name for name, _note in dialog.entries]
    assert not any(name.endswith((".png", ".pdf")) for name, _note in dialog.entries)


def test_s4_the_card_says_f_for_full_screen_where_present_mode_says_esc():
    assert ("F", "fullscreen") in web.CARD_KEYS and not any(k == "Esc" for k, _a in web.CARD_KEYS)
    assert [k for k in web.CARD_KEYS if k[0] != "F"] == [k for k in player.CARD_KEYS if k[0] != "Esc"]


@pytest.mark.commit
def test_s4_the_card_and_the_hint_are_the_programs_own_drawing():
    card = app.drawn_alone(lambda c: app.present_card(c, web.CARD_KEYS))
    on_slide = render_slide(sample_deck()[0].slides[2])
    over = on_slide.copy()
    over.blit(card, 0, 0)
    drawn = on_slide.copy()
    app.present_card(drawn, web.CARD_KEYS)
    assert over.buf == drawn.buf
    hint = app.drawn_alone(app.web_hint)
    rows = [y for y in range(180) if hint.data[4 * 320 * y + 3::4][:320].count(255)]
    assert rows and min(rows) >= 180 - 12                      # a line at the foot


def test_s2_a_gif_taller_than_a_browser_takes_is_split_into_pictures_of_whole_frames():
    n, h = 50, 180                                    # 9000 high: more than STRIP
    colors = [(k * 5, 255 - k * 5, k % 7 * 30, 255) for k in range(n)]
    g = gif_of(4, h, colors, [40] * n, x=0, y=0, id=1)
    data = web.deck_data(Deck((Slide((g,)),)))
    layer = data["slides"][0]["layers"][1]
    per = web.STRIP // h
    assert layer["per"] == per and len(layer["pics"]) == 2
    import base64
    from pixeldeck.pixels import png
    strips = [png.read(base64.b64decode(data["pics"][i])) for i in layer["pics"]]
    assert [s.h for s in strips] == [per * h, (n - per) * h]
    whole = web.slide_layers(Slide((g,)))[1]["image"]
    assert b"".join(s.data for s in strips) == whole.data


# -- GIFs that start on a click -------------------------------------------------------------
def test_a_gif_that_starts_on_a_click_has_its_number_and_waits_as_in_present_mode():
    a = gif_of(8, 8, [(255, 0, 0, 255), (0, 255, 0, 255)], (100, 50), start=2, id=1)
    b = gif_of(8, 8, [(0, 0, 255, 255), (255, 255, 0, 255)], (60, 90), x=12, start=1, id=2)
    c = gif_of(8, 8, [(9, 9, 9, 255), (200, 200, 200, 255)], (80, 80), x=30, id=3)
    slide = Slide((Group((a, Rect(0, 0, 4, 4, Style(fill=(0, 0, 255)), id=5)), id=4), b, c))
    got = web.slide_layers(slide)
    assert [layer.get("start") for layer in got if "times" in layer] == [2, 1, None]
    for starts in ({}, {1: 130}, {1: 130, 2: 410}):
        for t in range(0, 900, 37):
            assert web.compose(got, t, starts).buf == render_slide(slide, t, starts=starts).buf, (starts, t)
    data = web.deck_data(Deck((slide, Slide(()))))
    assert data["slides"][0]["clicks"] == 2 and "clicks" not in data["slides"][1]
    assert [layer.get("start") for layer in data["slides"][0]["layers"]] == [None, 2, None, 1, None]
