"""Export the actual text UI and an explicitly labeled native PNG board preview."""

import asyncio
import base64
import io
import os
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.pop("NO_COLOR", None)
os.environ["COLORTERM"] = "truecolor"

from PIL import Image  # noqa: E402
from terminal_svg import solid_borders  # noqa: E402
from textual.geometry import Region  # noqa: E402
from textual.screen import ModalScreen  # noqa: E402
from textual.widget import Widget  # noqa: E402
from textual.widgets import Input  # noqa: E402

from chess_line_interface.app import ChessApp  # noqa: E402
from chess_line_interface.game import GameSession  # noqa: E402
from chess_line_interface.time_controls import parse_control  # noqa: E402

DOCS = Path(__file__).resolve().parents[1] / "docs"


def screenshot(app: ChessApp) -> str:
    """Export the current screen as SVG with unbroken borders."""
    return solid_borders(app.export_screenshot())


def behind_dialog(app: ChessApp, image: Image.Image, region: Region) -> Image.Image:
    """Dim the board like the rest of the screen, and cut out the open dialog."""
    shade = app.screen.styles.background
    dimmed = Image.blend(
        image.convert("RGB"), Image.new("RGB", image.size, shade.rgb), shade.a
    ).convert("RGBA")
    dialog = app.screen.query_one(".dialog").region.intersection(region)
    across, down = image.width / region.width, image.height / region.height
    left, top = (dialog.x - region.x) * across, (dialog.y - region.y) * down
    hole = (left, top, left + dialog.width * across, top + dialog.height * down)
    dimmed.paste((0, 0, 0, 0), tuple(round(edge) for edge in hole))
    return dimmed


def native_preview(app: ChessApp, background_svg: str) -> str:
    """Include the actual image layer that Textual's SVG exporter cannot record.

    This is an app-rendered preview, not a screenshot of a terminal emulator.
    Layout comes from the mounted widgets; artwork comes from the image widget.
    """
    namespace = "http://www.w3.org/2000/svg"
    ET.register_namespace("", namespace)
    root = ET.fromstring(background_svg)
    terminal = next(
        element
        for element in root.iter(f"{{{namespace}}}g")
        if "clip-terminal" in element.get("clip-path", "")
    )
    lines = [
        element[0]
        for element in root.iter(f"{{{namespace}}}clipPath")
        if "-line-" in element.get("id", "")
    ]
    cell_width = float(lines[0].get("width")) / app.size.width
    cell_height = float(lines[1].get("y")) - float(lines[0].get("y"))
    artwork = app.main_query("#board-artwork", Widget)
    region = artwork.region
    image = artwork.image
    if isinstance(app.screen, ModalScreen):
        image = behind_dialog(app, image, region)
    data = io.BytesIO()
    image.save(data, format="PNG")
    ET.SubElement(
        terminal,
        f"{{{namespace}}}image",
        {
            "x": str(region.x * cell_width),
            "y": str(region.y * cell_height + float(lines[0].get("y"))),
            "width": str(region.width * cell_width),
            "height": str(region.height * cell_height),
            "preserveAspectRatio": "none",
            "href": "data:image/png;base64," + base64.b64encode(data.getvalue()).decode("ascii"),
        },
    )
    return ET.tostring(root, encoding="unicode")


async def capture(destination: Path = DOCS) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for size, filename, renderer in (
        ((120, 44), "board.svg", "blocks"),
        ((80, 24), "compact.svg", "blocks"),
        ((120, 44), "png-board.svg", "sixel"),
    ):
        elapsed = [0.0]
        game = GameSession(parse_control("blitz-5-3"), now=lambda elapsed=elapsed: elapsed[0])
        game.start()
        for move in ("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"):
            elapsed[0] += 6
            game.play(move)
        app = ChessApp(
            game, show_setup=False, auto_save=False, renderer=renderer, color_theme="forest"
        )
        async with app.run_test(size=size) as pilot:
            app.query_one("#move-input", Input).cursor_blink = False
            await pilot.pause()
            if renderer == "sixel":
                # Native graphics contain control bytes, which aren't valid SVG text.
                # Export the surrounding UI, then include the exact mounted image layer.
                artwork = app.query_one("#board-artwork")
                artwork.display = False
                await pilot.pause()
                background_svg = screenshot(app)
                artwork.display = True
                await pilot.pause()
                rendered = native_preview(app, background_svg)
            else:
                rendered = screenshot(app)
            (destination / filename).write_text(rendered, encoding="utf-8")
            if renderer == "sixel":
                app.query_one("#board-artwork").image.save(destination / "pieces-board.png")
            if size[0] == 120 and renderer == "blocks":
                await pilot.press("f4")
                await pilot.pause()
                (destination / "new-game.svg").write_text(screenshot(app), encoding="utf-8")
    print(f"Screenshots saved in {destination}")


if __name__ == "__main__":
    asyncio.run(capture())
