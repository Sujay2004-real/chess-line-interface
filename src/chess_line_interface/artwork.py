"""Everything the game draws as a picture: the board, the clocks, and the title.

Colors come from the current theme. The bundled wood grain only makes them lighter or darker,
so every theme gets its own stained board from the same three textures.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from importlib.resources import files
from typing import Literal

import chess
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageOps

from .themes import DEFAULT_THEME, ColorTheme

Box = tuple[int, int, int, int]
Renderer = Literal["auto", "sixel", "kitty", "blocks"]
SERIF = "Spectral-SemiBold.ttf"
FRAME_SHARE = 0.058
SMOOTH = 4  # Shapes are drawn this much larger, then reduced, to smooth their edges.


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


def _asset(*path: str):
    return files("chess_line_interface").joinpath("assets", *path)


@lru_cache(maxsize=24)
def piece_png(symbol: str, flat: bool = False) -> Image.Image:
    """Load artwork through package resources, including in an installed wheel."""
    if symbol not in "KQRBNPkqrbnp" or not symbol:
        raise ValueError(f"Unknown piece: {symbol!r}")
    name = f"{'w' if symbol.isupper() else 'b'}{symbol.upper()}.png"
    with (
        _asset("pieces", "flat" if flat else "carved", name).open("rb") as stream,
        Image.open(stream) as original,
    ):
        return original.convert("RGBA")


@lru_cache(maxsize=4)
def _texture(name: str) -> Image.Image:
    with _asset("wood", f"{name}.jpg").open("rb") as stream, Image.open(stream) as original:
        return original.convert("L")


@lru_cache(maxsize=32)
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    with _asset("fonts", name).open("rb") as stream:
        return ImageFont.truetype(stream, size)


def shade(color: str, factor: float) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        *(max(0, min(255, round(value * factor))) for value in ImageColor.getrgb(color)[:3])
    )


def _stain(texture: Image.Image, color: str) -> Image.Image:
    return ImageOps.colorize(texture, black=shade(color, 0.62), mid=color, white=shade(color, 1.38))


def _fit(texture: Image.Image, width: int, height: int) -> Image.Image:
    return ImageOps.fit(texture, (width, height), Image.Resampling.BICUBIC)


def _lit(image: Image.Image, darkest: float = 0.72) -> Image.Image:
    """Darken away from a lamp above the top left corner's side."""
    width, height = image.size
    glow = Image.radial_gradient("L").resize((width * 2, height * 2))
    left, top = round(width * 0.64), round(height * 0.72)
    glow = glow.crop((left, top, left + width, top + height))
    glow = glow.point([round(255 - value * (1 - darkest)) for value in range(256)])
    return ImageChops.multiply(image, Image.merge("RGB", (glow, glow, glow)))


def _shape(width: int, height: int, draw) -> Image.Image:
    """Draw a mask with smooth edges. The callback gets the enlarged canvas and its scale."""
    mask = Image.new("L", (width * SMOOTH, height * SMOOTH), 0)
    draw(ImageDraw.Draw(mask), SMOOTH)
    return mask.resize((width, height), Image.Resampling.LANCZOS)


# The board


@dataclass(frozen=True)
class BoardView:
    """What the board shows. Two views can be compared to find the squares to redraw."""

    pieces: Mapping[chess.Square, str] = field(default_factory=dict)
    colors: Mapping[chess.Square, str] = field(default_factory=dict)
    targets: frozenset[chess.Square] = frozenset()
    cursor: chess.Square | None = None
    arrow: tuple[chess.Square, chess.Square] | None = None
    flipped: bool = False

    def changes(self, other: BoardView) -> set[chess.Square]:
        changed = {
            square
            for square in chess.SQUARES
            if self.pieces.get(square) != other.pieces.get(square)
            or self.colors.get(square) != other.colors.get(square)
        }
        changed |= self.targets ^ other.targets
        if self.cursor != other.cursor:
            changed |= {square for square in (self.cursor, other.cursor) if square is not None}
        if self.arrow != other.arrow:
            for arrow in (self.arrow, other.arrow):
                if arrow is not None:
                    changed |= _between(*arrow)
        return changed


def _between(start: chess.Square, end: chess.Square) -> set[chess.Square]:
    """Every square in the rectangle that the two squares span."""
    files = sorted((chess.square_file(start), chess.square_file(end)))
    ranks = sorted((chess.square_rank(start), chess.square_rank(end)))
    return {
        chess.square(file, rank)
        for file in range(files[0], files[1] + 1)
        for rank in range(ranks[0], ranks[1] + 1)
    }


class BoardPainter:
    """Draws a board at one pixel size in one theme, whole or in part."""

    def __init__(self, width: int, height: int, theme: ColorTheme = DEFAULT_THEME) -> None:
        self.width, self.height, self.theme = width, height, theme
        side = min(width, height)
        self.margin = max(2, round(side * FRAME_SHARE))
        self.square = max(1, (side - 2 * self.margin) // 8)
        self.x = (width - 8 * self.square) // 2
        self.y = (height - 8 * self.square) // 2
        self.pad = max(1, self.square // 5)  # How far a shadow reaches past its square.
        self._bases: dict[bool, Image.Image] = {}
        self._tiles: dict[tuple[chess.Square, str], Image.Image] = {}
        self._sprites: dict[str, Image.Image] = {}

    # Geometry

    def corner(self, square: chess.Square, flipped: bool) -> tuple[int, int]:
        file, rank = chess.square_file(square), chess.square_rank(square)
        column, row = (7 - file, rank) if flipped else (file, 7 - rank)
        return self.x + column * self.square, self.y + row * self.square

    def square_at(self, x: float, y: float, flipped: bool) -> chess.Square | None:
        column, row = math.floor((x - self.x) / self.square), math.floor((y - self.y) / self.square)
        if not (0 <= column < 8 and 0 <= row < 8):
            return None
        return chess.square(7 - column if flipped else column, row if flipped else 7 - row)

    def box(self, squares: Iterable[chess.Square], flipped: bool) -> Box:
        """The pixels to redraw when these squares change, including their shadows."""
        corners = [self.corner(square, flipped) for square in squares]
        return (
            max(0, min(x for x, _ in corners) - self.pad),
            max(0, min(y for _, y in corners) - self.pad),
            min(self.width, max(x for x, _ in corners) + self.square + self.pad),
            min(self.height, max(y for _, y in corners) + self.square + self.pad),
        )

    # Parts

    @cached_property
    def _woods(self) -> tuple[Image.Image, Image.Image]:
        size = (self.square * 6, self.square * 4)
        return _fit(_texture("dark"), *size), _fit(_texture("light"), *size)

    def _tile(self, square: chess.Square, color: str | None = None) -> Image.Image:
        """One square cut from its own part of the plank, in its usual or a highlight color."""
        file, rank, size = chess.square_file(square), chess.square_rank(square), self.square
        light = (file + rank) % 2 == 1
        color = color or (self.theme.light_square if light else self.theme.dark_square)
        key = (square, color)
        if key not in self._tiles:
            if self.theme.flat:
                tile = Image.new("RGB", (size, size), color)
            else:
                left = (file * 37 + rank * 59) % 101 * (size * 5) // 100
                top = (file * 71 + rank * 23) % 101 * (size * 3) // 100
                wood = self._woods[light].crop((left, top, left + size, top + size))
                tile = _stain(wood, shade(color, 0.95 + (file * 5 + rank * 3) % 7 / 70))
            self._tiles[key] = tile
        return self._tiles[key]

    def _base(self, flipped: bool) -> Image.Image:
        if flipped not in self._bases:
            self._bases[flipped] = self._draw_base(flipped)
        return self._bases[flipped]

    def _draw_base(self, flipped: bool) -> Image.Image:
        theme, margin, size = self.theme, self.margin, self.square * 8
        image = Image.new("RGB", (self.width, self.height), theme.background)
        left, top = self.x - margin, self.y - margin
        side = size + 2 * margin
        if theme.flat:
            frame = Image.new("RGB", (side, side), theme.frame)
        else:
            # The side rails run their grain upwards and meet the others in mitred corners.
            plank = _stain(_fit(_texture("frame"), side, side), theme.frame)
            frame = plank.copy()
            rails = Image.new("L", (side, side), 0)
            middle = side // 2
            draw = ImageDraw.Draw(rails)
            draw.polygon([(0, 0), (middle, middle), (0, side)], fill=255)
            draw.polygon([(side, 0), (middle, middle), (side, side)], fill=255)
            frame.paste(plank.transpose(Image.Transpose.ROTATE_90), (0, 0), rails)
        draw = ImageDraw.Draw(frame)
        draw.rectangle(
            (0, 0, side - 1, side - 1), outline=shade(theme.frame, 1.6), width=max(1, margin // 16)
        )
        step = max(1, margin // 9)
        for gap, color, thickness in ((3, theme.inlay, max(1, step // 2)), (1, "", step)):
            edge = margin - gap * step
            draw.rectangle(
                (edge, edge, side - edge - 1, side - edge - 1),
                outline=color or shade(theme.frame, 0.3),
                width=thickness,
            )
        image.paste(frame, (left, top))
        for square in chess.SQUARES:
            image.paste(self._tile(square), self.corner(square, flipped))
        if not theme.flat:
            image.paste(_lit(image.crop((left, top, left + side, top + side))), (left, top))
        self._draw_coordinates(image, flipped)
        return image

    def _draw_coordinates(self, image: Image.Image, flipped: bool) -> None:
        if self.margin < 9:
            return
        draw = ImageDraw.Draw(image)
        font = _font(SERIF, max(9, round(self.margin * 0.52)))
        far, half = round(self.margin * 0.60), self.square // 2
        for index in range(8):
            file = "hgfedcba"[index] if flipped else "abcdefgh"[index]
            rank = str(index + 1 if flipped else 8 - index)
            along = index * self.square + half
            for at, text in (
                ((self.x + along, self.y - far), file),
                ((self.x + along, self.y + 8 * self.square + far), file),
                ((self.x - far, self.y + along), rank),
                ((self.x + 8 * self.square + far, self.y + along), rank),
            ):
                draw.text(at, text, font=font, fill=self.theme.inlay, anchor="mm")

    def sprite(self, symbol: str) -> Image.Image:
        """A piece with its shadow, padded so the shadow is not cut off."""
        if symbol not in self._sprites:
            size, pad = self.square, self.pad
            inset = max(1, round(size * 0.03))
            piece = piece_png(symbol, self.theme.flat).resize(
                (max(1, size - 2 * inset),) * 2, Image.Resampling.LANCZOS
            )
            sprite = Image.new("RGBA", (size + 2 * pad,) * 2, (10, 5, 2, 0))
            if not self.theme.flat:
                shadow = Image.new("L", sprite.size, 0)
                shadow.paste(
                    piece.getchannel("A"), (pad + inset + size // 16, pad + inset + size // 13)
                )
                shadow = shadow.filter(ImageFilter.GaussianBlur(size / 24))
                sprite.putalpha(shadow.point([round(value * 0.6) for value in range(256)]))
            sprite.alpha_composite(piece, (pad + inset, pad + inset))
            self._sprites[symbol] = sprite
        return self._sprites[symbol]

    @cached_property
    def _dot(self) -> Image.Image:
        size = self.square
        return _shape(
            size,
            size,
            lambda draw, k: draw.ellipse(
                [size * k * share for share in (0.36, 0.36, 0.64, 0.64)], fill=235
            ),
        )

    @cached_property
    def _ring(self) -> Image.Image:
        size = self.square
        return _shape(
            size,
            size,
            lambda draw, k: draw.ellipse(
                [size * k * share for share in (0.045, 0.045, 0.955, 0.955)],
                outline=245,
                width=max(1, round(size * k * 0.075)),
            ),
        )

    @lru_cache(maxsize=4)  # noqa: B019 - painters are few and replaced on every resize.
    def _arrow(self, start: chess.Square, end: chess.Square, flipped: bool) -> Image.Image:
        half = self.square / 2
        (x1, y1), (x2, y2) = (
            (x + half, y + half)
            for x, y in (self.corner(square, flipped) for square in (start, end))
        )
        length = math.hypot(x2 - x1, y2 - y1)
        dx, dy = (x2 - x1) / length, (y2 - y1) / length
        thick, head = self.square * 0.085, self.square * 0.36
        x1, y1 = x1 + dx * half * 0.5, y1 + dy * half * 0.5
        neck_x, neck_y = x2 - dx * head, y2 - dy * head
        points = [
            (x1 - dy * thick, y1 + dx * thick),
            (neck_x - dy * thick, neck_y + dx * thick),
            (neck_x - dy * head * 0.6, neck_y + dx * head * 0.6),
            (x2, y2),
            (neck_x + dy * head * 0.6, neck_y - dx * head * 0.6),
            (neck_x + dy * thick, neck_y - dx * thick),
            (x1 + dy * thick, y1 - dx * thick),
        ]
        mask = Image.new("L", (self.width * 2, self.height * 2), 0)
        ImageDraw.Draw(mask).polygon([(x * 2, y * 2) for x, y in points], fill=215)
        return mask.resize((self.width, self.height), Image.Resampling.BOX)

    # Painting

    def paint(
        self,
        view: BoardView,
        box: Box | None = None,
        *,
        moving: Iterable[tuple[str, tuple[float, float]]] = (),
        hidden: Iterable[chess.Square] = (),
    ) -> Image.Image:
        """Draw the board, or only the pixels in ``box``. Moving pieces are drawn on top."""
        box = box or (0, 0, self.width, self.height)
        left, top, right, bottom = box
        size, pad, theme, hidden = self.square, self.pad, self.theme, set(hidden)
        canvas = self._base(view.flipped).crop(box)
        # From the top down, so that a shadow falls on the pieces below it.
        nearby = sorted(
            (y - top, x - left, square)
            for square in chess.SQUARES
            for x, y in (self.corner(square, view.flipped),)
            if x + size + pad > left and x - pad < right
            if y + size + pad > top and y - pad < bottom
        )
        for y, x, square in nearby:
            if square in view.colors:
                canvas.paste(self._tile(square, view.colors[square]), (x, y))
            if square == view.cursor:
                width = max(1, size // 18)
                ImageDraw.Draw(canvas).rectangle(
                    (x + 1, y + 1, x + size - 2, y + size - 2),
                    outline=theme.cursor_square,
                    width=width,
                )
            if square in view.targets:
                mark = self._ring if square in view.pieces else self._dot
                drop = max(1, size // 40)
                canvas.paste(shade(theme.frame, 0.4), (x + drop, y + drop), _faded(mark, 0.45))
                canvas.paste(theme.target, (x, y), mark)
        for y, x, square in nearby:
            if square in view.pieces and square not in hidden:
                sprite = self.sprite(view.pieces[square])
                canvas.paste(sprite, (x - pad, y - pad), sprite)
        if view.arrow is not None:
            mask = self._arrow(*view.arrow, view.flipped).crop(box)
            canvas.paste(theme.accent, (0, 0), mask)
        for symbol, (x, y) in moving:
            sprite = self.sprite(symbol)
            canvas.paste(sprite, (round(x) - pad - left, round(y) - pad - top), sprite)
        return canvas

    def sample(self) -> Image.Image:
        """A board with every piece and highlight, for choosing a palette."""
        theme = self.theme
        highlights = (
            theme.last_light,
            theme.last_dark,
            theme.selected_square,
            theme.check_square,
            theme.cursor_square,
            theme.accent,
        )
        colors = {
            chess.square(file, rank): color
            for rank, color in enumerate(highlights, start=1)
            for file in range(0, 8, 2)
        }
        start = {square: piece.symbol() for square, piece in chess.Board().piece_map().items()}
        return self.paint(
            BoardView(start, colors, frozenset(range(chess.A3, chess.H5 + 1)), chess.H4)
        )


def _faded(mask: Image.Image, strength: float) -> Image.Image:
    return mask.point([round(value * strength) for value in range(256)])


# The clocks


class ClockPainter:
    """A twin tournament clock. The hands reach twelve when a player's time runs out."""

    def __init__(self, width: int, height: int, theme: ColorTheme = DEFAULT_THEME) -> None:
        self.width, self.height, self.theme = width, height, theme
        self.radius = min(height * 0.44, width * 0.21)
        self._dials: dict[bool, Image.Image] = {}

    def dial_box(self, color: chess.Color) -> Box:
        x = round(self.width * (0.74 if color else 0.26))
        reach = math.ceil(self.radius * 1.08)
        y = self.height // 2
        return (
            max(0, x - reach),
            max(0, y - reach),
            min(self.width, x + reach),
            min(self.height, y + reach),
        )

    @cached_property
    def _case(self) -> Image.Image:
        width, height, theme = self.width, self.height, self.theme
        if theme.flat:
            wood = Image.new("RGB", (width, height), theme.panel)
        else:
            wood = _lit(_stain(_fit(_texture("frame"), width, height), shade(theme.frame, 1.2)))
        corner = height // 9
        body = _shape(
            width,
            height,
            lambda draw, k: draw.rounded_rectangle(
                (0, 0, width * k - 1, height * k - 1), corner * k, fill=255
            ),
        )
        edge = _shape(
            width,
            height,
            lambda draw, k: draw.rounded_rectangle(
                (k, k, width * k - k - 1, height * k - k - 1),
                corner * k,
                outline=200,
                width=max(k, height * k // 90),
            ),
        )
        image = Image.new("RGB", (width, height), theme.background)
        image.paste(wood, (0, 0), body)
        image.paste(shade(theme.inlay, 0.7), (0, 0), edge)
        return image

    def _dial(self, active: bool) -> Image.Image:
        """The still parts of a dial, drawn large because the hands are added at that size."""
        if active not in self._dials:
            theme, r = self.theme, self.radius * SMOOTH
            size = math.ceil(self.radius * 1.08) * 2 * SMOOTH
            center = size / 2
            image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            paper = theme.paper if active else shade(theme.paper, 0.80)
            for reach, color in (
                (1.06, theme.accent if active else shade(theme.inlay, 0.62)),
                (0.98, shade(theme.frame, 0.7)),
                (0.95, paper),
            ):
                reach *= r
                draw.ellipse(
                    (center - reach, center - reach, center + reach, center + reach), color
                )
            for minute in range(60):
                hour = minute % 5 == 0
                angle = minute * math.pi / 30
                x, y = math.sin(angle), -math.cos(angle)
                inner = 0.78 if hour else 0.86
                draw.line(
                    [center + v * r * reach for reach in (inner, 0.91) for v in (x, y)],
                    fill=theme.ink,
                    width=max(1, round(r * (0.035 if hour else 0.012))),
                )
                if hour and self.radius >= 40:
                    draw.text(
                        (center + x * r * 0.64, center + y * r * 0.64),
                        str(minute // 5 or 12),
                        font=_font(SERIF, round(r * 0.2)),
                        fill=theme.ink,
                        anchor="mm",
                    )
            self._dials[active] = image
        return self._dials[active]

    def paint_dial(self, color: chess.Color, seconds: float, active: bool) -> Image.Image:
        """One dial on its part of the case, exactly filling ``dial_box``."""
        box = self.dial_box(color)
        seconds = max(0, math.ceil(seconds))
        dial = self._dial(active).copy()
        draw, r, center = ImageDraw.Draw(dial), self.radius * SMOOTH, dial.width / 2

        def hand(turn: float, length: float, width: float, fill: str, tail: float) -> None:
            angle = -turn * 2 * math.pi
            x, y = math.sin(angle), -math.cos(angle)
            wide, tip = r * width, r * width * 0.35
            draw.polygon(
                [
                    (center - x * r * tail - y * wide, center - y * r * tail + x * wide),
                    (center + x * r * length - y * tip, center + y * r * length + x * tip),
                    (center + x * r * length + y * tip, center + y * r * length - x * tip),
                    (center - x * r * tail + y * wide, center - y * r * tail - x * wide),
                ],
                fill=fill,
            )

        hand(seconds / 43200, 0.48, 0.055, self.theme.ink, 0.12)
        hand(seconds / 3600, 0.76, 0.04, self.theme.ink, 0.12)
        hand(seconds / 60, 0.84, 0.014, "#B4342A", 0.2)
        hub = r * 0.07
        draw.ellipse(
            (center - hub, center - hub, center + hub, center + hub), shade(self.theme.inlay, 0.7)
        )
        size = dial.width // SMOOTH
        dial = dial.resize((size, size), Image.Resampling.LANCZOS)
        canvas = self._case.crop(box)
        at = ((canvas.width - size) // 2, (canvas.height - size) // 2)
        canvas.paste(dial, at, dial)
        return canvas

    def paint(
        self, seconds: Mapping[chess.Color, float], active: chess.Color | None
    ) -> Image.Image:
        image = self._case.copy()
        for color in chess.COLORS:
            dial = self.paint_dial(color, seconds[color], active == color)
            image.paste(dial, self.dial_box(color)[:2])
        return image


# The home screen


def title_picture(
    width: int, height: int, theme: ColorTheme = DEFAULT_THEME, *, title: bool = True
) -> Image.Image:
    """Six carved pieces on a shelf, over the game's name."""
    if theme.flat:
        image = Image.new("RGB", (width, height), theme.background)
    else:
        image = _lit(_stain(_fit(_texture("dark"), width, height), theme.frame), 0.35)
    shelf = height if not title else round(height * 0.66)
    size = min(round(shelf * 0.86), width // 7)
    painter = BoardPainter(size * 9, size * 9, theme)
    step = painter.square
    left = (width - step * 6) // 2
    draw = ImageDraw.Draw(image)
    if title:
        draw.line((left, shelf, left + step * 6, shelf), theme.inlay, max(1, height // 120))
    for index, symbol in enumerate("RNQkbp"):
        sprite = painter.sprite(symbol)
        at = (left + index * step - painter.pad, shelf - step - painter.pad)
        image.paste(sprite, at, sprite)
    if title:
        size = min(round(height * 0.17), width // 11)
        draw.text(
            (width // 2, round(height * 0.83)),
            "Chess Line Interface",
            font=_font(SERIF, max(8, size)),
            fill=theme.foreground,
            anchor="mm",
        )
    return image
