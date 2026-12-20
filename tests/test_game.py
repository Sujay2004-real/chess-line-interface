import io
import json

import chess
import chess.pgn
import pytest

from chess_line_interface.game import GameSession
from chess_line_interface.storage import GameStore, load_game
from chess_line_interface.time_controls import parse_control


def game_for(time_source, spec="untimed", **kwargs):
    game = GameSession(
        parse_control(spec), now=time_source.now, wall_now=time_source.wall_now, **kwargs
    )
    game.start()
    return game


def test_san_and_coordinate_moves_and_illegal_move_clock(time_source):
    game = game_for(time_source, "1")
    game.play("e4")
    game.play("e7e5")
    time_source.advance(4)
    with pytest.raises(ValueError, match="not legal"):
        game.play("e5")
    assert game.board.turn == chess.WHITE
    assert len(game.moves) == 2
    assert game.clock.remaining[chess.WHITE] == 56


@pytest.mark.parametrize("move", ["--", "0000", "Z0", "@@@@"])
def test_null_moves_are_not_legal_player_input(time_source, move):
    game = game_for(time_source)
    with pytest.raises(ValueError):
        game.play(move)
    assert not game.moves


def test_checkmate_stops_both_clocks(time_source):
    game = game_for(time_source, "3+2")
    for move in ["f3", "e5", "g4", "Qh4#"]:
        time_source.advance(2)
        game.play(move)
    assert game.result.score == "0-1"
    assert game.result.reason == "Checkmate"
    assert not game.clock.running
    remaining = game.clock.remaining.copy()
    time_source.advance(100)
    game.tick()
    assert game.clock.remaining == remaining


def test_flag_fall_rejects_late_move(time_source):
    game = game_for(time_source, "1s+10")
    time_source.advance(2)
    with pytest.raises(ValueError):
        game.play("e4")
    assert game.result.score == "0-1"
    assert len(game.moves) == 0


def test_timeout_draw_when_opponent_cannot_mate(time_source):
    game = game_for(time_source, "1s", fen="7k/8/8/8/8/8/R7/K7 w - - 0 1")
    time_source.advance(2)
    game.tick()
    assert game.result.score == "1/2-1/2"


def test_castling_en_passant_and_underpromotion(time_source):
    game = game_for(time_source, fen="r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    game.play("0-0")
    assert game.board.king(chess.WHITE) == chess.G1
    assert game.board.piece_at(chess.F1).piece_type == chess.ROOK
    game = game_for(time_source)
    for move in ["e4", "a6", "e5", "d5", "exd6"]:
        game.play(move)
    assert game.board.piece_at(chess.D5) is None
    assert game.board.piece_at(chess.D6).color == chess.WHITE
    game = game_for(time_source, fen="7k/P7/8/8/8/8/8/7K w - - 0 1")
    game.play("a8=N")
    assert game.board.piece_at(chess.A8).piece_type == chess.KNIGHT


def test_threefold_requires_claim_and_intended_move_is_explicit(time_source):
    game = game_for(time_source)
    for move in ["Nf3", "Nf6", "Ng1", "Ng8", "Nf3", "Nf6", "Ng1"]:
        game.play(move)
    assert game.result is None
    with pytest.raises(ValueError, match="No draw"):
        game.claim_draw()
    game.claim_draw("Ng8")
    assert game.result.score == "1/2-1/2"
    assert len(game.moves) == 7


def test_fivefold_repetition_is_automatic(time_source):
    game = game_for(time_source)
    for move in ["Nf3", "Nf6", "Ng1", "Ng8"] * 4:
        game.play(move)
    assert game.result.reason == "Fivefold repetition"


def test_draw_offer_must_be_accepted_by_opponent(time_source):
    game = game_for(time_source)
    with pytest.raises(ValueError, match="initial move"):
        game.offer_draw()
    game.play("e4")
    with pytest.raises(ValueError, match="initial move"):
        game.offer_draw()
    game.play("e5")
    game.offer_draw()
    with pytest.raises(ValueError, match="Only the opponent"):
        game.accept_draw()
    game.play("Nf3")
    game.accept_draw()
    assert game.result.reason == "Draw by agreement"


def test_replay_and_variations_preserve_the_actual_game_and_clocks(time_source):
    game = game_for(time_source, "5+3")
    for move in ["e4", "e5", "Nf3", "Nc6"]:
        game.play(move)
    original = game.board.fen()
    game.pause()
    clocks = game.clock.remaining.copy()
    game.branch("scotch", 2)
    game.play_variation("scotch", "d4")
    assert game.board.fen() == original
    assert game.clock.remaining == clocks
    assert game.board_at(line="scotch").piece_at(chess.D4).piece_type == chess.PAWN
    pgn = chess.pgn.read_game(io.StringIO(game.export_pgn()))
    assert not pgn.errors
    assert len(pgn.variations[0].variations[0].variations) == 2


def test_save_and_load_keep_full_repetition_history(time_source, tmp_path):
    game = game_for(time_source, "5+3")
    for move in ["Nf3", "Nf6", "Ng1", "Ng8"] * 2:
        game.play(move)
    path = GameStore(tmp_path).save(game, "evening")
    loaded = load_game(path)
    assert loaded.board.is_repetition(3)
    assert loaded.board.fen() == game.board.fen()
    assert not loaded.clock.running
    assert loaded.clock.remaining == game.clock.remaining


def test_correspondence_load_adjudicates_an_expired_game(time_source):
    game = game_for(time_source, "correspondence:1d")
    data = game.to_dict()
    time_source.advance(86401)
    loaded = GameSession.from_dict(data, now=time_source.now, wall_now=time_source.wall_now)
    assert loaded.result.score == "0-1"


def test_pgn_export_can_be_imported_with_variations(time_source):
    game = game_for(time_source)
    game.play("e4")
    game.play("e5")
    game.branch("sicilian", 1)
    game.play_variation("sicilian", "c5")
    imported = GameSession.from_pgn(game.export_pgn())
    assert imported.board.fen() == game.board.fen()
    assert ["e2e4", "c7c5"] in imported.variations.values()


def test_pgn_null_moves_are_rejected():
    with pytest.raises(ValueError, match="null"):
        GameSession.from_pgn("1. e4 e5 (1... --) *")


@pytest.mark.parametrize("damage", ["nan", "negative", "wrong_turn", "bad_move", "schema"])
def test_corrupt_saves_fail_without_partial_load(time_source, damage):
    data = game_for(time_source, "3+2").to_dict()
    if damage == "nan":
        data["clock"]["remaining"][0] = float("nan")
    elif damage == "negative":
        data["clock"]["remaining"][0] = -1
    elif damage == "wrong_turn":
        data["clock"]["active"] = "black"
    elif damage == "bad_move":
        data["moves"] = [{"uci": "e2e5", "clocks": [1, 1]}]
    else:
        data["schema"] = 99
    with pytest.raises(ValueError, match="saved game"):
        GameSession.from_dict(data)


def test_atomic_saves_are_json_and_names_cannot_escape_directory(time_source, tmp_path):
    store = GameStore(tmp_path)
    game = game_for(time_source)
    path = store.save(game, "test-game")
    assert json.loads(path.read_text())["schema"] == 2
    game.play("e4")
    store.save(game, "test-game")
    assert len(load_game(path).moves) == 1
    with pytest.raises(ValueError):
        store.save(game, "../outside")
