"""A deck as one web page that plays it: present mode in a browser.

File > Export > Deck as HTML... writes one file that holds everything: the
page (`data/web/player.html`, its style and its script), the deck's data,
and the pictures, as PNGs inside it. It loads nothing and sends nothing.

The program prepares the data so that the page does as little as possible.
Each slide is a stack of layers, bottom to top:

* a **still layer**: a run of objects that do not animate, drawn by the
  program into one picture. The first is the background and every object
  up to the first animated GIF, a solid 320x180 picture; the others are
  see-through where nothing is drawn and cover only the box they draw in.
* a **GIF layer**: an animated GIF's frames, each drawn as the slide places
  it (stretched, rotated, mirrored, Linear), one under another in one
  picture, with its frame times, speed and way of playing, and its click
  number (`start`) if it starts on a click. Each GIF is a layer of its own,
  so each keeps its own clock.

As in present mode, a GIF that starts on a click waits on its first frame
until an advance starts it (present/player.py), and plays from its first
frame from then on.

A slide with no animated GIF is one picture. The page lays the layers over
each other with the program's own rule (`Surface.put`), each GIF on the
frame its clock says (`frame_playing`, the rule of `Gif.frame_playing`).
`compose` is that rule in Python: the tests hold it equal to `render_slide`,
and the page's script equal to it.

A pixel drawn partly see-through over one that is partly see-through
itself is laid down in two steps by the program, so it rounds twice; a still
layer never holds such a pair (it starts a new layer instead), which is what
keeps the page's pixels exactly the program's.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
from typing import Dict, List, Optional, Sequence, Tuple

from ..pixels.geom import Box, mask_box
from ..doc.deck import Deck, Slide
from ..doc.objects import raster_of
from ..doc.objects.base import TEXT
from ..doc.objects.gif import frame_playing
from ..doc.render import background_raster
from ..doc.starts import highest, is_click
from ..pixels import png
from ..pixels.surface import H, W, Image, Raster, Surface
from . import player

PLAYER = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "web", "player.html")
DATA_MARK = "/*DECK*/null"          # where the page takes its data
TITLE_MARK = "<title>Pixel Deck</title>"
STRIP = 8192                         # the tallest picture: browsers refuse a canvas much taller


# The card `?` shows on the page: present mode's, but that a page goes full
# screen on `F` where present mode goes back to editing on `Esc`. And the
# line at its foot for its first three seconds. The app draws both
# (app.py), and they go into the page as pictures, so it holds no font.
CARD_KEYS = [k for k in player.CARD_KEYS if k[0] != "Esc"] + [("F", "fullscreen")]
HINT_KEYS = [("→", "next"), ("F", "fullscreen"), ("?", "keys")]


# ---------------------------------------------------------------------------
# A slide as layers
# ---------------------------------------------------------------------------
def leaves(slide: Slide) -> List:
    """The slide's objects as they are drawn, bottom first, with every group
    opened up into its members (a group draws exactly its members, in
    order), hidden ones left out."""
    out = []
    for obj in slide.objects:
        if slide.is_hidden(obj):
            continue
        out.extend(o for o in obj.walk() if o.members is None)
    return out


def _cover(r: Raster) -> Optional[Box]:
    """The box of the canvas the drawing touches, or None."""
    pts = [(x, y) for x, y in r.pixels() if 0 <= x < W and 0 <= y < H]
    if not pts:
        return None
    return mask_box(pts)


def _union(a: Optional[Box], b: Optional[Box]) -> Optional[Box]:
    if a is None or b is None:
        return a or b
    x0, y0 = min(a[0], b[0]), min(a[1], b[1])
    x1, y1 = max(a[0] + a[2], b[0] + b[2]), max(a[1] + a[3], b[1] + b[3])
    return x0, y0, x1 - x0, y1 - y0


def slide_layers(slide: Slide) -> List[dict]:
    """The slide as layers (see the module's note). A still layer is
    {"image": Image, "x", "y"}; a GIF layer adds "times", "mode", "speed",
    and its image holds its frames one under another, each "h" high."""
    layers: List[dict] = []
    base = Surface()
    background_raster(slide.background).apply(base)
    objs = leaves(slide)
    i = 0
    while i < len(objs) and not objs[i].animates():
        raster_of(objs[i], objs[i].frame_at(0)).apply(base)
        i += 1
    layers.append({"image": Image(W, H, _rgba(base.to_bytes())), "x": 0, "y": 0})
    run: Optional[Raster] = None
    clear: set = set()
    while i < len(objs):
        o = objs[i]
        if o.animates():
            if run is not None:
                _add_still(layers, run)
                run, clear = None, set()
            _add_gif(layers, o)
        else:
            r = raster_of(o, o.frame_at(0))
            if run is not None and r.blended() & clear:
                _add_still(layers, run)       # it would round twice: a layer of its own
                run, clear = None, set()
            if run is None:
                run = Raster()
            run.extend(r)
            clear = (clear - r.pixels()) | r.left_partly_clear()
        i += 1
    if run is not None:
        _add_still(layers, run)
    return layers


def _rgba(rgb: bytes) -> bytes:
    out = bytearray(b"\xff" * (len(rgb) // 3 * 4))
    out[0::4], out[1::4], out[2::4] = rgb[0::3], rgb[1::3], rgb[2::3]
    return bytes(out)


def _add_still(layers: List[dict], run: Raster) -> None:
    box = _cover(run)
    if box is not None:
        layers.append({"image": run.to_image(box), "x": box[0], "y": box[1]})


def _add_gif(layers: List[dict], gif) -> None:
    n = gif.frame_count()
    rasters = [raster_of(gif, k) for k in range(n)]
    box = None
    for r in rasters:
        box = _union(box, _cover(r))
    if box is None:
        return
    frames = b"".join(r.to_image(box).data for r in rasters)
    layer = {"image": Image(box[2], box[3] * n, frames), "x": box[0], "y": box[1],
             "h": box[3], "times": gif.times(), "mode": gif.mode, "speed": gif.speed}
    if is_click(gif):
        layer["start"] = gif.start
    layers.append(layer)


# ---------------------------------------------------------------------------
# Playing them: the page's rule, in Python
# ---------------------------------------------------------------------------
def compose(layers: Sequence[dict], elapsed_ms: int, starts: Optional[dict] = None) -> Surface:
    """The slide at this time, from its layers, laid as the page lays them.
    `starts`, as for `render_slide`: the slide's time at which each click
    number started. A layer that starts on a click and has not started
    shows its first frame. Without `starts`, every GIF plays at once."""
    s = Surface()
    for layer in layers:
        img = layer["image"]
        if "times" in layer:
            h = layer["h"]
            elapsed, k = elapsed_ms, 0
            if starts is not None and "start" in layer:
                elapsed = elapsed_ms - starts[layer["start"]] if layer["start"] in starts else None
            if elapsed is not None:
                k = frame_playing(layer["times"], layer["mode"], layer["speed"], elapsed)
            size = 4 * img.w * h
            img = Image(img.w, h, img.data[k * size:(k + 1) * size])
        s.blit(img, layer["x"], layer["y"])
    return s


# ---------------------------------------------------------------------------
# The deck as the page's data
# ---------------------------------------------------------------------------
def texts_of(slide: Slide) -> List[str]:
    """What the slide says, title first: for a screen reader and a search.
    A text said again (a shadow drawn under its text) is said once."""
    out = []
    title = slide.title_obj
    if title is not None and title.text.strip():
        out.append(title.text)
    for o in leaves(slide):
        if TEXT in o.props() and o is not title and o.text.strip() and o.text not in out:
            out.append(o.text)
    return out


def deck_data(deck: Deck, extras: Optional[Dict[str, Image]] = None) -> dict:
    """The deck as the page's data: every picture once, as a PNG in base64,
    and each slide's layers pointing at them by number. `extras` are
    pictures the page shows over the slide (the card of the keys, the
    opening hint), by name."""
    pics: List[str] = []
    seen: Dict[bytes, int] = {}

    def picture(img: Image) -> int:
        if img.data[3::4].count(255) == img.w * img.h:
            rgb = bytearray(3 * img.w * img.h)
            rgb[0::3], rgb[1::3], rgb[2::3] = img.data[0::4], img.data[1::4], img.data[2::4]
            data = png.write_rgb(img.w, img.h, bytes(rgb), level=9)
        else:
            data = png.write_rgba(img, level=9)
        if data not in seen:
            seen[data] = len(pics)
            pics.append(base64.b64encode(data).decode("ascii"))
        return seen[data]

    slides = []
    for slide in deck.slides:
        layers = []
        for layer in slide_layers(slide):
            img = layer["image"]
            if "times" in layer:
                h = layer["h"]
                per = max(1, STRIP // h)          # frames in one picture
                size = 4 * img.w * h * per
                strips = [Image(img.w, len(img.data[o:o + size]) // (4 * img.w), img.data[o:o + size])
                          for o in range(0, len(img.data), size)]
                gif = {"pics": [picture(p) for p in strips], "per": per, "x": layer["x"],
                       "y": layer["y"], "h": h, "times": list(layer["times"]),
                       "mode": layer["mode"], "speed": layer["speed"]}
                if "start" in layer:
                    gif["start"] = layer["start"]          # written only when it is set
                layers.append(gif)
            else:
                layers.append({"pic": picture(img), "x": layer["x"], "y": layer["y"]})
        one = {"layers": layers, "transition": slide.transition, "title": slide.title, "texts": texts_of(slide)}
        if highest(slide):
            one["clicks"] = highest(slide)       # how many advances start a GIF before the next slide
        slides.append(one)
    data = {"slides": slides, "pics": pics}
    if extras:
        data["extras"] = {}
        for name, img in extras.items():
            box = Raster().add_image(img, 0, 0)
            cover = _cover(box)
            if cover is not None:
                data["extras"][name] = {"pic": picture(box.to_image(cover)), "x": cover[0], "y": cover[1]}
    return data


def _hash(text: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def _escape_title(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def page(deck: Deck, title: str, extras: Optional[Dict[str, Image]] = None) -> str:
    """The finished page: the player with the deck's data in it."""
    with open(PLAYER, encoding="utf-8") as fp:
        html = fp.read()
    data = json.dumps(deck_data(deck, extras), separators=(",", ":"), ensure_ascii=True)
    # Nothing in the data may end the block it sits in, or start another.
    data = data.replace("<", "\\u003c")
    html = html.replace(TITLE_MARK, f"<title>{_escape_title(title)}</title>", 1)
    # The page's policy lets in its own style and script and nothing else:
    # each is named by its digest, so no other script can run in it.
    style = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
    script = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
    html = html.replace("'sha256-STYLE'", f"'{_hash(style)}'", 1).replace("'sha256-SCRIPT'", f"'{_hash(script)}'", 1)
    return html.replace(DATA_MARK, data, 1)
