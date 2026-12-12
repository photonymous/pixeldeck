"""A platform supplied entirely by a script: display size, files in memory,
the recent list, the preferences, and colors "picked from the desktop". No window, no disk,
no tkinter."""

from __future__ import annotations

import posixpath
from typing import Dict, Iterable, List, Optional, Tuple

from .base import Platform


class Headless(Platform):
    background_work = False    # scripted: long work is done at once, so every frame is the same each run
    def __init__(self, display: Tuple[int, int] = (1920, 1080), files: Optional[Dict[str, bytes]] = None,
                 home: str = "/home/user", recent: Iterable[str] = (), dirs: Iterable[str] = (),
                 prefs: Optional[Dict[str, object]] = None, start: Optional[str] = None,
                 drives: Iterable[str] = ()):
        """`drives` (`C:`, `D:`) makes the files a Windows machine's: the
        top of the tree holds the drives, a path is `C:/Users/ada`, and
        capitals do not tell two names apart."""
        self.display = display
        self.drives: List[str] = sorted(drives)
        self.window = (960, 540)
        self.fullscreen = True
        self.files: Dict[str, bytes] = dict(files or {})
        self.dirs = set(dirs) | {home, "/"} | set(self.drives)
        for p in self.files:
            self._add_parents(p)
        self._home = home
        self._start = start or home                   # the folder the program was started from
        self._recent: List[str] = list(recent)
        self.quit_requested = False
        self.read_only = set()
        self.clipboard_png: Optional[bytes] = None    # what the system clipboard holds: a picture
        self.clipboard_text: Optional[str] = None     # or text
        self.clipboard_file: Optional[str] = None     # or a file that a file manager copied
        self._prefs: Dict[str, object] = dict(prefs or {})   # none by default: every default holds
        self.backdrop = (0, 0, 0)                     # the color of the bars beside the picture
        self.errors: List[str] = []                   # what log_error was given
        self.program: Optional[str] = None            # the installed program's folder, when a script sets it
        self.samples: List[str] = []                  # the sample decks, when a script sets them
        self.head_reads: List[str] = []               # the files read_head read the start of

    def _add_parents(self, path: str) -> None:
        parts = path.split("/")
        for n in range(1, len(parts)):
            self.dirs.add("/".join(parts[:n]) or "/")

    def display_size(self):
        return self.display if self.fullscreen else self.window

    def set_fullscreen(self, on: bool) -> None:
        self.fullscreen = on

    def quit(self) -> None:
        self.quit_requested = True

    def log_error(self, text: str) -> str:
        self.errors.append(text)
        return self._home + "/.config/pixeldeck/pixeldeck-error.log"

    def read_head(self, path: str, size: int) -> bytes:
        self.head_reads.append(path)
        return self.read(path)[:size]

    def set_backdrop(self, color) -> None:
        self.backdrop = tuple(color)


    def put_clipboard_image(self, png: bytes) -> None:
        self.clipboard_png, self.clipboard_text, self.clipboard_file = png, None, None

    def put_clipboard_text(self, text: str) -> None:
        self.clipboard_png, self.clipboard_text, self.clipboard_file = None, text, None

    def get_clipboard_text(self) -> Optional[str]:
        """The text on the clipboard. While the clipboard holds a picture,
        tkinter returns the bytes of the picture as text, and so does this
        platform."""
        if self.clipboard_png is not None:
            return self.clipboard_png.decode("latin-1")
        return self.clipboard_text

    def get_clipboard_image(self) -> Optional[bytes]:
        return self.clipboard_png

    def get_clipboard_file(self) -> Optional[str]:
        return self.clipboard_file

    def home(self) -> str:
        return self._home

    def program_folder(self) -> Optional[str]:
        return self.program

    def sample_decks(self) -> List[str]:
        return [p for p in self.samples if p in self.files]

    def same_name(self, a: str, b: str) -> bool:
        return a.lower() == b.lower() if self.drives else a == b

    def start_folder(self) -> str:
        return self._start

    def join(self, folder: str, name: str) -> str:
        if self.drives and folder == "/":
            return name                       # a drive: `C:`, not `/C:`
        return posixpath.join(folder, name)

    def exists(self, path: str) -> bool:
        names = self.list_dir(posixpath.dirname(path) or "/")
        name = posixpath.basename(path)
        return name.lower() in (n.lower() for n in names) if self.drives else name in names

    def list_dir(self, path: str) -> List[str]:
        path = path.rstrip("/") or "/"
        if path not in self.dirs:
            raise FileNotFoundError(path)
        if self.drives and path == "/":
            return list(self.drives)
        prefix = "" if path == "/" else path
        out = set()
        for p in list(self.files) + list(self.dirs):
            if p.startswith(prefix + "/") and p != path:
                rest = p[len(prefix) + 1:]
                if rest:
                    out.add(rest.split("/")[0])
        return sorted(out)

    def is_dir(self, path: str) -> bool:
        return (path.rstrip("/") or "/") in self.dirs

    def read(self, path: str) -> bytes:
        if path not in self.files:
            raise FileNotFoundError(path)
        return self.files[path]

    def write(self, path: str, data: bytes) -> None:
        folder = posixpath.dirname(path) or "/"
        if folder not in self.dirs or path in self.read_only or folder in self.read_only:
            raise PermissionError(path)
        self.files[path] = bytes(data)

    def recent(self) -> List[str]:
        return list(self._recent)

    def add_recent(self, path: str) -> None:
        self._recent = [path] + [p for p in self._recent if p != path]

    def clear_recent(self) -> None:
        self._recent = []

    def prefs(self) -> Dict[str, object]:
        return dict(self._prefs)

    def set_pref(self, name: str, value) -> None:
        self._prefs[name] = value
