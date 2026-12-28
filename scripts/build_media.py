"""Build every README and guide image, including the demo recording, from the actual app.

Install the documentation extra first: python -m pip install -e '.[docs]'.
The analysis scenes need Stockfish on PATH, or pass --stockfish PATH.
Pass --output-dir PATH to write a copy elsewhere instead of updating docs/.
These are app-rendered previews, not captures of a desktop terminal emulator.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
from collections.abc import Callable
from html import escape
from pathlib import Path

import resvg_py
from capture_demo import DOCS, capture, native_preview, screenshot
from PIL import Image
from textual.widget import Widget
from textual.widgets import Input

from chess_line_interface import __version__
from chess_line_interface.analysis_widgets import GameReviewScreen
from chess_line_interface.app import ChessApp
from chess_line_interface.engine import MISSING_ENGINE, find_stockfish
from chess_line_interface.game import GameSession
from chess_line_interface.storage import load_game
from chess_line_interface.time_controls import parse_control

EXAMPLE_GAME = DOCS.parent / "examples" / "opera-game.pgn"
EVALUATION_DEPTH = 16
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


def cover(board: Image.Image, destination: Path) -> None:
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="660">
      <rect width="1600" height="660" rx="28" fill="{BACKGROUND}"/>
      <rect x="1" y="1" width="1598" height="658" rx="27" fill="none" stroke="#324B3B"/>
      <rect x="54" y="52" width="94" height="42" rx="8" fill="{GOLD}"/>
      <g font-family="monospace">
        <text x="101" y="82" text-anchor="middle" fill="{BACKGROUND}" font-size="28"
              font-weight="bold">CLI</text>
        <text x="170" y="81" fill="#9BB5A2" font-size="20" letter-spacing="3">v{__version__}</text>
        <text x="52" y="199" fill="{CREAM}" font-size="76" font-weight="bold">Chess Line</text>
        <text x="52" y="285" fill="{CREAM}" font-size="76" font-weight="bold">Interface.</text>
        <text x="56" y="354" fill="#B5C5B7" font-size="27">A friend. A board. Your terminal.</text>
        <text x="56" y="414" fill="{GOLD}" font-size="23"
              >PNG pieces / real clocks / local play</text>
        <rect x="54" y="468" width="755" height="69" rx="10" fill="#203428" stroke="#3B5543"/>
        <text x="80" y="512" fill="{GOLD}" font-size="25">&gt;</text>
        <text x="116" y="512" fill="{CREAM}" font-size="25">chess-line --time "3+2"</text>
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
    render_svg(svg).save(destination / "cover.png", optimize=True)


def captioned(image: Image.Image, number: int, title: str) -> Image.Image:
    height = image.height + 72
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="{height}">
      <rect width="1280" height="{height}" fill="{BACKGROUND}"/>
      <image href="{image_uri(image)}" width="1280" height="{image.height}"/>
      <rect x="22" y="{image.height + 18}" width="34" height="34" rx="7" fill="{GOLD}"/>
      <g font-family="monospace">
        <text x="39" y="{image.height + 43}" text-anchor="middle" fill="{BACKGROUND}"
              font-size="22" font-weight="bold">{number}</text>
        <text x="74" y="{image.height + 43}" fill="{CREAM}" font-size="23">{escape(title)}</text>
        <text x="1257" y="{image.height + 43}" text-anchor="end" fill="#9BB5A2"
              font-size="17">APP-RENDERED PREVIEW</text>
      </g>
    </svg>'''
    return render_svg(svg)


async def capture_frame(app: ChessApp, pilot) -> Image.Image:
    artwork = app.main_query("#board-artwork", Widget)
    artwork.display = False
    await pilot.pause()
    surrounding_ui = screenshot(app)
    artwork.display = True
    await pilot.pause()
    return render_svg(native_preview(app, surrounding_ui), width=1280)


class Recorder:
    """Drive the app and keep a captioned, timed frame after each visible change."""

    def __init__(self) -> None:
        self.elapsed = [0.0]
        self.frames: list[Image.Image] = []
        self.durations: list[int] = []
        self.scene = 0
        self.title = ""

    def drive(self, app: ChessApp, pilot) -> None:
        self.app, self.pilot = app, pilot

    def caption(self, title: str) -> None:
        self.scene += 1
        self.title = title

    async def show(self, milliseconds: int) -> None:
        """Record the current screen for this long."""
        self.app.refresh_status()
        frame = await capture_frame(self.app, self.pilot)
        self.frames.append(captioned(frame, self.scene, self.title))
        self.durations.append(milliseconds)

    async def wait_for(self, ready: Callable[[], bool], seconds: int = 90) -> None:
        """Wait for Stockfish without recording anything."""
        async with asyncio.timeout(seconds):
            while not ready():
                await self.pilot.pause(0.05)

    async def evaluated(self) -> None:
        """Wait for a settled evaluation of the position on the board."""
        await self.wait_for(
            lambda: (
                self.app.evaluation is not None and self.app.evaluation.depth >= EVALUATION_DEPTH
            )
        )

    async def think(self, seconds: int) -> None:
        """Let the game clock run, recording each second at double speed."""
        for _ in range(seconds):
            self.elapsed[0] += 1
            await self.show(500)

    async def press(self, *keys: str, hold: int = 1200) -> None:
        await self.pilot.press(*keys)
        await self.show(hold)

    async def enter_move(self, move: str) -> None:
        self.app.query_one("#move-input").focus()
        for character in move:
            await self.press(character, hold=180)
        await self.press("enter", hold=900)

    async def click_square(self, column: int, row: int, hold: int = 1000) -> None:
        """Click a square, counted from the top left of the unflipped board."""
        board = self.app.query_one("#board")
        width, height = board.cell_width, board.cell_height
        offset = (3 + column * width + width // 2, 1 + row * height + height // 2)
        await self.pilot.click("#board", offset=offset)
        await self.show(hold)

    def save(self, path: Path) -> None:
        # Share one palette to prevent colors shimmering between otherwise identical frames.
        strip = Image.new("RGB", (320 * len(self.frames), 240))
        for index, frame in enumerate(self.frames):
            thumbnail = frame.copy()
            thumbnail.thumbnail((320, 240), Image.Resampling.LANCZOS)
            strip.paste(thumbnail, (index * 320, 0))
        palette = strip.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
        encoded = [
            frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in self.frames
        ]
        encoded[0].save(
            path,
            save_all=True,
            append_images=encoded[1:],
            duration=self.durations,
            loop=0,
            optimize=True,
        )


async def record_demo(media: Path, stockfish: Path) -> Recorder:
    """Record the walkthrough. Add a scene here when a new feature belongs in the demo."""
    demo = Recorder()
    game = GameSession(parse_control("3+2"), now=lambda: demo.elapsed[0])
    app = ChessApp(game, show_setup=False, auto_save=False, renderer="sixel", color_theme="forest")
    async with app.run_test(size=(120, 38)) as pilot:
        app.query_one("#move-input", Input).cursor_blink = False
        await pilot.pause()
        cover(app.query_one("#board-artwork").image, media)
        demo.drive(app, pilot)

        demo.caption("Choose your pace. This is 3 + 2 blitz.")
        await demo.show(1500)
        demo.caption("F2 starts the clock when both players are ready.")
        await demo.press("f2", hold=600)
        await demo.think(2)
        demo.caption("Click a piece to see its legal moves.")
        await demo.click_square(4, 6)
        await demo.click_square(4, 4, hold=800)
        demo.caption("Or type your move, then press Enter.")
        await demo.think(2)
        await demo.enter_move("e5")
        await demo.think(1)
        await demo.enter_move("Nf3")
        assert [move.san for move in app.game.moves] == ["e4", "e5", "Nf3"]
        demo.frames[-1].save(media / "demo-still.png", optimize=True)
        await demo.think(2)
        await demo.enter_move("Nc6")
        demo.caption("F5 flips the board for the other player.")
        await demo.press("f5", hold=1600)
        await demo.press("f5", hold=600)
        demo.caption("F3 opens replay. Step back through the game.")
        await demo.press("f3", hold=900)
        for ply in (3, 2, 1):
            await demo.press("ctrl+left", hold=700)
            assert app.review_ply == ply

    app = ChessApp(
        load_game(EXAMPLE_GAME),
        show_setup=False,
        auto_save=False,
        renderer="sixel",
        color_theme="forest",
        stockfish=stockfish,
    )
    async with app.run_test(size=(120, 38)) as pilot:
        app.query_one("#move-input", Input).cursor_blink = False
        await pilot.pause()
        demo.drive(app, pilot)
        demo.caption("F10 shows who is winning and the best move.")
        await pilot.press("f10")
        for ply in (17, 18, 19):
            app._enter_review(ply)
            await demo.evaluated()
            await demo.show(1300)
        demo.frames[-1].save(media / "analysis.png", optimize=True)
        demo.caption("Ctrl+R reviews the whole game and finds the mistakes.")
        await pilot.press("ctrl+r")
        await demo.wait_for(lambda: isinstance(app.screen, GameReviewScreen))
        await demo.show(3000)
        demo.frames[-1].save(media / "game-review.png", optimize=True)
    demo.save(media / "demo.gif")
    return demo


async def build(docs: Path, stockfish: Path) -> None:
    # build_theme_media imports this module's rendering helpers.
    from build_theme_media import build as build_themes

    media = docs / "media"
    media.mkdir(parents=True, exist_ok=True)
    await capture(docs)
    for name in ("board", "compact", "new-game", "png-board"):
        rendered = render_svg((docs / f"{name}.svg").read_text(encoding="utf-8"))
        rendered.save(docs / f"{name}.png", optimize=True)
        if name in ("compact", "new-game"):
            target = "time-settings" if name == "new-game" else name
            rendered.save(media / f"{target}.png", optimize=True)
    demo = await record_demo(media, stockfish)
    await build_themes(media / "themes")
    seconds = sum(demo.durations) / 1000
    print(f"Built the cover, screenshots, and a {seconds:.0f}-second demo in {docs}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DOCS, help="default: docs/")
    parser.add_argument("--stockfish", type=Path, help="Stockfish executable (default: from PATH)")
    args = parser.parse_args()
    stockfish = find_stockfish(args.stockfish)
    if stockfish is None:
        parser.error(MISSING_ENGINE)
    asyncio.run(build(args.output_dir, stockfish))


if __name__ == "__main__":
    main()
