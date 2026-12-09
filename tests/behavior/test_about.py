"""Help > About Pixel Deck... (pixeldeck/editor/dialogs/about.py): the
version, and the one request the program makes of the network, made only
when Check for updates is chosen."""

from devtools.driver import Driver
from pixeldeck import __version__, installer
from pixeldeck.editor.dialogs.about import AboutBox


class FakeInstaller:
    def __init__(self, here=True, fails=None):
        self.here, self.fails, self.updated = here, fails, False

    def installed_here(self, _package):
        return self.here

    def update(self, force=False):
        if self.fails:
            raise self.fails
        self.updated = True
        return True


def box(latest, inst=None):
    asked = []

    def ask():
        asked.append(1)
        if isinstance(latest, Exception):
            raise latest
        return latest
    d = Driver().open_sample(0)
    inst = inst or FakeInstaller()
    b = AboutBox(d.app.editor, latest=ask, make_installer=lambda: inst)
    d.app.stack.push(b)
    d.app.frame()
    return d, b, asked, inst


def test_file_about_opens_the_box_with_the_version():
    d = Driver().open_sample(0).key("Alt+h", "b")
    top = d.app.stack.top
    assert isinstance(top, AboutBox) and f"Pixel Deck {__version__}" in top.lines()


def test_nothing_is_asked_of_the_network_until_check_for_updates_is_chosen():
    d, b, asked, _ = box("9.9.9")
    assert not asked
    d.key("Esc")
    assert not asked and b.closed


def test_a_newer_version_offers_update_now_which_installs_it():
    d, b, asked, inst = box("9.9.9")
    d.key("u")
    assert asked and b.state == "newer" and b.choices == ["&Update now", "&Later"]
    d.key("Enter")
    assert inst.updated and b.state == "updated" and not b.closed
    assert "start it again" in " ".join(b.lines()) and b.choices == ["&Quit now", "&Later"]


def test_quit_now_after_an_update_quits_asking_first_about_unsaved_changes():
    d, b, _asked, _inst = box("9.9.9")
    d.app.session.saved = None                          # changes not saved
    d.key("u", "Enter", "q")
    assert b.closed and not d.platform.quit_requested   # asked first
    d2, b2, _a2, _i2 = box("9.9.9")
    d2.key("u", "Enter", "q")
    assert d2.platform.quit_requested


def test_later_closes_the_box_and_installs_nothing():
    d, b, _asked, inst = box("9.9.9")
    d.key("u", "l")
    assert b.closed and not inst.updated


def test_the_same_version_is_up_to_date():
    d, b, _, _ = box(__version__)
    d.key("u")
    assert b.state == "current"


def test_a_copy_not_from_the_installer_is_told_how_to_update():
    d, b, _, inst = box("9.9.9", FakeInstaller(here=False))
    d.key("u")
    assert b.state == "manual" and "&Update now" not in b.choices


def test_no_network_says_so_and_offers_to_check_again():
    d, b, asked, _ = box(installer.Failed("Could not fetch"))
    d.key("u")
    assert b.state == "offline"
    d.key("a")
    assert len(asked) == 2


def test_a_failed_update_says_what_went_wrong():
    d, b, _, _ = box("9.9.9", FakeInstaller(fails=installer.Failed("The download is damaged.")))
    d.key("u", "u")
    assert b.state == "failed" and any("damaged" in line for line in b.lines())
