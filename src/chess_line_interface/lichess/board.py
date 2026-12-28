"""The shared layout and move entry of the full-screen Lichess boards."""

from __future__ import annotations

import chess
from rich.text import Text
from textual import events, on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Input, OptionList, Static

from ..move_validation import parse_move
from ..screens import PromotionScreen
from ..widgets import BoardFrame, ChessBoard, MoveHistory, MoveInput


class OnlineBoardScreen(Screen):
    """A board with a side panel. Subclasses decide what a submitted move means."""

    DEFAULT_CSS = """
    OnlineBoardScreen .online-title {
        height: 1;
        padding: 0 2;
        background: $surface;
        color: $accent;
        text-style: bold;
    }
    OnlineBoardScreen .online-body { height: 1fr; padding: 0 2; }
    OnlineBoardScreen .online-play { width: 1fr; align-horizontal: center; }
    OnlineBoardScreen .online-caption {
        height: 1;
        width: 100%;
        text-align: center;
        color: $accent;
        text-style: bold;
    }
    OnlineBoardScreen BoardFrame { height: 1fr; width: 100%; align-horizontal: center; }
    OnlineBoardScreen .online-detail {
        height: 1;
        width: 100%;
        text-align: center;
        color: $cli-muted;
    }
    OnlineBoardScreen .online-side { width: 35; margin-left: 2; }
    OnlineBoardScreen MoveHistory { height: 1fr; min-height: 2; scrollbar-size: 1 1; }
    OnlineBoardScreen .online-message { height: 1; padding: 0 2; color: $cli-muted; }
    OnlineBoardScreen .online-message.online-error { color: $error; }
    OnlineBoardScreen .online-input {
        height: 3;
        margin: 0 2;
        border: tall $cli-border;
        background: $panel;
    }
    OnlineBoardScreen .online-input:focus { border: tall $accent; }
    OnlineBoardScreen .online-buttons { height: auto; }
    OnlineBoardScreen .online-buttons Button {
        min-width: 0;
        margin-right: 1;
        background: $cli-button;
        color: $foreground;
    }
    OnlineBoardScreen .online-buttons Button:focus,
    OnlineBoardScreen .online-buttons Button:hover {
        background: $accent;
        color: $cli-on-accent;
    }
    OnlineBoardScreen .player-card {
        height: 4;
        padding: 0 1;
        border: round $cli-border;
        background: $panel;
    }
    OnlineBoardScreen .player-card.active-player {
        border: round $accent;
        background: $cli-active-panel;
    }
    OnlineBoardScreen .player-card.low-time { color: $error; }
    OnlineBoardScreen.online-short .online-input { height: 1; border: none; padding: 0 1; }
    OnlineBoardScreen.online-narrow .online-side { width: 29; margin-left: 1; }
    OnlineBoardScreen.online-narrow .online-body { padding: 0 1; }
    """
    BINDINGS = [
        ("escape", "leave", "Back"),
        ("f5", "flip", "Flip"),
        ("f6", "toggle_pieces", "ASCII"),
    ]
    heading = "LICHESS"
    placeholder = "Your move: e4, Nf3, O-O..."

    def __init__(self) -> None:
        super().__init__()
        self.flipped = False

    def compose_side(self) -> ComposeResult:
        raise NotImplementedError

    def compose(self) -> ComposeResult:
        yield Static(self.heading, classes="online-title", markup=False)
        with Horizontal(classes="online-body"):
            with Vertical(classes="online-play"):
                yield Static("", classes="online-caption", markup=False)
                with BoardFrame():
                    yield ChessBoard(renderer=self.app.renderer, palette=self.app.palette)
                yield Static("", classes="online-detail", markup=False)
            with Vertical(classes="online-side"):
                yield from self.compose_side()
        yield Static("", classes="online-message", markup=False)
        yield MoveInput(placeholder=self.placeholder, classes="online-input")
        yield Footer()

    def on_mount(self) -> None:
        self._apply_size()
        self.query_one(Input).focus()

    def on_resize(self, event: events.Resize) -> None:
        self._apply_size()

    def _apply_size(self) -> None:
        self.set_class(self.app.size.height < 30, "online-short")
        self.set_class(self.app.size.width < 90, "online-narrow")

    # What a subclass provides

    def current_board(self) -> chess.Board | None:
        """The position to show and to check moves against."""
        raise NotImplementedError

    def refuse_move(self) -> str | None:
        """Why a move cannot be made now, or None."""
        raise NotImplementedError

    def submit_move(self, move: chess.Move) -> None:
        raise NotImplementedError

    def run_command(self, command: str) -> None:
        raise ValueError(f"Unknown command '/{command}'.")

    def action_leave(self) -> None:
        self.dismiss(None)

    # Shared behavior

    def say(self, message: str, *, error: bool = False) -> None:
        if not self.is_running:
            return
        line = self.query_one(".online-message", Static)
        line.set_class(error, "online-error")
        line.update(Text(message))

    def show_position(self, caption: str, detail: str, history: object | None) -> None:
        board = self.current_board()
        if board is not None:
            self.query_one(ChessBoard).set_position(
                board.copy(), flipped=self.flipped, ascii_pieces=self.app.ascii_pieces
            )
        self.query_one(".online-caption", Static).update(Text(caption))
        self.query_one(".online-detail", Static).update(Text(detail))
        if history is not None:
            self.query_one(MoveHistory).update_line(history, "main", None)

    def action_flip(self) -> None:
        self.flipped = not self.flipped
        self._redraw()

    def action_toggle_pieces(self) -> None:
        self.app.ascii_pieces = not self.app.ascii_pieces
        self._redraw()

    def _redraw(self) -> None:
        board = self.current_board()
        if board is not None:
            self.query_one(ChessBoard).set_position(
                board.copy(), flipped=self.flipped, ascii_pieces=self.app.ascii_pieces
            )

    def try_move(self, text: str) -> None:
        board = self.current_board()
        if board is None:
            raise ValueError("The board is still loading.")
        refusal = self.refuse_move()
        if refusal:
            raise ValueError(refusal)
        self.submit_move(parse_move(board, text))

    # Every handler stops its event: the local game underneath listens for the same ones.

    @on(Input.Submitted)
    def _text_entered(self, event: Input.Submitted) -> None:
        event.stop()
        text = event.value.strip()
        event.input.value = ""
        if not text:
            return
        try:
            if text.startswith("/"):
                self.run_command(text[1:].strip().lower())
            else:
                self.try_move(text)
        except ValueError as exc:
            self.say(str(exc), error=True)

    @on(OptionList.OptionSelected)
    def _history_chosen(self, event: OptionList.OptionSelected) -> None:
        event.stop()

    @on(Button.Pressed)
    def _button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.press(event.button.id or "")

    def press(self, button: str) -> None:
        raise NotImplementedError

    @on(ChessBoard.SquareChosen)
    def _square_chosen(self, event: ChessBoard.SquareChosen) -> None:
        event.stop()
        board, widget, square = self.current_board(), self.query_one(ChessBoard), event.square
        refusal = self.refuse_move() if board is not None else "The board is still loading."
        if board is None or refusal:
            widget.selected = None
            self.say(refusal or "", error=True)
            return
        start = widget.selected
        if start == square:
            widget.selected = None
            return
        if start is not None:
            moves = [
                move
                for move in board.legal_moves
                if move.from_square == start and move.to_square == square
            ]
            if moves:
                widget.selected = None
                if moves[0].promotion:
                    squares = chess.square_name(start) + chess.square_name(square)

                    def promote(piece: str | None) -> None:
                        if piece:
                            self._try_from_board(squares + piece)

                    self.app.push_screen(PromotionScreen(), promote)
                else:
                    self._try_from_board(moves[0].uci())
                return
        piece = board.piece_at(square)
        if piece is not None and piece.color == board.turn:
            widget.selected = square
        elif start is not None:
            widget.selected = None
            self._try_from_board(chess.square_name(start) + chess.square_name(square))
        else:
            self.say("Choose one of your own pieces.", error=True)

    def _try_from_board(self, text: str) -> None:
        # The position can change while the promotion dialog is open, so check again.
        try:
            self.try_move(text)
        except ValueError as exc:
            self.say(str(exc), error=True)
