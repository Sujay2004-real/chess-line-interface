"""The state of one online game. Lichess decides legality, clocks, and results."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import chess
import chess.pgn

from ..time_controls import format_clock
from .client import LICHESS_URL

SUPPORTED_VARIANTS = {"standard", "chess960", "fromPosition"}
RESULT_REASONS = {
    "mate": "Checkmate",
    "resign": "Resignation",
    "stalemate": "Stalemate",
    "timeout": "A player left the game",
    "draw": "Draw",
    "outoftime": "Time expired",
    "cheat": "Fair play violation",
    "noStart": "A player did not start",
    "unknownFinish": "Finished",
    "insufficientMaterialClaim": "Insufficient material",
    "variantEnd": "Finished",
}


@dataclass(frozen=True)
class OnlinePlayer:
    id: str | None
    name: str
    rating: int | None = None

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> OnlinePlayer:
        if data.get("aiLevel"):
            return cls(None, f"Lichess level {data['aiLevel']}")
        name = str(data.get("name") or "Anonymous")
        title = data.get("title")
        rating = data.get("rating")
        return cls(
            data.get("id"),
            f"{title} {name}" if title else name,
            rating if isinstance(rating, int) else None,
        )

    @property
    def label(self) -> str:
        return self.name if self.rating is None else f"{self.name} ({self.rating})"


class OnlineGame:
    def __init__(
        self, full: dict[str, Any], user_id: str, *, now: Callable[[], float] = time.monotonic
    ) -> None:
        self.now = now
        self.id = str(full["id"])
        self.user_id = user_id
        variant = full.get("variant") or {}
        self.variant = str(variant.get("key", "standard"))
        if self.variant not in SUPPORTED_VARIANTS:
            raise ValueError(
                f"{variant.get('name', self.variant)} can only be played on lichess.org."
            )
        self.players = {
            chess.WHITE: OnlinePlayer.from_json(full["white"]),
            chess.BLACK: OnlinePlayer.from_json(full["black"]),
        }
        self.color: chess.Color = self.players[chess.BLACK].id != user_id
        fen = full.get("initialFen") or "startpos"
        self.root_fen = chess.STARTING_FEN if fen == "startpos" else str(fen)
        self.rated = bool(full.get("rated"))
        self.speed = str(full.get("speed", ""))
        self.clock: dict[str, int] | None = full.get("clock")
        self.days = full.get("daysPerTurn")
        self.created_at = full.get("createdAt")
        self.moves: list[str] = []
        self.board = self.root_board()
        self.status = "created"
        self.winner: chess.Color | None = None
        self.draw_offer: chess.Color | None = None
        self.takeback_offer: chess.Color | None = None
        self.claim_at: float | None = None
        self._remaining = {chess.WHITE: 0.0, chess.BLACK: 0.0}
        self._clock_read = now()
        self.update(full["state"])

    def root_board(self) -> chess.Board:
        return chess.Board(self.root_fen, chess960=self.variant == "chess960")

    def line_moves(self, name: str = "main") -> list[str]:
        """The interface the move history widget reads."""
        return self.moves.copy()

    def update(self, state: dict[str, Any]) -> None:
        """Apply a full state: moves can also shrink, after a takeback."""
        texts = str(state.get("moves") or "").split()
        board = self.root_board()
        moves = []
        for text in texts:
            move = board.parse_uci(text)
            moves.append(move.uci())
            board.push(move)
        if moves != self.moves:
            self.claim_at = None  # A moving opponent has not left.
        self.moves, self.board = moves, board
        self.status = str(state.get("status", "started"))
        winner = state.get("winner")
        self.winner = None if winner not in ("white", "black") else winner == "white"
        self.draw_offer = self._offer(state, "wdraw", "bdraw")
        self.takeback_offer = self._offer(state, "wtakeback", "btakeback")
        self._remaining = {
            chess.WHITE: max(0, state.get("wtime") or 0) / 1000,
            chess.BLACK: max(0, state.get("btime") or 0) / 1000,
        }
        self._clock_read = self.now()

    @staticmethod
    def _offer(state: dict[str, Any], white: str, black: str) -> chess.Color | None:
        if state.get(white):
            return chess.WHITE
        return chess.BLACK if state.get(black) else None

    def opponent_gone(self, event: dict[str, Any]) -> None:
        seconds = event.get("claimWinInSeconds")
        if event.get("gone") and isinstance(seconds, int):
            self.claim_at = self.now() + seconds
        else:
            self.claim_at = None

    @property
    def claim_in(self) -> float | None:
        """Seconds until the win can be claimed, or None while the opponent is present."""
        return None if self.claim_at is None else max(0.0, self.claim_at - self.now())

    @property
    def over(self) -> bool:
        return self.status not in {"created", "started"}

    @property
    def my_turn(self) -> bool:
        return not self.over and self.board.turn == self.color

    @property
    def can_abort(self) -> bool:
        return not self.over and len(self.moves) < 2

    @property
    def clock_running(self) -> bool:
        """Correspondence time always runs; a live clock waits for each side's first move."""
        if self.over or not self.timed:
            return False
        return self.clock is None or len(self.moves) >= 2

    @property
    def timed(self) -> bool:
        return self.clock is not None or bool(self.days)

    def remaining(self, color: chess.Color) -> float:
        left = self._remaining[color]
        if self.clock_running and self.board.turn == color:
            left -= self.now() - self._clock_read
        return max(0.0, left)

    def clock_text(self, color: chess.Color) -> str:
        return format_clock(self.remaining(color)) if self.timed else "UNTIMED"

    @property
    def time_label(self) -> str:
        if self.clock is not None:
            minutes = self.clock.get("initial", 0) / 60000
            return f"{minutes:g}+{self.clock.get('increment', 0) // 1000}"
        return f"{self.days} days per move" if self.days else "Unlimited"

    @property
    def format_label(self) -> str:
        names = {"chess960": "Chess960", "fromPosition": "Custom position"}
        parts = [names.get(self.variant, "Standard"), self.time_label]
        return "  ·  ".join([*parts, "Rated" if self.rated else "Casual"])

    @property
    def score(self) -> str:
        if not self.over or self.status == "aborted":
            return "*"
        if self.winner is None:
            return "*" if self.status in {"noStart", "unknownFinish"} else "1/2-1/2"
        return "1-0" if self.winner else "0-1"

    @property
    def result_text(self) -> str:
        if self.status == "aborted":
            return "Game aborted"
        reason = RESULT_REASONS.get(self.status, "Finished")
        if self.winner is None:
            return reason if self.score == "*" else f"Draw · {reason}".removesuffix(" · Draw")
        return f"{'You won' if self.winner == self.color else 'You lost'} · {reason}"

    def export_pgn(self) -> str:
        game = chess.pgn.Game()
        if self.root_fen != chess.STARTING_FEN or self.variant == "chess960":
            game.setup(self.root_board())
        created = (
            datetime.fromtimestamp(self.created_at / 1000, UTC)
            if isinstance(self.created_at, int)
            else datetime.now(UTC)
        )
        clock = self.clock
        game.headers.update(
            Event=f"Lichess {'rated' if self.rated else 'casual'} {self.speed} game".replace(
                "  ", " "
            ),
            Site=f"{LICHESS_URL}/{self.id}",
            Date=created.strftime("%Y.%m.%d"),
            White=self.players[chess.WHITE].name,
            Black=self.players[chess.BLACK].name,
            Result=self.score,
            TimeControl=(
                f"{clock.get('initial', 0) // 1000}+{clock.get('increment', 0) // 1000}"
                if clock
                else "-"
            ),
        )
        for color, name in ((chess.WHITE, "WhiteElo"), (chess.BLACK, "BlackElo")):
            if self.players[color].rating is not None:
                game.headers[name] = str(self.players[color].rating)
        if self.over:
            game.headers["Termination"] = RESULT_REASONS.get(self.status, "Unterminated")
        node: chess.pgn.GameNode = game
        for text in self.moves:
            node = node.add_variation(chess.Move.from_uci(text))
        return str(game) + "\n"
