"""Theme previews, board redraws, and preferences across application launches."""

import json

import chess
import pytest
from PIL import ImageColor
from textual.widgets import Input, OptionList

from chess_line_interface.app import ChessApp
from chess_line_interface.game import GameSession
from chess_line_interface.screens import ThemeScreen
from chess_line_interface.storage import GameStore, load_game
from chess_line_interface.themes import THEMES, get_color_theme
from chess_line_interface.time_controls import parse_control
from chess_line_interface.widgets import ChessBoard


@pytest.mark.parametrize("renderer", ["blocks", "sixel", "kitty"])
async def test_themes_recolor_the_app_but_keep_the_wooden_board_and_the_game(
    tmp_path, time_source, renderer
):
    game = GameSession(parse_control("3+2"), now=time_source.now, wall_now=time_source.wall_now)
    app = ChessApp(game, data_dir=tmp_path, show_setup=False, auto_save=False, renderer=renderer)
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2", "e", "4", "enter")
        board = app.query_one(ChessBoard)
        board.selected = chess.E7
        app.query_one("#move-input", Input).value = "Nf"
        position = game.board.fen()
        remaining = game.clock.remaining.copy()
        image_widget = app.query_one("#board-artwork") if board.native_images else None

        looks = set()
        for theme in THEMES:
            previous_palette = board.palette
            previous_image = image_widget.image if image_widget else None
            app.run_command(f"theme {theme.id}")
            await pilot.pause()

            assert app.palette == board.palette == theme
            assert app.screen.styles.background.hex == theme.background
            assert app.query_one("#score-sheet").palette == theme
            if image_widget:
                # The same board in every theme, on that theme's background.
                picture = board.board_png()
                x, y = board._painter.x, board._painter.y
                size = board._painter.square * 8
                looks.add(picture.crop((x, y, x + size, y + size)).tobytes())
                assert picture.getpixel((0, 0)) == ImageColor.getrgb(theme.background)
            assert board.selected == chess.E7
            assert app.query_one("#move-input", Input).value == "Nf"
            assert game.board.fen() == position
            assert len(game.moves) == 1
            assert game.clock.remaining == remaining
            assert game.clock.running and game.clock.active == chess.BLACK
            if image_widget and previous_palette != theme:
                assert image_widget.image is not previous_image

        assert len(looks) == (1 if image_widget else 0)
        await pilot.press("f6")
        assert board.ascii_pieces
        assert all(symbol in board.render().plain for symbol in "KQRBNPkqrbnp")


@pytest.mark.parametrize("size, confirmation", [((80, 24), "enter"), ((120, 44), "button")])
async def test_picker_previews_cancels_and_remembers_a_confirmed_choice(
    tmp_path, time_source, size, confirmation
):
    store = GameStore(tmp_path)
    store.save_theme("plum")
    game = GameSession(parse_control("3+2"), now=time_source.now, wall_now=time_source.wall_now)
    app = ChessApp(game, data_dir=tmp_path, show_setup=False, auto_save=False)
    async with app.run_test(size=size) as pilot:
        await pilot.press("f2", "e", "4", "enter", "f7")
        assert isinstance(app.screen, ThemeScreen)
        options = app.screen.query_one("#theme-list", OptionList)
        assert options.highlighted == options.get_option_index("plum")
        dialog = app.screen.query_one("#theme-dialog")
        assert dialog.region.right <= size[0] and dialog.region.bottom <= size[1]
        assert app.screen.query_one("#apply-theme").region.bottom <= dialog.region.bottom

        await pilot.press("up")
        assert app.palette.id == "midnight"
        assert store.load_theme() == "plum"
        time_source.advance(3)
        app._tick()
        await pilot.press("f2")  # An unrelated game action stays blocked by the modal.
        assert game.clock.running and game.clock.remaining[chess.BLACK] == 177
        await pilot.press("escape")
        assert app.palette.id == "plum"
        assert store.load_theme() == "plum"

        await pilot.press("f7", "down")
        assert app.palette.id == "parchment"
        if confirmation == "enter":
            await pilot.press("enter")
        else:
            await pilot.click("#apply-theme")
        assert app.screen is app._game_screen
        assert store.load_theme() == "parchment"
        assert game.board.piece_at(chess.E4).piece_type == chess.PAWN

    restored = ChessApp(data_dir=tmp_path, show_setup=False, auto_save=False)
    assert restored.palette.id == "parchment"
    overridden = ChessApp(data_dir=tmp_path, color_theme="forest", auto_save=False)
    assert overridden.palette.id == "forest"
    assert store.load_theme() == "parchment"


@pytest.mark.parametrize("preferences", ["not JSON", '{"schema": 1, "theme": "missing"}', "[]"])
def test_unreadable_preferences_fall_back_and_do_not_replace_named_games(tmp_path, preferences):
    store = GameStore(tmp_path)
    game = GameSession(parse_control("untimed"))
    save = store.save(game, "settings")
    store.preferences.parent.mkdir()
    store.preferences.write_text(preferences, encoding="utf-8")
    app = ChessApp(data_dir=tmp_path, show_setup=False, auto_save=False)
    assert app.palette.id == "walnut"
    assert load_game(save).id == game.id
    assert json.loads(save.read_text(encoding="utf-8"))["schema"] == 2


async def test_preference_write_failure_keeps_the_selected_theme_usable(tmp_path, monkeypatch):
    app = ChessApp(data_dir=tmp_path, show_setup=False, auto_save=False)

    def cannot_save(name):
        raise OSError("read-only directory")

    monkeypatch.setattr(app.store, "save_theme", cannot_save)
    async with app.run_test(size=(100, 38)) as pilot:
        app.run_command("theme high-contrast")
        await pilot.pause()
        assert app.palette == get_color_theme("high-contrast")
        assert app.query_one("#activity").has_class("activity-error")
        await pilot.press("f2", "e", "4", "enter")
        assert app.game.moves[-1].san == "e4"
