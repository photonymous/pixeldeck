"""Start Pixel Deck: `python3 -m pixeldeck [deck.pdeck] [--windowed] [--marching-ants]`.

`--marching-ants` draws selections as marching ants (two white, two black)
instead of the noise of half-white, half-black and see-through pixels.
`--version` prints the version; `--update` and `--uninstall` update or
remove a copy put there by the installer (installer.py), and need no
window, so they work without tkinter too.
`--diagnose` opens a plain window that lists what this machine reports
(versions, the screen, each key as it is pressed), to send on when
something differs from one system to another.

A Python without tkinter (on Debian, Ubuntu, Mint, Fedora and Arch it is a
package of its own) is told which package to install, not shown a traceback.
Started without a terminal (on Windows, from the Start menu or by a
double-click), what goes wrong before the window exists is said in a
message box, since there is nowhere to print it."""

from __future__ import annotations

import argparse
import importlib.util
import os
import sys
import traceback

from . import __version__

NO_TKINTER = """Pixel Deck needs tkinter, which this Python does not have. Install it:
  Debian, Ubuntu, Mint:  sudo apt install python3-tk
  Fedora:                sudo dnf install python3-tkinter
  Arch:                  sudo pacman -S tk
  macOS with Homebrew:   brew install python-tk
  Windows:               run the Python installer again, choose Modify,
                         and check the box for tcl/tk and IDLE"""

CRASH_FILE = "pixeldeck-error.txt"


def complain(text: str) -> None:
    """Say what went wrong: on the terminal, or in a message box when the
    program was started without one."""
    if sys.stderr is not None:
        print(text, file=sys.stderr)
    else:
        from .platform import windows
        windows.message_box("Pixel Deck", text)


def arguments() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pixeldeck", description="Slide decks in pixel art.")
    parser.add_argument("deck", nargs="?", help="a .pdeck file to open")
    parser.add_argument("--windowed", action="store_true", help="start in a window instead of fullscreen")
    parser.add_argument("--marching-ants", action="store_true",
                        help="draw selections as marching ants instead of the twinkling outline")
    parser.add_argument("--diagnose", action="store_true",
                        help="list what your system reports, and each key as you press it")
    parser.add_argument("--version", action="version", version=f"Pixel Deck {__version__}")
    parser.add_argument("--update", action="store_true", help="install the latest version, if it is newer")
    parser.add_argument("--uninstall", action="store_true", help="remove Pixel Deck, after asking for confirmation")
    return parser


def main(argv=None) -> int:
    try:
        args, _unknown = arguments().parse_known_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as stop:                            # --help or --version, printed
        return stop.code or 0
    if args.update or args.uninstall:
        from . import installer
        return installer.main(["update" if args.update else "uninstall"])
    if importlib.util.find_spec("_tkinter") is None:       # looked for, not loaded
        complain(NO_TKINTER)
        return 1
    if sys.stderr is not None and sys.stderr.isatty():
        return start(args)
    try:                                                   # no terminal: a traceback would be seen by nobody
        return start(args)
    except Exception:
        where = os.path.join(os.path.expanduser("~"), CRASH_FILE)
        try:
            with open(where, "w", encoding="utf-8") as fp:
                fp.write(traceback.format_exc())
        except OSError:
            where = "(the file could not be written)"
        complain(f"Pixel Deck stopped because of an error.\n\nThe details are in\n{where}")
        return 1


def start(args) -> int:
    if args.diagnose:
        from .platform.tk_backend import diagnose
        return diagnose()
    from .app.app import App
    from .editor import marks
    if args.marching_ants:
        marks.ANTS_NOISE = False
    from .platform.tk_backend import TkPlatform
    platform = TkPlatform(fullscreen=not args.windowed)
    app = App(platform, platform.now())
    if args.deck:
        app.editor.files.open_path(os.path.abspath(args.deck).replace("\\", "/"))
    platform.run(app)
    return 0


if __name__ == "__main__":
    sys.exit(main())
