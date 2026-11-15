"""Terminal widgets: a real square grid, readable clocks, and a score sheet."""

from __future__ import annotations

import chess
from PIL import Image
from rich.style import Style
from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Digits, Static

from .artwork import image_widget, square_blocks, square_png
from .game import GameSession
from .time_controls import ClockMode


class ChessBoard(Widget, can_focus=True):
    BINDINGS = [
        ("up", "cursor(0, -1)", "Up"),
        ("down", "cursor(0, 1)", "Down"),
        ("left", "cursor(-1, 0)", "Left"),
        ("right", "cursor(1, 0)", "Right"),
        ("enter,space", "choose", "Select"),
        ("escape", "deselect", "Deselect"),
    ]

    class SquareChosen(Message):
        def __init__(self, square: chess.Square) -> None:
            self.square = square
            super().__init__()

    def __init__(self, *, renderer: str = "blocks", **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.position = chess.Board()
        self.flipped = False
        self.ascii_pieces = False
        self.renderer = renderer
        self._selected: chess.Square | None = None
        self.cursor_square = chess.E2
        self.cell_width = 6
        self.cell_height = 3
        self._cell_aspect = 2.0
        self._image_state: tuple | None = None
        self._image_widget = image_widget(renderer) if self.native_images else None

    @property
    def native_images(self) -> bool:
        return self.renderer in {"sixel", "kitty"}

    @property
    def selected(self) -> chess.Square | None:
        return self._selected

    @selected.setter
    def selected(self, square: chess.Square | None) -> None:
        self._selected = square
        self._sync_artwork()
        self.refresh()

    def compose(self) -> ComposeResult:
        if self._image_widget is not None:
            yield self._image_widget

    def on_mount(self) -> None:
        self.resize_board()

    def resize_board(self) -> None:
        size = self.app.size
        if self.native_images:
            from textual_image._terminal import get_cell_size

            pixels = get_cell_size()  # Cached before the app starts reading input.
            self._cell_aspect = pixels.height / pixels.width
        narrow = size.width < 100
        sidebar = 20 if size.width < 72 else (28 if narrow else 35)
        gutters = (2 if narrow else 6) + (1 if narrow else 2) + 6
        columns = max(2, (size.width - sidebar - gutters) // 8)
        overhead = 8 if size.height < 29 else 14
        rows = max(1, min(8, (size.height - overhead) // 8))
        while rows > 1 and round(rows * self._cell_aspect) > columns:
            rows -= 1
        self.cell_height = rows
        self.cell_width = min(columns, max(4, round(rows * self._cell_aspect)))
        self.styles.width = 8 * self.cell_width + 6
        self.styles.height = 8 * self.cell_height + 2
        if self._image_widget is not None:
            self._image_widget.styles.position = "absolute"
            self._image_widget.styles.offset = (3, 1)
            self._image_widget.styles.width = 8 * self.cell_width
            self._image_widget.styles.height = 8 * self.cell_height
        self._sync_artwork()
        self.refresh(layout=True)

    def set_position(self, board: chess.Board, *, flipped: bool, ascii_pieces: bool) -> None:
        self.position = board
        self.flipped = flipped
        self.ascii_pieces = ascii_pieces
        self.selected = None

    def _tiles(self) -> list[list[tuple[str, str, bool]]]:
        board = self.position
        last = board.peek() if board.move_stack else None
        targets = {
            move.to_square for move in board.legal_moves if move.from_square == self.selected
        }
        checked_king = board.king(board.turn) if board.is_check() else None
        tiles = []
        for row in range(8):
            rank = []
            for column in range(8):
                square = self._square(column, row)
                light = (chess.square_file(square) + chess.square_rank(square)) % 2 == 1
                background = "#E1D7BC" if light else "#7F9B85"
                if last and square in {last.from_square, last.to_square}:
                    background = "#D5C87F" if light else "#A9AF63"
                if square == self.selected:
                    background = "#E6B967"
                elif self.has_focus and square == self.cursor_square:
                    background = "#AAC7BA"
                if square == checked_king:
                    background = "#D78674"
                piece = board.piece_at(square)
                rank.append((piece.symbol() if piece else "", background, square in targets))
            tiles.append(rank)
        return tiles

    def board_png(self) -> Image.Image:
        """The exact raster sent to the native terminal image widget."""
        width = 96
        height = max(1, round(width * self.cell_height * self._cell_aspect / self.cell_width))
        artwork = Image.new("RGB", (8 * width, 8 * height))
        for row, rank in enumerate(self._tiles()):
            for column, (symbol, background, target) in enumerate(rank):
                artwork.paste(
                    square_png(symbol, background, target, width, height),
                    (column * width, row * height),
                )
        return artwork

    def _sync_artwork(self) -> None:
        if self._image_widget is None:
            return
        self._image_widget.display = not self.ascii_pieces
        if self.ascii_pieces:
            return
        state = (
            self.position.fen(),
            self.position.peek().uci() if self.position.move_stack else None,
            self.flipped,
            self.selected,
            self.cursor_square if self.has_focus else None,
            self.cell_width,
            self.cell_height,
            self._cell_aspect,
        )
        if state != self._image_state:
            self._image_widget.image = self.board_png()
            self._image_state = state

    def _square(self, column: int, row: int) -> chess.Square:
        return chess.square(
            7 - column if self.flipped else column, row if self.flipped else 7 - row
        )

    def on_click(self, event: events.Click) -> None:
        offset = event.get_content_offset(self)
        if offset is None:
            return
        x, y = offset
        column = (x - 3) // self.cell_width
        row = (y - 1) // self.cell_height
        if x >= 3 and y >= 1 and 0 <= column < 8 and 0 <= row < 8:
            self.focus()
            self.cursor_square = self._square(column, row)
            self.post_message(self.SquareChosen(self.cursor_square))

    def action_cursor(self, dx: int, dy: int) -> None:
        file, rank = chess.square_file(self.cursor_square), chess.square_rank(self.cursor_square)
        file += -dx if self.flipped else dx
        rank += dy if self.flipped else -dy
        self.cursor_square = chess.square(max(0, min(7, file)), max(0, min(7, rank)))
        self._sync_artwork()
        self.refresh()

    def action_choose(self) -> None:
        self.post_message(self.SquareChosen(self.cursor_square))

    def action_deselect(self) -> None:
        self.selected = None
        self.refresh()

    def on_focus(self) -> None:
        self._sync_artwork()
        self.refresh()

    def on_blur(self) -> None:
        self._sync_artwork()
        self.refresh()

    def render(self) -> Text:
        files = "hgfedcba" if self.flipped else "abcdefgh"
        text = Text(
            "   " + "".join(f.center(self.cell_width) for f in files) + "   \n", style="#9AAE9F"
        )
        letters = self.ascii_pieces or (not self.native_images and self.cell_height < 3)
        for row, tiles in enumerate(self._tiles()):
            rank = row + 1 if self.flipped else 8 - row
            for line in range(self.cell_height):
                middle = line == self.cell_height // 2
                text.append(f" {rank} " if middle else "   ", style="#9AAE9F")
                for symbol, background, target in tiles:
                    if letters:
                        marker = (symbol or ("." if target else " ")) if middle else " "
                        text.append(
                            marker.center(self.cell_width),
                            Style(
                                color="#FFFFFF" if symbol.isupper() else "#172D24",
                                bgcolor=background,
                                bold=True,
                            ),
                        )
                    elif self.native_images:
                        text.append(" " * self.cell_width, Style(bgcolor=background))
                    else:
                        text.append_text(
                            square_blocks(
                                symbol, background, target, self.cell_width, self.cell_height
                            )[line]
                        )
                text.append(f" {rank}" if middle else "  ", style="#9AAE9F")
                text.append("\n")
        text.append("   " + "".join(f.center(self.cell_width) for f in files), style="#9AAE9F")
        return text


class ClockCard(Vertical):
    def __init__(self, color: chess.Color, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.color = color

    def compose(self) -> ComposeResult:
        yield Static("", classes="clock-label")
        yield Digits("00:00", classes="clock-digits")
        yield Static("UNTIMED", classes="clock-text")
        yield Static("", classes="clock-note")

    def update_clock(self, session: GameSession, *, studying: bool = False) -> None:
        clock = session.clock
        active = clock.active == self.color and clock.running and not session.result
        color_name = "WHITE" if self.color else "BLACK"
        name = session.players[self.color]
        label = color_name if name.lower() == color_name.lower() else f"{color_name} / {name}"
        if active:
            label += "  >"
        self.query_one(".clock-label", Static).update(Text(label))
        self.set_class(active, "active-clock")
        low = session.control.timed and clock.remaining[self.color] < 20 and not session.result
        self.set_class(low, "low-time")
        display = session.clock_text(self.color)
        digits = session.control.timed and "d" not in display
        self.set_class(digits, "show-digits")
        if digits:
            self.query_one(Digits).update(display)
        self.query_one(".clock-text", Static).update(Text(display))
        if session.result:
            note = (
                "DRAW"
                if session.result.winner is None
                else ("WINNER" if session.result.winner == self.color else "GAME OVER")
            )
        elif not clock.started:
            note = "Ready when you are"
        elif not clock.running:
            note = "Paused for review" if studying else "Paused"
        elif clock.active != self.color:
            note = "Waiting"
        elif session.control.mode == ClockMode.DELAY and clock.delay_left > 0:
            note = f"Delay {clock.delay_left:.1f}s"
        elif len(session.control.stages) > 1:
            stage = session.control.stages[clock.stage_index[self.color]]
            note = f"Stage {clock.stage_index[self.color] + 1}"
            if stage.moves:
                note += f" / {stage.moves - clock.moves_in_stage[self.color]} moves to next"
        else:
            note = "Your move" if self.color == clock.active else "Waiting"
        self.query_one(".clock-note", Static).update(Text(note))


def score_sheet(session: GameSession, line: str = "main", selected_ply: int | None = None) -> Text:
    board = chess.Board(session.root_fen)
    moves = session.line_moves(line)
    text = Text()
    if not moves:
        return Text("Your story starts\nat move one.\n\nTry e4, d4, or Nf3.", style="#859C8C")
    for index, uci in enumerate(moves):
        if board.turn == chess.WHITE:
            if index:
                text.append("\n")
            text.append(f"{board.fullmove_number:>3}  ", style="#869D8E")
        elif index == 0:
            text.append(f"{board.fullmove_number:>3}  {'...':<10}", style="#869D8E")
        move = chess.Move.from_uci(uci)
        san = board.san(move)
        style = "bold #18271E on #E6B967" if selected_ply == index + 1 else "#E5ECDD"
        text.append(f"{san:<10}", style=style)
        board.push(move)
    return text


def material_summary(board: chess.Board, *, ascii_pieces: bool = False) -> Text:
    values = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
    balance = sum(
        value * (len(board.pieces(piece, chess.WHITE)) - len(board.pieces(piece, chess.BLACK)))
        for piece, value in values.items()
    )
    if balance == 0:
        return Text("Material even", style="#9AAE9F")
    side = "White" if balance > 0 else "Black"
    return Text(f"{side} +{abs(balance)} material", style="#E5BE7B")
