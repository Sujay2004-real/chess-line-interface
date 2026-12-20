"""Chess960 starting positions, saves, castling, and the optional Rust core."""

import json
import os

import chess
import pytest

from chess_line_interface import native
from chess_line_interface.formats import create_board
from chess_line_interface.game import GameSession
from chess_line_interface.storage import GameStore, load_game
from chess_line_interface.time_controls import parse_control

NATIVE_REQUIRED = bool(os.environ.get("CHESS_LINE_NATIVE_LIBRARY"))


@pytest.fixture
def python_backend(monkeypatch, tmp_path):
    monkeypatch.delenv("CHESS_LINE_NATIVE_LIBRARY", raising=False)
    monkeypatch.setattr(native, "tools_directory", lambda: tmp_path)
    assert native.backend_name() == "Python"


def chess960_game(position, time_source=None, **kwargs):
    clocks = {"now": time_source.now, "wall_now": time_source.wall_now} if time_source else {}
    return GameSession(
        parse_control("untimed"), variant="chess960", chess960_position=position, **clocks, **kwargs
    )


@pytest.mark.parametrize("position, rank", [(0, "BBQNNRKR"), (518, "RNBQKBNR"), (959, "RKRNNQBB")])
def test_python_fallback_builds_known_positions(python_backend, position, rank):
    board, index = create_board("chess960", chess960_position=position)
    assert index == position
    assert board.chess960
    assert board.board_fen().split("/")[-1] == rank
    assert board.board_fen().split("/")[0] == rank.lower()


def test_random_positions_are_valid(python_backend):
    for _ in range(20):
        board, index = create_board("chess960")
        assert 0 <= index < 960
        assert board.is_valid()
        assert board.chess960_pos() == index


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"variant": "atomic"}, "supported game format"),
        ({"variant": "chess960", "chess960_position": 960}, "0 to 959"),
        ({"variant": "chess960", "chess960_position": True}, "0 to 959"),
        ({"variant": "standard", "chess960_position": 4}, "only be used with"),
        ({"variant": "standard", "fen": 42}, "FEN string"),
        (
            {
                "variant": "chess960",
                "fen": chess.Board.from_chess960_pos(0).fen(),
                "chess960_position": 1,
            },
            "does not match",
        ),
    ],
)
def test_invalid_format_requests_are_rejected(kwargs, message):
    variant = kwargs.pop("variant")
    with pytest.raises(ValueError, match=message):
        create_board(variant, **kwargs)


def test_chess960_castling_uses_king_to_rook_moves(python_backend):
    # Position 518 is the standard setup, which makes the castling squares easy to read.
    game = chess960_game(518)
    game.start()
    for move in ["e4", "e5", "Nf3", "Nf6", "Bc4", "Bc5"]:
        game.play(move)
    game.play("e1h1")
    assert game.board.piece_at(chess.G1) == chess.Piece(chess.KING, chess.WHITE)
    assert game.board.piece_at(chess.F1) == chess.Piece(chess.ROOK, chess.WHITE)
    game.play("O-O")
    assert game.board.piece_at(chess.G8) == chess.Piece(chess.KING, chess.BLACK)


def test_chess960_games_survive_save_load_and_pgn(python_backend, time_source, tmp_path):
    game = chess960_game(42, time_source)
    game.start()
    game.play(next(iter(game.board.legal_moves)).uci())
    path = GameStore(tmp_path).save(game, "shuffle")
    data = json.loads(path.read_text())
    assert (data["schema"], data["variant"], data["chess960_position"]) == (2, "chess960", 42)
    loaded = load_game(path)
    assert loaded.variant == "chess960"
    assert loaded.chess960_position == 42
    assert loaded.board == game.board
    pgn = game.export_pgn()
    assert '[Variant "Chess960"]' in pgn
    assert f'[FEN "{game.root_fen}"]' in pgn


def test_schema_one_saves_still_load_as_standard_games(time_source, tmp_path):
    game = GameSession(parse_control("untimed"), now=time_source.now, wall_now=time_source.wall_now)
    game.start()
    game.play("e4")
    data = game.to_dict()
    data["schema"] = 1
    for key in ("variant", "chess960_position"):
        data.pop(key)
    path = tmp_path / "old.json"
    path.write_text(json.dumps(data))
    loaded = load_game(path)
    assert loaded.variant == "standard"
    assert loaded.computer is None
    assert [move.san for move in loaded.moves] == ["e4"]


def test_native_override_must_exist(monkeypatch, tmp_path):
    monkeypatch.setenv("CHESS_LINE_NATIVE_LIBRARY", str(tmp_path / "missing.so"))
    with pytest.raises(ValueError, match="does not exist"):
        native.backend_name()
    with pytest.raises(ValueError, match="does not exist"):
        native.chess960_rank(0)


def test_native_rank_rejects_invalid_positions():
    for value in (-1, 960, True, 1.0, "1"):
        with pytest.raises(ValueError, match="0 to 959"):
            native.chess960_rank(value)


@pytest.mark.skipif(
    not NATIVE_REQUIRED, reason="Set CHESS_LINE_NATIVE_LIBRARY to test the Rust core."
)
def test_rust_core_matches_python_chess_for_every_position():
    assert native.backend_name() == "Rust"
    for position in range(960):
        expected = chess.Board.from_chess960_pos(position).board_fen().split("/")[-1]
        assert native.chess960_rank(position) == expected
        board, index = create_board("chess960", chess960_position=position)
        assert index == position
        assert board.is_valid()
