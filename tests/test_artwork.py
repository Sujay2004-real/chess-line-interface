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
from chess_line_interface.artwork import piece_png
from chess_line_interface.game import GameSession
from chess_line_interface.picture import cell_pixels
from chess_line_interface.time_controls import parse_control
from chess_line_interface.widgets import ChessBoard

PIECE_SETS, KINDS = ("carved", "flat"), "KQRBNP"


def test_both_piece_sets_are_bundled_and_intact():
    resources = files("chess_line_interface").joinpath("assets", "pieces")
    hashes = json.loads(resources.joinpath("sources.json").read_text(encoding="utf-8"))["sha256"]
    names = {
        f"{style}/{color}{kind}.png" for style in PIECE_SETS for color in "wb" for kind in KINDS
    }
    assert set(hashes) == names
    assert len(set(hashes.values())) == 24
    for name, expected in hashes.items():
        asset = resources.joinpath(*name.split("/"))
        assert hashlib.sha256(asset.read_bytes()).hexdigest() == expected
        with asset.open("rb") as stream, Image.open(stream) as image:
            assert image.format == "PNG"
            assert image.getchannel("A").getextrema() == (0, 255)


@pytest.mark.parametrize("flat", [False, True])
@pytest.mark.parametrize("symbol", list("KQRBNPkqrbnp"))
def test_png_pieces_occupy_most_of_the_square(symbol, flat):
    piece = piece_png(symbol, flat)
    left, top, right, bottom = piece.getchannel("A").getbbox()
    assert bottom - top >= piece.height * 0.6
    assert abs((left + right) / 2 - piece.width / 2) < piece.width * 0.05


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
        cell_width, cell_height = cell_pixels()
        assert artwork.region == board.region  # The picture includes the frame.
        assert artwork.image.size == (
            artwork.size.width * cell_width,
            artwork.size.height * cell_height,
        )
        assert ready_images == [artwork.image]
        initial = artwork.image.copy()
        await pilot.press("f2")
        await pilot.click("#board", offset=board.square_offset(chess.E2))
        await pilot.pause()
        assert board.selected == chess.E2
        assert ImageChops.difference(initial, artwork.image).getbbox() is not None
        await pilot.click("#board", offset=board.square_offset(chess.E4))
        await pilot.pause()
        assert app.game.moves[-1].san == "e4"
        before_flip = artwork.image.copy()
        await pilot.press("f5")
        assert ImageChops.difference(before_flip, artwork.image).getbbox() is not None
        await pilot.click("#board", offset=board.square_offset(chess.E7))
        await pilot.pause()
        assert board.selected == chess.E7
        await pilot.click("#board", offset=board.square_offset(chess.E5))
        await pilot.pause()
        assert app.game.moves[-1].san == "e5"

        await pilot.press("f1")
        assert type(app.screen).__name__ == "HelpScreen"
        await pilot.press("escape", "f6")
        assert not artwork.display
        assert "r" in board.render().plain
        await pilot.press("f6")
        assert artwork.display
        for size in ((160, 50), (80, 24), (60, 30)):
            await pilot.resize_terminal(*size)
            await pilot.pause()
            assert artwork.region.area > 0
            screen = Region(0, 0, *size)
            assert artwork.region in screen
            entry = app.query_one("#move-input").region
            assert entry in screen
            assert not entry.overlaps(artwork.region)
            assert artwork.image.size[0] == artwork.size.width * cell_width


async def test_clock_ticks_keep_the_same_png_and_sixel_payload(tmp_path, time_source):
    game = GameSession(parse_control("3+2"), now=time_source.now)
    app = ChessApp(game, show_setup=False, auto_save=False, data_dir=tmp_path, renderer="sixel")
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2")
        await pilot.pause()
        image_widget = app.query_one("#board-artwork")
        image = image_widget.image
        strips = image_widget.render_lines(Region(0, 0, *image_widget.size))
        payload = "".join(segment.text for strip in strips for segment in strip)
        assert "\x1bP" in payload  # Actual Sixel graphics, not a text placeholder.
        assert "\x1b\\" in payload
        assert app.query_one("#clock-picture").image is not None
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
        assert set(text) & set("▀▄▌▐▖▗▘▝▞▚▙▛▜▟")
        assert all(symbol in text for symbol in "KQRBNPkqrbnp")
        await pilot.resize_terminal(80, 24)
        await pilot.pause()
        text = board.render().plain
        assert all(symbol in text for symbol in "KQRBNPkqrbnp")
        assert not board.region.overlaps(app.query_one("#move-input").region)
