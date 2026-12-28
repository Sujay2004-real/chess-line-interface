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
import os
from collections.abc import Callable
from html import escape
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

import chess
import resvg_py
from capture_demo import DOCS, capture, native_preview
from PIL import Image
from textual.widgets import Input

from chess_line_interface import __version__
from chess_line_interface.analysis_widgets import GameReviewScreen
from chess_line_interface.app import ChessApp
from chess_line_interface.engine import MISSING_ENGINE, find_stockfish
from chess_line_interface.game import GameSession
from chess_line_interface.picture import Picture
from chess_line_interface.screens import HomeScreen
from chess_line_interface.storage import GameStore, load_game
from chess_line_interface.themes import DEFAULT_THEME
from chess_line_interface.time_controls import parse_control

EXAMPLE_GAME = DOCS.parent / "examples" / "opera-game.pgn"
EVALUATION_DEPTH = 16
MENU_TIME = 1_798_000_000  # When the game on the menu was saved.
THEME = DEFAULT_THEME
BACKGROUND, PANEL, LINE = THEME.background, THEME.panel, THEME.border
GOLD, CREAM, MUTED = THEME.accent, THEME.foreground, THEME.muted
FONT = files("chess_line_interface").joinpath("assets", "fonts", "Spectral-SemiBold.ttf")
MONO = "Consolas" if Path("C:/Windows/Fonts/consola.ttf").exists() else "DejaVu Sans Mono"


def render_svg(source: str, width: int | None = None) -> Image.Image:
    data = resvg_py.svg_to_bytes(
        svg_string=source,
        width=width,
        monospace_family=MONO,
        font_family=MONO,
        font_files=[str(FONT)],
    )
    return Image.open(io.BytesIO(data)).convert("RGB")


def image_uri(image: Image.Image) -> str:
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode("ascii")


def save(image: Image.Image, path: Path) -> None:
    """Write a PNG with 256 colors, which keeps wood grain at a third of the size."""
    image.quantize(colors=256, method=Image.Quantize.MEDIANCUT).save(path, optimize=True)


def cover(board: Image.Image, destination: Path) -> None:
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="660">
      <rect width="1600" height="660" rx="28" fill="{BACKGROUND}"/>
      <rect x="1" y="1" width="1598" height="658" rx="27" fill="none" stroke="{LINE}"/>
      <rect x="54" y="52" width="94" height="42" rx="8" fill="{GOLD}"/>
      <g font-family="monospace">
        <text x="101" y="82" text-anchor="middle" fill="{BACKGROUND}" font-size="28"
              font-weight="bold">CLI</text>
        <text x="170" y="81" fill="{MUTED}" font-size="20" letter-spacing="3">v{__version__}</text>
        <g font-family="Spectral SemiBold, Spectral" font-weight="600" font-size="98">
          <text x="50" y="205" fill="{CREAM}">Chess Line</text>
          <text x="50" y="300" fill="{CREAM}">Interface</text>
        </g>
        <text x="56" y="366" fill="{CREAM}" font-size="27">A friend. A board. Your terminal.</text>
        <text x="56" y="418" fill="{GOLD}" font-size="23"
              >Carved pieces / real clocks / local play</text>
        <rect x="54" y="468" width="755" height="69" rx="10" fill="{PANEL}" stroke="{LINE}"/>
        <text x="80" y="512" fill="{GOLD}" font-size="25">&gt;</text>
        <text x="116" y="512" fill="{CREAM}" font-size="25">chess-line --time "3+2"</text>
        <text x="56" y="599" fill="{MUTED}" font-size="19">WINDOWS / macOS / LINUX</text>
        <text x="540" y="599" fill="{MUTED}" font-size="19">PYTHON 3.11+</text>
      </g>
      <image href="{image_uri(board)}" x="938" y="30" width="600" height="600"/>
    </svg>'''
    save(render_svg(svg), destination / "cover.png")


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
        <text x="1257" y="{image.height + 43}" text-anchor="end" fill="{MUTED}"
              font-size="17">APP-RENDERED PREVIEW</text>
      </g>
    </svg>'''
    return render_svg(svg)


async def capture_frame(app: ChessApp, pilot) -> Image.Image:
    return render_svg(await native_preview(app, pilot), width=1280)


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

    async def click_square(self, square: chess.Square, hold: int = 1000) -> None:
        board = self.app.query_one("#board")
        await self.pilot.click("#board", offset=board.square_offset(square))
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
    app = ChessApp(game, show_setup=False, auto_save=False, renderer="sixel", color_theme="walnut")
    async with app.run_test(size=(120, 44)) as pilot:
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
        await demo.click_square(chess.E2)
        await demo.click_square(chess.E4, hold=800)
        demo.caption("Or type your move, then press Enter.")
        await demo.think(2)
        await demo.enter_move("e5")
        await demo.think(1)
        await demo.enter_move("Nf3")
        assert [move.san for move in app.game.moves] == ["e4", "e5", "Nf3"]
        save(demo.frames[-1], media / "demo-still.png")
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
        color_theme="walnut",
        stockfish=stockfish,
    )
    async with app.run_test(size=(120, 44)) as pilot:
        app.query_one("#move-input", Input).cursor_blink = False
        await pilot.pause()
        demo.drive(app, pilot)
        demo.caption("F10 shows who is winning and the best move.")
        await pilot.press("f10")
        for ply in (17, 18, 19):
            app._enter_review(ply)
            await demo.evaluated()
            await demo.show(1300)
        save(demo.frames[-1], media / "analysis.png")
        demo.caption("Ctrl+R reviews the whole game and finds the mistakes.")
        await pilot.press("ctrl+r")
        await demo.wait_for(lambda: isinstance(app.screen, GameReviewScreen))
        await demo.show(3000)
        save(demo.frames[-1], media / "game-review.png")
    demo.save(media / "demo.gif")
    return demo


async def capture_menu(media: Path) -> None:
    """The menu at launch, with a game to resume."""
    with TemporaryDirectory() as folder:
        store = GameStore(Path(folder))
        elapsed = [0.0]
        game = GameSession(parse_control("blitz-5-3"), "Alice", "Bob", now=lambda: elapsed[0])
        game.start()
        for move in ("e4", "e5", "Nf3", "Nc6", "Bc4"):
            elapsed[0] += 9
            game.play(move)
        store.save(game)
        os.utime(store.autosave, (MENU_TIME, MENU_TIME))
        app = ChessApp(data_dir=Path(folder), renderer="sixel", color_theme="walnut")
        async with app.run_test(size=(120, 44)) as pilot:
            async with asyncio.timeout(10):
                while not (
                    isinstance(app.screen, HomeScreen) and app.screen.query_one(Picture).image
                ):
                    await pilot.pause(0.05)
            save(await capture_frame(app, pilot), media / "menu.png")


async def build(docs: Path, stockfish: Path) -> None:
    # build_theme_media imports this module's rendering helpers.
    from build_theme_media import build as build_themes

    media = docs / "media"
    media.mkdir(parents=True, exist_ok=True)
    await capture(docs)
    await capture_menu(media)
    for name in ("board", "compact", "new-game", "png-board"):
        rendered = render_svg((docs / f"{name}.svg").read_text(encoding="utf-8"))
        save(rendered, docs / f"{name}.png")
        if name in ("compact", "new-game"):
            target = "time-settings" if name == "new-game" else name
            save(rendered, media / f"{target}.png")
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
