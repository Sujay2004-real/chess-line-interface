"""The full-screen puzzle trainer. It works without a Lichess account."""

from __future__ import annotations

import chess
from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Label, Select, Static

from ..widgets import ChessBoard, MoveHistory
from .board import OnlineBoardScreen
from .client import LichessClient, LichessError
from .puzzles import DIFFICULTIES, THEMES, Puzzle

REPLY_DELAY = 0.5


def readable_theme(theme: str) -> str:
    return "".join(f" {letter.lower()}" if letter.isupper() else letter for letter in theme)


class PuzzleScreen(OnlineBoardScreen):
    heading = "LICHESS  /  PUZZLES"
    placeholder = "Find the best move: Qxf7, e7e8q...   /hint  /solution  /next"
    DEFAULT_CSS = """
    PuzzleScreen Select { height: 3; }
    PuzzleScreen Label { height: 1; color: $cli-muted; }
    PuzzleScreen .puzzle-score { height: 2; color: $foreground; }
    PuzzleScreen.online-short Label { display: none; }
    """
    BINDINGS = [
        ("f2", "hint", "Hint"),
        ("f3", "solution", "Solution"),
        ("f4", "next", "Next puzzle"),
    ]

    def __init__(self, client: LichessClient, *, daily: bool = False) -> None:
        super().__init__()
        self.client = client
        self.daily = daily
        self.puzzle: Puzzle | None = None
        self.angle, self.difficulty = "mix", "normal"
        self.solved = self.attempted = self.streak = 0
        self._counted = False

    def compose_side(self) -> ComposeResult:
        yield Label("Theme")
        yield Select(THEMES, value="mix", allow_blank=False, id="puzzle-theme")
        yield Label("Difficulty")
        yield Select(DIFFICULTIES, value="normal", allow_blank=False, id="puzzle-difficulty")
        yield Static("", classes="puzzle-score", markup=False)
        yield MoveHistory(id="puzzle-history")
        with Horizontal(classes="online-buttons"):
            yield Button("Hint", id="puzzle-hint", compact=True)
            yield Button("Solution", id="puzzle-solution", compact=True)
            yield Button("Next", id="puzzle-next", compact=True)

    def on_mount(self) -> None:
        self._load(daily=self.daily)

    def _load(self, *, daily: bool = False) -> None:
        self.say("Getting a puzzle from Lichess...")
        self.run_worker(self._fetch(daily), group="puzzle", exclusive=True)

    async def _fetch(self, daily: bool) -> None:
        try:
            if daily:
                data = await self.client.daily_puzzle()
            else:
                data = await self.client.next_puzzle(self.angle, self.difficulty)
            puzzle = Puzzle(data)
        except (LichessError, ValueError) as exc:
            self.say(f"{exc} F4 to try again.", error=True)
            return
        self.puzzle, self.daily, self._counted = puzzle, daily, False
        self.flipped = puzzle.color == chess.BLACK
        self.say(f"{'White' if puzzle.color else 'Black'} to move. Find the best move.")
        self._refresh()

    def current_board(self) -> chess.Board | None:
        return self.puzzle.board if self.puzzle else None

    def _refresh(self) -> None:
        puzzle = self.puzzle
        if puzzle is None or not self.is_running:
            return
        name = "Puzzle of the day" if self.daily else f"Puzzle {puzzle.id}"
        side = "White" if puzzle.color else "Black"
        if puzzle.solved:
            themes = ", ".join(readable_theme(theme) for theme in puzzle.themes[:4])
            detail = f"Rated {puzzle.rating}  ·  {themes}"
        else:
            detail = f"{side} to play  ·  lichess.org/training/{puzzle.id}"
        self.show_position(f"{name}  ·  {'Solved' if puzzle.solved else side}", detail, puzzle)
        self.query_one(".puzzle-score", Static).update(
            f"Solved {self.solved} of {self.attempted}\nStreak {self.streak}"
        )

    def _count(self) -> None:
        """Score each puzzle once: at the first mistake or help, or when it is solved."""
        assert self.puzzle is not None
        if self._counted:
            return
        self._counted = True
        self.attempted += 1
        if self.puzzle.failed:
            self.streak = 0
        else:
            self.solved += 1
            self.streak += 1

    def refuse_move(self) -> str | None:
        assert self.puzzle is not None
        if self.puzzle.solved:
            return "This puzzle is solved. F4 for the next one."
        return None if self.puzzle.my_turn else "Wait for the reply."

    def submit_move(self, move: chess.Move) -> None:
        assert self.puzzle is not None
        san, right = self.puzzle.play(move.uci())
        if not right:
            self._count()
            self._refresh()
            self.say(f"{san} is not the best move. Try again, or F2 for a hint.", error=True)
            return
        self._after_right_move(f"{san} is right.")

    def _after_right_move(self, message: str) -> None:
        puzzle = self.puzzle
        assert puzzle is not None
        if puzzle.solved:
            self._count()
            self.say(f"{message} Puzzle {'finished' if puzzle.failed else 'solved'}! F4 for more.")
        else:
            self.say(f"{message} Keep going.")
            self.set_timer(REPLY_DELAY, lambda: self._reply(puzzle))
        self._refresh()

    def _reply(self, puzzle: Puzzle) -> None:
        if puzzle is not self.puzzle or puzzle.solved or puzzle.my_turn:
            return
        san = puzzle.reply()
        self.say(f"The reply is {san}. Your move.")
        self._refresh()

    def _ready(self) -> Puzzle:
        if self.puzzle is None:
            raise ValueError("The puzzle is still loading.")
        refusal = self.refuse_move()
        if refusal:
            raise ValueError(refusal)
        return self.puzzle

    def run_command(self, command: str) -> None:
        if command == "hint":
            puzzle = self._ready()
            square = puzzle.hint()
            self._count()
            self._refresh()
            self.query_one(ChessBoard).selected = square
            self.say(f"Look at the piece on {chess.square_name(square)}.")
        elif command == "solution":
            puzzle = self._ready()
            san = puzzle.reveal()
            self._count()
            self._after_right_move(f"The move is {san}.")
        elif command == "next":
            self._load()
        elif command == "daily":
            self._load(daily=True)
        elif command in {"leave", "back"}:
            self.action_leave()
        elif command == "flip":
            self.action_flip()
        else:
            raise ValueError(f"Unknown command '/{command}'.")

    def _command(self, command: str) -> None:
        try:
            self.run_command(command)
        except ValueError as exc:
            self.say(str(exc), error=True)

    def press(self, button: str) -> None:
        self._command(button.removeprefix("puzzle-"))

    def action_hint(self) -> None:
        self._command("hint")

    def action_solution(self) -> None:
        self._command("solution")

    def action_next(self) -> None:
        self._command("next")

    @on(Select.Changed)
    def _choose_kind(self, event: Select.Changed) -> None:
        event.stop()
        if event.select.id == "puzzle-theme":
            changed, self.angle = self.angle != event.value, str(event.value)
        else:
            changed, self.difficulty = self.difficulty != event.value, str(event.value)
        if changed:
            self._load()
