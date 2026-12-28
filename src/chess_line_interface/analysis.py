"""Position evaluation and game review, independent of the terminal UI.

Scores are always from White's point of view. Moves are judged by how much of the
mover's winning chance they give away, so losing a pawn in an equal game counts for
more than losing one in a game that is already decided.
"""

from __future__ import annotations

import asyncio
import math
import os
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

import chess
import chess.engine
from chess.engine import Cp, Mate, PovScore, Score

from .draw_rules import is_dead_position
from .engine import open_engine

LIVE_SECONDS = 12.0
LIVE_LINES = 3
HINT_SECONDS = 0.8
ENGINE_ERRORS = (OSError, chess.engine.EngineError, ValueError, NotImplementedError)

# Points of winning chance (0-100) lost by a move, worst first. These match Lichess.
JUDGEMENTS = ((15.0, "blunder"), (10.0, "mistake"), (5.0, "inaccuracy"))
SYMBOLS = {"blunder": "??", "mistake": "?", "inaccuracy": "?!", "best": "✓"}


@dataclass(frozen=True)
class Line:
    score: Score
    moves: tuple[chess.Move, ...]


@dataclass(frozen=True)
class Evaluation:
    lines: tuple[Line, ...]
    depth: int = 0

    @property
    def score(self) -> Score:
        return self.lines[0].score

    @property
    def best(self) -> chess.Move | None:
        return self.lines[0].moves[0] if self.lines[0].moves else None


def win_chance(score: Score) -> float:
    """White's winning chance from 0 to 100, using Lichess's published curve."""
    centipawns = max(-1000, min(1000, score.score(mate_score=100_000)))
    return 100 / (1 + math.exp(-0.00368208 * centipawns))


def score_label(score: Score) -> str:
    if score.is_mate():
        moves = score.mate()
        if moves == 0:
            return "1-0" if score > Cp(0) else "0-1"
        return f"M{moves}" if moves > 0 else f"-M{-moves}"
    centipawns = score.score()
    return f"{centipawns / 100:+.2f}" if centipawns else "0.00"


def finished_evaluation(board: chess.Board) -> Evaluation | None:
    """The exact value of a position that has ended, which needs no engine."""
    if board.is_checkmate():
        return Evaluation((Line(PovScore(Mate(0), board.turn).white(), ()),))
    if board.is_game_over() or is_dead_position(board):
        return Evaluation((Line(Cp(0), ()),))
    return None


class Analyst:
    """A full-strength engine process, separate from the computer opponent's."""

    def __init__(self, executable: Path) -> None:
        self.executable = executable
        self._opening: asyncio.Future | None = None
        self._searching = asyncio.Lock()

    async def _connect(self) -> chess.engine.UciProtocol:
        if self._opening is None:
            self._opening = asyncio.ensure_future(self._open())
        # Stepping quickly through a game must not abandon a half-started process.
        _, protocol = await asyncio.shield(self._opening)
        return protocol

    async def _open(self) -> tuple[asyncio.SubprocessTransport, chess.engine.UciProtocol]:
        transport, protocol = await open_engine(self.executable)
        wanted = {"Threads": max(1, min(4, (os.cpu_count() or 2) // 2)), "Hash": 64}
        try:
            await protocol.configure({k: v for k, v in wanted.items() if k in protocol.options})
        except BaseException:
            transport.close()
            raise
        return transport, protocol

    async def stream(
        self, board: chess.Board, *, game_id: str, seconds: float, lines: int = 1
    ) -> AsyncIterator[Evaluation]:
        """Yield improving evaluations, then the final one."""
        finished = finished_evaluation(board)
        if finished is not None:
            yield finished
            return
        protocol = await self._connect()
        if "MultiPV" not in protocol.options:
            lines = 1
        loop = asyncio.get_running_loop()
        shown = loop.time()
        async with self._search(protocol, board, seconds, lines, game_id) as search:
            while await asyncio.wait_for(search.next(), seconds + 5) is not None:
                if loop.time() - shown >= 0.15 and (current := _evaluation(search)):
                    shown = loop.time()
                    yield current
            final = _evaluation(search)
        if final is None:
            raise chess.engine.EngineError("The engine did not return an evaluation.")
        yield final

    @asynccontextmanager
    async def _search(
        self,
        protocol: chess.engine.UciProtocol,
        board: chess.Board,
        seconds: float,
        lines: int,
        game_id: str,
    ) -> AsyncIterator[chess.engine.AnalysisResult]:
        """Run one search at a time; python-chess fails if a waiting search is replaced."""
        async with self._searching:
            limit = chess.engine.Limit(time=seconds)
            starting = asyncio.ensure_future(
                protocol.analysis(board, limit, multipv=lines, game=game_id)
            )
            try:
                yield await asyncio.shield(starting)
            finally:
                try:
                    async with asyncio.timeout(5):
                        search = await starting
                        search.stop()
                        await search.wait()
                except TimeoutError:
                    self.close()
                except chess.engine.EngineError:
                    pass  # The search itself already reports this.

    async def evaluate(self, board: chess.Board, *, game_id: str, seconds: float) -> Evaluation:
        results = [r async for r in self.stream(board, game_id=game_id, seconds=seconds)]
        return results[-1]

    def close(self) -> None:
        opening, self._opening = self._opening, None
        if opening is not None:
            opening.add_done_callback(_close_transport)


def _close_transport(opening: asyncio.Future) -> None:
    if not opening.cancelled() and opening.exception() is None:
        opening.result()[0].close()


def _evaluation(search: chess.engine.AnalysisResult) -> Evaluation | None:
    lines = tuple(
        Line(info["score"].white(), tuple(info["pv"]))
        for info in search.multipv
        if "score" in info and info.get("pv")
    )
    return Evaluation(lines, search.info.get("depth", 0)) if lines else None


@dataclass(frozen=True)
class ReviewedMove:
    ply: int  # Half-moves after this one was played.
    color: chess.Color
    number: str
    san: str
    judgement: str  # A SYMBOLS key, "good", or "forced".
    before: Score
    after: Score
    lost: float  # Winning chance given away, 0 to 100.
    best: chess.Move
    best_san: str

    @property
    def symbol(self) -> str:
        return SYMBOLS.get(self.judgement, "")

    @property
    def flagged(self) -> bool:
        return self.judgement in {"blunder", "mistake", "inaccuracy"}

    def describe(self) -> str:
        text = f"{self.number} {self.san}"
        if self.judgement == "best":
            return f"{text} was the best move ({score_label(self.after)})."
        if self.judgement == "forced":
            return f"{text} was the only legal move ({score_label(self.after)})."
        change = f"{score_label(self.before)} to {score_label(self.after)}"
        if self.flagged:
            article = "an" if self.judgement == "inaccuracy" else "a"
            return f"{text} was {article} {self.judgement}: {change}. Best was {self.best_san}."
        return f"{text} was good: {change}. Best was {self.best_san}."


@dataclass(frozen=True)
class GameReview:
    game_id: str
    line: tuple[str, ...]
    moves: tuple[ReviewedMove, ...] = field(repr=False)

    def covers(self, game_id: str, line: Sequence[str]) -> bool:
        return self.game_id == game_id and self.line == tuple(line)

    def count(self, color: chess.Color, judgement: str) -> int:
        return sum(move.color == color and move.judgement == judgement for move in self.moves)

    def accuracy(self, color: chess.Color) -> float | None:
        """Mean move accuracy, using Lichess's per-move formula."""
        scores = [
            max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * move.lost) - 3.1669))
            for move in self.moves
            if move.color == color
        ]
        return sum(scores) / len(scores) if scores else None

    @property
    def key_moments(self) -> tuple[ReviewedMove, ...]:
        return tuple(move for move in self.moves if move.flagged)


def judge_move(
    board: chess.Board, move: chess.Move, before: Evaluation, after: Evaluation
) -> ReviewedMove:
    """Judge a move from the evaluations of the positions on either side of it."""
    assert before.best is not None
    # A move that ends the game with checkmate is always best, even if the search missed it.
    mates = after.score.is_mate() and after.score.mate() == 0
    best = move if mates else before.best
    chance = win_chance(before.score) - win_chance(after.score)
    lost = 0.0 if move == best else max(0.0, chance if board.turn else -chance)
    if board.legal_moves.count() == 1:
        judgement, lost = "forced", 0.0
    elif move == best:
        judgement = "best"
    else:
        judgement = next((name for limit, name in JUDGEMENTS if lost >= limit), "good")
    return ReviewedMove(
        ply=len(board.move_stack) + 1,
        color=board.turn,
        number=f"{board.fullmove_number}{'.' if board.turn else '...'}",
        san=board.san(move),
        judgement=judgement,
        before=before.score,
        after=after.score,
        lost=lost,
        best=best,
        best_san=board.san(best),
    )


async def review_game(
    analyst: Analyst,
    root: chess.Board,
    line: Sequence[str],
    *,
    game_id: str,
    on_progress: Callable[[int], object] = lambda done: None,
) -> GameReview:
    """Evaluate every position once, then judge each move from its neighbours."""
    # About half a minute for a typical game; long games get less time per move.
    seconds = max(0.05, min(0.35, 40 / (len(line) + 1)))
    board = root.copy()
    before = await analyst.evaluate(board, game_id=game_id, seconds=seconds)
    reviewed = []
    for index, uci in enumerate(line):
        move = chess.Move.from_uci(uci)
        previous = board.copy()
        board.push(move)
        after = await analyst.evaluate(board, game_id=game_id, seconds=seconds)
        judged = judge_move(previous, move, before, after)
        reviewed.append(judged)
        before = after
        on_progress(index + 1)
    return GameReview(game_id, tuple(line), tuple(reviewed))
