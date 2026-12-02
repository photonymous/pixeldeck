#!/usr/bin/env python3
"""The approved screens: which does a change alter, and accepting it.

    python3 devtools/screens.py                  # list changed screens, write pictures
    python3 devtools/screens.py --expect a,b     # fail unless exactly a and b changed
    python3 devtools/screens.py --accept a b     # make what the program draws now the approved a and b
    python3 devtools/screens.py --pictures       # write every approved screen to docs/screens/

"Before" is tests/golden/approved/; "after" is what the program draws now for
each scenario in tests/golden/scenarios.py. For every changed screen a
picture with before | after | difference (changed pixels in magenta) is
written to tests/golden/failures/. Screens that were not expected to change
must not change: that is the point.

A new screen is a new scenario; `--accept` it once it looks right.
Accepting also writes the screen's picture in docs/screens/.
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pixeldeck.pixels import png  # noqa: E402
from tests.golden import frames, picture  # noqa: E402
from tests.golden.scenarios import SCENARIOS  # noqa: E402

DOCS = os.path.join(ROOT, "docs", "screens")
W, H = 320, 180
SCALE = 3                 # each screen's own picture
COLUMNS, GAP = 6, 4       # the contact sheet, at 1x
EDGE = bytes((48, 48, 48))


def write_pictures(names=None) -> None:
    """docs/screens/NN_name.png for these screens (default: all), and the
    contact sheet of all of them."""
    os.makedirs(DOCS, exist_ok=True)
    listed = frames.order()
    for n, name in enumerate(listed):
        if names is None or name in names:
            rgb = png.scale_rgb(W, H, frames.approved(name), SCALE)
            with open(os.path.join(DOCS, f"{n + 1:02d}_{name}.png"), "wb") as fp:
                fp.write(png.write_rgb(W * SCALE, H * SCALE, rgb))
    wanted = {f"{n + 1:02d}_{name}.png" for n, name in enumerate(listed)} | {"contact_sheet.png"}
    for f in os.listdir(DOCS):
        if f.endswith(".png") and f not in wanted:
            os.remove(os.path.join(DOCS, f))      # a screen that was renumbered or removed
    rows = -(-len(listed) // COLUMNS)
    width = COLUMNS * W + (COLUMNS + 1) * GAP
    sheet = [EDGE * width] * GAP
    for r in range(rows):
        shots = [frames.approved(name) for name in listed[r * COLUMNS:(r + 1) * COLUMNS]]
        for y in range(H):
            line = EDGE * GAP
            for c in range(COLUMNS):
                line += (shots[c][3 * W * y:3 * W * (y + 1)] if c < len(shots) else EDGE * W) + EDGE * GAP
            sheet.append(line)
        sheet += [EDGE * width] * GAP
    with open(os.path.join(DOCS, "contact_sheet.png"), "wb") as fp:
        fp.write(png.write_rgb(width, len(sheet), b"".join(sheet)))


def main() -> int:
    args = sys.argv[1:]
    if args[:1] == ["--pictures"]:
        write_pictures()
        print(f"wrote {len(frames.order())} screens and the contact sheet to {DOCS}/")
        return 0
    names = frames.order() + [n for n in SCENARIOS if n not in frames.order()]
    new = [n for n in names if frames.approved(n) is None]
    changed = {n: picture.count_diff(frames.approved(n), frames.shot(n))
               for n in names if n not in new and frames.approved(n) != frames.shot(n)}
    for n in new:
        print(f"  new screen      {n}")
    for n, px in changed.items():
        picture.write_diff(n, frames.approved(n), frames.shot(n))
        print(f"  changed         {n:28s} {px} px")
    if not (changed or new):
        print("no screen changed")
    if changed:
        print(f"pictures: {picture.OUT}/")
    if args[:1] == ["--expect"]:
        want = set(a for a in (args[1].split(",") if len(args) > 1 else []) if a)
        got = set(changed) | set(new)
        if got != want:
            print("NOT AS EXPECTED")
            if got - want:
                print("  changed but should not have:", ", ".join(sorted(got - want)))
            if want - got:
                print("  expected to change but did not:", ", ".join(sorted(want - got)))
            return 1
        print("exactly the expected screens changed")
        return 0
    if args[:1] == ["--accept"]:
        accept = set(args[1:])
        unknown = accept - set(names)
        if unknown:
            print("no such screen:", ", ".join(sorted(unknown)))
            return 1
        frames.accept(sorted(accept, key=names.index))
        write_pictures(accept)
        print(f"accepted {len(accept)} screens")
        return 0
    return 1 if (changed or new) else 0


if __name__ == "__main__":
    sys.exit(main())
