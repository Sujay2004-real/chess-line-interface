"""Stockfish opponent: configuration, the UCI bridge, and automatic play in the app."""

import json
import sys
from pathlib import Path

import chess
import chess.engine
import pytest

from chess_line_interface import engine as engine_module
from chess_line_interface.app import ChessApp
from chess_line_interface.engine import ComputerOpponent, Stockfish, find_stockfish
from chess_line_interface.game import GameSession
from chess_line_interface.storage import GameStore, load_game
from chess_line_interface.time_controls import parse_control

FAKE_ENGINE = Path(__file__).parent / "fixtures" / "fake_uci.py"


@pytest.fixture
def fake_engine(monkeypatch):
    """Run the scripted UCI engine through this Python, on every platform."""
    original = chess.engine.popen_uci
    extra: list[str] = []

    async def popen_uci(command, **kwargs):
        return await original([sys.executable, str(FAKE_ENGINE), *extra], **kwargs)

    monkeypatch.setattr(chess.engine, "popen_uci", popen_uci)
    return extra


def computer_game(time_source, side=chess.BLACK, spec="untimed", **kwargs):
    game = GameSession(
        parse_control(spec),
        computer=ComputerOpponent(side, "easy"),
        now=time_source.now,
        wall_now=time_source.wall_now,
        **kwargs,
    )
    return game


@pytest.mark.parametrize(
    "side, difficulty", [(1, "easy"), (None, "easy"), (True, "impossible"), (False, 3)]
)
def test_computer_opponent_rejects_invalid_settings(side, difficulty):
    with pytest.raises(ValueError):
        ComputerOpponent(side, difficulty)


def test_computer_opponent_round_trips_and_rejects_bad_saves():
    opponent = ComputerOpponent(chess.WHITE, "hard")
    assert opponent.color == "White"
    assert ComputerOpponent.from_dict(opponent.to_dict()) == opponent
    assert ComputerOpponent.from_dict(None) is None
    assert ComputerOpponent.from_dict({"side": "black"}).difficulty == "normal"
    for value in ({"side": "red"}, [], "white", {"side": "white", "difficulty": "max"}):
        with pytest.raises(ValueError):
            ComputerOpponent.from_dict(value)


def test_find_stockfish_uses_path_or_validates_an_explicit_file(tmp_path, monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: None)
    assert find_stockfish() is None
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: str(tmp_path / "sf"))
    assert find_stockfish() == (tmp_path / "sf").absolute()
    with pytest.raises(ValueError, match="Not a Stockfish executable"):
        find_stockfish(tmp_path / "missing")
    with pytest.raises(ValueError, match="Not a Stockfish executable"):
        find_stockfish(tmp_path)


def test_computer_games_name_the_engine_and_limit_formats(time_source):
    game = computer_game(time_source, chess.WHITE)
    assert game.players == {chess.WHITE: "Stockfish", chess.BLACK: "Black"}
    assert game.computer_turn
    with pytest.raises(ValueError, match="Standard chess"):
        computer_game(time_source, variant="chess960", chess960_position=0)
    with pytest.raises(ValueError, match="correspondence"):
        computer_game(time_source, spec="correspondence:1d")


def test_humans_cannot_move_draw_or_claim_for_the_engine(time_source):
    game = computer_game(time_source)
    game.start()
    game.play("e4")
    assert game.computer_turn
    with pytest.raises(ValueError, match="not Stockfish's"):
        game.claim_draw()
    with pytest.raises(ValueError, match="not available against Stockfish"):
        game.offer_draw()


def test_resigning_against_the_engine_always_resigns_the_human(time_source):
    game = computer_game(time_source)
    game.start()
    game.play("e4")
    game.resign()  # Stockfish (Black) is to move, but White, the human, resigns.
    assert game.result.reason == "White resigned"


def test_saves_keep_the_computer_opponent(time_source, tmp_path):
    game = computer_game(time_source, chess.WHITE)
    path = GameStore(tmp_path).save(game, "versus")
    data = json.loads(path.read_text())
    assert data["computer"] == {"side": "white", "difficulty": "easy"}
    assert load_game(path).computer == ComputerOpponent(chess.WHITE, "easy")


async def test_stockfish_bridge_returns_a_legal_move(fake_engine):
    stockfish = Stockfish(Path("fake"))
    board = chess.Board()
    board.push_san("e4")
    try:
        move = await stockfish.move(board, "easy", game_id="test", available_seconds=0.01)
        assert move == chess.Move.from_uci("a7a5")
        assert move in board.legal_moves
    finally:
        stockfish.close()


async def test_stockfish_bridge_rejects_engines_without_skill_levels(fake_engine):
    fake_engine.append("--no-skill")
    stockfish = Stockfish(Path("fake"))
    try:
        with pytest.raises(chess.engine.EngineError, match="skill levels"):
            await stockfish.move(chess.Board(), "normal", game_id="test")
    finally:
        stockfish.close()


async def test_app_plays_the_engine_reply_automatically(fake_engine, time_source, tmp_path):
    game = computer_game(time_source, chess.BLACK, spec="3+2")
    app = ChessApp(
        game, data_dir=tmp_path, show_setup=False, auto_save=False, stockfish=Path("fake")
    )
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2", "e", "4", "enter")
        for _ in range(100):
            if len(app.game.moves) == 2:
                break
            await pilot.pause(0.05)
        assert [move.san for move in app.game.moves] == ["e4", "a5"]
        assert not app.game.computer_turn


async def test_app_pauses_with_a_message_when_stockfish_is_missing(time_source, tmp_path):
    game = computer_game(time_source, chess.WHITE)
    app = ChessApp(game, data_dir=tmp_path, show_setup=False, auto_save=False)
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2")
        await pilot.pause()
        assert not app.game.moves
        assert not app.game.clock.running
