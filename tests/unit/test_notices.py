"""Four bundled fonts come from sources whose notices must travel with
every copy. The notices sit beside the fonts,
in `pixeldeck/data/fonts/NOTICES.txt`, so whatever holds the fonts holds
them: a checkout, a release, an installed copy."""

import os

FONTS = os.path.join(os.path.dirname(__file__), "..", "..", "pixeldeck", "data", "fonts")
NOTICED = {
    "typewriter11.json.gz": "Adobe Systems Incorporated",
    "typewriter14.json.gz": "Adobe Systems Incorporated",
    "sansb11.json.gz": "Adobe Systems Incorporated",
    "console16.json.gz": "Dmitry Bolkhovityanov",
}


def test_each_font_that_owes_a_notice_is_named_in_the_notices_file_with_its_sources_notice():
    there = [f for f in NOTICED if os.path.exists(os.path.join(FONTS, f))]
    assert there, "the fonts were renamed: this test names them by file"
    with open(os.path.join(FONTS, "NOTICES.txt"), encoding="utf-8") as fp:
        text = fp.read()
    for f in there:
        part = text[text.index(f):]
        assert NOTICED[f] in part.split("\n== ")[0], f
    assert "shall be included in" in text and "appear in all" in text


def test_the_notices_file_ships_with_the_fonts():
    with open(os.path.join(FONTS, "..", "..", "..", "pyproject.toml"), encoding="utf-8") as fp:
        assert '"data/fonts/*"' in fp.read()
