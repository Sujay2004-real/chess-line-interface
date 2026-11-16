"""Build the README's PNG cover and animated walkthrough from the actual app.

Install the documentation extra first: python -m pip install -e '.[docs]'.
These are app-rendered previews, not captures of a desktop terminal emulator.
"""

from __future__ import annotations

import asyncio
import base64
import io
from pathlib import Path

import resvg_py
from capture_demo import native_preview
from PIL import Image

from chess_line_interface.app import ChessApp
from chess_line_interface.game import GameSession
from chess_line_interface.time_controls import parse_control

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "docs" / "media"
BACKGROUND = "#101E16"
GOLD = "#E6B967"
CREAM = "#E5EBDD"
MONO = "Consolas" if Path("C:/Windows/Fonts/consola.ttf").exists() else "DejaVu Sans Mono"


def render_svg(source: str, width: int | None = None) -> Image.Image:
    data = resvg_py.svg_to_bytes(
        svg_string=source,
        width=width,
        monospace_family=MONO,
        font_family=MONO,
    )
    return Image.open(io.BytesIO(data)).convert("RGB")


def image_uri(image: Image.Image) -> str:
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode("ascii")


def cover(board: Image.Image) -> None:
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="660">
      <rect width="1600" height="660" rx="28" fill="{BACKGROUND}"/>
      <rect x="1" y="1" width="1598" height="658" rx="27" fill="none" stroke="#324B3B"/>
      <rect x="54" y="52" width="94" height="42" rx="8" fill="{GOLD}"/>
      <g font-family="monospace">
        <text x="101" y="82" text-anchor="middle" fill="{BACKGROUND}" font-size="28"
              font-weight="bold">CLI</text>
        <text x="170" y="81" fill="#9BB5A2" font-size="20" letter-spacing="3">v0.1.0</text>
        <text x="52" y="199" fill="{CREAM}" font-size="76" font-weight="bold">Chess Line</text>
        <text x="52" y="285" fill="{CREAM}" font-size="76" font-weight="bold">Interface.</text>
        <text x="56" y="354" fill="#B5C5B7" font-size="27">A friend. A board. Your terminal.</text>
        <text x="56" y="414" fill="{GOLD}" font-size="23"
              >PNG pieces / real clocks / local play</text>
        <rect x="54" y="468" width="755" height="69" rx="10" fill="#203428" stroke="#3B5543"/>
        <text x="80" y="512" fill="{GOLD}" font-size="25">&gt;</text>
        <text x="116" y="512" fill="{CREAM}" font-size="25">python play.py --time "3+2"</text>
        <text x="56" y="599" fill="#9BB5A2" font-size="19">WINDOWS / macOS / LINUX</text>
        <text x="540" y="599" fill="#9BB5A2" font-size="19">PYTHON 3.11+</text>
      </g>
      <rect x="903" y="53" width="554" height="554" rx="12" fill="#E2D9BC"/>
      <image href="{image_uri(board)}" x="908" y="58" width="544" height="544"/>
      <path d="M1500 58v544" stroke="#324B3B"/>
      <g fill="#9BB5A2" font-family="monospace" font-size="18" text-anchor="middle">
        <text x="1538" y="112">8</text><text x="1538" y="180">7</text>
        <text x="1538" y="248">6</text><text x="1538" y="316">5</text>
        <text x="1538" y="384">4</text><text x="1538" y="452">3</text>
        <text x="1538" y="520">2</text><text x="1538" y="588">1</text>
      </g>
    </svg>'''
    render_svg(svg).save(MEDIA / "cover.png", optimize=True)


def captioned(image: Image.Image, number: int, title: str) -> Image.Image:
    height = image.height + 72
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="{height}">
      <rect width="1280" height="{height}" fill="{BACKGROUND}"/>
      <image href="{image_uri(image)}" width="1280" height="{image.height}"/>
      <rect x="22" y="{image.height + 18}" width="34" height="34" rx="7" fill="{GOLD}"/>
      <g font-family="monospace">
        <text x="39" y="{image.height + 43}" text-anchor="middle" fill="{BACKGROUND}"
              font-size="22" font-weight="bold">{number}</text>
        <text x="74" y="{image.height + 43}" fill="{CREAM}" font-size="23">{title}</text>
        <text x="1257" y="{image.height + 43}" text-anchor="end" fill="#9BB5A2"
              font-size="17">APP-RENDERED PREVIEW</text>
      </g>
    </svg>'''
    return render_svg(svg)


async def capture_frame(app: ChessApp, pilot) -> Image.Image:
    artwork = app.query_one("#board-artwork")
    artwork.display = False
    await pilot.pause()
    surrounding_ui = app.export_screenshot()
    artwork.display = True
    await pilot.pause()
    return render_svg(native_preview(app, surrounding_ui), width=1280)


async def build() -> None:
    MEDIA.mkdir(exist_ok=True)
    elapsed = [0.0]
    game = GameSession(parse_control("3+2"), now=lambda: elapsed[0])
    app = ChessApp(game, show_setup=False, auto_save=False, renderer="sixel", color_theme="forest")
    frames: list[Image.Image] = []
    async with app.run_test(size=(120, 38)) as pilot:
        await pilot.pause()
        cover(app.query_one("#board-artwork").image)
        titles = [
            "Choose your pace. This is 3 + 2 blitz.",
            "F2 starts the clock when both players are ready.",
            "Click a piece to see its legal moves.",
            "Play e4. The clock passes to Black.",
            "Or type your move: e5, then Enter.",
            "Nf3. Moves appear on the score sheet.",
            "F5 flips the board for the other player.",
            "F3 opens replay. Step back through the game.",
        ]

        async def take(index: int) -> None:
            frames.append(captioned(await capture_frame(app, pilot), index + 1, titles[index]))

        await take(0)
        await pilot.press("f2")
        await take(1)
        board = app.query_one("#board")
        width, height = board.cell_width, board.cell_height
        await pilot.click(
            "#board", offset=(3 + 4 * width + width // 2, 1 + 6 * height + height // 2)
        )
        await take(2)
        elapsed[0] += 4
        await pilot.click(
            "#board", offset=(3 + 4 * width + width // 2, 1 + 4 * height + height // 2)
        )
        await take(3)
        elapsed[0] += 5
        app.query_one("#move-input").focus()
        await pilot.press("e", "5", "enter")
        await take(4)
        elapsed[0] += 3
        await pilot.press("N", "f", "3", "enter")
        assert [move.san for move in app.game.moves] == ["e4", "e5", "Nf3"]
        await take(5)
        frames[-1].save(MEDIA / "demo-still.png", optimize=True)
        await pilot.press("f5")
        await take(6)
        await pilot.press("f5", "f3", "ctrl+left")
        assert app.review_ply == 2
        await take(7)

    # Share one palette to prevent colors shimmering between otherwise identical frames.
    strip = Image.new("RGB", (320 * len(frames), 240))
    for index, frame in enumerate(frames):
        thumbnail = frame.copy()
        thumbnail.thumbnail((320, 240), Image.Resampling.LANCZOS)
        strip.paste(thumbnail, (index * 320, 0))
    palette = strip.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    encoded = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
    encoded[0].save(
        MEDIA / "demo.gif",
        save_all=True,
        append_images=encoded[1:],
        duration=[2200, 1600, 1800, 1600, 1600, 1800, 1700, 2500],
        loop=0,
        optimize=True,
    )
    for source, target in (("new-game.svg", "time-settings.png"), ("compact.svg", "compact.png")):
        rendered = render_svg((ROOT / "docs" / source).read_text(encoding="utf-8"))
        rendered.save(MEDIA / target, optimize=True)
    print(f"Built {len(frames)} demo frames, cover, and screenshots in {MEDIA}")


if __name__ == "__main__":
    asyncio.run(build())
