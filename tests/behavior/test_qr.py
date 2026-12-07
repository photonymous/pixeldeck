"""QR codes in the editor: the QR CODE box makes and edits them (specification,
section 9.3). The codes themselves are tested in tests/unit/test_qr.py."""

import pytest

from pixeldeck.doc import pdeck
from pixeldeck.doc.objects import QrCode

from devtools.driver import Driver

pytestmark = pytest.mark.commit

URL = "https://example.com/sale"


def qr_codes(d):
    return [o for o in d.session.slide.objects if isinstance(o, QrCode)]


def test_the_box_makes_a_qr_code_that_is_edited_undone_and_saved():
    d = Driver().open_sample(5)
    d.key("Alt+t", "o")
    assert qr_codes(d) == []                          # nothing until it has text
    d.type(URL).key("Enter").type("Spring sale?")
    assert [q.text for q in qr_codes(d)] == [URL + "\nSpring sale?"]      # live, `?` typed
    d.key("Ctrl+z", "Ctrl+Enter")
    (q,) = qr_codes(d)
    assert q.text == URL + "\nSpring " and q.level == "M" and d.session.selection == {q.id}
    assert q.w % q.source_size()[0] == 0              # whole slide pixels per module
    d.key("Enter", "Tab", "Right", "Right", "Enter")             # Enter on the level: OK
    assert qr_codes(d)[0].level == "H" and d.app.stack.top is d.app.editor
    d.key("Enter", "Ctrl+a").type("changed").key("Esc")
    assert qr_codes(d)[0].text == URL + "\nSpring "    # Esc returns it to what it was
    assert pdeck.loads(pdeck.dumps(d.session.deck)) == d.session.deck
    d.key("Enter", "Ctrl+a", "Del", "Ctrl+Enter")
    assert qr_codes(d) == []                          # emptied: deleted


def test_text_that_does_not_fit_is_refused_and_so_is_a_level_that_cannot_hold_it():
    d = Driver().open_sample(5)
    d.app.platform.put_clipboard_text("x" * 2000)
    d.key("Alt+t", "o", "Ctrl+v", "Tab", "Left")       # M holds 2331 bytes, L 2953
    assert d.app.stack.top.chosen() == ("x" * 2000, "L")
    d.key("Right", "Right")                            # Q holds 1663: refused
    assert d.app.stack.top.chosen() == ("x" * 2000, "M")
    d.app.platform.put_clipboard_text("x" * 2400)
    d.key("Tab", "Ctrl+v")                             # 4400 bytes: refused, and the box says so
    assert d.app.stack.top.title == "CANNOT PASTE"
    d.key("Enter")
    d.app.platform.put_clipboard_text("x" * 2330)
    d.key("Ctrl+a", "Ctrl+v").type("yyy")              # the paste replaces the selected characters
    assert d.app.stack.top.chosen() == ("x" * 2330 + "y", "M")
