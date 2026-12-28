"""A Sixel encoder that keeps one palette, so small changes stay cheap and colors stay put.

General encoders choose colors for each image. Redrawing one square would then shift its
colors against the rest of the board, and every change would need the whole board again.
"""

from __future__ import annotations

import re

from PIL import Image

COLORS = 128  # Enough for wood grain; more only slows terminals down.
BAND = 6  # A Sixel character holds six pixels, one above another.
END = "\x1b\\"

_RUN = re.compile(rb"(.)\1{3,}", re.DOTALL)
_PRINTABLE = bytes((63 + (value & 63)) for value in range(256))
# For each color and row in a band, a table that turns matching pixels into that row's bit.
_MASKS = [
    [bytes((1 << row) if value == color else 0 for value in range(256)) for row in range(BAND)]
    for color in range(COLORS)
]


def make_palette(sample: Image.Image) -> Image.Image:
    """Choose the colors for every image that will be drawn over or beside the sample."""
    return sample.convert("RGB").quantize(COLORS, method=Image.Quantize.MEDIANCUT)


def to_palette(image: Image.Image, palette: Image.Image) -> Image.Image:
    return image.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE)


def _compress(match: re.Match[bytes]) -> bytes:
    return b"!%d%b" % (match.end() - match.start(), match.group(1))


def _encode_band(rows: list[bytes], width: int) -> bytes:
    parts = []
    for color in sorted(set().union(*rows)):
        bits = 0
        for row, pixels in enumerate(rows):
            if color in pixels:
                bits |= int.from_bytes(pixels.translate(_MASKS[color][row]), "little")
        cells = bits.to_bytes(width, "little").rstrip(b"\0").translate(_PRINTABLE)
        parts.append(b"#%d%b" % (color, _RUN.sub(_compress, cells)))
    return b"$".join(parts)


def encode_bands(image: Image.Image, first: int = 0, last: int | None = None) -> list[bytes]:
    """Encode a palette image's bands, optionally only a range of them."""
    width, height = image.size
    data = image.tobytes()
    count = -(-height // BAND)
    return [
        _encode_band(
            [
                data[y * width : (y + 1) * width]
                for y in range(band * BAND, min(height, (band + 1) * BAND))
            ],
            width,
        )
        for band in range(first, count if last is None else min(count, last))
    ]


def assemble(image: Image.Image, bands: list[bytes]) -> str:
    """Join encoded bands into one complete Sixel sequence."""
    colors = image.getpalette() or []
    registers = b"".join(
        b"#%d;2;%d;%d;%d" % (index, *(round(v * 100 / 255) for v in colors[at : at + 3]))
        for index, at in enumerate(range(0, min(len(colors), COLORS * 3), 3))
    )
    # P2=1 leaves pixels below the image alone when its height is not a multiple of six.
    header = b'\x1bP0;1;0q"1;1;%d;%d' % image.size
    return (header + registers + b"-".join(bands)).decode("ascii") + END


def encode(image: Image.Image) -> str:
    return assemble(image, encode_bands(image))
