"""Analysis mode, hints, and game review for the main chess screen.

Every engine request first calls ``_require_engine``. A screen for games where engine help
is not allowed should not use this class.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path

import chess
import chess.pgn
from chess.engine import PovScore
from rich.text import Text
from textual.widgets import Button, Static
from textual.worker import Worker

from .analysis import (
    ENGINE_ERRORS,
    HINT_SECONDS,
    LIVE_LINES,
    LIVE_SECONDS,
    Analyst,
    Evaluation,
    GameReview,
    ReviewedMove,
    finished_evaluation,
    review_game,
    score_label,
)
from .analysis_widgets import AnalysisLines, EvalBar, GameReviewScreen
from .engine import MISSING_ENGINE
from .move_validation import parse_move
from .widgets import BoardFrame, ChessBoard

# A starting position and the moves played from it, so repetitions count as different.
Position = tuple[str, tuple[chess.Move, ...]]
NAGS = {
    "blunder": chess.pgn.NAG_BLUNDER,
    "mistake": chess.pgn.NAG_MISTAKE,
    "inaccuracy": chess.pgn.NAG_DUBIOUS_MOVE,
}


def _position(board: chess.Board) -> Position:
    return board.root().fen(), tuple(board.move_stack)


class AnalysisMode:
    """Mixed into ChessApp, which provides the game, the board, and the message line."""

    def _init_analysis(self) -> None:
        self.analyzing = False
        self.review: GameReview | None = None
        self.evaluation: Evaluation | None = None
        self._analyst: Analyst | None = None
        self._analysis_worker: Worker[None] | None = None
        self._analysis_position: Position | None = None
        self._review_analyst: Analyst | None = None
        self._review_worker: Worker[None] | None = None
        self._review_progress = (0, 0)
        self._described: tuple[str, int | None] | None = None
        self._hint: tuple[Position, chess.Move, int] | None = None

    def _reset_analysis(self) -> None:
        """Stop every search and forget results that belong to the current game."""
        self._stop_search()
        self._stop_review()
        if self._analyst is not None:
            self._analyst.close()
        self._init_analysis()

    def _require_engine(self) -> Path:
        if self.stockfish is None:
            raise ValueError(MISSING_ENGINE)
        return self.stockfish

    def _require_analyst(self) -> Analyst:
        engine = self._require_engine()
        if self._analyst is None:
            self._analyst = Analyst(engine)
        return self._analyst

    def _stop_search(self) -> None:
        if self._analysis_worker is not None:
            self._analysis_worker.cancel()
            self._analysis_worker = None
        self._analysis_position = None
        self.evaluation = None

    def _stop_review(self) -> None:
        if self._review_worker is not None:
            self._review_worker.cancel()
            self._review_worker = None
        if self._review_analyst is not None:
            self._review_analyst.close()
            self._review_analyst = None

    def _analysis_failed(self, exc: Exception) -> None:
        self._stop_search()
        if self._analyst is not None:
            self._analyst.close()
            self._analyst = None
        self.analyzing = False
        self.refresh_game()
        self.say(f"Analysis stopped: {exc or 'the engine did not respond in time.'}", error=True)

    # Analysis mode

    def action_analyze(self) -> None:
        if self.analyzing:
            self.analyzing = False
            self.refresh_game()
            self.say("Analysis off. F10 turns it on again; F3 returns to the game.")
            return
        try:
            self._require_analyst()
        except ValueError as exc:
            self.say(str(exc), error=True)
            return
        self.analyzing = True
        self._enter_review()
        self.say("Analysis on. Play any move to explore it, or Ctrl+Left/Right to step.")

    def _sync_analysis(self) -> None:
        """Match the search and the analysis display to the position on the board."""
        bar = self.main_query("#eval-bar", EvalBar)
        if bar.display != self.analyzing:
            bar.display = self.analyzing
            self.main_query("#board-frame", BoardFrame).fit()
        self.main_query("#analysis-lines", AnalysisLines).display = self.analyzing
        button = self.main_query("#analyze-button", Button)
        button.set_class(self.studying, "available")
        button.label = "Stop analysis" if self.analyzing else "Analyze"
        self.main_query("#game-review-button", Button).set_class(
            self.game.result is not None and bool(self.game.moves) and self.stockfish is not None,
            "available",
        )
        board = self.display_board
        position = _position(board)
        if self._hint is not None and self._hint[0] != position:
            self._hint = None
        if not self.analyzing:
            if self._analysis_position is not None:
                self._stop_search()
        elif position != self._analysis_position:
            self._stop_search()
            self._analysis_position = position
            self.evaluation = finished_evaluation(board)
            if self.evaluation is None:
                self._analysis_worker = self.run_worker(partial(self._analyze, board, position))
        self._show_evaluation(board)
        self._describe_move()

    async def _analyze(self, board: chess.Board, position: Position) -> None:
        analyst = self._require_analyst()
        try:
            async for evaluation in analyst.stream(
                board, game_id=self.game.id, seconds=LIVE_SECONDS, lines=LIVE_LINES
            ):
                if self._analysis_position != position:
                    return
                self.evaluation = evaluation
                self._show_evaluation(board)
        except ENGINE_ERRORS as exc:
            if self._analyst is analyst and self._analysis_position == position:
                self._analysis_failed(exc)

    def _show_evaluation(self, board: chess.Board) -> None:
        if not self._running:
            return
        self.main_query("#eval-bar", EvalBar).show(self.evaluation, flipped=self.flipped)
        self.main_query("#analysis-lines", AnalysisLines).show(board, self.evaluation)
        squares: tuple[chess.Square, ...] = ()
        if self._hint is not None:
            _, move, level = self._hint
            squares = (move.from_square, move.to_square)[:level]
        elif self.evaluation is not None and self.evaluation.best is not None:
            squares = (self.evaluation.best.from_square, self.evaluation.best.to_square)
        self.main_query("#board", ChessBoard).set_hint(*squares)
        self.refresh_status()

    def _analysis_caption(self) -> str:
        if not self.analyzing or self.evaluation is None:
            return ""
        text = f"  ·  {score_label(self.evaluation.score)}"
        if self.evaluation.best is not None:
            text += f"  ·  best {self.display_board.san(self.evaluation.best)}"
        return text

    def _explore(self, text: str) -> None:
        """Play a move in analysis, keeping the actual game and other lines unchanged."""
        board = self.display_board
        if finished_evaluation(board) is not None:
            raise ValueError("This line has ended. Step back with Ctrl+Left to try another move.")
        move = parse_move(board, text)
        san = board.san(move)
        moves = self.game.line_moves(self.line)
        ply = self.review_ply
        assert ply is not None
        if ply < len(moves) and moves[ply] == move.uci():
            message = f"{san} follows {'the game' if self.line == 'main' else self.line}."
        else:
            if self.line == "main" or ply < len(moves):
                number = 1
                while f"analysis-{number}" in self.game.variations:
                    number += 1
                self.game.branch(f"analysis-{number}", ply, source=self.line)
                self.line = f"analysis-{number}"
            self.game.play_variation(self.line, move.uci())
            message = f"{self.line} / {san}. Your actual game is unchanged; F3 returns to it."
        self.review_ply = ply + 1
        self.say(message)

    # Hints

    def action_hint(self) -> None:
        try:
            if self.game.result and not self.studying:
                raise ValueError("The game is over. Press Ctrl+R for a game review.")
            self._require_player_turn()
            board = self.display_board
            if finished_evaluation(board) is not None:
                raise ValueError("This line has ended, so there is no move to suggest.")
            analyst = self._require_analyst()
        except ValueError as exc:
            self.say(str(exc), error=True)
            return
        position = _position(board)
        if self._hint is not None and self._hint[0] == position:
            self._show_hint(board, self._hint[1], 2)
        elif self.analyzing:
            if self.evaluation is not None and self.evaluation.best is not None:
                self._show_hint(board, self.evaluation.best, 2)
        elif self._analysis_worker is None:
            self.say("Looking for a hint…")
            self._analysis_worker = self.run_worker(partial(self._find_hint, analyst, board))

    async def _find_hint(self, analyst: Analyst, board: chess.Board) -> None:
        try:
            result = await analyst.evaluate(board, game_id=self.game.id, seconds=HINT_SECONDS)
        except ENGINE_ERRORS as exc:
            if self._analyst is analyst:
                self._analysis_failed(exc)
            return
        if self._analyst is not analyst or self.analyzing:
            return
        self._analysis_worker = None
        if _position(self.display_board) == _position(board) and result.best is not None:
            self._show_hint(board, result.best, 1)

    def _show_hint(self, board: chess.Board, move: chess.Move, level: int) -> None:
        self._hint = (_position(board), move, level)
        if level == 1:
            piece = chess.piece_name(board.piece_type_at(move.from_square))
            square = chess.square_name(move.from_square)
            self.say(f"Hint: look at your {piece} on {square}. Ctrl+T again shows the move.")
        else:
            self.say(f"Hint: {board.san(move)}")
        self._show_evaluation(board)

    # Game review

    def action_game_review(self) -> None:
        line = self.game.line_moves()
        if self.review is not None and self.review.covers(self.game.id, line):
            self._open_review()
            return
        if self._review_worker is not None:
            self.say("Still reviewing: {} of {} moves.".format(*self._review_progress))
            return
        try:
            if not line:
                raise ValueError("Play or load a game first, then press Ctrl+R to review it.")
            engine = self._require_engine()
        except ValueError as exc:
            self.say(str(exc), error=True)
            return
        if not self.studying:
            self._enter_review()
        self._review_analyst = Analyst(engine)
        self._review_progress = (0, len(line))
        self._review_worker = self.run_worker(
            partial(self._run_review, self._review_analyst, self.game.id, line)
        )
        self.refresh_game()
        self.say("Reviewing the game. You can keep looking around while it runs.")

    async def _run_review(self, analyst: Analyst, game_id: str, line: list[str]) -> None:
        def progress(done: int) -> None:
            if self._running and self._review_analyst is analyst:
                self._review_progress = (done, len(line))
                if self.line == "main":
                    self.main_query("#score-title", Static).update(Text(self._history_title()))

        try:
            review = await review_game(
                analyst, self.game.root_board(), line, game_id=game_id, on_progress=progress
            )
        except ENGINE_ERRORS as exc:
            if self._review_analyst is analyst:
                self._stop_review()
                self.refresh_game()
                reason = exc or "the engine did not respond in time."
                self.say(f"Game review stopped: {reason}", error=True)
            return
        if self._review_analyst is not analyst:
            return
        self._review_worker = None  # This worker; it must not cancel itself.
        self._stop_review()
        self.review = review
        self.refresh_game()
        if self.screen is self._game_screen and self.studying:
            self._open_review()
        else:
            self.say("Game review ready. Press Ctrl+R to open it.")

    def _open_review(self) -> None:
        assert self.review is not None
        self.push_screen(
            GameReviewScreen(self.review, self.game.players, self.palette.accent),
            self._show_reviewed_move,
        )

    def _show_reviewed_move(self, ply: int | None) -> None:
        if ply is not None:
            self.line = "main"
            self._described = None
            self._enter_review(ply)

    def _history_title(self) -> str:
        if self._review_worker is None:
            return "Move history"
        return "Reviewing {} of {} moves".format(*self._review_progress)

    def _reviewed(self) -> tuple[ReviewedMove, ...]:
        """Judged moves of the main line, while the game still begins with them."""
        if self.review is None or self.review.game_id != self.game.id:
            return ()
        return self.review.moves

    def _review_marks(self) -> tuple[str, ...]:
        return tuple(move.symbol for move in self._reviewed()) if self.line == "main" else ()

    def _describe_move(self) -> None:
        """Explain each reviewed move once as the player steps onto it."""
        current = (self.line, self.review_ply)
        if current == self._described:
            return
        self._described = current
        moves = self._reviewed()
        if self.line == "main" and self.review_ply and self.review_ply <= len(moves):
            self.say(moves[self.review_ply - 1].describe())

    def _annotator(self) -> Callable[[int, chess.pgn.ChildNode], None] | None:
        moves = self._reviewed()
        if not moves:
            return None

        def annotate(ply: int, node: chess.pgn.ChildNode) -> None:
            if ply <= len(moves):
                judged = moves[ply - 1]
                if judged.after.mate() != 0:  # "Checkmate" has no PGN evaluation.
                    node.set_eval(PovScore(judged.after, chess.WHITE))
                if judged.judgement in NAGS:
                    node.nags.add(NAGS[judged.judgement])

        return annotate
