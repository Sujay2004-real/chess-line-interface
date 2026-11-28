"""Draw claims and conservative proofs of dead, locked positions."""

from __future__ import annotations

from dataclasses import dataclass

import chess


@dataclass(frozen=True)
class DrawClaim:
    reason: str
    move: str | None = None


@dataclass(frozen=True)
class DrawAction:
    command: str
    color: chess.Color | None = None
    move: str | None = None


def available_claims(board: chess.Board) -> tuple[DrawClaim, ...]:
    current = []
    if board.is_repetition(3):
        current.append(DrawClaim("Threefold repetition"))
    if board.is_fifty_moves():
        current.append(DrawClaim("Fifty-move rule"))
    if current:
        return tuple(current)
    repetition = board.can_claim_threefold_repetition()
    fifty = board.can_claim_fifty_moves()
    if not (repetition or fifty):
        return ()
    trial = board.copy()
    claims = []
    for move in board.legal_moves:
        trial.push(move)
        reasons = []
        if repetition and trial.is_repetition(3):
            reasons.append("Threefold repetition")
        if fifty and trial.is_fifty_moves():
            reasons.append("Fifty-move rule")
        trial.pop()
        if reasons:
            claims.append(DrawClaim(" / ".join(reasons), board.san(move)))
    return tuple(claims)


def is_dead_position(board: chess.Board) -> bool:
    if board.is_insufficient_material():
        return True
    if board.ep_square is not None or board.is_check() or not board.is_valid():
        return False
    kings = {color: board.king(color) for color in (chess.WHITE, chess.BLACK)}
    if any(square is None for square in kings.values()):
        return False

    # A locked-position proof: no non-king can move, and neither king can ever
    # reach a capturable enemy piece. Removing kings over-approximates piece
    # mobility, so a king temporarily blocking a path cannot create a false draw.
    fixed = board.copy(stack=False)
    for square in kings.values():
        fixed.remove_piece_at(square)
    for color in (chess.WHITE, chess.BLACK):
        fixed.turn = color
        if any(fixed.generate_pseudo_legal_moves()):
            return False
    for color in (chess.WHITE, chess.BLACK):
        own = fixed.occupied_co[color]
        enemy = fixed.occupied_co[not color]
        attacks = 0
        # Pawn/knight attacks are permanent. Slider attacks are deliberately
        # ignored: a moving king might block a ray. This over-approximates king
        # reachability and keeps the test a proof rather than a fortress guess.
        for square in chess.SquareSet(enemy & (fixed.pawns | fixed.knights)):
            attacks |= fixed.attacks_mask(square)
        frontier = [kings[color]]
        visited = {kings[color]}
        while frontier:
            square = frontier.pop()
            for target in chess.SquareSet(chess.BB_KING_ATTACKS[square] & ~own & ~attacks):
                if chess.BB_SQUARES[target] & enemy:
                    return False
                if target not in visited:
                    visited.add(target)
                    frontier.append(target)
    return True
