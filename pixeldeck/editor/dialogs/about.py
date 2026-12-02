"""File > About Pixel Deck...: the version, the license, the web address,
and Check for updates (SPECIFICATION.md, 11.5).

The program never goes online by itself: Check for updates is the one
request it makes, and only when it is chosen. It runs beside the program
(editor/working.py's Job), the box saying "Checking...", and ends as one
of:

- up to date;
- a newer version, with Update now and Later. Update now fetches the
  release, checks its checksum and installs it with the release's own
  installer (installer.py), beside the program: the new version is used
  once Pixel Deck is started again, and the box offers Quit now (Later
  leaves it running, on files that are no longer its own);
- a newer version, for a copy not put there by the installer (a git
  checkout, a pip install): it says how such a copy is updated instead;
- the address could not be reached.

The box is a question box (dialogs/message.py) whose text and choices
change with what it is doing.
"""

from __future__ import annotations

import os
from typing import Callable, Optional

from ... import __version__, installer
from ...ui.boxtext import BODY, CHAR_W, FIELD_H, HELP, PAD, ROW_H, foot_h, hints_w
from ...ui.widgets import wrap
from ..working import Job
from .message import MessageBox

TITLE = "ABOUT PIXEL DECK"
ABOUT = "Pixel Deck {}\nSlide decks in pixel art.\nMIT license\ngithub.com/photonymous/pixeldeck"
PACKAGE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
POLL_MS = 100
KEYS = [("←→", "choose"), ("Enter", "ok"), ("Esc", "close"), HELP]
TIMEOUT = 10                       # seconds the check waits for an answer


class AboutBox(MessageBox):
    def __init__(self, ed, latest: Optional[Callable[[], str]] = None,
                 make_installer: Optional[Callable[[], installer.Installer]] = None,
                 version: Optional[str] = None):
        """`latest` asks for the newest version, `make_installer` makes the
        installer that updates (both stand-ins in the tests). `version` is
        the version shown and compared, this copy's own unless given: the
        approved screens show a fixed one, so a release changes no screen."""
        self.version = version or __version__
        self.about = ABOUT.format(self.version)
        super().__init__(ed, TITLE, self.about, [], lambda n: None, KEYS, help_name="dialog.about")
        self.latest_version = latest or (lambda: installer.latest_version(timeout=TIMEOUT))
        self.make_installer = make_installer or (lambda: installer.Installer(say=lambda line: None))
        self.job: Optional[Job] = None
        self.latest = ""
        self.show("start")

    # Each state: its text, and its choices with what each does.
    def show(self, state: str, detail: str = "") -> None:
        self.state = state
        v, new, about = self.version, self.latest, self.about
        text, choices = {
            "start": (about, [("Check for &updates", self.check), ("&Close", None)]),
            "checking": (f"{about}\nChecking for updates...", [("&Close", None)]),
            "current": (f"{about}\nPixel Deck {v} is up to date.", [("&Close", None)]),
            "newer": (f"{about}\nVersion {new} is available.", [("&Update now", self.update), ("&Later", None)]),
            "manual": (f"{about}\nVersion {new} is available. This copy was not set up by the installer, so "
                       "update it the same way it was installed; for a git checkout, run git pull.",
                       [("&Close", None)]),
            "offline": (f"{about}\nThe update server could not be reached. Check the internet connection.",
                        [("Check &again", self.check), ("&Close", None)]),
            "updating": (f"{about}\nInstalling version {new}...", [("&Close", None)]),
            "updated": (f"{about}\nVersion {new} is installed. To use the new version, quit Pixel Deck "
                        "and start it again.", [("&Quit now", self.quit_now), ("&Later", None)]),
            "failed": (f"{about}\n{detail}", [("&Close", None)]),
        }[state]
        self.text = text
        self.choices = [label for label, _do in choices]
        self.actions = [do for _label, do in choices]
        self.selected = 0

    def width(self) -> int:
        return max(150, hints_w(KEYS) + 8)

    def lines(self) -> list:
        """Its text, a paragraph to a line: the version, what it is, the
        license, the address, then what the check found, wrapped."""
        return [line for para in self.text.split("\n") for line in wrap(para, (self.width() - 2 * PAD) // CHAR_W)]

    def size(self):
        return self.width(), BODY + len(self.lines()) * ROW_H + 1 + FIELD_H + 1 + foot_h([self.keys])

    def choose(self, n: Optional[int]) -> None:
        do = self.actions[n] if n is not None and n < len(self.actions) else None
        if do is None:
            self.close()
        else:
            do()

    # The check and the update, beside the program.
    def start(self, state: str, work: Callable) -> None:
        self.show(state)
        self.job = Job(lambda report: work(), self.ed.app.platform.background_work)
        self.tick(self.ed.app.now)

    def check(self) -> None:
        self.start("checking", self.latest_version)

    def update(self) -> None:
        self.start("updating", lambda: self.make_installer().update(force=True))

    def quit_now(self) -> None:
        """Quit, asking first about unsaved changes: the program's files
        were just replaced, and this one should not go on reading them."""
        self.close()
        self.ed.files.quit()

    def tick(self, now: int) -> None:
        job = self.job
        if job is None or not job.finished:
            return
        self.job = None
        if self.state == "checking":
            if job.error is not None:
                self.show("offline")
                return
            self.latest = job.result
            if installer.version_key(self.latest) <= installer.version_key(self.version):
                self.show("current")
            elif self.make_installer().installed_here(PACKAGE):
                self.show("newer")
            else:
                self.show("manual")
        elif self.state == "updating":
            if job.error is not None:
                self.show("failed", str(job.error) if isinstance(job.error, installer.Failed) else
                          "The update could not be installed; this version is still in place.")
            else:
                self.show("updated")

    def next_wake(self, now: int) -> Optional[int]:
        return POLL_MS if self.job is not None else None
