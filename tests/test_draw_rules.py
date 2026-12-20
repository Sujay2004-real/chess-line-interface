"""Draw claims and the proof that a locked position is dead."""

import chess
import pytest

from chess_line_interface.draw_rules import available_claims, is_dead_position
from chess_line_interface.game import GameSession
from chess_line_interface.time_controls import parse_control

SHUFFLE = ["Nf3", "Nf6", "Ng1", "Ng8"]


def board_after(moves):
    board = chess.Board()
    for move in moves:
        board.push_san(move)
    return board


def test_no_claims_in_a_fresh_game():
    assert available_claims(chess.Board()) == ()


def test_a_repetition_on_the_board_is_claimable_now():
    board = board_after(SHUFFLE * 2)
    claims = available_claims(board)
    assert [claim.reason for claim in claims] == ["Threefold repetition"]
    assert claims[0].move is None


def test_a_move_that_would_repeat_is_offered_as_an_intended_claim():
    board = board_after(SHUFFLE + ["Nf3", "Nf6", "Ng1"])
    claims = available_claims(board)
    assert ("Threefold repetition", "Ng8") in {(claim.reason, claim.move) for claim in claims}
    assert all(claim.move for claim in claims)


def test_fifty_move_rule_claims():
    board = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 100 80")
    assert [claim.reason for claim in available_claims(board)] == ["Fifty-move rule"]
    almost = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 99 80")
    claims = available_claims(almost)
    assert claims and all(claim.reason == "Fifty-move rule" for claim in claims)
    assert "Ra2" in {claim.move for claim in claims}


def test_game_claims_finish_the_game_or_explain_why_not():
    game = GameSession(parse_control("untimed"))
    game.start()
    with pytest.raises(ValueError, match="No draw claim here"):
        game.claim_draw()
    for move in SHUFFLE + ["Nf3", "Nf6", "Ng1"]:
        game.play(move)
    game.claim_draw("Ng8")
    assert game.result.reason == "Threefold repetition claimed"
    assert game.result.winner is None


@pytest.mark.parametrize(
    "fen",
    [
        "4k3/8/8/8/8/8/8/4K3 w - - 0 1",  # Bare kings.
        "4k3/8/8/8/8/8/8/4KB2 w - - 0 1",  # King and bishop.
        # Locked pawn chains with no way for either king to reach a target.
        "4k3/8/8/1p1p1p1p/pPpPpPpP/P1P1P1P1/8/4K3 w - - 0 1",
    ],
)
def test_dead_positions_are_recognised(fen):
    assert is_dead_position(chess.Board(fen))


@pytest.mark.parametrize(
    "fen",
    [
        chess.STARTING_FEN,
        "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1",  # A free pawn can promote.
        # Locked pawns, but an open side lets the kings walk round to them.
        "4k3/8/8/p1p1p3/P1P1P3/8/8/4K3 w - - 0 1",
        # Locked chain plus a rook that can still move.
        "4k3/8/8/1p1p1p1p/pPpPpPpP/P1P1P1P1/8/R3K3 w - - 0 1",
        "4k3/8/8/8/8/8/8/4K2r w - - 0 1",  # In check.
    ],
)
def test_live_positions_are_not_called_dead(fen):
    assert not is_dead_position(chess.Board(fen))


def test_an_en_passant_chance_keeps_the_position_alive():
    board = chess.Board("4k3/8/8/1p1p1p1p/pPpPpPpP/P1P1P1P1/8/4K3 w - - 0 1")
    board.ep_square = chess.B6
    assert not is_dead_position(board)
