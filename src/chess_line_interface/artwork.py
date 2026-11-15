"""Bundled PNG artwork and a readable fallback for text-only terminals."""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files
from typing import Literal

from PIL import Image, ImageDraw, ImageOps
from rich.style import Style
from rich.text import Text

Renderer = Literal["auto", "sixel", "kitty", "blocks"]


@lru_cache(maxsize=12)
def piece_png(symbol: str) -> Image.Image:
    """Load artwork through package resources, including in an installed wheel."""
    if symbol not in "KQRBNPkqrbnp":
        raise ValueError(f"Unknown piece: {symbol!r}")
    name = f"{'w' if symbol.isupper() else 'b'}{symbol.upper()}.png"
    source = files("chess_line_interface").joinpath("assets", "pieces", name)
    with source.open("rb") as stream, Image.open(stream) as original:
        # Trim only the set's outer transparent margin, keeping relative piece sizes.
        return original.convert("RGBA").crop((4, 4, 76, 76))


@lru_cache(maxsize=512)
def square_png(
    symbol: str,
    background: str,
    target: bool = False,
    width: int = 96,
    height: int = 96,
) -> Image.Image:
    """Composite a square before terminal scaling, avoiding black alpha backgrounds."""
    tile = Image.new("RGBA", (width, height), background)
    if symbol:
        padding = max(1, round(min(width, height) * 0.04))
        piece = ImageOps.contain(
            piece_png(symbol),
            (width - padding * 2, height - padding * 2),
            Image.Resampling.LANCZOS,
        )
        tile.alpha_composite(piece, ((width - piece.width) // 2, (height - piece.height) // 2))
    if target:
        draw = ImageDraw.Draw(tile)
        if symbol:
            inset = max(2, round(min(width, height) * 0.04))
            draw.rounded_rectangle(
                (inset, inset, width - inset - 1, height - inset - 1),
                radius=inset * 2,
                outline="#374E3F",
                width=max(2, inset),
            )
        else:
            radius = max(2, round(min(width, height) * 0.085))
            x, y = width // 2, height // 2
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill="#526D58")
    return tile.convert("RGB")


@lru_cache(maxsize=512)
def square_blocks(
    symbol: str, background: str, target: bool, width: int, height: int
) -> tuple[Text, ...]:
    """Render the same PNG as colored half blocks, with a corner identity label."""
    tile = square_png(symbol, background, target).resize(
        (width, height * 2), Image.Resampling.LANCZOS
    )
    rows = []
    for y in range(height):
        row = Text()
        for x in range(width):
            upper = tile.getpixel((x, y * 2))
            lower = tile.getpixel((x, y * 2 + 1))
            if symbol and y == height - 1 and x == width - 1:
                # At terminal pixel resolution a small label distinguishes e.g. K/Q/B.
                row.append(
                    symbol,
                    Style(color="#FFFFFF" if symbol.isupper() else "#14251A", bgcolor=background),
                )
            else:
                row.append(
                    "▀",
                    Style(
                        color="#{:02x}{:02x}{:02x}".format(*upper),
                        bgcolor="#{:02x}{:02x}{:02x}".format(*lower),
                    ),
                )
        rows.append(row)
    return tuple(rows)


def resolve_renderer(requested: Renderer = "auto") -> str:
    """Probe before Textual takes stdin; headless use deliberately chooses color blocks."""
    from textual_image._terminal import get_cell_size
    from textual_image.renderable import Image as AutoImage
    from textual_image.renderable import SixelImage, TGPImage

    get_cell_size()
    if requested != "auto":
        return requested
    if AutoImage is SixelImage:
        return "sixel"
    if AutoImage is TGPImage:
        return "kitty"
    return "blocks"


def image_widget(renderer: str):
    """Use the library's Textual widgets so image clipping and modal screens work."""
    from textual_image.widget import SixelImage, TGPImage

    image_type = SixelImage if renderer == "sixel" else TGPImage
    return image_type(id="board-artwork")
