"""In-memory file trees for scenarios: the folders and files the screens show.

Every picture really is a PNG or GIF of the size the file list shows, and
every deck really holds the number of slides it shows, because the program
reads them.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Dict

from pixeldeck.doc import pdeck
from pixeldeck.doc.deck import Deck, Slide
from pixeldeck.doc.render import render_slide
from pixeldeck.pixels import png

from . import gifwrite
from .driver import DECKS, HOME, Driver, sample_bytes, sample_deck

SPRITES = HOME + "/art/sprites"
BACKGROUNDS = HOME + "/art/backgrounds"

# The decks of the open and save-as screens: name and slide count.
DECK_FILES = [("demo.pdeck", 12), ("holiday.pdeck", 3), ("pitch.pdeck", 8), ("pitch-1.pdeck", 7),
              ("review.pdeck", 26), ("retro.pdeck", 5), ("standup.pdeck", 4), ("talk.pdeck", 18)]

RECENT = [
    "pitch.pdeck", "roadmap-2027.pdeck", "standup-mon.pdeck", "all-hands.pdeck", "budget-q3.pdeck",
    "onboarding.pdeck", "retro-sprint9.pdeck", "demo-day.pdeck", "icons-test.pdeck", "wedding.pdeck",
    "lightning-talk.pdeck", "pricing.pdeck", "team-offsite.pdeck", "bug-bash.pdeck", "press-kit.pdeck",
    "hiring.pdeck", "postmortem.pdeck", "trivia-night.pdeck", "launch-plan.pdeck", "thanks.pdeck",
    "old-pitch.pdeck", "scratch.pdeck", "untitled-3.pdeck",
]
RECENT_PATHS = [f"{DECKS}/{n}" for n in RECENT]


@lru_cache(maxsize=None)
def png_of_size(w: int, h: int, rgb=(40, 60, 90)) -> bytes:
    return png.write_rgb(w, h, bytes(rgb) * (w * h), level=1)


@lru_cache(maxsize=None)
def gif_of_size(w: int, h: int, frames: int = 2) -> bytes:
    pix = [[(200, (80 + 40 * f) % 256, 60, 255)] * (w * h) for f in range(frames)]
    return gifwrite.write(w, h, pix)


@lru_cache(maxsize=None)
def slime_gif() -> bytes:
    deck, tags = sample_deck()
    return deck.slides[6].find(tags[6]["slime1"][0]).asset.data


@lru_cache(maxsize=None)
def sunset_png() -> bytes:
    """Slide 1 of the sample deck without its texts, as a 320x180 picture."""
    deck, _tags = sample_deck()
    s = deck.slides[0]
    scene = s.with_objects(o for o in s.objects if o.KIND != "TEXT")
    return png.write_rgb(320, 180, render_slide(scene).to_bytes(), level=1)


@lru_cache(maxsize=None)
def blank_deck(n: int) -> bytes:
    return pdeck.dumps(Deck(tuple(Slide() for _ in range(n))))


def sprites() -> Dict[str, bytes]:
    f = {
        "bat.gif": gif_of_size(16, 16), "coin.gif": gif_of_size(8, 8, 4), "heart.png": png_of_size(7, 7),
        "logo.png": png_of_size(48, 16), "slime.gif": slime_gif(), "sunset.png": sunset_png(),
        "torch.gif": gif_of_size(8, 16), "tree.png": png_of_size(24, 32), "ufo.gif": gif_of_size(24, 12),
        "walk_cycle.gif": gif_of_size(32, 32, 6), "wizard.png": png_of_size(16, 24),
    }
    return {f"{SPRITES}/{k}": v for k, v in f.items()}


def backgrounds() -> Dict[str, bytes]:
    f = {"cave.png": png_of_size(320, 180, (30, 20, 20)), "clouds.png": png_of_size(320, 180, (150, 190, 230)),
         "dusk.png": png_of_size(320, 180, (60, 40, 90)), "grid.png": png_of_size(16, 16),
         "stars.png": png_of_size(64, 64, (5, 5, 20)), "sunset.png": sunset_png(),
         "water.gif": gif_of_size(320, 180, 2)}
    return {f"{BACKGROUNDS}/{k}": v for k, v in f.items()}


def decks(damaged: str = "") -> Dict[str, bytes]:
    out = {}
    for name, n in DECK_FILES:
        if name == "pitch.pdeck":
            out[f"{DECKS}/{name}"] = sample_bytes()
        elif name == damaged:
            out[f"{DECKS}/{name}"] = b"PK\x03\x04 this is not really a deck"
        else:
            out[f"{DECKS}/{name}"] = blank_deck(n)
    return out


def deck_dirs():
    return [f"{DECKS}/archive", f"{DECKS}/talks"]


def export_tree() -> Dict[str, bytes]:
    out = {f"{DECKS}/export/pitch-0{n}.png": png_of_size(1920, 1080, (0, 0, 0)) for n in (1, 2, 3)}
    out[f"{DECKS}/export/intro.gif"] = gif_of_size(64, 64)
    return out


def export_dirs():
    return [f"{DECKS}/export/handout", f"{DECKS}/export/web"]


def art_dirs():
    return [f"{SPRITES}/tiles", f"{SPRITES}/ui", f"{BACKGROUNDS}/old"]


def everything(damaged: str = "", export: bool = False):
    """(files, dirs) for a scenario."""
    files = {}
    files.update(decks(damaged))
    files.update(sprites())
    files.update(backgrounds())
    dirs = deck_dirs() + art_dirs()
    if export:
        files.update(export_tree())
        dirs += export_dirs()
    return files, dirs


def driver(damaged: str = "", export: bool = False, **kw):
    """A driver whose platform holds the files and folders of `everything`."""
    files, dirs = everything(damaged, export)
    return Driver(files=files, dirs=dirs, **kw)


def with_a_file(data: bytes):
    """A driver on slide 5 of the sample deck, with `data` as photo.jpg in
    the sprites folder, where Import... starts."""
    files, dirs = everything()
    files[SPRITES + "/photo.jpg"] = data
    d = Driver(files=files, dirs=dirs).open_sample(4)
    d.app.editor.files.import_folder = SPRITES
    return d
