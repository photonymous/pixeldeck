"""Snapshots of states that have no approved screen (PLAN.md, 4.8). They guard against
accidents; they are not specification. Replaced only by
`./check commit --update-snapshots`, after looking at the pictures
(written next to them as PNGs at 3x)."""

import os
import zlib

import pytest

from pixeldeck.pixels import png

from devtools.driver import Driver

HERE = os.path.dirname(os.path.abspath(__file__))
pytestmark = pytest.mark.commit


def line_half_drawn():
    d = Driver().open_sample(4)
    return d.key("l").drag((40, 120), (90, 170), release=False)


def polygon_closed():
    d = Driver().open_sample(0)
    d.key("g")
    for p in ((20, 20), (80, 30), (60, 70), (25, 60)):
        d.click(*p)
    return d.key("Enter").move(150, 150)


def text_typed_and_finished():
    d = Driver().open_sample(5)
    return d.key("t").click(30, 165).type("Hello, deck!").key("Esc").move(200, 170)


def wipe_and_push_halfway():
    d = Driver().open_sample(2).key("Shift+F5").at(1000).key("Right")
    return d.at(1250)


def push_halfway():
    d = Driver().open_sample(5).key("Shift+F5").at(1000).key("Right")
    return d.at(1250)


def gradient_applied():
    d = Driver().open_sample(3)
    d.move(40, 40).key("Alt+s", "b", "g", "a", "Right", "Right", "+", "Enter")
    return d


def added_slide_in_the_list():
    return Driver().open_sample(2).key("Ctrl+m", "Tab")


def help_for_the_status_readout():
    d = Driver().open_sample(4).key("?").hold("Alt")    # with the menu bar showing (Alt+? opens the Help menu)
    d.app.frame()
    x, y, w, h = next(box for box, name in d.app.editor.regions() if name == "region.status")
    return d.click(x + w // 2, y + h // 2)              # wherever the help pointer's hint line leaves it


SNAPSHOTS = {f.__name__: f for f in (line_half_drawn, polygon_closed, text_typed_and_finished,
                                     wipe_and_push_halfway, push_halfway, gradient_applied,
                                     added_slide_in_the_list, help_for_the_status_readout)}


@pytest.mark.parametrize("name", list(SNAPSHOTS))
def test_snapshot(name, request):
    frame = SNAPSHOTS[name]().frame()
    path = os.path.join(HERE, name + ".rgb.z")
    if request.config.getoption("--update-snapshots"):
        with open(path, "wb") as fp:
            fp.write(zlib.compress(frame, 9))
        with open(os.path.join(HERE, name + ".png"), "wb") as fp:
            fp.write(png.write_rgb(960, 540, png.scale_rgb(320, 180, frame, 3)))
        return
    assert os.path.exists(path), f"{name} has no snapshot: look, then --update-snapshots"
    assert zlib.decompress(open(path, "rb").read()) == frame, f"{name} changed: look, then --update-snapshots"
