"""Build the theme gallery and exact palette swatches from the application.

Requires the documentation extra: python -m pip install -e '.[docs]'.
The images are deterministic, app-rendered previews using the bundled artwork.
"""

from __future__ import annotations

import argparse
import asyncio
import xml.etree.ElementTree as ET
from pathlib import Path

from build_media import capture_frame, image_uri, render_svg, save
from capture_demo import screenshot
from PIL import Image
from textual.widgets import Input

from chess_line_interface.app import ChessApp
from chess_line_interface.game import GameSession
from chess_line_interface.screens import ThemeScreen
from chess_line_interface.themes import DEFAULT_THEME, THEMES, ColorTheme
from chess_line_interface.time_controls import parse_control

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "docs" / "media" / "themes"
SVG = "http://www.w3.org/2000/svg"
PALETTE_FIELDS = (
    ("Background", "background"),
    ("Surface", "surface"),
    ("Panel", "panel"),
    ("Text", "foreground"),
    ("Muted text", "muted"),
    ("Accent", "accent"),
    ("Accent text", "on_accent"),
    ("Border", "border"),
    ("Button", "button"),
    ("Button hover", "button_hover"),
    ("Error / low time", "error"),
    ("Light square", "light_square"),
    ("Dark square", "dark_square"),
    ("Selected square", "selected_square"),
    ("Last move: light", "last_light"),
    ("Last move: dark", "last_dark"),
    ("Cursor square", "cursor_square"),
    ("Check square", "check_square"),
    ("Legal target", "target"),
    ("Board frame", "frame"),
    ("Inlay", "inlay"),
    ("Score sheet", "paper"),
    ("Score sheet line", "paper_line"),
    ("Score sheet text", "ink"),
)


def text(
    parent: ET.Element,
    content: str,
    x: float,
    y: float,
    color: str,
    *,
    size: int = 14,
    bold: bool = False,
    anchor: str = "start",
) -> None:
    element = ET.SubElement(
        parent,
        f"{{{SVG}}}text",
        {
            "x": str(x),
            "y": str(y),
            "fill": color,
            "font-size": str(size),
            "font-weight": "bold" if bold else "normal",
            "text-anchor": anchor,
        },
    )
    element.text = content


def palette_svg() -> str:
    ET.register_namespace("", SVG)
    width, height = 1280, 1442
    root = ET.Element(
        f"{{{SVG}}}svg",
        {"width": str(width), "height": str(height), "viewBox": f"0 0 {width} {height}"},
    )
    ET.SubElement(root, f"{{{SVG}}}title").text = "All six Chess Line Interface color palettes"
    description = ET.SubElement(root, f"{{{SVG}}}desc")
    description.text = "Twenty-four labeled color swatches with hexadecimal values for each theme."
    ET.SubElement(
        root,
        f"{{{SVG}}}rect",
        {"width": str(width), "height": str(height), "fill": DEFAULT_THEME.background},
    )
    group = ET.SubElement(root, f"{{{SVG}}}g", {"font-family": "monospace"})
    text(group, "Theme color palettes", 24, 42, DEFAULT_THEME.accent, size=30, bold=True)
    text(
        group,
        "Every interface and board color / generated from themes.py",
        24,
        68,
        DEFAULT_THEME.foreground,
        size=16,
    )
    for index, theme in enumerate(THEMES):
        x, y = 24 + (index % 2) * 628, 90 + (index // 2) * 442
        card = ET.SubElement(group, f"{{{SVG}}}g")
        ET.SubElement(
            card,
            f"{{{SVG}}}rect",
            {
                "x": str(x),
                "y": str(y),
                "width": "604",
                "height": "418",
                "rx": "12",
                "fill": theme.background,
                "stroke": theme.border,
            },
        )
        text(card, theme.label, x + 20, y + 34, theme.accent, size=24, bold=True)
        text(
            card,
            "DARK" if theme.dark else "LIGHT",
            x + 584,
            y + 32,
            theme.muted,
            size=13,
            anchor="end",
        )
        text(card, f"--theme {theme.id}", x + 20, y + 56, theme.muted, size=13)
        for field_index, (label, field) in enumerate(PALETTE_FIELDS):
            sx = x + 20 + (field_index % 5) * 114
            sy = y + 72 + (field_index // 5) * 66
            value = getattr(theme, field)
            text(card, label, sx, sy + 12, theme.foreground, size=11)
            ET.SubElement(
                card,
                f"{{{SVG}}}rect",
                {
                    "x": str(sx),
                    "y": str(sy + 18),
                    "width": "106",
                    "height": "22",
                    "rx": "3",
                    "fill": value,
                    "stroke": theme.border,
                },
            )
            text(card, value, sx, sy + 56, theme.foreground, size=13)
    text(
        group,
        "Chess Line Interface / six coordinated themes",
        24,
        height - 20,
        DEFAULT_THEME.muted,
        size=14,
    )
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode")


def caption(image: Image.Image, theme: ColorTheme) -> Image.Image:
    root = ET.Element(
        f"{{{SVG}}}svg", {"width": str(image.width), "height": str(image.height + 64)}
    )
    ET.SubElement(
        root,
        f"{{{SVG}}}rect",
        {"width": "100%", "height": "100%", "fill": theme.background},
    )
    ET.SubElement(
        root,
        f"{{{SVG}}}image",
        {"width": str(image.width), "height": str(image.height), "href": image_uri(image)},
    )
    group = ET.SubElement(root, f"{{{SVG}}}g", {"font-family": "monospace"})
    text(group, theme.label, 24, image.height + 40, theme.accent, size=24, bold=True)
    text(
        group,
        f"APP-RENDERED PREVIEW / --theme {theme.id}",
        image.width - 24,
        image.height + 40,
        theme.muted,
        size=15,
        anchor="end",
    )
    return render_svg(ET.tostring(root, encoding="unicode"))


async def build(destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    palette = palette_svg()
    (destination / "palettes.svg").write_text(palette + "\n", encoding="utf-8")
    render_svg(palette).save(destination / "palettes.png", optimize=True)

    elapsed = [0.0]
    game = GameSession(parse_control("3+2"), now=lambda: elapsed[0])
    game.start()
    for seconds, move in ((4, "e4"), (5, "e5"), (3, "Nf3")):
        elapsed[0] += seconds
        game.play(move)
    position, remaining = game.board.fen(), game.clock.remaining.copy()
    app = ChessApp(game, show_setup=False, auto_save=False, renderer="sixel", color_theme="walnut")
    async with app.run_test(size=(120, 44)) as pilot:
        app.query_one("#move-input", Input).cursor_blink = False
        for theme in THEMES:
            app.apply_color_theme(theme.id)
            await pilot.pause()
            image = caption(await capture_frame(app, pilot), theme)
            save(image, destination / f"{theme.id}.png")
            assert game.board.fen() == position and game.clock.remaining == remaining

    # Text graphics let the normal SVG export capture the modal and its background together.
    picker = ChessApp(
        game, show_setup=False, auto_save=False, renderer="blocks", color_theme="parchment"
    )
    async with picker.run_test(size=(100, 36)) as pilot:
        picker.query_one("#move-input", Input).cursor_blink = False
        await pilot.press("f7")
        assert isinstance(picker.screen, ThemeScreen)
        render_svg(screenshot(picker), width=1280).save(destination / "picker.png", optimize=True)
        await pilot.press("escape")
    assert [move.san for move in game.moves] == ["e4", "e5", "Nf3"]
    assert game.board.fen() == position and game.clock.remaining == remaining
    print(f"Built six theme previews, palette SVG/PNG, and picker in {destination}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DESTINATION)
    args = parser.parse_args()
    asyncio.run(build(args.output_dir))


if __name__ == "__main__":
    main()
