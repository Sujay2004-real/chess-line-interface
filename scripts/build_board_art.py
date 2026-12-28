"""Build the bundled piece and wood artwork.

Install the documentation extra first: python -m pip install -e '.[docs]'.
The pieces are the Cburnett vector drawings that python-chess ships. The carved set shapes and
lights them as wood; the flat set keeps the drawings as they are. The wood grain is generated.
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import chess
import chess.svg
import numpy as np
import resvg_py
from PIL import Image, ImageFilter

ASSETS = Path(__file__).resolve().parents[1] / "src" / "chess_line_interface" / "assets"
SIZE = 240  # Pixels per piece: sharp on a 4K display with a full-screen board.
SYMBOLS = "KQRBNPkqrbnp"


def file_name(symbol: str) -> str:
    return f"{'w' if symbol.isupper() else 'b'}{symbol.upper()}.png"


def drawing(symbol: str) -> Image.Image:
    source = chess.svg.piece(chess.Piece.from_symbol(symbol), size=SIZE)
    data = resvg_py.svg_to_bytes(svg_string=source, width=SIZE, height=SIZE)
    return Image.open(io.BytesIO(bytes(data))).convert("RGBA")


def channel(image: Image.Image) -> np.ndarray:
    return np.asarray(image, "float32") / 255


def grain(width: int, height: int, seed: int, rings: float) -> np.ndarray:
    """Wood grain along the x axis, from 0 (light) to 1 (dark)."""
    random = np.random.default_rng(seed)

    def noise(columns: int, rows: int) -> np.ndarray:
        cells = (random.random((rows, columns)) * 255).astype("uint8")
        return channel(Image.fromarray(cells).resize((width, height), Image.Resampling.BICUBIC))

    y = np.linspace(0, height / 90 * rings, height, dtype="float32")[:, None]
    warp = y * 5 + noise(3, 5) * 4 + noise(5, 9) * 1.1
    ring = (np.sin(warp * 2 * np.pi) * 0.5 + 0.5) ** 1.6
    fibre = noise(max(4, width // 60), max(8, int(height / 1.6)))
    pores = noise(max(4, width // 22), height) > 0.72
    return 0.42 * ring + 0.38 * fibre + 0.20 * pores


def carved(symbol: str) -> Image.Image:
    white = symbol.isupper()
    light_wood, dark_wood, inlay = (
        ("#EBCB94", "#D3A565", "#5A3817") if white else ("#3A2720", "#22150F", "#C99B62")
    )
    colors = [
        np.array([int(value[i : i + 2], 16) for i in (1, 3, 5)], "float32")
        for value in (light_wood, dark_wood, inlay)
    ]
    art = drawing(symbol)
    outline = art.getchannel("A")
    alpha, brightness = channel(outline), channel(art.convert("L"))
    engraving = (1 - brightness if white else brightness) * alpha * 0.77
    # Round the silhouette into a height map, then light it from the top left.
    height = np.sqrt(channel(outline.filter(ImageFilter.GaussianBlur(SIZE * 0.055))))
    height += 0.25 * channel(outline.filter(ImageFilter.GaussianBlur(SIZE * 0.02)))
    slope_y, slope_x = np.gradient(height * SIZE * 0.16)
    light = (slope_x * 0.55 + slope_y * 0.65 + 0.62) / np.sqrt(slope_x**2 + slope_y**2 + 1)
    shine = np.clip(light, 0, 1) ** 14 * (0.55 if white else 0.44)
    texture = grain(SIZE, SIZE, 5 if white else 9, 0.6)[..., None]
    wood = colors[0] + (colors[1] - colors[0]) * texture
    wood = wood * (0.62 + 0.62 * light)[..., None]
    wood = wood * (1 - engraving[..., None]) + colors[2] * engraving[..., None]
    wood += shine[..., None] * np.array([255, 238, 205], "float32")
    pixels = np.dstack([wood.clip(0, 255), alpha * 255]).astype("uint8")
    return Image.fromarray(pixels)


def main() -> None:
    records = {}
    for style, build in (("carved", carved), ("flat", drawing)):
        folder = ASSETS / "pieces" / style
        folder.mkdir(parents=True, exist_ok=True)
        for symbol in SYMBOLS:
            path = folder / file_name(symbol)
            build(symbol).save(path, optimize=True)
            records[f"{style}/{path.name}"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (ASSETS / "pieces" / "sources.json").write_text(
        json.dumps(
            {"source": f"python-chess {chess.__version__}, chess.svg.PIECES", "sha256": records},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (ASSETS / "wood").mkdir(exist_ok=True)
    for name, seed, rings in (("light", 11, 1.0), ("dark", 12, 1.0), ("frame", 3, 0.8)):
        # 128 stands for the theme's own color; the grain only makes it lighter or darker.
        texture = grain(1200, 800, seed, rings)
        shade = (128 + (texture.mean() - texture) * 150).clip(0, 255).astype("uint8")
        Image.fromarray(shade).save(ASSETS / "wood" / f"{name}.jpg", quality=88, optimize=True)
    print(f"Artwork saved in {ASSETS}")


if __name__ == "__main__":
    main()
