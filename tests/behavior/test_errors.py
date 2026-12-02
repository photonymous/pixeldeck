"""Errors nobody expected are reported, never silent (SPECIFICATION.md,
11.5): half a character never stops a deck being saved, Save says what
went wrong whatever it was, an error in drawing closes what failed and
says so, and the screen never stops changing."""

import io
import zipfile
from dataclasses import replace

from devtools.driver import DECKS, Driver
from pixeldeck.app import app as app_module
from pixeldeck.doc import pdeck
from pixeldeck.doc.objects import Text
from pixeldeck.edit import clipboard
from pixeldeck.editor.dialogs.message import MessageBox
from pixeldeck.pixels.font import mended
from pixeldeck.platform.base import ERROR_LOG, DiskFiles
from pixeldeck.platform.tk_backend import key_from
from pixeldeck.ui.layers import Layer

HALF, PAIR = "\ud83d", "😀"


def deck_with(text: str):
    d = Driver().open_sample(0)
    deck = d.app.session.deck
    slide = deck.slides[0]
    slide = replace(slide, objects=slide.objects + (Text(10, 10, text, id=9999),))
    return d, deck.with_slide(0, slide)


def rewritten(data: bytes, change) -> bytes:
    """The deck with its deck.json changed by `change` (bytes to bytes)."""
    src, out = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for info in src.infolist():
            body = src.read(info)
            z.writestr(info, change(body) if info.filename == "deck.json" else body)
    return out.getvalue()


def test_mended_joins_a_pair_and_drops_a_half():
    assert mended("a" + PAIR + "b" + HALF + "c") == "a\U0001F600bc"
    assert mended("plain") == "plain"


def test_a_deck_holding_any_string_can_be_saved_and_read_back():
    for text in (HALF, PAIR, "x" + HALF + HALF[::-1] + "\udc00y", "\x00\x7f￿"):
        _d, deck = deck_with(text)
        back = pdeck.loads(pdeck.dumps(deck))
        kept = [o for o in back.slides[0].objects if o.id == 9999][0]
        assert kept.text == mended(text)


def test_half_a_character_in_a_file_is_mended_on_reading():
    _d, deck = deck_with("@")
    back = pdeck.loads(rewritten(pdeck.dumps(deck), lambda j: j.replace(b'"text": "@"', b'"text": "\\ud83d!"')))
    assert [o.text for o in back.slides[0].objects if o.id == 9999] == ["!"]


def test_half_a_character_is_never_typed_and_a_pasted_one_is_mended():
    assert key_from("??", HALF, 0) is None
    assert clipboard.clean_text("a" + HALF + PAIR) == "a\U0001F600"


def test_save_that_fails_for_any_reason_says_cannot_save_and_logs_it(monkeypatch):
    d = Driver().open_sample(0, modified=True)

    def broken(*_a, **_k):
        raise ValueError("not the disk")
    monkeypatch.setattr(pdeck, "dumps", broken)
    d.key("Ctrl+s")
    top = d.app.stack.top
    assert isinstance(top, MessageBox) and top.title == "CANNOT SAVE"
    assert d.app.session.saved is None and any("not the disk" in e for e in d.platform.errors)


class Breaks(Layer):
    def draw(self, c, ctx=None):
        raise RuntimeError("drawing went wrong")


def test_an_error_in_drawing_closes_what_failed_and_says_so():
    d = Driver().open_sample(0)
    bad = d.app.stack.push(Breaks())
    out = d.app.step(0)
    assert bad.closed and out is not None and d.app.broken is None
    top = d.app.stack.top
    assert isinstance(top, MessageBox) and top.title == app_module.WRONG
    assert "pixeldeck-error.log" in top.text
    assert any("drawing went wrong" in e for e in d.platform.errors)
    d.app.step(16)                                     # and it goes on drawing
    assert d.app.broken is None


def test_one_box_at_a_time_however_many_errors():
    d = Driver().open_sample(0)
    for _ in range(3):
        d.app.report("Traceback: one more")
    assert sum(isinstance(l, MessageBox) and l.title == app_module.WRONG for l in d.app.stack) == 1
    assert len(d.platform.errors) == 3


def test_when_the_editor_itself_cannot_draw_the_deck_is_kept_and_esc_quits(monkeypatch):
    d = Driver(dirs=["/home/user/.config/pixeldeck"]).open_sample(0)

    def broken(*_a, **_k):
        raise RuntimeError("the editor cannot draw")
    monkeypatch.setattr(d.app.editor, "draw", broken)
    d.app.step(0)
    assert d.app.broken and "recovered.pdeck" in d.app.broken
    kept = d.platform.files["/home/user/.config/pixeldeck/recovered.pdeck"]
    assert len(pdeck.loads(kept).slides) == len(d.app.session.deck.slides)
    d.app.step(16)                                     # the error screen, again, and no exception
    d.key("a")
    assert not d.platform.quit_requested
    d.key("Esc")
    assert d.platform.quit_requested


def test_the_error_log_is_kept_in_the_config_folder(tmp_path):
    files = DiskFiles(str(tmp_path / "cfg"))
    where = files.log_error("Traceback: first")
    files.log_error("Traceback: second")
    text = (tmp_path / "cfg" / ERROR_LOG).read_text(encoding="utf-8")
    assert where.endswith(ERROR_LOG) and "first" in text and "second" in text and "Pixel Deck" in text


def test_a_deck_saved_with_a_path_still_opens_after_a_failed_save(monkeypatch):
    d = Driver().open_sample(0, modified=True)
    monkeypatch.setattr(pdeck, "dumps", lambda *_a, **_k: (_ for _ in ()).throw(MemoryError()))
    d.key("Ctrl+s")
    assert d.app.session.path == DECKS + "/pitch.pdeck" and d.app.session.saved is None
