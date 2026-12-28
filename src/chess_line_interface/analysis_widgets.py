"""The evaluation bar, the engine's preferred lines, and the game review dialog."""

from __future__ import annotations

import chess
from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Button, OptionList, Static
from textual.widgets.option_list import Option

from .analysis import LIVE_LINES, Evaluation, GameReview, score_label, win_chance

# The bar shows the two players rather than the theme, so it keeps piece colors.
WHITE_FILL = "#F2F0E6"
BLACK_FILL = "#4A4A4A"
BLOCKS = " ▁▂▃▄▅▆▇█"


def fill_rows(chance: float, height: int, *, flipped: bool) -> list[tuple[str, str, str]]:
    """Top-to-bottom (block, foreground, background) cells for White's share of the bar."""
    upper, lower = (WHITE_FILL, BLACK_FILL) if flipped else (BLACK_FILL, WHITE_FILL)
    share = 100 - chance if flipped else chance
    eighths = round(share / 100 * height * 8)
    return [
        (BLOCKS[max(0, min(8, eighths - 8 * below))], lower, upper)
        for below in reversed(range(height))
    ]


class EvalBar(Widget):
    """A vertical bar: the more White is winning, the more of it is white."""

    WIDTH = 7

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.evaluation: Evaluation | None = None
        self.flipped = False
        self.display = False

    def show(self, evaluation: Evaluation | None, *, flipped: bool) -> None:
        self.evaluation, self.flipped = evaluation, flipped
        self.refresh()

    def render(self) -> Text:
        label = score_label(self.evaluation.score) if self.evaluation else "…"
        text = Text(label.center(self.WIDTH) + "\n", style="bold")
        chance = 50.0
        if self.evaluation:
            score = self.evaluation.score
            chance = win_chance(score)
            if score.is_mate():
                chance = 100.0 if chance > 50 else 0.0
        for block, color, background in fill_rows(
            chance, max(1, self.size.height - 2), flipped=self.flipped
        ):
            text.append("  ")
            text.append(block * 3, Style(color=color, bgcolor=background))
            text.append("\n")
        return text


class AnalysisLines(Static):
    """The engine's best continuations, one per row."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__("", **kwargs)
        self.display = False

    def show(self, board: chess.Board, evaluation: Evaluation | None) -> None:
        if evaluation is None:
            text = Text("Stockfish is thinking…" + "\n" * LIVE_LINES)
        elif evaluation.best is None:
            text = Text("This line has ended." + "\n" * LIVE_LINES)
        else:
            rows = [f"Stockfish · depth {evaluation.depth}"]
            for line in evaluation.lines[:LIVE_LINES]:
                moves = board.variation_san(line.moves[:8])
                rows.append(f"{score_label(line.score):>6}  {moves}")
            rows += [""] * (LIVE_LINES + 1 - len(rows))
            text = Text("\n".join(rows))
        self.update(text)


class GameReviewScreen(ModalScreen[int | None]):
    """A summary of both players; choosing a move returns its ply."""

    BINDINGS = [("escape,ctrl+r", "close", "Close")]

    def __init__(self, review: GameReview, players: dict[chess.Color, str], accent: str) -> None:
        super().__init__()
        self.review, self.players, self.accent = review, players, accent

    def _summary(self) -> Table:
        table = Table(box=None, expand=True, padding=(0, 1), header_style=f"bold {self.accent}")
        table.add_column("")
        for color in chess.COLORS:
            name, side = self.players[color], "White" if color else "Black"
            label = side if name.lower() == side.lower() else f"{side} · {name}"
            table.add_column(Text(label, overflow="ellipsis", no_wrap=True), justify="right")
        accuracies = [self.review.accuracy(color) for color in chess.COLORS]
        table.add_row("Accuracy", *("–" if a is None else f"{a:.0f}%" for a in accuracies))
        for label, judgement in (
            ("✓  Best moves", "best"),
            ("?! Inaccuracies", "inaccuracy"),
            ("?  Mistakes", "mistake"),
            ("?? Blunders", "blunder"),
        ):
            table.add_row(
                label, *(str(self.review.count(color, judgement)) for color in chess.COLORS)
            )
        return table

    def compose(self) -> ComposeResult:
        moments = self.review.key_moments
        with Vertical(classes="dialog", id="game-review-dialog"):
            yield Static("GAME REVIEW", classes="dialog-eyebrow")
            yield Static(self._summary(), id="game-review-summary")
            if moments:
                yield Static("Choose a move to see it on the board.", classes="form-hint")
                yield OptionList(
                    *(Option(self._moment(move), id=str(move.ply)) for move in moments),
                    id="key-moments",
                )
            else:
                yield Static("No inaccuracies, mistakes, or blunders found.", classes="form-hint")
            with Horizontal(classes="dialog-buttons"):
                yield Button("Back to the board", variant="primary", id="close-game-review")

    @staticmethod
    def _moment(move) -> Text:
        played = f"{move.number} {move.san}{move.symbol}"
        change = f"{score_label(move.before)} to {score_label(move.after)}"
        return Text(f"{played:<15} {change:<17} best {move.best_san}", no_wrap=True)

    def on_mount(self) -> None:
        if self.review.key_moments:
            self.query_one("#key-moments", OptionList).focus()

    @on(OptionList.OptionSelected, "#key-moments")
    def choose_move(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self.dismiss(int(event.option.id))

    @on(Button.Pressed, "#close-game-review")
    def action_close(self) -> None:
        self.dismiss(None)
