"""Decks saved by earlier versions, kept so that every later version is
tested against them (SPECIFICATION.md, section 5).

`released/` holds a deck saved by each release, named for the release
(`0.1.0.pdeck`), and decks kept from before the first release. Beside each
deck is a JSON file with the `deck.json` that the current program writes
after it opens the deck. A renamed or dropped key changes that JSON, so the
test fails, even where the program would read its own decks correctly.

A change to the stored JSON that is meant: look at the difference, then run
`python3 tests/formats/test_released.py --accept`.

A release that changes the format adds a deck that the release saves:
`python3 tests/formats/test_released.py --save X.Y.Z`, then `--accept`.
A kept deck is never saved again.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys

import pytest

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from pixeldeck.doc import pdeck
from pixeldeck.doc.objects import KINDS
from tests.formats.test_pdeck import FOLDER, generated

RELEASED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "released")
DECKS = sorted(n[:-len(pdeck.EXTENSION)] for n in os.listdir(RELEASED) if n.endswith(pdeck.EXTENSION))


def opened(name: str):
    """The kept deck `name`, opened from FOLDER, the folder that the deck
    was saved in."""
    with open(os.path.join(RELEASED, name + pdeck.EXTENSION), "rb") as fp:
        return pdeck.loads(fp.read(), FOLDER)


def as_json(deck) -> dict:
    """What the current program writes to `deck.json` for `deck`, as JSON
    reads it back (lists, not tuples), with each asset named by its pixels.

    The program names an asset by a hash of its bytes, and it encodes a
    bitmap's PNG with zlib. Another build of zlib compresses the same
    pixels to other bytes, and so gives the asset another name."""
    names = {a.filename: by_pixels(a) for a in deck.assets().values()}

    def renamed(v):
        if isinstance(v, dict):
            return {k: renamed(x) for k, x in v.items()}
        if isinstance(v, list):
            return [renamed(x) for x in v]
        return names.get(v, v) if isinstance(v, str) else v

    return renamed(json.loads(json.dumps(pdeck.to_json(deck, FOLDER), ensure_ascii=False)))


def by_pixels(asset) -> str:
    """A name for `asset` from its frames, their delays and its kind, the
    same for every build of zlib."""
    frames, delays = asset.decode()
    h = hashlib.sha1(repr([(f.w, f.h) for f in frames] + list(delays)).encode())
    for f in frames:
        h.update(bytes(f.data))
    return f"{h.hexdigest()[:16]}.{asset.kind}"


def stored(name: str) -> dict:
    with open(os.path.join(RELEASED, name + ".json"), encoding="utf-8") as fp:
        return json.load(fp)


@pytest.mark.commit
@pytest.mark.parametrize("name", DECKS)
def test_a_kept_deck_opens_to_the_stored_json(name):
    """Compared as text, so that a failure shows the lines that differ."""
    text = lambda raw: json.dumps(raw, indent=1, ensure_ascii=False, sort_keys=True)
    assert text(as_json(opened(name))) == text(stored(name)), \
        "the file format changed: look at the difference, then accept it (see the top of this file)"


@pytest.mark.commit
@pytest.mark.parametrize("name", DECKS)
def test_a_kept_deck_saves_and_opens_to_the_same_deck(name):
    deck = opened(name)
    assert deck.slides and pdeck.loads(pdeck.dumps(deck, FOLDER), FOLDER) == deck


def keys(raw: dict) -> set:
    """Every key in this `deck.json`, as (where, key): where is "deck",
    "slide", a background kind, an object kind, or an object kind and one
    of its keys that holds keys of its own ("text.style")."""
    out = {("deck", k) for k in raw}
    for s in raw["slides"]:
        out |= {("slide", k) for k in s}
        out |= {("background " + s["background"]["type"], k) for k in s["background"]}
        out |= _object_keys(s["objects"])
    return out


def _object_keys(objects: list) -> set:
    out = set()
    for o in objects:
        for k, v in o.items():
            out.add((o["type"], k))
            if isinstance(v, dict):
                out |= {(o["type"] + "." + k, kk) for kk in v}
            elif isinstance(v, list) and v and all(isinstance(m, dict) and "type" in m for m in v):
                out |= _object_keys(v)        # a group's members
    return out


def known_keys() -> set:
    """Every key that the current program writes: the keys of a generated
    deck, which sets every value it can, and every field of every object
    kind that the file holds."""
    out = keys(as_json(generated(0)))
    for cls in KINDS.values():
        out |= {(cls.TYPE, "png" if n == pdeck.PIXELS else n)
                for n in pdeck.field_types(cls) if n not in pdeck.NOT_WRITTEN}
    return out


@pytest.mark.commit
def test_every_key_is_in_a_kept_deck():
    """A new key, object kind or background kind needs a kept deck that
    holds it: the deck that the release that adds it saves."""
    kept = set().union(*(keys(stored(n)) for n in DECKS))
    assert not known_keys() - kept, sorted(known_keys() - kept)


def _accept():
    for name in DECKS:
        with open(os.path.join(RELEASED, name + ".json"), "w", encoding="utf-8") as fp:
            json.dump(as_json(opened(name)), fp, indent=1, ensure_ascii=False)
            fp.write("\n")
        print("accepted", name + ".json")


def _save(version: str):
    path = os.path.join(RELEASED, version + pdeck.EXTENSION)
    if os.path.exists(path):
        sys.exit(f"{path} exists: a kept deck is never saved again")
    with open(path, "wb") as fp:
        fp.write(pdeck.dumps(generated(0), FOLDER))
    print("saved", path)


if __name__ == "__main__":
    if sys.argv[1:] == ["--accept"]:
        _accept()
    elif len(sys.argv) == 3 and sys.argv[1] == "--save":
        _save(sys.argv[2])
    else:
        sys.exit(__doc__)
