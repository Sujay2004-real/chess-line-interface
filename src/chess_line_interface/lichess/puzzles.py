"""Lichess puzzles: read one, check the player's moves, and play the replies."""

from __future__ import annotations

from typing import Any

import chess

from ..move_validation import parse_move

THEMES = (
    ("Healthy mix", "mix"),
    ("Mate in 1", "mateIn1"),
    ("Mate in 2", "mateIn2"),
    ("Mate in 3", "mateIn3"),
    ("Forks", "fork"),
    ("Pins", "pin"),
    ("Skewers", "skewer"),
    ("Discovered attacks", "discoveredAttack"),
    ("Hanging pieces", "hangingPiece"),
    ("Sacrifices", "sacrifice"),
    ("Defensive moves", "defensiveMove"),
    ("Openings", "opening"),
    ("Middlegames", "middlegame"),
    ("Endgames", "endgame"),
)
DIFFICULTIES = (
    ("Easiest", "easiest"),
    ("Easier", "easier"),
    ("Normal", "normal"),
    ("Harder", "harder"),
    ("Hardest", "hardest"),
)


class Puzzle:
    def __init__(self, data: dict[str, Any]) -> None:
        try:
            puzzle, game = data["puzzle"], data["game"]
            self.id = str(puzzle["id"])
            self.rating = int(puzzle["rating"])
            self.plays = int(puzzle.get("plays", 0))
            self.themes = [str(theme) for theme in puzzle.get("themes", [])]
            board = chess.Board()
            for san in str(game["pgn"]).split():
                board.push_san(san)
            fen = puzzle.get("fen")
            if fen and chess.Board(fen).board_fen() != board.board_fen():
                raise ValueError("the position does not match its game")
            self.start = board.copy()
            self.solution: list[chess.Move] = []
            for text in puzzle["solution"]:
                move = board.parse_uci(text)
                self.solution.append(move)
                board.push(move)
            if not self.solution:
                raise ValueError("the solution is empty")
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ValueError(f"Could not read this puzzle: {exc}") from exc
        self.color = self.start.turn
        self.board = self.start.copy()
        self.step = 0
        self.failed = False

    @property
    def solved(self) -> bool:
        return self.step >= len(self.solution)

    @property
    def my_turn(self) -> bool:
        return not self.solved and self.board.turn == self.color

    def root_board(self) -> chess.Board:
        board = self.start.copy(stack=False)
        return board

    def line_moves(self, name: str = "main") -> list[str]:
        """The interface the move history widget reads."""
        return [move.uci() for move in self.solution[: self.step]]

    def play(self, text: str) -> tuple[str, bool]:
        """Try a move. Returns its notation and whether it is right; a wrong move is undone."""
        if self.solved:
            raise ValueError("This puzzle is solved. Press F4 for the next one.")
        if not self.my_turn:
            raise ValueError("Wait for the reply.")
        move = parse_move(self.board, text)
        san = self.board.san(move)
        after = self.board.copy()
        after.push(move)
        if after.is_checkmate() and move != self.solution[self.step]:
            # Any mate solves the puzzle, as on Lichess.
            self.solution[self.step :] = [move]
        if move != self.solution[self.step]:
            self.failed = True
            return san, False
        self.board = after
        self.step += 1
        return san, True

    def reply(self) -> str:
        """Play the opponent's answer from the solution."""
        return self._advance()

    def reveal(self) -> str:
        """Show the next move of the solution. The puzzle no longer counts as solved alone."""
        self.failed = True
        return self._advance()

    def hint(self) -> chess.Square:
        self.failed = True
        return self.solution[self.step].from_square

    def _advance(self) -> str:
        move = self.solution[self.step]
        san = self.board.san(move)
        self.board.push(move)
        self.step += 1
        return san
