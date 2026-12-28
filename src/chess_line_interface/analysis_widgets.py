"""The evaluation bar, the engine's preferred lines, and the game review dialog."""

from __future__ import annotations

import chess
import chess.engine
from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Button, OptionList, Static
from textual.widgets.option_list import Option

from .analysis import LIVE_LINES, Evaluation, GameReview, score_label, win_chance

# The bar shows the two players rather than the theme, so it keeps piece colors.
WHITE_FILL = "#EBD3A6"
BLACK_FILL = "#3E2A20"
BLOCKS = " ▁▂▃▄▅▆▇█"


def white_share(score: chess.engine.Score) -> float:
    """White's winning chances in percent, counting a forced mate as certain."""
    chance = win_chance(score)
    if score.is_mate():
        return 100.0 if chance > 50 else 0.0
    return chance


def evaluation_graph(review: GameReview, width: int, height: int, *, marks: str) -> Text:
    """White's chances over the whole game, with a mark under each serious mistake."""
    moves = review.moves
    text = Text(no_wrap=True)
    if not moves:
        return text
    # Every column shows one move; short games repeat columns and long ones skip moves.
    shown = [moves[column * len(moves) // width] for column in range(width)]
    columns = [fill_rows(white_share(move.after), height, flipped=False) for move in shown]
    for row in range(height):
        for column in columns:
            block, color, background = column[row]
            text.append(block, Style(color=color, bgcolor=background))
        text.append("\n")
    signs = [" "] * width
    for index, move in enumerate(moves):
        if move.judgement in {"mistake", "blunder"}:
            signs[min(width - 1, (2 * index + 1) * width // (2 * len(moves)))] = "▲"
    text.append("".join(signs), marks)
    return text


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
    """A vertical bar: the more White is winning, the more of it is light."""

    WIDTH = 7
    # What the bar shows while it glides to a new evaluation.
    shown: reactive[float] = reactive(50.0)

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.evaluation: Evaluation | None = None
        self.flipped = False
        self.display = False

    def show(self, evaluation: Evaluation | None, *, flipped: bool) -> None:
        self.evaluation, self.flipped = evaluation, flipped
        if evaluation is not None:
            chance = white_share(evaluation.score)
            if self.is_attached and self.display:
                self.animate("shown", chance, duration=0.4, easing="out_cubic")
            else:
                self.shown = chance
        self.refresh()

    def render(self) -> Text:
        label = score_label(self.evaluation.score) if self.evaluation else "…"
        text = Text(label.center(self.WIDTH) + "\n", style="bold")
        for block, color, background in fill_rows(
            self.shown, max(1, self.size.height - 2), flipped=self.flipped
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
        text.no_wrap, text.overflow = True, "ellipsis"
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
            yield Static("", id="review-graph")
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

    def on_resize(self) -> None:
        graph = self.query_one("#review-graph", Static)
        graph.display = self.app.size.height >= 30
        width = self.query_one("#game-review-dialog").content_size.width
        graph.update(evaluation_graph(self.review, max(8, width), 6, marks=self.accent))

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
