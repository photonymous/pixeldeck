"""The approved screens, and what the program draws for each now.

`tests/golden/approved/` holds one compressed 320x180 frame per screen, and
`order.txt` lists the screens in order. They are the specification of what
the program looks like (SPECIFICATION.md, section 1): the program must draw
exactly them, each for the scripted input in scenarios.py. A change shows up
as a short, exact list of screens, looked at and accepted one by one with
`devtools/screens.py`.
"""

from __future__ import annotations

import os
import zlib
from typing import Dict, Iterable, List, Optional

from .scenarios import SCENARIOS

APPROVED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "approved")


def order() -> List[str]:
    with open(os.path.join(APPROVED, "order.txt"), encoding="utf-8") as fp:
        return [line.strip() for line in fp if line.strip()]


def path(name: str) -> str:
    return os.path.join(APPROVED, name + ".rgb.z")


def approved(name: str) -> Optional[bytes]:
    """The approved frame of a screen, or None if it has none yet."""
    try:
        with open(path(name), "rb") as fp:
            return zlib.decompress(fp.read())
    except FileNotFoundError:
        return None


_shots: Dict[str, bytes] = {}


def shot(name: str) -> bytes:
    """The frame the program draws now for this screen's scenario."""
    if name not in _shots:
        _shots[name] = SCENARIOS[name]().frame()
    return _shots[name]


def accept(names: Iterable[str]) -> None:
    """Make what the program draws now the approved frame of these screens.
    A screen that is new is added to the end of the order."""
    listed = order()
    for name in names:
        with open(path(name), "wb") as fp:
            fp.write(zlib.compress(shot(name), 9))
        if name not in listed:
            listed.append(name)
    with open(os.path.join(APPROVED, "order.txt"), "w", encoding="utf-8") as fp:
        fp.write("\n".join(listed) + "\n")
