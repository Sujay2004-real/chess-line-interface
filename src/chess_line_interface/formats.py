"""Game-format configuration and variant-aware starting positions."""

from __future__ import annotations

import secrets
from dataclasses import dataclass

import chess

from .engine import ComputerOpponent
from .native import chess960_rank
from .time_controls import TimeControl


@dataclass(frozen=True)
class ChessFormat:
    id: str
    label: str
    description: str


FORMATS = (
    ChessFormat("standard", "Standard", "The familiar starting position and standard chess rules."),
    ChessFormat("chess960", "Chess960", "960 back ranks. After castling, king c/g and rook d/f."),
)


@dataclass(frozen=True)
class NewGameOptions:
    control: TimeControl
    white: str
    black: str
    variant: str = "standard"
    chess960_position: int | None = None
    computer: ComputerOpponent | None = None


def validate_position(position: int | None) -> int | None:
    if position is not None and (
        isinstance(position, bool) or not isinstance(position, int) or not 0 <= position < 960
    ):
        raise ValueError("A Chess960 position must be an integer from 0 to 959.")
    return position


def create_board(
    variant: str, *, fen: str | None = None, chess960_position: int | None = None
) -> tuple[chess.Board, int | None]:
    if not isinstance(variant, str) or variant not in {format.id for format in FORMATS}:
        raise ValueError("Choose a supported game format: standard or chess960.")
    if fen is not None and not isinstance(fen, str):
        raise ValueError("The starting position must be a FEN string.")
    position = validate_position(chess960_position)
    if variant == "standard":
        if position is not None:
            raise ValueError("A Chess960 position can only be used with the Chess960 format.")
        return chess.Board(chess.STARTING_FEN if fen is None else fen), None
    if fen is not None:
        board = chess.Board(fen, chess960=True)
        inferred = board.chess960_pos()
        if position is not None and inferred != position:
            raise ValueError("The saved Chess960 index does not match its starting position.")
        return board, inferred
    position = secrets.randbelow(960) if position is None else position
    rank = chess960_rank(position)
    if rank is None:
        board = chess.Board.from_chess960_pos(position)
    else:
        board = chess.Board(
            f"{rank.lower()}/pppppppp/8/8/8/8/PPPPPPPP/{rank} w KQkq - 0 1", chess960=True
        )
        if board.chess960_pos() != position:
            raise ValueError("The Rust core returned a mismatched Chess960 starting position.")
    return board, position
