"""QR codes in byte mode (ISO/IEC 18004): text as UTF-8, at one of the four
error correction levels, in the smallest version that holds it.

The mask is chosen by the standard's penalty rules, scored the way
libqrencode scores them, so that a code made here is the code that the
`qrencode` program makes for the same text and level.
"""

from __future__ import annotations

from functools import lru_cache
from itertools import groupby
from typing import List, Tuple

LEVELS = "LMQH"                   # low (7%), medium (15%), quartile (25%), high (30%)
_LEVEL_BITS = {"L": 1, "M": 0, "Q": 3, "H": 2}

# For each level, by version (1 to 40): the error correction codewords in
# each block, and the number of blocks.
_ECC = {
    "L": (7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28,
          28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    "M": (10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26,
          26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28),
    "Q": (13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30,
          28, 30, 30, 30, 30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    "H": (17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28,
          30, 24, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
}
_BLOCKS = {
    "L": (1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8,
          8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25),
    "M": (1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16,
          17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49),
    "Q": (1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20,
          23, 23, 25, 27, 29, 34, 34, 35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68),
    "H": (1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25,
          25, 34, 30, 32, 35, 37, 40, 42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81),
}

# The eight masks: a module (row i, column j) outside the patterns is
# inverted where the mask's expression is 0.
_MASKS = (lambda i, j: (i + j) % 2, lambda i, j: i % 2, lambda i, j: j % 3, lambda i, j: (i + j) % 3,
          lambda i, j: (i // 2 + j // 3) % 2, lambda i, j: i * j % 2 + i * j % 3,
          lambda i, j: (i * j % 2 + i * j % 3) % 2, lambda i, j: ((i + j) % 2 + i * j % 3) % 2)

# Arithmetic in GF(256), for the Reed-Solomon codewords.
_EXP, _LOG = [0] * 510, [0] * 256
_v = 1
for _i in range(255):
    _EXP[_i] = _EXP[_i + 255] = _v
    _LOG[_v] = _i
    _v = (_v << 1) ^ (0x11D if _v & 0x80 else 0)


def _mul(a: int, b: int) -> int:
    return _EXP[_LOG[a] + _LOG[b]] if a and b else 0


@lru_cache(maxsize=None)
def _generator(n: int) -> Tuple[int, ...]:
    g = [1]
    for i in range(n):
        g = [a ^ _mul(b, _EXP[i]) for a, b in zip(g + [0], [0] + g)]
    return tuple(g[1:])


def _ecc(data: bytes, n: int) -> List[int]:
    rem = [0] * n
    for d in data:
        f = d ^ rem.pop(0)
        rem.append(0)
        rem = [r ^ _mul(g, f) for r, g in zip(rem, _generator(n))]
    return rem


def _raw_bytes(v: int) -> int:
    """The codewords that version `v` holds, data and error correction."""
    bits = (16 * v + 128) * v + 64
    if v >= 2:
        a = v // 7 + 2
        bits -= (25 * a - 10) * a - 55 + (36 if v >= 7 else 0)
    return bits // 8


def _data_bytes(v: int, level: str) -> int:
    return _raw_bytes(v) - _ECC[level][v - 1] * _BLOCKS[level][v - 1]


def capacity(level: str, v: int = 40) -> int:
    """How many bytes of text version `v` holds at `level`."""
    return (_data_bytes(v, level) * 8 - 4 - (8 if v < 10 else 16)) // 8


def fits(text: str, level: str) -> bool:
    """Does a QR code at `level` hold `text`?"""
    return len(text.encode("utf-8")) <= capacity(level)


def version_for(n: int, level: str) -> int:
    """The smallest version that holds `n` bytes at `level`; 0 if none does."""
    return next((v for v in range(1, 41) if capacity(level, v) >= n), 0)


def _codewords(data: bytes, v: int, level: str) -> List[int]:
    """The text's bits, padded, split into blocks with their error
    correction, and interleaved."""
    room = _data_bytes(v, level)
    bits = "0100" + format(len(data), "016b" if v >= 10 else "08b") + "".join(format(b, "08b") for b in data)
    bits += "0" * min(4, room * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = bytes(int(bits[k:k + 8], 2) for k in range(0, len(bits), 8))
    words += bytes((0xEC, 0x11) * room)[:room - len(words)]
    nb, ecn = _BLOCKS[level][v - 1], _ECC[level][v - 1]
    short = nb - _raw_bytes(v) % nb
    blocks, k = [], 0
    for b in range(nb):
        n = _raw_bytes(v) // nb - ecn + (b >= short)
        blocks.append((words[k:k + n], _ecc(words[k:k + n], ecn)))
        k += n
    longest = max(len(d) for d, _e in blocks)
    return ([d[i] for i in range(longest) for d, _e in blocks if i < len(d)]
            + [e[i] for i in range(ecn) for _d, e in blocks])


def _alignment(v: int) -> List[int]:
    if v == 1:
        return []
    n = v // 7 + 2
    step = (v * 8 + n * 3 + 5) // (n * 4 - 4) * 2
    return [6] + [4 * v + 10 - i * step for i in reversed(range(n - 1))]


def _bch(data: int, n: int, poly: int) -> int:
    """`data` followed by its `n` BCH check bits (the format and version bits)."""
    rem = data
    for _ in range(n):
        rem = (rem << 1) ^ ((rem >> (n - 1)) * poly)
    return data << n | rem


def _format_cells(size: int, bits: int):
    """(x, y, dark) of the 15 format bits, both copies."""
    for i in range(15):
        b = bits >> i & 1
        yield (8, i if i < 6 else i + 1 if i < 8 else size - 15 + i, b)
        yield (size - 1 - i if i < 8 else 14 - i + (i < 9), 8, b)


@lru_cache(maxsize=32)
def matrix(text: str, level: str) -> Tuple[str, ...]:
    """The QR code of `text` at `level`: its rows, without the quiet zone,
    "1" for a dark module and "0" for a light module. ValueError if it is too long."""
    data = text.encode("utf-8")
    v = version_for(len(data), level)
    if not v:
        raise ValueError(f"too long for a QR code at level {level}: {len(data)} bytes")
    size = 4 * v + 17
    grid = [bytearray(size) for _ in range(size)]
    fn = [bytearray(size) for _ in range(size)]

    def put(x, y, dark):
        grid[y][x], fn[y][x] = dark, 1

    for i in range(size):
        put(6, i, 1 - i % 2)
        put(i, 6, 1 - i % 2)

    def square(cx, cy, r, dark):
        """A pattern of rings about (cx, cy), out to `r`: `dark(ring)`."""
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if 0 <= cx + dx < size and 0 <= cy + dy < size:
                    put(cx + dx, cy + dy, int(dark(max(abs(dx), abs(dy)))))

    al = _alignment(v)
    for cx in al:
        for cy in al:
            if (cx, cy) not in ((6, 6), (6, size - 7), (size - 7, 6)):      # where the finder patterns are
                square(cx, cy, 2, lambda ring: ring != 1)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        square(cx, cy, 4, lambda ring: ring not in (2, 4))
    for x, y, _b in _format_cells(size, 0):
        put(x, y, 0)
    put(8, size - 8, 1)
    if v >= 7:
        for i in range(18):
            b = _bch(v, 12, 0x1F25) >> i & 1
            put(size - 11 + i % 3, i // 3, b)
            put(i // 3, size - 11 + i % 3, b)
    bits = "".join(format(w, "08b") for w in _codewords(data, v, level))
    k = 0
    for right in range(size - 1, 0, -2):
        right -= right <= 6
        for vert in range(size):
            for x in (right, right - 1):
                y = vert if (right + 1) & 2 else size - 1 - vert
                if not fn[y][x] and k < len(bits):
                    grid[y][x] = bits[k] == "1"
                    k += 1
    return min((_masked(grid, fn, m, level) for m in range(8)), key=_penalty)[1]


def _masked(grid, fn, m: int, level: str):
    """(m, the rows) of the code with mask `m` and that mask's format bits."""
    size = len(grid)
    g = [bytearray(row) for row in grid]
    for x, y, b in _format_cells(size, _bch(_LEVEL_BITS[level] << 3 | m, 10, 0x537) ^ 0x5412):
        g[y][x] = b
    rows = []
    for i in range(size):
        pattern = "".join("0" if _MASKS[m](i, j) else "1" for j in range(6)) * (size // 6 + 1)
        flips = int(pattern[:size], 2) & ~int(bytes(fn[i]).translate(_DIGITS), 2)
        rows.append(format(int(bytes(g[i]).translate(_DIGITS), 2) ^ flips, f"0{size}b"))
    return m, tuple(rows)


_DIGITS = bytes.maketrans(b"\x00\x01", b"01")


def _penalty(masked) -> Tuple[int, int]:
    """The score of a masked code (lower is better), and its mask, for ties."""
    m, rows = masked
    size, score = len(rows), 0
    for line in rows + tuple("".join(c) for c in zip(*rows)):
        runs = ([-1] if line[0] == "1" else []) + [len(list(g)) for _k, g in groupby(line)]
        score += sum(r - 2 for r in runs if r >= 5)
        n = len(runs)
        for i in range(3, n - 2, 2):
            f = runs[i] // 3
            if runs[i] % 3 == 0 and runs[i - 2] == runs[i - 1] == runs[i + 1] == runs[i + 2] == f and (
                    i == 3 or runs[i - 3] >= 4 * f or i + 4 >= n or runs[i + 3] >= 4 * f):
                score += 40
    ints = [int(r, 2) for r in rows]
    pairs = (1 << (size - 1)) - 1
    for a, b in zip(ints, ints[1:]):
        score += 3 * (~(a ^ b) & ~(a ^ a >> 1) & ~(b ^ b >> 1) & pairs).bit_count()
    dark, total = sum(v.bit_count() for v in ints), size * size
    return score + abs((200 * dark + total) // total // 2 - 50) // 5 * 10, m
