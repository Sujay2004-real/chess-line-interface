"""Artwork delivery, native terminal redraws, and image-layer interaction."""

import asyncio
import hashlib
import json
from importlib.resources import files

import chess
import pytest
from PIL import Image, ImageChops
from textual.geometry import Region

from chess_line_interface.app import ChessApp
from chess_line_interface.artwork import piece_png, square_png
from chess_line_interface.game import GameSession
from chess_line_interface.time_controls import parse_control
from chess_line_interface.widgets import ChessBoard


def test_all_twelve_original_pngs_are_bundled_and_intact():
    resources = files("chess_line_interface").joinpath("assets", "pieces")
    manifest = json.loads(resources.joinpath("sources.json").read_text(encoding="utf-8"))
    assert len(manifest["files"]) == 12
    hashes = set()
    for record in manifest["files"]:
        asset = resources.joinpath(record["file"])
        digest = hashlib.sha256(asset.read_bytes()).hexdigest()
        assert digest == record["sha256"]
        hashes.add(digest)
        with asset.open("rb") as stream, Image.open(stream) as image:
            assert image.format == "PNG"
            assert image.size == (80, 80)
            assert image.getchannel("A").getextrema() == (0, 255)
    assert len(hashes) == 12


@pytest.mark.parametrize("symbol", list("KQRBNPkqrbnp"))
def test_png_pieces_occupy_most_of_the_square(symbol):
    bounds = piece_png(symbol).getchannel("A").getbbox()
    assert bounds is not None
    assert bounds[3] - bounds[1] >= 50
    tile = square_png(symbol, "#7F9B85")
    assert tile.mode == "RGB"
    assert tile.getpixel((0, 0)) == (127, 155, 133)
    assert ImageChops.difference(tile, Image.new("RGB", tile.size, "#7F9B85")).getbbox()


@pytest.mark.parametrize("renderer", ["sixel", "kitty"])
async def test_native_png_board_click_flip_modal_and_ascii(tmp_path, renderer):
    ready = asyncio.Event()
    ready_images = []

    def on_ready():
        ready_images.append(app.query_one("#board-artwork").image)
        ready.set()

    app = ChessApp(
        show_setup=False,
        auto_save=False,
        data_dir=tmp_path,
        renderer=renderer,
        on_ready=on_ready,
    )
    async with app.run_test(size=(120, 44)) as pilot:
        await asyncio.wait_for(ready.wait(), timeout=5)
        await pilot.pause()
        board = app.query_one(ChessBoard)
        artwork = app.query_one("#board-artwork")
        assert artwork.region == Region(
            board.region.x + 3,
            board.region.y + 1,
            board.cell_width * 8,
            board.cell_height * 8,
        )
        assert artwork.image is not None
        assert ready_images == [artwork.image]
        initial = artwork.image.copy()
        w, h = board.cell_width, board.cell_height

        await pilot.press("f2")
        await pilot.click("#board", offset=(3 + 4 * w + w // 2, 1 + 6 * h + h // 2))
        await pilot.pause()
        assert board.selected == chess.E2
        assert ImageChops.difference(initial, artwork.image).getbbox() is not None
        await pilot.click("#board", offset=(3 + 4 * w + w // 2, 1 + 4 * h + h // 2))
        await pilot.pause()
        assert app.game.moves[-1].san == "e4"
        before_flip = artwork.image.copy()
        await pilot.press("f5")
        assert ImageChops.difference(before_flip, artwork.image).getbbox() is not None
        await pilot.click("#board", offset=(3 + 3 * w + w // 2, 1 + 6 * h + h // 2))
        await pilot.pause()
        assert board.selected == chess.E7
        await pilot.click("#board", offset=(3 + 3 * w + w // 2, 1 + 4 * h + h // 2))
        await pilot.pause()
        assert app.game.moves[-1].san == "e5"

        await pilot.press("f1")
        assert type(app.screen).__name__ == "HelpScreen"
        await pilot.press("escape", "f6")
        assert not artwork.display
        assert "r" in board.render().plain
        await pilot.press("f6")
        assert artwork.display

        async def settle(cell_height):
            # A resize lays out the screen first, then the board inside it: two passes.
            for _ in range(100):
                await pilot.pause(0.02)
                if artwork.region.height == 8 * board.cell_height == 8 * cell_height:
                    return

        await pilot.resize_terminal(160, 50)
        await settle(4)
        assert board.cell_height == 4
        assert artwork.region.height == board.cell_height * 8
        assert artwork.region.bottom < app.query_one("#move-input").region.y
        await pilot.resize_terminal(80, 24)
        await settle(2)
        assert board.cell_height == 2
        assert artwork.region.height == 16
        assert artwork.region.bottom < app.query_one("#move-input").region.y


async def test_clock_ticks_keep_the_same_png_and_sixel_payload(tmp_path, time_source):
    game = GameSession(parse_control("3+2"), now=time_source.now)
    app = ChessApp(game, show_setup=False, auto_save=False, data_dir=tmp_path, renderer="sixel")
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2")
        await pilot.pause()
        image_widget = app.query_one("#board-artwork")
        image = image_widget.image
        pixels = image_widget.children[0]
        assert pixels.region.size == image_widget.region.size
        strips = pixels.render_lines(Region(0, 0, pixels.size.width, pixels.size.height))
        payload = "".join(segment.text for strip in strips for segment in strip)
        assert "\x1bP" in payload  # Actual Sixel graphics, not a text placeholder.
        assert "\x1b\\" in payload
        time_source.advance(1)
        app._tick()
        await pilot.pause()
        assert image_widget.image is image
        assert game.clock.remaining[chess.WHITE] == 179


async def test_text_fallback_is_colored_artwork_with_piece_labels(tmp_path):
    app = ChessApp(show_setup=False, auto_save=False, data_dir=tmp_path, renderer="blocks")
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.pause()
        board = app.query_one(ChessBoard)
        text = board.render().plain
        assert "▀" in text
        assert all(symbol in text for symbol in "KQRBNPkqrbnp")
        await pilot.resize_terminal(80, 24)
        await pilot.pause()
        text = board.render().plain
        assert all(symbol in text for symbol in "KQRBNPkqrbnp")
        assert board.region.bottom < app.query_one("#move-input").region.y
