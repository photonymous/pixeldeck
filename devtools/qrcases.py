#!/usr/bin/env python3
"""The QR codes that tests/unit/test_qr.py compares Pixel Deck's against.

    python3 devtools/qrcases.py

This runs the `qrencode` program (libqrencode, which the qtqr program also
uses) in byte mode for each text and level below, and writes the codes into
`tests/unit/qr_codes.json`. Each code is a list of rows, without the quiet
zone; each row is a hexadecimal number whose binary digits are the row's
modules, 1 for dark. The tests read only that file, so qrencode is needed
only to make it again.
"""

from __future__ import annotations

import json
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "tests", "unit", "qr_codes.json")

COPY = ("Spring sale: 30% off every deck template until Friday. Bring this code to the "
        "front desk, or scan it to order online and pick up in store.")
CASES = [
    ("https://example.com", "L"), ("https://example.com", "M"), ("https://example.com", "Q"),
    ("https://example.com", "H"), ("A", "L"), ("HELLO WORLD", "H"),
    ("https://example.com/products/pixel-deck?utm_source=slide&utm_medium=qr", "M"),
    ("https://example.com/products/pixel-deck?utm_source=slide&utm_medium=qr", "H"),
    (COPY, "L"), (COPY, "Q"), (COPY + "\nhttps://example.com/sale", "M"),
    ("Café crème, 3,50 €. Grüße aus München!", "Q"), ("Price: ¥1,200 / £9.99 / ₹799 ✓", "L"),
    ("Line one\nLine two\n\nLine four", "M"), ("WIFI:T:WPA;S:Guest Network;P:correct horse battery;;", "Q"),
    ("mailto:sales@example.com?subject=Pixel%20Deck%20demo", "H"),
    ("BEGIN:VCARD\nVERSION:3.0\nN:Doe;Jane\nORG:Example Inc.\nTEL:+1-555-0100\n"
     "URL:https://example.com\nEND:VCARD", "M"),
    (COPY * 6, "M"), ("0123456789" * 120, "H"), ("x" * 2953, "L"),
]


def qrencode(text: str, level: str) -> list:
    out = subprocess.run(["qrencode", "-8", "-l", level, "-m", "0", "-t", "ASCII", text],
                         capture_output=True, text=True, check=True).stdout
    rows = [line[::2].replace("#", "1").replace(" ", "0") for line in out.splitlines() if line]
    return [format(int(row, 2), "x") for row in rows]


def main() -> None:
    cases = [{"text": text, "level": level, "rows": qrencode(text, level)} for text, level in CASES]
    with open(OUT, "w", encoding="utf-8") as fp:
        json.dump(cases, fp, ensure_ascii=False, indent=0)
        fp.write("\n")
    print(f"{len(cases)} codes written to {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
