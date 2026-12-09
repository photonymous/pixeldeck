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
from urllib.parse import unquote, urlparse

NAME = "linux"
PNG = b"\x89PNG\r\n\x1a\n"
GIFS = (b"GIF87a", b"GIF89a")
# A picture on the clipboard, in the order asked for: a program that offers
# both kinds offers the GIF as the original, which may be animated.
PICTURE_KINDS = (("image/gif", GIFS), ("image/png", (PNG,)))
# How a file manager offers copied files: GNOME's Files, then the standard kind.
COPIED_FILES = ("x-special/gnome-copied-files", "text/uri-list")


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


def clipboard_kinds() -> List[str]:
    """The kinds of data (MIME types) that the clipboard offers, as wl-paste
    or xclip lists them. Empty when neither is installed."""
    if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-paste"):
        cmd = ["wl-paste", "--list-types"]
    elif shutil.which("xclip"):
        cmd = ["xclip", "-selection", "clipboard", "-t", "TARGETS", "-o"]
    else:
        return []
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=1)
    except (OSError, subprocess.SubprocessError):
        return []
    return r.stdout.decode("utf-8", "replace").split() if r.returncode == 0 else []


def clipboard_data(kind: str) -> Optional[bytes]:
    """What the clipboard holds as the kind `kind`, if it offers that kind."""
    if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-paste"):
        cmd = ["wl-paste", "--no-newline", "--type", kind]
    elif shutil.which("xclip"):
        cmd = ["xclip", "-selection", "clipboard", "-t", kind, "-o"]
    else:
        return None
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def get_image(window=None) -> Optional[bytes]:
    """The GIF or PNG on the clipboard, if there is one."""
    kinds = clipboard_kinds()
    for kind, signatures in PICTURE_KINDS:
        if kind in kinds:
            data = clipboard_data(kind)
            if data is not None and data.startswith(signatures):
                return data
    return None


def copied_file(kind: str, data: bytes) -> Optional[str]:
    """The path of the one local file in a list of copied files (`kind`,
    one of COPIED_FILES). None when the list holds several files, or a file
    that is not local. GNOME's list starts with the line `copy` or `cut`.
    Any other line is a URI, and the standard list may hold comments."""
    lines = [line.strip() for line in data.decode("utf-8", "replace").splitlines()]
    lines = [line for line in lines if line and not line.startswith("#")]
    if kind == COPIED_FILES[0] and lines and lines[0] in ("copy", "cut"):
        lines = lines[1:]
    if len(lines) != 1:
        return None
    uri = urlparse(lines[0])
    if uri.scheme != "file" or uri.netloc not in ("", "localhost"):
        return None
    return unquote(uri.path) or None


def get_file(window=None) -> Optional[str]:
    """The one local file that a file manager copied, if exactly one was copied."""
    kinds = clipboard_kinds()
    for kind in COPIED_FILES:
        if kind in kinds:
            data = clipboard_data(kind)
            return copied_file(kind, data) if data is not None else None
    return None
