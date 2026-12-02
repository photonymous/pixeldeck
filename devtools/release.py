#!/usr/bin/env python3
"""A release, as GitHub will serve it (SPECIFICATION.md, 11.6).

    python3 devtools/release.py [OUT]          # make release; OUT: dist/release

Writes into OUT:

    pixeldeck.zip    what gets installed: pixeldeck/, decks/, README.md, LICENSE
    VERSION          one line, pixeldeck.__version__
    SHA256SUMS       of every other file here, as sha256sum writes them
    install.sh       the installers (installers/)
    install.ps1
    install.cmd

The zip is made from the working tree's files that git knows of or would
add (`git ls-files --cached --others --exclude-standard`), so it can be
tried before a commit, and holds no caches or stray files. Its dates are
fixed, so the same tree makes the same zip. Serve OUT with
`python3 -m http.server` and point PIXELDECK_SOURCE at it to try an
install or an update before anything is published.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DECKS = {"docs/showcase.pdeck": "decks/showcase.pdeck",
         "docs/tutorial.pdeck": "decks/tutorial.pdeck"}
TOP = {"README.md": "README.md", "LICENSE": "LICENSE"}
SCRIPTS = ("install.sh", "install.ps1", "install.cmd")
WHEN = (2026, 1, 1, 0, 0, 0)


def version() -> str:
    with open(os.path.join(ROOT, "pixeldeck", "__init__.py"), encoding="utf-8") as fp:
        return re.search(r'^__version__\s*=\s*"([^"]+)"', fp.read(), re.M).group(1)


def program_files() -> list:
    """The program's files, as git sees the working tree."""
    try:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", "pixeldeck"],
                             cwd=ROOT, check=True, capture_output=True).stdout.decode()
        names = [n for n in out.split("\0") if n]
    except (OSError, subprocess.CalledProcessError):
        names = [os.path.relpath(os.path.join(d, f), ROOT).replace(os.sep, "/")
                 for d, _dirs, files in os.walk(os.path.join(ROOT, "pixeldeck")) for f in files]
    return sorted(n for n in names if "__pycache__" not in n and not n.endswith(".pyc")
                  and os.path.isfile(os.path.join(ROOT, n)))


def add(z: zipfile.ZipFile, src: str, name: str) -> None:
    info = zipfile.ZipInfo(name, WHEN)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    with open(os.path.join(ROOT, src), "rb") as fp:
        z.writestr(info, fp.read(), compresslevel=9)


def make(out: str) -> str:
    os.makedirs(out, exist_ok=True)
    zpath = os.path.join(out, "pixeldeck.zip")
    with zipfile.ZipFile(zpath, "w") as z:
        for name in program_files():
            add(z, name, name)
        for src, name in {**DECKS, **TOP}.items():
            add(z, src, name)
    v = version()
    with open(os.path.join(out, "VERSION"), "w", encoding="utf-8", newline="\n") as fp:
        fp.write(v + "\n")
    for s in SCRIPTS:
        dest = os.path.join(out, s)
        with open(os.path.join(ROOT, "installers", s), "rb") as fp:
            data = fp.read()
        if not s.endswith(".sh"):                        # Windows' scripts with Windows' line ends
            data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        with open(dest, "wb") as fp:
            fp.write(data)
        if s.endswith(".sh"):
            os.chmod(dest, 0o755)
    lines = []
    for name in ["pixeldeck.zip", "VERSION", *SCRIPTS]:
        with open(os.path.join(out, name), "rb") as fp:
            lines.append(f"{hashlib.sha256(fp.read()).hexdigest()}  {name}\n")
    with open(os.path.join(out, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as fp:
        fp.writelines(lines)
    return v


def main() -> int:
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dist", "release")
    v = make(out)
    size = os.path.getsize(os.path.join(out, "pixeldeck.zip"))
    print(f"Pixel Deck {v}: {out} (pixeldeck.zip {size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
