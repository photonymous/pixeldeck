"""A PDF of pictures: one page each, nothing else in it.

Each page is a single RGB picture, compressed without loss and marked not
to be smoothed, stretched to fill the page. That is all a deck needs to be
handed to someone as a PDF, and it is a few dozen lines over zlib.
"""

from __future__ import annotations

import zlib
from typing import List, Sequence, Tuple

Page = Tuple[int, int, bytes]          # width, height, RGB bytes (3 per pixel, rows from the top)

# 13.33 x 7.5 inches in points: the usual 16:9 slide, and three times 320x180.
PAGE_SIZE = (960, 540)


def _stream(head: str, data: bytes) -> bytes:
    return f"<< {head} /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream"


def write(pages: Sequence[Page], page_size: Tuple[int, int] = PAGE_SIZE, level: int = 6) -> bytes:
    """The PDF file of these pictures, a page each, in order."""
    pw, ph = page_size
    count = len(pages)
    # Object numbers: 1 the catalog, 2 the list of pages, then three for
    # each page: the page, what it draws, and its picture.
    objects: List[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        ("<< /Type /Pages /Count %d /Kids [%s] >>"
         % (count, " ".join(f"{3 + 3 * n} 0 R" for n in range(count)))).encode(),
    ]
    for n, (w, h, rgb) in enumerate(pages):
        if len(rgb) != 3 * w * h:
            raise ValueError("a page's picture is not width x height x 3 bytes")
        page, draws, picture = 3 + 3 * n, 4 + 3 * n, 5 + 3 * n
        objects.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {pw} {ph}] "
                        f"/Resources << /XObject << /Im0 {picture} 0 R >> >> "
                        f"/Contents {draws} 0 R >>").encode())
        objects.append(_stream("", f"q {pw} 0 0 {ph} 0 0 cm /Im0 Do Q".encode()))
        objects.append(_stream(f"/Type /XObject /Subtype /Image /Width {w} /Height {h} "
                               "/ColorSpace /DeviceRGB /BitsPerComponent 8 /Interpolate false "
                               "/Filter /FlateDecode", zlib.compress(rgb, level)))
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for n, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for at in offsets:
        out += f"{at:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(out)
