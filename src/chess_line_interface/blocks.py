"""Pictures made of colored block characters, for terminals that cannot show images."""

from __future__ import annotations

import os
import sys
from functools import lru_cache

from PIL import Image, ImageDraw
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual.color import Color

from .artwork import piece_png
from .themes import DEFAULT_THEME, ColorTheme

RGB = tuple[int, int, int]
# Quarters of a cell, by which of them show the foreground: 1 top left, 2 top right,
# 4 bottom left, 8 bottom right.
QUADRANTS = " ▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"
# The first quarter always shows the background, which leaves these ways to split a cell.
SPLITS = [bits for bits in range(2, 16, 2)]


def quadrants_supported(environ: dict[str, str] | None = None, system: str | None = None) -> bool:
    """The classic Windows console fonts have half blocks but no quarter blocks."""
    env = os.environ if environ is None else environ
    if (system or sys.platform) != "win32":
        return True
    return bool(env.get("WT_SESSION") or env.get("TERM_PROGRAM"))


def _mean(colors: list[RGB]) -> RGB:
    count = len(colors)
    return (
        sum(c[0] for c in colors) // count,
        sum(c[1] for c in colors) // count,
        sum(c[2] for c in colors) // count,
    )


def _error(colors: list[RGB], mean: RGB) -> int:
    return sum(
        (c[0] - mean[0]) ** 2 + (c[1] - mean[1]) ** 2 + (c[2] - mean[2]) ** 2 for c in colors
    )


@lru_cache(maxsize=16384)
def _best_quadrant(cell: tuple[RGB, RGB, RGB, RGB]) -> tuple[str, RGB, RGB]:
    """The character and two colors that come closest to four pixels."""
    if len(set(cell)) == 1:
        return " ", cell[0], cell[0]
    best = None
    for bits in SPLITS:
        front = [cell[i] for i in range(4) if bits >> i & 1]
        back = [cell[i] for i in range(4) if not bits >> i & 1]
        front_mean, back_mean = _mean(front), _mean(back)
        error = _error(front, front_mean) + _error(back, back_mean)
        if best is None or error < best[0]:
            best = (error, QUADRANTS[bits], front_mean, back_mean)
    assert best is not None
    return best[1:]


@lru_cache(maxsize=4096)
def _style(front: RGB, back: RGB) -> Style:
    return Style(
        color="#{:02x}{:02x}{:02x}".format(*front), bgcolor="#{:02x}{:02x}{:02x}".format(*back)
    )


def picture_rows(
    image: Image.Image, width: int, height: int, *, quadrants: bool | None = None
) -> list[list[Segment]]:
    """Reduce an image to rows of colored cells."""
    if quadrants is None:
        quadrants = quadrants_supported()
    across = 2 if quadrants else 1
    small = image.convert("RGB").resize((width * across, height * 2), Image.Resampling.LANCZOS)
    data = small.tobytes()
    stride = small.width * 3
    pixels = [
        [tuple(data[at : at + 3]) for at in range(y * stride, (y + 1) * stride, 3)]
        for y in range(small.height)
    ]
    rows = []
    for y in range(0, height * 2, 2):
        upper, lower = pixels[y], pixels[y + 1]
        row = []
        for x in range(width):
            if quadrants:
                cell = (upper[2 * x], upper[2 * x + 1], lower[2 * x], lower[2 * x + 1])
                character, front, back = _best_quadrant(cell)
            else:
                character, front, back = "▀", upper[x], lower[x]
            row.append(Segment(character, _style(front, back)))
        rows.append(row)
    return rows


@lru_cache(maxsize=1024)
def square_blocks(
    symbol: str,
    background: str,
    target: bool,
    width: int,
    height: int,
    *,
    palette: ColorTheme = DEFAULT_THEME,
) -> tuple[Text, ...]:
    """Draw one square as colored cells, with a corner letter naming its piece."""
    tile = Image.new("RGB", (width * 16, height * 32), background)
    if symbol:
        side = min(tile.size)
        piece = piece_png(symbol, palette.flat).resize((side, side), Image.Resampling.LANCZOS)
        tile.paste(piece, ((tile.width - side) // 2, (tile.height - side) // 2), piece)
    if target:
        draw = ImageDraw.Draw(tile)
        if symbol:
            draw.rectangle(
                (0, 0, tile.width - 1, tile.height - 1), outline=palette.target, width=12
            )
        else:
            x, y, reach = tile.width // 2, tile.height // 2, max(16, min(tile.size) // 7)
            draw.ellipse((x - reach, y - reach, x + reach, y + reach), fill=palette.target)
    rows = []
    for y, segments in enumerate(picture_rows(tile, width, height)):
        row = Text(no_wrap=True)
        for x, (character, style, _) in enumerate(segments):
            if symbol and (x, y) == (width - 1, height - 1):
                # At this resolution a small label distinguishes e.g. K/Q/B.
                character = symbol
                style = Style(color=piece_text_color(background), bgcolor=background, bold=True)
            row.append(character, style)
        rows.append(row)
    return tuple(rows)


@lru_cache(maxsize=64)
def piece_text_color(background: str) -> str:
    """Keep ASCII pieces and identity labels readable on any theme's squares."""
    return Color.parse(background).get_contrast_text(alpha=1).hex


# Three-row clock digits from half blocks, on a grid three wide and five high.
DIGITS = {
    "0": "111101101101111",
    "1": "010110010010111",
    "2": "111001111100111",
    "3": "111001111001111",
    "4": "101101111001001",
    "5": "111100111001111",
    "6": "111100111101111",
    "7": "111001001001001",
    "8": "111101111101111",
    "9": "111101111001111",
    ":": "01010",
    ".": "00001",
}


def big_digits(value: str) -> Text | None:
    """The value in tall digits, or None when it has characters without a tall form."""
    if any(character not in DIGITS for character in value):
        return None
    rows = ["", "", ""]
    for index, character in enumerate(value):
        pattern = DIGITS[character] + "000"
        width = len(DIGITS[character]) // 5
        for row in range(3):
            # A no-break space, because leading spaces would be lost when aligning right.
            gap = "\u00a0" if index else ""
            rows[row] += gap + "".join(
                "\u00a0▀▄█"[int(upper) + 2 * int(lower)]
                for upper, lower in zip(
                    pattern[2 * row * width : (2 * row + 1) * width],
                    pattern[(2 * row + 1) * width :][:width] if row < 2 else "000",
                    strict=False,
                )
            )
    return Text("\n".join(rows), no_wrap=True)
