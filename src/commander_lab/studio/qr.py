"""A small QR code encoder for the join link of a game with friends (no dependency).

Byte mode, error correction level L, versions 1 to 5: every one of them is a single block, which
is all a link of up to 106 bytes needs. The picture is an SVG data address, so a page shows it in
an ordinary ``<img>``.
"""

from __future__ import annotations

import base64
from collections.abc import Callable

# version -> (data codewords, error correction codewords, centre of the alignment pattern)
_VERSIONS = {1: (19, 7, 0), 2: (34, 10, 18), 3: (55, 15, 22), 4: (80, 20, 26), 5: (108, 26, 30)}
_FORMAT_L = 0b01


def _gf_tables() -> tuple[list[int], list[int]]:
    exp, log = [0] * 512, [0] * 256
    value = 1
    for power in range(255):
        exp[power], log[value] = value, power
        value <<= 1
        if value & 0x100:
            value ^= 0x11D
    for power in range(255, 512):
        exp[power] = exp[power - 255]
    return exp, log


_EXP, _LOG = _gf_tables()


def _error_codewords(data: list[int], count: int) -> list[int]:
    generator = [1]
    for power in range(count):
        product = [0] * (len(generator) + 1)
        for at, factor in enumerate(generator):
            product[at] ^= factor
            if factor:
                product[at + 1] ^= _EXP[_LOG[factor] + power]
        generator = product
    rest = data + [0] * count
    for at in range(len(data)):
        lead = rest[at]
        if lead:
            for offset, factor in enumerate(generator):
                if factor:
                    rest[at + offset] ^= _EXP[_LOG[factor] + _LOG[lead]]
    return rest[len(data) :]


def _codewords(payload: bytes) -> tuple[int, list[int]]:
    version = next((v for v, row in _VERSIONS.items() if len(payload) + 2 <= row[0]), None)
    if version is None:
        raise ValueError("the link is too long for this QR code")
    room, extra, _centre = _VERSIONS[version]
    bits = f"0100{len(payload):08b}" + "".join(f"{byte:08b}" for byte in payload)
    bits += "0" * min(4, room * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    data = [int(bits[at : at + 8], 2) for at in range(0, len(bits), 8)]
    data += [(0xEC, 0x11)[at % 2] for at in range(room - len(data))]
    return version, data + _error_codewords(data, extra)


_MASKS: tuple[Callable[[int, int], bool], ...] = (
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
)


def _penalty(grid: list[list[bool]]) -> int:
    size = len(grid)
    lines = [*grid, *([row[c] for row in grid] for c in range(size))]
    score = 0
    for line in lines:
        run = 1
        for at in range(1, size + 1):
            if at < size and line[at] == line[at - 1]:
                run += 1
                continue
            if run >= 5:
                score += run - 2
            run = 1
        text = "".join("1" if cell else "0" for cell in line)
        for pattern in ("10111010000", "00001011101"):
            at = text.find(pattern)
            while at >= 0:
                score += 40
                at = text.find(pattern, at + 1)
    for r in range(size - 1):
        for c in range(size - 1):
            if grid[r][c] == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                score += 3
    dark = sum(map(sum, grid)) * 100 // (size * size)
    return score + abs(dark - 50) // 5 * 10


def matrix(text: str) -> list[list[bool]]:
    """The modules of the QR code of ``text``, rows of booleans (True is dark), without margin."""
    version, words = _codewords(text.encode("utf-8"))
    size = 17 + 4 * version
    fixed: dict[tuple[int, int], bool] = {}
    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= top + r < size and 0 <= left + c < size:
                    ring = max(abs(r - 3), abs(c - 3))
                    fixed[top + r, left + c] = ring in (0, 1, 3)
    for at in range(8, size - 8):
        fixed[6, at] = fixed[at, 6] = at % 2 == 0
    centre = _VERSIONS[version][2]
    if centre:
        for r in range(-2, 3):
            for c in range(-2, 3):
                fixed[centre + r, centre + c] = max(abs(r), abs(c)) != 1
    for at in range(9):  # room for the format bits, filled in per mask below
        fixed.setdefault((8, at), False)
        fixed.setdefault((at, 8), False)
    for at in range(8):
        fixed.setdefault((8, size - 1 - at), False)
        fixed.setdefault((size - 1 - at, 8), False)
    fixed[size - 8, 8] = True

    bits = [word >> shift & 1 for word in words for shift in range(7, -1, -1)]
    path: list[tuple[int, int]] = []
    upward = True
    right = size - 1
    while right > 0:
        if right == 6:
            right -= 1
        for step in range(size):
            row = size - 1 - step if upward else step
            path += [(row, col) for col in (right, right - 1) if (row, col) not in fixed]
        upward = not upward
        right -= 2

    best: tuple[int, list[list[bool]]] | None = None
    for number, mask in enumerate(_MASKS):
        grid = [[fixed.get((r, c), False) for c in range(size)] for r in range(size)]
        for at, (r, c) in enumerate(path):
            grid[r][c] = bool(at < len(bits) and bits[at]) != mask(r, c)
        info = _FORMAT_L << 3 | number
        rest = info << 10
        for shift in range(4, -1, -1):
            if rest >> (shift + 10) & 1:
                rest ^= 0x537 << shift
        code = (info << 10 | rest) ^ 0x5412
        for at in range(15):
            dark = bool(code >> at & 1)
            row = at if at < 6 else at + 1 if at < 8 else size - 15 + at
            col = size - 1 - at if at < 8 else 7 if at == 8 else 14 - at
            grid[row][8] = dark
            grid[8][col] = dark
        score = _penalty(grid)
        if best is None or score < best[0]:
            best = (score, grid)
    if best is None:
        raise RuntimeError("no mask was tried")
    return best[1]


def svg_data_url(text: str, *, margin: int = 4) -> str:
    """The QR code of ``text`` as an SVG data address (dark on white, so every camera reads it)."""
    rows = matrix(text)
    side = len(rows) + 2 * margin
    path = "".join(
        f"M{c + margin} {r + margin}h1v1h-1z"
        for r, row in enumerate(rows)
        for c, dark in enumerate(row)
        if dark
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side} {side}" '
        f'shape-rendering="crispEdges"><path fill="#fff" d="M0 0h{side}v{side}H0z"/>'
        f'<path d="{path}"/></svg>'
    )
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
