"""Terminal widgets: the board, the players' clocks, and the score sheet."""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence

import chess
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.geometry import Region, Size
from textual.message import Message
from textual.scroll_view import ScrollView
from textual.strip import Strip
from textual.timer import Timer
from textual.widget import Widget
from textual.widgets import Input, Static

from .analysis_widgets import EvalBar
from .artwork import BoardPainter, BoardView, ClockPainter
from .blocks import big_digits, piece_text_color, square_blocks
from .game import GameSession
from .picture import Picture, cell_pixels
from .themes import DEFAULT_THEME, ColorTheme
from .time_controls import ClockMode

MOVE_SECONDS = 0.22
FRAMES_PER_SECOND = 30


def last_move_squares(board: chess.Board) -> set[chess.Square]:
    if not board.move_stack:
        return set()
    move = board.peek()
    squares = {move.from_square, move.to_square}
    if board.chess960:
        before = board.copy()
        before.pop()
        if before.is_castling(move):
            rank = chess.square_rank(move.from_square)
            kingside = before.is_kingside_castling(move)
            squares.update(
                {chess.square(6 if kingside else 2, rank), chess.square(5 if kingside else 3, rank)}
            )
    return squares


def moved_pieces(
    before: Mapping[chess.Square, str], after: Mapping[chess.Square, str]
) -> list[tuple[str, chess.Square, chess.Square]]:
    """The pieces that changed squares, as (symbol, from, to), for one move in either direction."""
    left = {square: s for square, s in before.items() if after.get(square) != s}
    arrived = {square: s for square, s in after.items() if before.get(square) != s}
    if not arrived or len(arrived) > 2 or len(left) > 3:
        return []
    moves = []
    for end, symbol in sorted(arrived.items()):
        starts = [square for square, s in left.items() if s == symbol]
        if not starts:  # A promotion, or taking one back, changes the piece on the way.
            starts = [
                square
                for square, s in left.items()
                if s.isupper() == symbol.isupper() and "P" in (s + symbol).upper()
            ]
        if len(starts) == 1:
            moves.append((symbol, starts[0], end))
    return moves


class BoardFrame(Vertical):
    def on_resize(self, event: events.Resize) -> None:
        self.fit()

    def fit(self) -> None:
        """Size the board to the space left beside the evaluation bar, when that is shown."""
        size = self.content_size
        bars = self.query(EvalBar)
        width = size.width - sum(EvalBar.WIDTH for bar in bars if bar.display)
        board = self.query_one(ChessBoard)
        board.resize_board(Size(max(0, width), size.height))
        for bar in bars:
            bar.styles.height = board.styles.height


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

    def __init__(
        self, *, renderer: str = "blocks", palette: ColorTheme = DEFAULT_THEME, **kwargs: object
    ) -> None:
        super().__init__(**kwargs)
        self.position = chess.Board()
        self.flipped = False
        self.ascii_pieces = False
        self.renderer = renderer
        self.palette = palette
        self._selected: chess.Square | None = None
        self._hint: tuple[chess.Square, ...] = ()
        self.cursor_square = chess.E2
        self.cell_width = 6
        self.cell_height = 3
        self.picture = Picture(renderer, id="board-artwork") if self.native_images else None
        self._painter: BoardPainter | None = None
        self._view: BoardView | None = None  # What the picture shows now.
        self._animation: Timer | None = None
        self._pressed: chess.Square | None = None

    @property
    def native_images(self) -> bool:
        return self.renderer in {"sixel", "kitty"}

    @property
    def shows_picture(self) -> bool:
        return self.picture is not None and not self.ascii_pieces

    @property
    def selected(self) -> chess.Square | None:
        return self._selected

    @selected.setter
    def selected(self, square: chess.Square | None) -> None:
        self._selected = square
        self._sync()

    def set_hint(self, *squares: chess.Square) -> None:
        """Highlight a suggested piece and, when given a second square, the whole move."""
        if squares != self._hint:
            self._hint = squares
            self._sync()

    def compose(self) -> ComposeResult:
        if self.picture is not None:
            yield self.picture

    # Size

    def resize_board(self, size: Size) -> None:
        pixel_width, pixel_height = cell_pixels()
        aspect = pixel_height / pixel_width
        if self.picture is not None:
            rows = max(4, min(size.height, int(size.width / aspect)))
            columns = max(8, min(size.width, round(rows * aspect)))
        else:
            fit = max(1, (size.height - 2) // 8)
            while fit > 1 and round(fit * aspect) > (size.width - 6) // 8:
                fit -= 1
            rows = 8 * fit + 2
            columns = 8 * min((size.width - 6) // 8, max(4, round(fit * aspect))) + 6
        self.cell_height = max(1, (rows - 2) // 8)
        self.cell_width = max(2, (columns - 6) // 8)
        self.styles.width, self.styles.height = columns, rows
        if self.picture is not None:
            self.picture.styles.width, self.picture.styles.height = columns, rows
            pixels = columns * pixel_width, rows * pixel_height
            painter = self._painter
            if painter is None or (painter.width, painter.height) != pixels:
                self._painter = BoardPainter(*pixels, self.palette)
                self._view = None
        self._sync()

    def square_offset(self, square: chess.Square) -> tuple[int, int]:
        """The cell at the center of a square, relative to this widget."""
        if self.shows_picture and self._painter is not None:
            width, height = cell_pixels()
            x, y = self._painter.corner(square, self.flipped)
            half = self._painter.square / 2
            return int((x + half) / width), int((y + half) / height)
        file, rank = chess.square_file(square), chess.square_rank(square)
        column, row = (7 - file, rank) if self.flipped else (file, 7 - rank)
        return (
            3 + column * self.cell_width + self.cell_width // 2,
            1 + row * self.cell_height + self.cell_height // 2,
        )

    def _square_at(self, x: int, y: int) -> chess.Square | None:
        if self.shows_picture and self._painter is not None:
            width, height = cell_pixels()
            return self._painter.square_at((x + 0.5) * width, (y + 0.5) * height, self.flipped)
        column, row = (x - 3) // self.cell_width, (y - 1) // self.cell_height
        return self._square(column, row) if 0 <= column < 8 and 0 <= row < 8 else None

    def _square(self, column: int, row: int) -> chess.Square:
        return chess.square(
            7 - column if self.flipped else column, row if self.flipped else 7 - row
        )

    # What is shown

    def set_position(self, board: chess.Board, *, flipped: bool, ascii_pieces: bool) -> None:
        self.position = board
        self.flipped = flipped
        self.ascii_pieces = ascii_pieces
        self._hint = ()
        self.selected = None

    def set_palette(self, palette: ColorTheme) -> None:
        self.palette = palette
        if self._painter is not None:
            self._painter = BoardPainter(self._painter.width, self._painter.height, palette)
            self._view = None
        self._sync()

    def view(self) -> BoardView:
        board, palette = self.position, self.palette
        colors: dict[chess.Square, str] = {}
        for square in last_move_squares(board):
            light = (chess.square_file(square) + chess.square_rank(square)) % 2 == 1
            colors[square] = palette.last_light if light else palette.last_dark
        targets: frozenset[chess.Square] = frozenset()
        arrow = None
        if self.selected is not None:
            colors[self.selected] = palette.selected_square
            targets = frozenset(
                move.to_square for move in board.legal_moves if move.from_square == self.selected
            )
        elif self._hint:
            colors[self._hint[0]] = palette.selected_square
            if len(self._hint) == 2:
                arrow = (self._hint[0], self._hint[1])
        king = board.king(board.turn) if board.is_check() else None
        if king is not None:
            colors[king] = palette.check_square
        return BoardView(
            pieces={square: piece.symbol() for square, piece in board.piece_map().items()},
            colors=colors,
            targets=targets,
            cursor=self.cursor_square if self.has_focus else None,
            arrow=arrow,
            flipped=self.flipped,
        )

    def board_png(self):
        """The whole board as the image terminals receive it."""
        assert self._painter is not None
        return self._painter.paint(self.view())

    def _sync(self) -> None:
        """Bring the screen up to date, drawing only the squares that changed."""
        self.refresh()
        if self.picture is None:
            return
        self.picture.display = not self.ascii_pieces
        if self.ascii_pieces or self._painter is None:
            return
        view, before = self.view(), self._view
        if view == before:
            return
        self._stop_slide()
        self._view = view
        painter = self._painter
        if before is None or before.flipped != view.flipped:
            self.picture.show(
                painter.paint(view), painter.sample() if self.renderer == "sixel" else None
            )
            return
        moves = moved_pieces(before.pieces, view.pieces)
        changed = view.changes(before)
        if moves and self.renderer == "sixel" and self.picture.can_draw:
            self._slide(before, view, moves, changed)
        else:
            self._patch(view, changed)

    def _patch(self, view: BoardView, changed: set[chess.Square]) -> None:
        assert self._painter is not None and self.picture is not None
        if self.renderer != "sixel" or len(changed) > 24:
            box = self._painter.box(changed, view.flipped)
            self.picture.patch(self._painter.paint(view, box), box[:2])
            return
        for group in _neighbors(changed):
            box = self._painter.box(group, view.flipped)
            self.picture.patch(self._painter.paint(view, box), box[:2])

    # Movement

    def _slide(
        self,
        before: BoardView,
        view: BoardView,
        moves: list[tuple[str, chess.Square, chess.Square]],
        changed: set[chess.Square],
    ) -> None:
        painter, picture = self._painter, self.picture
        assert painter is not None and picture is not None
        ends = {end for _, _, end in moves}
        starts = {start for _, start, _ in moves}
        pieces = {square: s for square, s in view.pieces.items() if square not in ends}
        # A captured piece stays until the one that takes it has arrived.
        pieces.update({end: before.pieces[end] for end in ends - starts if end in before.pieces})
        still = BoardView(pieces, view.colors, flipped=view.flipped)
        paths = [
            (symbol, painter.corner(start, view.flipped), painter.corner(end, view.flipped))
            for symbol, start, end in moves
        ]
        began: float | None = None
        previous = [start for _, start, _ in paths]

        def draw(progress: float) -> None:
            nonlocal previous
            eased = progress * progress * (3 - 2 * progress)
            current = [
                (start[0] + (end[0] - start[0]) * eased, start[1] + (end[1] - start[1]) * eased)
                for _, start, end in paths
            ]
            moving = [(path[0], at) for path, at in zip(paths, current, strict=True)]
            for old, new in zip(previous, current, strict=True):
                reach = painter.square + painter.pad
                box = picture.cell_box(
                    (
                        max(0, int(min(old[0], new[0])) - painter.pad),
                        max(0, int(min(old[1], new[1])) - painter.pad),
                        min(painter.width, int(max(old[0], new[0])) + reach + 1),
                        min(painter.height, int(max(old[1], new[1])) + reach + 1),
                    )
                )
                picture.overlay(painter.paint(still, box, moving=moving), box[:2])
            previous = current

        def frame() -> None:
            nonlocal began
            now = time.monotonic()
            if began is None:
                began = now - 1 / FRAMES_PER_SECOND
            progress = min(1.0, (now - began) / MOVE_SECONDS)
            if progress >= 1 or not picture.can_draw:
                self._stop_slide()
                return
            draw(progress)

        def settle() -> None:
            # Everything the pieces passed over, whichever frame was drawn last.
            squares = set(changed)
            for old, (_, start, end) in zip(previous, paths, strict=True):
                for at in (old, start, end):
                    for dx in (0, painter.square - 1):
                        for dy in (0, painter.square - 1):
                            square = painter.square_at(at[0] + dx, at[1] + dy, view.flipped)
                            if square is not None:
                                squares.add(square)
            self._patch(view, squares)

        self._settle = settle
        # The rest of the screen may take a while to update before the next frame, so the pieces
        # stay visible where they are, and the time starts to count at that frame.
        with picture.together():
            self._patch(still, changed)
            draw(0)
        self._animation = self.set_interval(1 / FRAMES_PER_SECOND, frame)

    def _stop_slide(self) -> None:
        """End any movement at once, with every piece on its final square."""
        if self._animation is not None:
            self._animation.stop()
            self._animation = None
            self._settle()

    # Input

    def on_mouse_down(self, event: events.MouseDown) -> None:
        offset = event.get_content_offset(self)
        self._pressed = self._square_at(*offset) if offset is not None else None

    def on_click(self, event: events.Click) -> None:
        offset = event.get_content_offset(self)
        square = self._square_at(*offset) if offset is not None else None
        pressed, self._pressed = self._pressed, None
        if square is None:
            return
        self.focus()
        if pressed is not None and pressed != square and pressed != self.selected:
            self.post_message(self.SquareChosen(pressed))  # The piece was dragged.
        self.cursor_square = square
        self.post_message(self.SquareChosen(square))

    def action_cursor(self, dx: int, dy: int) -> None:
        file, rank = chess.square_file(self.cursor_square), chess.square_rank(self.cursor_square)
        file += -dx if self.flipped else dx
        rank += dy if self.flipped else -dy
        self.cursor_square = chess.square(max(0, min(7, file)), max(0, min(7, rank)))
        self._sync()

    def action_choose(self) -> None:
        self.post_message(self.SquareChosen(self.cursor_square))

    def action_deselect(self) -> None:
        self.selected = None

    def on_focus(self) -> None:
        self._sync()

    def on_blur(self) -> None:
        self._sync()

    def on_unmount(self) -> None:
        if self._animation is not None:
            self._animation.stop()

    # The board as text

    def _tiles(self) -> list[list[tuple[str, str, bool]]]:
        view, palette = self.view(), self.palette
        rows = []
        for row in range(8):
            rank = []
            for column in range(8):
                square = self._square(column, row)
                light = (chess.square_file(square) + chess.square_rank(square)) % 2 == 1
                color = palette.light_square if light else palette.dark_square
                color = view.colors.get(square, color)
                if square == view.cursor and square != self.selected:
                    color = palette.cursor_square
                elif view.arrow is not None and square == view.arrow[1]:
                    color = palette.cursor_square
                rank.append((view.pieces.get(square, ""), color, square in view.targets))
            rows.append(rank)
        return rows

    def render(self) -> Text:
        if self.shows_picture:
            return Text("")
        frame = Style(color=self.palette.inlay, bgcolor=self.palette.frame)
        files = "hgfedcba" if self.flipped else "abcdefgh"
        letters = "   " + "".join(f.center(self.cell_width) for f in files) + "   "
        text = Text(letters + "\n", style=frame, no_wrap=True)
        plain = self.ascii_pieces or self.cell_height < 3
        for row, tiles in enumerate(self._tiles()):
            rank = row + 1 if self.flipped else 8 - row
            for line in range(self.cell_height):
                middle = line == self.cell_height // 2
                text.append(f" {rank} " if middle else "   ", frame)
                for symbol, background, target in tiles:
                    if plain:
                        marker = (symbol or ("•" if target else " ")) if middle else " "
                        text.append(
                            marker.center(self.cell_width),
                            Style(
                                color=piece_text_color(background), bgcolor=background, bold=True
                            ),
                        )
                    else:
                        text.append_text(
                            square_blocks(
                                symbol,
                                background,
                                target,
                                self.cell_width,
                                self.cell_height,
                                palette=self.palette,
                            )[line]
                        )
                text.append(f" {rank} \n" if middle else "   \n", frame)
        text.append(letters, frame)
        return text


def _neighbors(squares: set[chess.Square]) -> list[set[chess.Square]]:
    """Split squares into groups that touch, so that distant changes are drawn separately."""
    groups: list[set[chess.Square]] = []
    for square in sorted(squares):
        touching = [g for g in groups if any(chess.square_distance(square, s) <= 1 for s in g)]
        groups = [g for g in groups if g not in touching]
        groups.append({square}.union(*touching))
    return groups


CAPTURE_ORDER = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def captured_pieces(
    root: chess.Board, board: chess.Board, color: chess.Color
) -> tuple[list[chess.PieceType], int]:
    """The opponent's pieces that are gone, and how many points ``color`` is ahead."""
    gone = [
        piece
        for piece in CAPTURE_ORDER
        for _ in range(len(root.pieces(piece, not color)) - len(board.pieces(piece, not color)))
    ]
    lead = sum(
        value * (len(board.pieces(piece, color)) - len(board.pieces(piece, not color)))
        for piece, value in VALUES.items()
    )
    return gone, lead


class ClockCard(Vertical):
    """A player's name, remaining time, and captured pieces."""

    def __init__(self, color: chess.Color, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.color = color

    def compose(self) -> ComposeResult:
        yield Static("", classes="clock-digits")
        yield Static("", classes="clock-label")
        yield Static("", classes="clock-captures")
        yield Static("", classes="clock-note")

    def update_captures(
        self, root: chess.Board, board: chess.Board, *, ascii_pieces: bool, palette: ColorTheme
    ) -> None:
        gone, lead = captured_pieces(root, board, self.color)
        # The taken pieces have the opponent's color.
        shade = palette.muted if self.color else palette.foreground
        names = "PNBRQ" if ascii_pieces else ("♟\ufe0e", "♞", "♝", "♜", "♛")  # Text, not emoji.
        text = Text("".join(names[CAPTURE_ORDER.index(piece)] for piece in gone), style=shade)
        if lead > 0:
            text.append(f" +{lead}" if gone else f"+{lead}", palette.accent)
        text.no_wrap = True
        self.query_one(".clock-captures", Static).update(text)

    def update_clock(self, session: GameSession, *, studying: bool = False) -> None:
        clock = session.clock
        active = clock.active == self.color and clock.running and not session.result
        color_name = "White" if self.color else "Black"
        computer = session.computer
        if computer is not None:
            label = (
                f"Stockfish {computer.difficulty}"
                if self.color == computer.side
                else f"You · {color_name}"
            )
        else:
            label = session.players[self.color]
        self.set_class(active, "active-clock")
        low = session.control.timed and clock.remaining[self.color] < 20 and not session.result
        self.set_class(low, "low-time")
        display = session.clock_text(self.color) if session.control.timed else ""
        name = Text(label)
        if self.app.screen_stack[0].has_class("narrow-screen") and display:
            name = Text(f"{display}  {label}")  # One line has to hold everything.
        self.query_one(".clock-label", Static).update(name)
        digits = big_digits(display) if len(display) <= 5 and self.size.width >= 18 else None
        self.set_class(digits is not None, "tall-digits")
        self.query_one(".clock-digits", Static).display = bool(display)
        self.query_one(".clock-digits", Static).update(digits or Text(display, style="bold"))
        note = ""
        if session.result:
            winner = session.result.winner
            note = "Draw" if winner is None else ("Winner" if winner == self.color else "")
        elif clock.started and not clock.running and clock.active == self.color:
            note = "Paused for review" if studying else "Paused"
        elif not active:
            pass
        elif session.control.mode == ClockMode.DELAY and clock.delay_left > 0:
            note = f"Delay {clock.delay_left:.1f}s"
        elif len(session.control.stages) > 1:
            stage = session.control.stages[clock.stage_index[self.color]]
            note = f"Stage {clock.stage_index[self.color] + 1}"
            if stage.moves:
                note += f", {stage.moves - clock.moves_in_stage[self.color]} moves left"
        self.query_one(".clock-note", Static).update(Text(note, no_wrap=True))


class ClockPicture(Picture):
    """The twin clock. Only a dial whose time or turn changed is drawn again."""

    def __init__(self, renderer: str, palette: ColorTheme, **kwargs: object) -> None:
        super().__init__(renderer, **kwargs)
        self.palette = palette
        self._painter: ClockPainter | None = None
        self._dials: dict[chess.Color, tuple[int, bool]] = {}

    def set_palette(self, palette: ColorTheme) -> None:
        self.palette = palette
        self._painter = None

    def update_clock(self, session: GameSession) -> None:
        if not self.display or not self.size.area:
            return
        width, height = cell_pixels()
        pixels = self.size.width * width, self.size.height * height
        clock = session.clock
        active = clock.active if clock.running and not session.result else None
        dials = {
            color: (-int(-clock.remaining[color] // 1), active == color) for color in chess.COLORS
        }
        painter = self._painter
        if painter is None or (painter.width, painter.height) != pixels:
            self._painter = painter = ClockPainter(*pixels, self.palette)
            image = painter.paint({color: dials[color][0] for color in dials}, active)
            sample = painter.paint({color: 2000 for color in dials}, not active)
            both = image.copy()
            both.paste(sample.crop((0, 0, sample.width // 2, sample.height)), (0, 0))
            self.show(image, both)
        else:
            for color, dial in dials.items():
                if dial != self._dials.get(color):
                    self.patch(painter.paint_dial(color, *dial), painter.dial_box(color)[:2])
        self._dials = dials


class MoveHistory(ScrollView, can_focus=True):
    """A paper score sheet. Click a move, or choose one with the arrow keys and Enter."""

    BINDINGS = [
        ("up", "move(-2)", "Up"),
        ("down", "move(2)", "Down"),
        ("left", "move(-1)", "Previous"),
        ("right", "move(1)", "Next"),
        ("enter", "choose", "Show"),
    ]

    class MoveChosen(Message):
        """The number of half-moves on the board after the chosen move."""

        def __init__(self, ply: int) -> None:
            self.ply = ply
            super().__init__()

    def __init__(self, *, palette: ColorTheme = DEFAULT_THEME, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.palette = palette
        self.moves: tuple[str, ...] = ()  # With their review marks.
        self._line: tuple | None = None
        self._first_number = 1
        self._black_first = False
        self._ply: int | None = None
        self.cursor = 0

    def set_palette(self, palette: ColorTheme) -> None:
        self.palette = palette
        self.refresh()

    def update_line(
        self, session: GameSession, line: str, ply: int | None, marks: Sequence[str] = ()
    ) -> None:
        moves = tuple(session.line_moves(line))
        key = (session, line, moves, tuple(marks))
        if key == self._line and ply == self._ply:
            return
        if key != self._line:
            board = session.root_board()
            self._first_number, self._black_first = board.fullmove_number, not board.turn
            names = []
            for index, uci in enumerate(moves):
                move = chess.Move.from_uci(uci)
                mark = f" {marks[index]}" if index < len(marks) and marks[index] else ""
                names.append(board.san(move) + mark)
                board.push(move)
            self.moves = tuple(names)
            self._line = key
            self.virtual_size = Size(self.size.width, self._rows)
        self._ply = ply
        self.cursor = len(moves) if ply is None else ply
        self._show_cursor()

    @property
    def _rows(self) -> int:
        return 1 + (len(self.moves) + self._black_first + 1) // 2

    def _show_cursor(self) -> None:
        row = 1 + max(0, self.cursor - 1 + self._black_first) // 2
        if self.cursor <= 1:
            row = 0
        self.call_after_refresh(
            self.scroll_to_region, Region(0, row, 1, 1), animate=False, force=True
        )
        self.refresh()

    def on_resize(self) -> None:
        self.virtual_size = Size(self.size.width, self._rows)
        self._show_cursor()

    def _columns(self) -> tuple[int, int]:
        """Where White's and Black's moves start."""
        return 6, 6 + (self.size.width - 6) // 2

    def render_line(self, y: int) -> Strip:
        palette, width = self.palette, self.size.width
        row = y + self.scroll_offset.y
        paper = palette.paper if row % 2 else palette.paper_line
        plain = Style(color=palette.ink, bgcolor=paper)
        faint = Style.combine([plain, Style(dim=False, color=_mix(palette.ink, paper))])
        white, black = self._columns()
        if row == 0:
            header = f"{'':{white}}{'White':{black - white}}Black"
            return Strip([Segment(f"{header:{width}.{width}}", faint + Style(bold=True))], width)
        index = 2 * (row - 1) - self._black_first
        number = str(self._first_number + row - 1) if row < self._rows else ""
        segments = [Segment(f"{number:>4}  ", faint)]
        for ply, room in ((index + 1, black - white), (index + 2, width - black)):
            name = self.moves[ply - 1] if 1 <= ply <= len(self.moves) else ""
            style = plain
            if name and ply == self.cursor:
                style = Style(color=palette.on_accent, bgcolor=palette.accent, bold=True)
            elif name.endswith("?"):
                style = plain + Style(bold=True)
            label = f"{name:{room - 1}.{room - 1}}"
            segments += [Segment(label, style), Segment(" ", plain)]
        return Strip(segments, width)

    def on_click(self, event: events.Click) -> None:
        offset = event.get_content_offset(self)
        if offset is None:
            return
        row = offset.y + self.scroll_offset.y
        ply = 2 * (row - 1) - self._black_first + (2 if offset.x >= self._columns()[1] else 1)
        if row > 0 and 1 <= ply <= len(self.moves):
            self.post_message(self.MoveChosen(ply))

    def action_move(self, plies: int) -> None:
        if self.moves:
            self.cursor = max(1, min(len(self.moves), self.cursor + plies))
            self._show_cursor()

    def action_choose(self) -> None:
        if self.cursor:
            self.post_message(self.MoveChosen(self.cursor))


def _mix(front: str, back: str) -> str:
    from textual.color import Color

    return Color.parse(back).blend(Color.parse(front), 0.6).hex


class MoveInput(Input):
    """Submit on Enter in key order, so fast typing never runs into the next move."""

    async def _on_key(self, event: events.Key) -> None:
        if event.key != "enter":
            await super()._on_key(event)
            return
        # Textual runs an Enter binding only after keys that are already queued.
        event.stop()
        event.prevent_default()
        await self.action_submit()
        self.value = ""
