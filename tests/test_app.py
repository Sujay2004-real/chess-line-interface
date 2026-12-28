import chess
import pytest
from textual.events import Key
from textual.widgets import Button, Input, Select

from chess_line_interface.app import ChessApp
from chess_line_interface.game import GameSession
from chess_line_interface.screens import NewGameScreen, PromotionScreen
from chess_line_interface.time_controls import ClockMode, parse_control
from chess_line_interface.widgets import ChessBoard


def app_for(time_source, tmp_path, spec="3+2", **kwargs):
    game = GameSession(
        parse_control(spec), now=time_source.now, wall_now=time_source.wall_now, **kwargs
    )
    return ChessApp(game, data_dir=tmp_path, show_setup=False, auto_save=False)


async def test_keyboard_game_review_branch_and_return(time_source, tmp_path):
    app = app_for(time_source, tmp_path)
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2", "e", "4", "enter", "e", "5", "enter")
        assert len(app.game.moves) == 2
        assert app.game.board.turn == chess.WHITE
        await pilot.press("f3", "ctrl+left")
        assert app.review_ply == 1
        assert not app.game.clock.running
        app.run_command("branch sicilian")
        app.make_move("c5")
        assert app.line == "sicilian"
        assert app.display_board.piece_at(chess.C5).color == chess.BLACK
        assert app.game.board.piece_at(chess.E5).color == chess.BLACK
        app.run_command("live")
        await pilot.press("f2")
        assert app.game.clock.running
        assert not app.studying


async def test_board_clicks_make_a_move_and_flipping_keeps_coordinates_correct(
    time_source, tmp_path
):
    app = app_for(time_source, tmp_path)
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2")
        board = app.query_one(ChessBoard)
        w, h = board.cell_width, board.cell_height
        await pilot.click("#board", offset=(3 + 4 * w + w // 2, 1 + 6 * h + h // 2))
        assert board.selected == chess.E2
        await pilot.click("#board", offset=(3 + 4 * w + w // 2, 1 + 4 * h + h // 2))
        assert app.game.moves[-1].san == "e4"
        await pilot.press("f5")
        await pilot.click("#board", offset=(3 + 3 * w + w // 2, 1 + 6 * h + h // 2))
        assert board.selected == chess.E7
        await pilot.click("#board", offset=(3 + 3 * w + w // 2, 1 + 4 * h + h // 2))
        assert app.game.moves[-1].san == "e5"


async def test_clock_expires_even_while_help_is_open(time_source, tmp_path):
    app = app_for(time_source, tmp_path, "1s+10")
    async with app.run_test(size=(100, 36)) as pilot:
        await pilot.press("f2", "f1")
        time_source.advance(2)
        app._tick()
        await pilot.pause()
        assert app.game.result.score == "0-1"
        assert app.game.clock.remaining[chess.WHITE] == 0


async def test_promotion_dialog_supports_underpromotion(time_source, tmp_path):
    app = app_for(time_source, tmp_path, fen="7k/P7/8/8/8/8/8/7K w - - 0 1")
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2")
        app.choose_square(ChessBoard.SquareChosen(chess.A7))
        app.choose_square(ChessBoard.SquareChosen(chess.A8))
        await pilot.pause()
        assert isinstance(app.screen, PromotionScreen)
        await pilot.press("n")
        assert app.game.board.piece_at(chess.A8).piece_type == chess.KNIGHT


async def test_new_game_form_validates_custom_control(time_source, tmp_path):
    app = app_for(time_source, tmp_path)
    async with app.run_test(size=(110, 42)) as pilot:
        await pilot.press("f4")
        await pilot.pause()  # Settle the Select's initial mount before changing its value.
        assert isinstance(app.screen, NewGameScreen)
        app.screen.query_one("#preset", Select).value = "rapid-15-10"
        await pilot.pause()
        assert app.screen.query_one("#time-spec", Input).value == "15+10"
        app.screen.query_one("#time-spec", Input).value = "invalid"
        await pilot.pause()
        assert app.screen.query_one("#start-game", Button).disabled
        app.screen.query_one("#time-spec", Input).value = "delay:3+2"
        await pilot.pause()
        await pilot.click("#start-game")
        assert app.game.control.mode == ClockMode.DELAY
        assert app.game.clock.running


@pytest.mark.parametrize("size", [(80, 24), (80, 30), (100, 38), (120, 44), (160, 50)])
async def test_board_and_input_fit_supported_terminal_sizes(time_source, tmp_path, size):
    app = app_for(time_source, tmp_path)
    async with app.run_test(size=size) as pilot:
        await pilot.pause()
        board = app.query_one("#board")
        move_input = app.query_one("#move-input")
        assert board.region.x >= 0
        assert board.region.right <= size[0]
        assert board.region.bottom <= move_input.region.y
        assert move_input.region.bottom <= size[1]
        for player in ("white", "black"):
            assert app.query_one(f"#{player}-clock").region.right <= size[0]


async def test_named_save_can_be_reloaded_and_exported(time_source, tmp_path):
    app = app_for(time_source, tmp_path)
    async with app.run_test(size=(100, 36)) as pilot:
        await pilot.press("f2", "e", "4", "enter")
        app.run_command("save evening")
        app.run_command("export evening")
        assert (tmp_path / "evening.json").exists()
        assert (tmp_path / "evening.pgn").exists()
        app.run_command("load evening")
        assert len(app.game.moves) == 1
        assert not app.game.clock.running


async def test_quit_saves_the_position_and_stops_the_local_clock(time_source, tmp_path):
    app = app_for(time_source, tmp_path)
    app.auto_save = True
    async with app.run_test(size=(100, 36)) as pilot:
        await pilot.press("f2", "e", "4", "enter", "ctrl+q")
        assert app._quit_requested
    from chess_line_interface.storage import load_game

    restored = load_game(tmp_path / "autosave.json")
    assert restored.moves[-1].san == "e4"
    assert not restored.clock.running


async def test_modal_does_not_allow_an_unrelated_game_action(time_source, tmp_path):
    app = app_for(time_source, tmp_path)
    async with app.run_test(size=(100, 36)) as pilot:
        await pilot.press("f2", "f1", "f4", "f2")
        assert type(app.screen).__name__ == "HelpScreen"
        assert app.game.clock.running


async def test_moves_typed_faster_than_the_app_responds_are_all_played(time_source, tmp_path):
    app = app_for(time_source, tmp_path)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press("f2")
        for character in "e4\re5\rNf3\r":
            app.post_message(Key("enter" if character == "\r" else character, character))
        for _ in range(100):
            if len(app.game.moves) == 3:
                break
            await pilot.pause(0.05)
        assert [move.san for move in app.game.moves] == ["e4", "e5", "Nf3"]
