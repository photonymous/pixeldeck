"""The exported page's script, run by Node without a browser
(`html_player.js`), held to present mode's frames byte for byte, and to the
program's whole-number scale. Skipped, and saying
so, where Node is not installed: it is a tool for a test, not something the
program needs."""

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
from dataclasses import replace

import pytest

from pixeldeck.doc.deck import TRANSITION_NAMES, Deck
from pixeldeck.pixels import png
from pixeldeck.pixels import scale as scaling
from pixeldeck.pixels.events import Key, MouseDown
from pixeldeck.present import transitions, web
from pixeldeck.present.player import Player

from devtools.driver import sample_deck, sample_deck_data

NODE = shutil.which("node")
RUNNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "html_player.js")

pytestmark = [pytest.mark.commit,
              pytest.mark.skipif(NODE is None, reason="Node is not installed: the page's script is not run")]

# The browser's names for the keys, and the program's.
KEYS = {"ArrowRight": "Right", "ArrowLeft": "Left", "ArrowDown": "Down", "ArrowUp": "Up",
        "PageDown": "PgDn", "PageUp": "PgUp", " ": "Space", "Enter": "Enter", "Backspace": "Backspace",
        "Home": "Home", "End": "End", "?": "?"}

STILL_TIMES = (0, 99, 100, 250, 1234, 9999)
IN_TRANSITION = (100, 250, 400)


def player_script() -> str:
    with open(web.PLAYER, encoding="utf-8") as fp:
        return re.search(r"<script>(.*?)</script>", fp.read(), re.S).group(1)


def decoded(data: dict) -> list:
    out = []
    for b64 in data["pics"]:
        img = png.read(base64.b64decode(b64))
        out.append({"w": img.w, "h": img.h, "data": base64.b64encode(img.data).decode("ascii")})
    return out


def run_node(request: dict) -> dict:
    r = subprocess.run([NODE, RUNNER], input=json.dumps(request), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def digest(surface) -> str:
    return hashlib.sha256(bytes(surface.buf)).hexdigest()


def program_run(deck: Deck, steps) -> list:
    """What present mode shows at each {frame} of `steps`."""
    out, player = [], None
    for s in steps:
        if "start" in s:
            player = Player(deck, s["start"], s["now"])
        elif "key" in s:
            player.handle(Key(KEYS[s["key"]]), s["now"])
        elif "click" in s:
            player.handle(MouseDown(10, 10, s["click"]), s["now"])
        elif "frame" in s:
            out.append(digest(player.frame(s["frame"])))
    return out


def still_runs(deck: Deck):
    return [[{"start": n, "now": 0}] + [{"frame": t} for t in STILL_TIMES] for n in range(len(deck.slides))]


def moving_run(frames_in_transition=True):
    """Through the deck by every key and button there is, looking at frames
    while each slide plays and, unless told not to, during each transition."""
    def during(at):
        return [{"frame": at + t} for t in IN_TRANSITION] if frames_in_transition else []
    steps = [{"start": 5, "now": 0}, {"frame": 300}]
    at = 1000
    for move in [{"key": "ArrowRight"}, {"key": "PageDown"}, {"key": "ArrowLeft"}, {"key": "PageUp"},
                 {"click": 1}, {"key": " "}, {"click": 3}, {"key": "Backspace"}, {"key": "Enter"},
                 {"key": "ArrowDown"}, {"key": "ArrowUp"}, {"key": "End"}, {"key": "Home"}]:
        steps.append(dict(move, now=at))
        steps += during(at) + [{"frame": at + 700}, {"frame": at + 1333}]
        at += 2000
    # The card of the keys: nothing moves while it shows, and the slide plays on.
    steps += [{"key": "?", "now": at}, {"key": "ArrowRight", "now": at + 50}, {"click": 1, "now": at + 60},
              {"frame": at + 100}, {"key": "?", "now": at + 200}, {"key": "ArrowRight", "now": at + 300}]
    steps += during(at + 300) + [{"frame": at + 900}]
    at += 2000
    # A move during a transition starts from the slide as it now is.
    steps += [{"key": "ArrowRight", "now": at}, {"key": "ArrowRight", "now": at + 150}]
    steps += during(at + 150) + [{"frame": at + 800}]
    # Going on from the last slide does nothing.
    steps += [{"key": "End", "now": at + 2000}, {"key": "ArrowRight", "now": at + 2100}, {"frame": at + 2200}]
    return steps


def split_gif():
    """(deck, its data, steps): a GIF too tall for one picture of all its
    frames, so the page holds it as two, looked at in every frame."""
    from pixeldeck.doc.objects import Gif
    from pixeldeck.doc.objects.gif import Frames
    from pixeldeck.doc.deck import Slide
    n, h = 50, 180
    cels = tuple(bytes((k * 5, 255 - k * 5, k % 7 * 30, 255)) * (4 * h) for k in range(n))
    deck = Deck((Slide((Gif(3, 0, 4, h, edited=Frames(4, h, cels, (40,) * n), id=1),)),))
    steps = [{"start": 0, "now": 0}] + [{"frame": t} for t in range(0, 40 * n, 40)]
    return deck, web.deck_data(deck), steps


def click_gifs():
    """(deck, its data, steps): the sample deck with three of slide 7's GIFs
    starting on clicks 1, 2 and 3, and the last slide with one, walked
    through by every advance there is, looking at frames as each GIF waits
    and plays, going back and arriving again."""
    from pixeldeck.doc.starts import gifs, set_start
    deck = sample_deck()[0]
    slide = deck.slides[6]
    ids = [g.id for _n, g in gifs(slide)]
    for k, oid in enumerate(ids[:3]):
        slide = set_start(slide, [oid], k + 1)
    last = deck.slides[-1]
    last = last.add(replace(slide.find(ids[0]), id=deck.next_id(), start=1, x=200, y=20))
    deck = with_transitions(deck.with_slide(6, slide).with_slide(len(deck.slides) - 1, last), "wipe left")
    at, steps = 1000, [{"start": 5, "now": 0}, {"key": "ArrowRight", "now": 500}]
    for move in [None, {"key": "ArrowRight"}, {"click": 1}, {"key": "?"}, {"key": " "}, {"key": "?"},
                 {"key": "Enter"}, {"key": "PageDown"}, {"key": "ArrowLeft"}, {"key": "ArrowUp"},
                 {"key": "ArrowDown"}, {"key": "ArrowDown"}, {"key": "End"}, {"click": 1},
                 {"key": "ArrowRight"}, {"key": "ArrowRight"}]:
        if move is not None:
            steps.append(dict(move, now=at))
        steps += [{"frame": at + t} for t in (0, 130, 420, 990)]
        at += 1000
    return deck, web.deck_data(deck), steps


def one_slide():
    """(deck, its data, steps): a deck that has only one slide, with a GIF
    that plays once immediately and a GIF that starts on a click. Every key
    and button that would change slides restarts the slide."""
    from pixeldeck.doc.objects import Gif
    from pixeldeck.doc.objects.gif import Frames
    from pixeldeck.doc.deck import Slide
    cels = tuple(bytes((k * 40, 255 - k * 40, 9, 255)) * 64 for k in range(4))
    deck = Deck((Slide((Gif(10, 10, 8, 8, edited=Frames(8, 8, cels, (90,) * 4), mode="once", id=1),
                        Gif(30, 10, 8, 8, edited=Frames(8, 8, cels, (70,) * 4), start=1, id=2)),
                       transition="wipe left"),))
    at, steps = 1000, [{"start": 0, "now": 0}]
    for move in [None, {"key": "PageDown"}, {"key": "PageDown"}, {"click": 1}, {"click": 1}, {"key": "ArrowLeft"},
                 {"click": 3}, {"key": "Home"}, {"key": "End"}, {"key": " "}, {"key": "Backspace"}]:
        if move is not None:
            steps.append(dict(move, now=at))
        steps += [{"frame": at + t} for t in (0, 75, 160, 420)]
        at += 1000
    return deck, web.deck_data(deck), steps


def with_transitions(deck: Deck, name: str) -> Deck:
    return Deck(tuple(replace(s, transition=name) for s in deck.slides))


@pytest.fixture(scope="module")
def answers():
    """Everything the tests ask of the script, asked of one run of Node."""
    deck = sample_deck()[0]
    names = [name for name in TRANSITION_NAMES if name != "dissolve"]
    data = sample_deck_data()
    runs = [{"steps": steps} for steps in still_runs(deck)]
    runs.append({"steps": moving_run(frames_in_transition=False)})
    runs += [{"steps": moving_run(), "transition": name} for name in names]
    fits = [[1920, 1080, 1], [1366, 768, 1], [2560, 1440, 1.5], [200, 100, 1], [1280, 720, 1.5],
            [1440, 900, 2], [320, 180, 1], [319, 180, 1], [1000, 600, 1.25], [412, 915, 2.625]]
    gif_deck, gif_data, gif_steps = split_gif()
    runs.append({"steps": gif_steps, "deck": gif_data, "pics": decoded(gif_data)})
    click_deck, click_data, click_steps = click_gifs()
    runs.append({"steps": click_steps, "deck": click_data, "pics": decoded(click_data)})
    one_deck, one_data, one_steps = one_slide()
    runs.append({"steps": one_steps, "deck": one_data, "pics": decoded(one_data)})
    times = list(range(0, 520, 20))
    got = run_node({"script": player_script(), "deck": data, "pics": decoded(data), "runs": runs,
                    "fits": fits, "dissolve": times + times})
    n = len(deck.slides)
    return {"still": got["runs"][:n], "sample": got["runs"][n],
            "moving": dict(zip(names, got["runs"][n + 1:-3])),
            "split_gif": (gif_deck, gif_data, gif_steps, got["runs"][-3]),
            "click_gifs": (click_deck, click_steps, got["runs"][-2]),
            "one_slide": (one_deck, one_steps, got["runs"][-1]),
            "fits": fits, "fit": got["fits"],
            "dissolve": got["dissolve"][:len(times)], "dissolve_again": got["dissolve"][len(times):],
            "decks": {name: with_transitions(deck, name) for name in names}}


# -- stage 2: still slides, GIFs, the size --------------------------------------------------
def test_s2_the_page_draws_every_sample_slide_as_present_mode_does_at_every_time(answers):
    deck = sample_deck()[0]
    for n, (got, steps) in enumerate(zip(answers["still"], still_runs(deck))):
        assert got == program_run(deck, steps), f"slide {n + 1}"


def test_s2_moving_through_the_deck_by_every_key_and_button_is_present_mode(answers):
    deck = sample_deck()[0]
    assert answers["sample"] == program_run(deck, moving_run(frames_in_transition=False))


def test_s2_the_factor_and_the_canvas_follow_the_programs_whole_number_rule(answers):
    for (w, h, dpr), f in zip(answers["fits"], answers["fit"]):
        sw, sh = round(w * dpr), round(h * dpr)
        k, left, top = scaling.placement(sw, sh)
        assert (f["k"], f["left"], f["top"]) == (k, left, top), (w, h, dpr)
        assert (f["screenW"], f["screenH"]) == (sw, sh)
    by_window = {tuple(q): f["k"] for q, f in zip(answers["fits"], answers["fit"])}
    assert by_window[(1920, 1080, 1)] == 6 and by_window[(1366, 768, 1)] == 4
    assert by_window[(2560, 1440, 1.5)] == 12                 # 3840x2160 at 150%: 12x, not 8x stretched
    assert by_window[(200, 100, 1)] == 1                      # never shrunk: cut off, centered
    tiny = answers["fit"][answers["fits"].index([200, 100, 1])]
    assert (tiny["left"], tiny["top"]) == (-60, -40)


def test_s2_a_gif_split_into_several_pictures_plays_every_frame_from_the_right_one(answers):
    deck, data, steps, got = answers["split_gif"]
    assert len(data["slides"][0]["layers"][1]["pics"]) == 2
    assert got == program_run(deck, steps)


def test_gifs_that_start_on_a_click_wait_and_start_as_in_present_mode(answers):
    deck, steps, got = answers["click_gifs"]
    assert got == program_run(deck, steps)
    assert len(set(got)) > 20                                  # the GIFs move: the frames are not all one


def test_a_one_slide_deck_restarts_as_in_present_mode(answers):
    deck, steps, got = answers["one_slide"]
    assert got == program_run(deck, steps)
    assert got[4 * 2] != got[4 * 2 + 3] and got[4 * 3] == got[0]     # restarted: back on the first frames


# -- stage 3: the transitions -----------------------------------------------------------------
@pytest.mark.parametrize("name", [n for n in TRANSITION_NAMES if n != "dissolve"])
def test_s3_each_transition_is_present_modes_frame_for_frame(answers, name):
    assert answers["moving"][name] == program_run(answers["decks"][name], moving_run()), name


def test_s3_dissolve_dissolves_and_does_it_the_same_way_every_time(answers):
    total = 320 * 180
    got = answers["dissolve"]
    for d in got:
        assert d["neither"] == 0                              # every pixel is the old slide's or the new one's
        assert d["kept"]                                      # a pixel once switched to the new slide stays switched
        if d["t"] < transitions.DURATION_MS:
            assert abs(d["switched"] / total - d["t"] / transitions.DURATION_MS) < 0.03, d
    assert got[0]["switched"] == 0 and got[-1]["switched"] == total
    assert got == answers["dissolve_again"]
