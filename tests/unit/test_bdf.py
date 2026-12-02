"""Fonts kept as BDF sources (fonts/*.bdf) and the files made from them.

A BDF here is the font's source; `devtools/bdf.py` writes Pixel Deck's font
file from it. These fail while the two differ, and when the BDF breaks the
format's rules, so it stays a standard font any BDF tool can open."""

import ast
import gzip
import json
import os
import re

import pytest

from devtools import bdf
from pixeldeck.pixels import font as fonts
from pixeldeck.ui import theme as T

from ..source import nodes, sources

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCES = {"calculator": ("fonts/calculator.bdf", "calculator display"),
           "nano": ("fonts/nano.bdf", "3x5"),
           "sans8": ("fonts/sans8.bdf", "sans"),
           "condensed": ("fonts/condensed.bdf", "condensed"),
           "italic": ("fonts/italic.bdf", "italic"),
           "serif": ("fonts/serif.bdf", "serif"),
           "display": ("fonts/display.bdf", "display")}

pytestmark = pytest.mark.commit


def source(key):
    path, note = SOURCES[key]
    with open(os.path.join(ROOT, path), encoding="ascii") as fp:
        return fp.read(), note


@pytest.mark.parametrize("key", sorted(SOURCES))
def test_the_font_file_is_what_its_bdf_makes(key):
    text, note = source(key)
    want = bdf.to_font(text, key, note)
    with gzip.open(os.path.join(bdf.FONTS, key + ".json.gz"), "rt", encoding="utf-8") as fp:
        got = json.load(fp)
    assert got == want, f"run: python3 devtools/bdf.py {SOURCES[key][0]} {key} \"{note}\""
    with open(os.path.join(bdf.FONTS, "index.json"), encoding="utf-8") as fp:
        assert bdf.index_entry(want) in json.load(fp)


@pytest.mark.parametrize("key", sorted(SOURCES))
def test_the_bdf_keeps_the_rules_of_the_format(key):
    text, _note = source(key)
    props, glyphs = bdf.parse(text)
    assert text.startswith("STARTFONT 2.1\n") and text.rstrip().endswith("ENDFONT")
    assert int(re.search(r"^CHARS (\d+)$", text, re.M).group(1)) == len(glyphs) == text.count("STARTCHAR ")
    assert props["CHARSET_REGISTRY"] == "ISO10646" and props["CHARSET_ENCODING"] == "1"   # Unicode
    w, h, x0, y0 = (int(n) for n in re.search(r"^FONTBOUNDINGBOX (.*)$", text, re.M).group(1).split())
    ascent, descent = int(props["FONT_ASCENT"]), int(props["FONT_DESCENT"])
    assert h == ascent + descent and y0 == -descent
    assert int(props["DEFAULT_CHAR"]) in glyphs                      # what a missing character shows
    if props["SPACING"] == "C":                                       # a character cell: every glyph in it
        assert all(adv == w and all(0 <= x < w and 0 <= y < h for x, y in px)
                   for adv, px in glyphs.values())
    assert props["FONT"].split("-")[2] == props["FAMILY_NAME"] if "FONT" in props else True


def interface_text(only=None):
    """Every character in the program's own strings and help text; `only`:
    the strings of these files and folders alone (paths in `pixeldeck/`),
    and the help text."""
    chars = set()
    for rel, _tree in sources():                    # parsed once per run, shared with test_structure
        if only is None or any(rel.startswith(o) for o in only):
            chars |= {ch for node in nodes(rel) if isinstance(node, ast.Constant)
                      and isinstance(node.value, str) for ch in node.value if ord(ch) >= 32}
    with open(os.path.join(ROOT, "pixeldeck", "data", "help", "help.txt"), encoding="utf-8") as fp:
        chars |= {ch for ch in fp.read() if ord(ch) >= 32}
    return chars


BOX_CODE = ("editor/pickers/", "editor/dialogs/", "editor/help.py", "editor/search.py", "editor/actions/",
            "ui/parts.py", "ui/boxtext.py", "present/")


def test_nano_draws_every_character_the_boxes_use():
    """The boxes (choosers, dialogs, questions, help) are written in Nano
    3x5 (ui/boxtext.py): their strings, the action names they show (the
    slide list's letters, help's titles) and the help text."""
    from pixeldeck.ui import boxtext
    nano = boxtext.font()
    missing = sorted(ch for ch in interface_text(BOX_CODE) if ch not in nano.glyphs)
    assert not missing, missing


def test_the_interface_font_draws_every_character_the_interface_uses():
    """Some strings are drawn in another font on purpose (the title menu's ►
    in Console 7x7, a code comment's ◄); those are listed here."""
    elsewhere = {"►", "◄"}
    ui = T.uifont()
    missing = sorted(ch for ch in interface_text() - elsewhere if ch not in ui.glyphs)
    assert not missing, missing
    assert ui.key == "calculator" and fonts.ui_font() is ui
