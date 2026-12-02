"""Text with keys marked: `*Esc*` is a key, as every hint line of the
program writes keys in a color of their own. Two asterisks are one, meant.
Used by the tutorial and the movies."""

from __future__ import annotations

from typing import List, Tuple


def runs(line: str) -> List[Tuple[str, bool]]:
    """A line's (text, is a key) runs: `*marked*` parts are keys."""
    out, hot = [], False
    for part in line.replace("**", "\0").split("*"):
        if part:
            out.append((part.replace("\0", "*"), hot))
        hot = not hot
    return out
