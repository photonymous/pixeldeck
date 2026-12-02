"""Imported pictures: the original file bytes, decoded on demand.

An asset is identified by a hash of its bytes, so the same picture used by
several objects (or several decks) is stored and decoded once. Decoded
frames are kept in a module-level cache, which is safe because an asset can
never change.
"""

from __future__ import annotations

import hashlib
from typing import List, Tuple

from ..pixels import gif, png
from ..pixels.cache import MB, Cache
from ..pixels.errors import ImageError
from ..pixels.surface import Image

# Decoded pictures by asset id: (frames, delays). Forgotten least recently
# used first; a picture forgotten is decoded again when next wanted.
DECODED_LIMIT = 128 * MB
_decoded = Cache(DECODED_LIMIT, lambda _id, got: sum(len(img.data) for img in got[0]))


class Asset:
    __slots__ = ("id", "name", "data", "kind")

    def __init__(self, data: bytes, name: str = ""):
        self.data = bytes(data)
        self.name = name
        self.id = hashlib.sha1(self.data).hexdigest()[:16]
        if self.data[:8] == png.SIGNATURE:
            self.kind = "png"
        elif self.data[:6] in gif.SIGNATURES:
            self.kind = "gif"
        else:
            raise ImageError("not a PNG or GIF file")

    def __eq__(self, other):
        return isinstance(other, Asset) and other.id == self.id

    def __hash__(self):
        return hash(self.id)

    def __repr__(self):
        return f"Asset({self.name!r}, {self.id})"

    @classmethod
    def of_image(cls, img: Image, name: str = "") -> "Asset":
        """A picture made here (a JPEG brought in) as a PNG asset, already
        decoded: its pixels are the ones given."""
        a = cls(png.write_rgba(img), name)
        if a.id not in _decoded:
            _decoded.put(a.id, ([img], [0]))
        return a

    @property
    def filename(self) -> str:
        return f"{self.id}.{self.kind}"

    def decode(self) -> Tuple[List[Image], List[int]]:
        got = _decoded.get(self.id)
        if got is None:
            try:
                if self.kind == "png":
                    got = ([png.read(self.data)], [0])
                else:
                    got = gif.read(self.data)
            except ImageError:
                raise
            except Exception as e:         # never anything else, whatever the file holds
                raise ImageError("the picture is damaged") from e
            _decoded.put(self.id, got)
        return got

    @property
    def frames(self) -> List[Image]:
        return self.decode()[0]

    @property
    def delays(self) -> List[int]:
        return self.decode()[1]

    @property
    def size(self) -> Tuple[int, int]:
        if self.kind == "png":
            return png.size(self.data)
        return gif.size(self.data)

