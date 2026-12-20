"""Illegal moves are rejected with short reasons that fit the position."""

import chess
import pytest

from chess_line_interface.move_validation import parse_move


def board_after(*moves, fen=chess.STARTING_FEN, chess960=False):
    board = chess.Board(fen, chess960=chess960)
    for move in moves:
        board.push_san(move)
    return board


@pytest.mark.parametrize(
    "text, expected",
    [
        ("e4", "e2e4"),
        ("  Nf3 ", "g1f3"),
        ("g1f3", "g1f3"),
        ("G1F3", "g1f3"),
    ],
)
def test_san_and_coordinates_are_accepted(text, expected):
    assert parse_move(chess.Board(), text).uci() == expected


@pytest.mark.parametrize("text", ["0-0", "o-o", "O-O+"])
def test_castling_accepts_zeros_and_lowercase(text):
    board = board_after("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5")
    assert parse_move(board, text) == chess.Move.from_uci("e1g1")


@pytest.mark.parametrize(
    "moves, text, reason",
    [
        ((), "e5", "no pawn can reach e5"),
        ((), "e2e5", "a pawn advances one square"),
        ((), "e3e4", "no piece on e3"),
        ((), "e7e5", "that is the opponent's piece"),
        ((), "Nf4", "no knight can reach f4"),
        ((), "g1g3", "a knight moves in an L-shape"),
        ((), "f1c4", "the path is blocked on e2"),
        ((), "a1a2", "your own piece occupies a2"),
        ((), "e2e3q", "promotion is only on the last rank"),
        ((), "g1h3q", "only pawns can promote"),
        ((), "e2d3", "pawn capture needs an enemy piece or en passant"),
        ((), "--", "passing a turn is not allowed"),
        ((), "hello", "unrecognized notation"),
        ((), "O-O", "the castling path is blocked"),
        (("e4", "e5"), "e4e5", "a pawn cannot capture straight ahead"),
        (("e4", "d5", "e5", "f5", "Nf3", "Nc6"), "e5e4", "pawns cannot move sideways or backwards"),
        (("a4", "b5"), "a4a6", "double pawn moves require the starting rank"),
    ],
)
def test_illegal_moves_explain_why(moves, text, reason):
    with pytest.raises(ValueError, match=f"^Move not legal: .*{reason}"):
        parse_move(board_after(*moves), text)


def test_check_and_pins_are_explained():
    in_check = board_after("e4", "e5", "Qh5", "Nc6", "Bc4", "Nf6", "Qxf7+")
    with pytest.raises(ValueError, match="you must get out of check"):
        parse_move(in_check, "a7a6")
    pinned = chess.Board("4k3/4r3/8/8/8/8/4B3/4K3 w - - 0 1")
    with pytest.raises(ValueError, match="exposes your king"):
        parse_move(pinned, "Bd3")
    attacked = chess.Board("4k3/8/8/8/8/8/3r4/4K3 w - - 0 1")
    with pytest.raises(ValueError, match="you must get out of check|under attack"):
        parse_move(attacked, "e1e2")
    near_rook = chess.Board("3rk3/8/8/8/8/8/8/4K3 w - - 0 1")
    with pytest.raises(ValueError, match="that square is under attack"):
        parse_move(near_rook, "Kd1")


@pytest.mark.parametrize(
    "fen, text, reason",
    [
        ("r3k2r/8/8/8/8/8/8/R3K2R w - - 0 1", "O-O", "no castling rights on that side"),
        ("4k3/8/8/8/8/8/8/4K3 w - - 0 1", "O-O", "the castling rook is missing"),
        ("r3k2r/8/8/8/4r3/8/8/R3K2R w KQ - 0 1", "O-O", "cannot castle while in check"),
        ("r3k2r/8/8/8/8/8/5r2/R3K2R w KQ - 0 1", "O-O", "cannot castle through an attacked"),
        ("r3k2r/8/8/8/8/8/6r1/R3K2R w KQ - 0 1", "O-O", "cannot castle into check"),
        ("r3k2r/8/8/8/8/8/8/RN2K2R w KQ - 0 1", "O-O-O", "the castling path is blocked"),
    ],
)
def test_castling_reasons(fen, text, reason):
    with pytest.raises(ValueError, match=reason):
        parse_move(chess.Board(fen), text)


def test_missing_piece_types_are_named():
    with pytest.raises(ValueError, match="no matching bishop to move"):
        parse_move(chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1"), "Bc4")


def test_ambiguous_and_promotion_prompts():
    knights = chess.Board("4k3/8/8/8/8/8/8/1N2KN2 w - - 0 1")
    with pytest.raises(ValueError, match="ambiguous move"):
        parse_move(knights, "Nd2")
    assert parse_move(knights, "Nbd2").uci() == "b1d2"
    promotion = chess.Board("8/4P1k1/8/8/8/8/8/4K3 w - - 0 1")
    with pytest.raises(ValueError, match="choose a promotion"):
        parse_move(promotion, "e7e8")
    assert parse_move(promotion, "e8=N").promotion == chess.KNIGHT
    assert parse_move(promotion, "e7e8r").promotion == chess.ROOK


def test_chess960_castling_needs_king_to_rook_squares():
    board = chess.Board("1k6/8/8/8/8/8/8/1K4R1 w G - 0 1", chess960=True)
    assert parse_move(board, "b1g1").to_square == chess.G1  # King takes its own rook.
    board = chess.Board("1k6/8/8/8/8/8/8/1K5R w H - 0 1", chess960=True)
    with pytest.raises(ValueError, match="king-to-rook squares"):
        parse_move(board, "b1g1")
