"""QR codes (pixels/qr.py) against the codes that the `qrencode` program made
for the same texts and levels (devtools/qrcases.py, qr_codes.json)."""

import json
import os

import pytest

from pixeldeck.pixels import qr

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "qr_codes.json"), encoding="utf-8") as _fp:
    CASES = json.load(_fp)


def _case(c):
    size = len(c["rows"])
    marks = [pytest.mark.commit] if size > 60 else []        # past version 10: too slow for the Quick tier
    return pytest.param(c, marks=marks, id=f"{c['level']}-v{(size - 17) // 4}-{len(c['text'].encode())}B")


@pytest.mark.parametrize("case", [_case(c) for c in CASES])
def test_the_code_is_the_one_qrencode_makes(case):
    size = len(case["rows"])
    want = tuple(format(int(row, 16), f"0{size}b") for row in case["rows"])
    assert qr.matrix(case["text"], case["level"]) == want


def test_text_too_long_for_the_level_is_refused():
    assert qr.capacity("L") == 2953 and qr.capacity("H") == 1273
    with pytest.raises(ValueError):
        qr.matrix("x" * 1274, "H")
