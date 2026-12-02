"""What Pixel Deck asks of a Linux desktop beyond what tkinter gives: pictures
on the clipboard.

It goes through programs of the desktop, started as they are needed, so
nothing here is imported that the standard library does not have. A
desktop without them loses only that. `windows.py` answers
the same calls on Windows, and `tk_backend.py` picks one of the two.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from typing import List, Optional

NAME = "linux"
PNG = b"\x89PNG\r\n\x1a\n"


def prepare() -> str:
    """Before the window is made: nothing to ask for here."""
    return "nothing needed"


def set_relaunch(window: Optional[int], executable: str) -> bool:
    """Nothing to do here: the menu entry tells the desktop how to start
    Pixel Deck again (its StartupWMClass matches the window)."""
    return False


def clear_relaunch(window: Optional[int]) -> None:
    """Nothing to clear here."""


def clipboard_tool(put: bool) -> Optional[List[str]]:
    """The command that offers a PNG on the clipboard, or reads one from it:
    wl-copy and wl-paste on Wayland, xclip on X. None when neither is installed."""
    if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
        return (["wl-copy", "--type", "image/png"] if put else
                ["wl-paste", "--no-newline", "--type", "image/png"])
    if shutil.which("xclip"):
        return ["xclip", "-selection", "clipboard", "-t", "image/png", "-i" if put else "-o"]
    return None


def clipboard_route() -> str:
    """Which way pictures reach the clipboard, in words, for --diagnose."""
    tool = clipboard_tool(True)
    return tool[0] if tool else "none (install wl-clipboard or xclip)"


def put_image(png: bytes, window=None) -> bool:
    """Offer a PNG on the clipboard. False when there is no program to hand
    it to: the caller then clears the clipboard itself."""
    cmd = clipboard_tool(True)
    if cmd is None:
        return False
    try:
        # The tool stays behind to hand the picture over when it is asked for.
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        p.stdin.write(png)
        p.stdin.close()
    except OSError:
        return True
    # It exits once another program takes the clipboard over: waited for
    # beside the program, so that it does not linger as a finished process.
    threading.Thread(target=p.wait, daemon=True).start()
    return True


def get_image(window=None) -> Optional[bytes]:
    """The PNG on the clipboard, if there is one."""
    cmd = clipboard_tool(False)
    if cmd is None:
        return None
    try:
        if cmd[0] == "xclip":
            kinds = subprocess.run(["xclip", "-selection", "clipboard", "-t", "TARGETS", "-o"],
                                   capture_output=True, timeout=1).stdout.split()
            if b"image/png" not in kinds:
                return None
        r = subprocess.run(cmd, capture_output=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    data = r.stdout
    return data if r.returncode == 0 and data[:8] == PNG else None
