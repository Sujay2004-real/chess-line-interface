"""The full-screen Chess Line Interface application."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path

import chess
import chess.engine
from rich.text import Text
from textual import events, on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Input, OptionList, Static
from textual.worker import Worker

from . import __version__
from .analysis_mode import AnalysisMode
from .analysis_widgets import AnalysisLines, EvalBar
from .artwork import Renderer, resolve_renderer
from .draw_rules import DrawAction, is_dead_position
from .engine import MISSING_ENGINE, Stockfish
from .formats import NewGameOptions
from .game import GameSession
from .lichess.lobby import LichessScreen
from .move_validation import parse_move
from .paths import games_directory
from .screens import (
    ConfirmScreen,
    DrawScreen,
    HelpScreen,
    LoadScreen,
    NewGameScreen,
    PromotionScreen,
    ResumeScreen,
    ThemeScreen,
)
from .storage import GameStore, load_game
from .themes import THEMES, get_color_theme
from .time_controls import ClockMode, parse_control
from .widgets import (
    BoardFrame,
    ChessBoard,
    ClockCard,
    MoveHistory,
    MoveInput,
    material_summary,
)


class ChessApp(AnalysisMode, App[None]):
    TITLE = "Chess Line Interface"
    SUB_TITLE = "Chess at the speed of your terminal"
    CSS_PATH = "app.tcss"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [
        Binding("f1", "help", "Help"),
        Binding("f2", "toggle_clock", "Start / pause"),
        Binding("f3", "review", "Review"),
        Binding("f4", "new_game", "New game"),
        Binding("f5", "flip", "Flip"),
        Binding("f6", "toggle_pieces", "ASCII", show=False),
        Binding("f7", "theme", "Theme"),
        Binding("f8", "draw", "Draw"),
        Binding("f9", "lichess", "Lichess"),
        Binding("f10", "analyze", "Analyze"),
        Binding("ctrl+t", "hint", "Hint"),
        Binding("ctrl+r", "game_review", "Game review"),
        Binding("ctrl+s", "save", "Save"),
        Binding("ctrl+o", "load", "Load", show=False),
        Binding("ctrl+e", "export", "Export", show=False),
        Binding("ctrl+left", "step(-1)", "Previous", show=False, priority=True),
        Binding("ctrl+right", "step(1)", "Next", show=False, priority=True),
        Binding("ctrl+home", "first", "First", show=False, priority=True),
        Binding("ctrl+end", "live", "Live", show=False, priority=True),
        Binding("ctrl+q", "quit", "Save & quit", priority=True),
    ]

    def __init__(
        self,
        game: GameSession | None = None,
        *,
        data_dir: Path | None = None,
        show_setup: bool = True,
        ascii_pieces: bool = False,
        color_theme: str | None = None,
        renderer: Renderer = "auto",
        auto_save: bool = True,
        stockfish: Path | None = None,
        open_lichess: bool = False,
        open_puzzles: bool = False,
        on_ready: Callable[[], object] | None = None,
    ) -> None:
        super().__init__()
        self.game = game or GameSession(parse_control("untimed"))
        self.store = GameStore(data_dir or games_directory())
        self.palette = get_color_theme(color_theme or self.store.load_theme())
        for palette in THEMES:
            self.register_theme(palette.as_textual_theme())
        self.theme = self.palette.id
        self.show_setup = show_setup
        self.open_lichess = open_lichess
        self.open_puzzles = open_puzzles
        self.ascii_pieces = ascii_pieces
        self.renderer = resolve_renderer(renderer)
        self.auto_save = auto_save
        self.stockfish = stockfish
        self._engine: Stockfish | None = None
        self._engine_worker: Worker[None] | None = None
        self.flipped = self.game.computer is not None and self.game.computer.side == chess.WHITE
        self.line = "main"
        self.review_ply: int | None = None
        self._game_screen: Screen | None = None
        self._last_save_error = ""
        self._shown_result = self.game.result
        self._quit_requested = False
        self._on_ready = on_ready
        self._init_analysis()

    @property
    def studying(self) -> bool:
        return self.line != "main" or self.review_ply is not None

    @property
    def display_board(self) -> chess.Board:
        if not self.studying:
            return self.game.board.copy()
        return self.game.board_at(self.review_ply, line=self.line)

    def compose(self) -> ComposeResult:
        with Horizontal(id="masthead"):
            yield Static(self._brand_text(), id="brand")
            yield Static(f"LOCAL TWO-PLAYER  /  v{__version__}", id="edition")
            yield Button("Show moves", id="history-button", classes="masthead-button", compact=True)
            yield Button(
                "Game review", id="game-review-button", classes="masthead-button", compact=True
            )
            yield Button("Analyze", id="analyze-button", classes="masthead-button", compact=True)
            yield Button(
                "Back to live game", id="live-button", classes="masthead-button", compact=True
            )
        with Horizontal(id="toolbar"):
            yield Button("New game", id="new-button")
            yield Button("Start", variant="primary", id="clock-button")
            yield Button("Review", id="review-button")
            yield Button("Flip", id="flip-button")
            yield Button("Save", id="save-button")
            yield Button("Load", id="load-button")
            yield Button("Theme", id="theme-button")
            yield Button("Draw", id="draw-button")
            yield Button("Lichess", id="lichess-button")
            yield Button("Help", id="help-button")
        with Container(id="workspace"):
            with Vertical(id="play-panel"):
                yield Static("Ready · F2 to start", id="board-caption")
                with BoardFrame(id="board-frame"):
                    yield EvalBar(id="eval-bar")
                    yield ChessBoard(id="board", renderer=self.renderer, palette=self.palette)
                yield Static("", id="board-detail")
                yield Static("", id="material")
            with Vertical(id="clock-panel"):
                yield ClockCard(chess.BLACK, id="black-clock")
                yield ClockCard(chess.WHITE, id="white-clock")
            with Vertical(id="score-panel"):
                yield Static("Move history", id="score-title")
                yield AnalysisLines(id="analysis-lines")
                yield MoveHistory(id="score-sheet")
        yield Static("Select a time format, then make your move.", id="activity", markup=False)
        yield MoveInput(
            placeholder="Your move: e4, Nf3, O-O...   /help for commands", id="move-input"
        )
        yield Footer()

    def on_mount(self) -> None:
        self._game_screen = self.screen
        self._apply_size()
        self.refresh_game()
        self.set_interval(0.1, self._tick)
        self.set_interval(5, self._periodic_save)
        self.main_query("#move-input", Input).focus()
        if self.open_lichess or self.open_puzzles:
            self.call_after_refresh(partial(self._show_lichess, open_puzzles=self.open_puzzles))
        elif self.show_setup:
            self.call_after_refresh(self._offer_resume)
        elif self.game.result:
            self.say(f"{self.game.result.score} / {self.game.result.reason}. F3 to review.")
        elif self.game.computer is not None and self.stockfish is None:
            self.say(MISSING_ENGINE + " You can still review this game.", error=True)
        elif self.game.clock.running:
            if self.game.computer:
                self.say("Stockfish plays automatically on its turn.")
            else:
                self.say(f"{self.game.side_to_move} to move. Type a move or select a piece.")
        elif self.game.clock.started and not self.game.clock.running and not self.game.result:
            self.say("Game restored. Press F2 to resume; review it with F3.")
        else:
            self.say("Press F2 to start, or New game to choose a time format.")
        if self._on_ready is not None:
            self.call_after_refresh(self._on_ready)

    def main_query(self, selector: str, widget_type: type):
        assert self._game_screen is not None
        return self._game_screen.query_one(selector, widget_type)

    def on_resize(self, event: events.Resize) -> None:
        if self._game_screen and self._running:
            # App updates its cached size after dispatching the subclass handler.
            self.call_after_refresh(self._apply_size)

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        board_actions = {
            "step",
            "first",
            "live",
            "toggle_clock",
            "review",
            "new_game",
            "flip",
            "toggle_pieces",
            "save",
            "load",
            "export",
            "help",
            "theme",
            "draw",
            "lichess",
            "analyze",
            "hint",
            "game_review",
        }
        if action == "quit" and getattr(self.screen, "confirms_quit", False):
            return False  # A live online game asks before leaving its clock running.
        if action in board_actions and self._game_screen:
            return self.screen is self._game_screen
        return True

    def _apply_size(self) -> None:
        assert self._game_screen is not None
        self._game_screen.set_class(self.size.width < 100, "narrow-screen")
        self._game_screen.set_class(
            self.size.width < 100 or self.size.height < 38, "compact-screen"
        )
        self._game_screen.set_class(self.size.height < 30, "short-screen")
        self._game_screen.set_class(self.size.width < 72, "tiny-screen")

    def say(self, message: str, *, error: bool = False) -> None:
        if self._game_screen:
            activity = self.main_query("#activity", Static)
            activity.set_class(error, "activity-error")
            activity.update(Text(message))

    def _brand_text(self) -> Text:
        return Text.assemble(
            ("CLI", f"bold {self.palette.accent}"),
            ("  /  CHESS LINE INTERFACE", f"bold {self.palette.foreground}"),
        )

    def apply_color_theme(self, name: str) -> None:
        """Update colors without changing the game, review position, or selected piece."""
        self.palette = get_color_theme(name)
        self.theme = self.palette.id
        if self._game_screen and self._running:
            self.main_query("#brand", Static).update(self._brand_text())
            self.main_query("#board", ChessBoard).set_palette(self.palette)
            self.main_query("#material", Static).update(
                material_summary(self.display_board, palette=self.palette)
            )

    def _tick(self) -> None:
        # Textual may have a queued timer while it removes the screen during shutdown.
        if not self._running or self._quit_requested:
            return
        self.game.tick()
        if self.game.result != self._shown_result:
            self._shown_result = self.game.result
            if self.game.result:
                self.say(
                    f"{self.game.result.score} / {self.game.result.reason}. "
                    "F3 to review, F4 for a new game."
                    + (" Ctrl+R finds your mistakes." if self.stockfish else "")
                )
                self._persist(archive=True)
        self._sync_computer()
        self.refresh_status()

    def _cancel_computer(self) -> None:
        if self._engine_worker is not None:
            self._engine_worker.cancel()
            self._engine_worker = None
        if self._engine is not None:
            self._engine.close()
            self._engine = None

    def _sync_computer(self) -> None:
        game = self.game
        if game.result or self.studying or not game.clock.running:
            if game.result or self._engine_worker is not None:
                self._cancel_computer()
            return
        if not game.computer_turn or self._engine_worker is not None:
            return
        if self.stockfish is None:
            self._computer_error(MISSING_ENGINE)
            return
        if self._engine is None:
            self._engine = Stockfish(self.stockfish)
        self._engine_worker = self.run_worker(partial(self._play_computer, game, self._engine))

    async def _play_computer(self, game: GameSession, engine: Stockfish) -> None:
        assert game.computer is not None
        board = game.board.copy()
        available = None
        if game.control.timed:
            available = game.clock.remaining[board.turn]
            if game.control.mode == ClockMode.DELAY:
                available += game.clock.delay_left
        try:
            move = await engine.move(
                board, game.computer.difficulty, game_id=game.id, available_seconds=available
            )
        except (OSError, chess.engine.EngineError, ValueError, NotImplementedError) as exc:
            if self._engine is engine:
                self._engine_worker = None
                self._computer_error(str(exc) or "The engine did not respond in time.")
            return
        if self._engine is not engine:
            return  # This search was cancelled or replaced.
        self._engine_worker = None
        if (
            self.game is not game
            or self._quit_requested
            or self.studying
            or game.result
            or not game.clock.running
            or game.board.ply() != board.ply()
            or game.board != board
        ):
            return
        try:
            record = game.play(move.uci())
        except ValueError as exc:
            if game.result:
                self._tick()  # Flag fall takes priority over a late reply.
            else:
                self._computer_error(str(exc))
            return
        self.say(f"Stockfish played {record.san}.")
        self._after_move()

    def _computer_error(self, reason: str) -> None:
        self._cancel_computer()
        self.game.pause()
        if not self.game.result:
            self._persist()
            self.say(f"Stockfish unavailable: {reason} Game paused; F2 to retry.", error=True)
        self.refresh_status()

    def refresh_status(self) -> None:
        if not self._game_screen or not self._running:
            return
        for color in ("white", "black"):
            self.main_query(f"#{color}-clock", ClockCard).update_clock(
                self.game, studying=self.studying
            )
        clock = self.game.clock
        claims = self.game.draw_claims()
        if self.line != "main":
            board = self.display_board
            outcome = board.outcome(claim_draw=False)
            if outcome:
                reason = outcome.termination.name.replace("_", " ").capitalize()
                caption = f"VARIATION / {reason}"
            elif is_dead_position(board):
                caption = "VARIATION / Dead position"
            else:
                side = "White" if board.turn else "Black"
                caption = f"VARIATION / {self.line}  ·  {side} to move"
        elif self.review_ply is not None:
            caption = f"Review · {self.review_ply} of {len(self.game.moves)} half-moves"
            if self.analyzing:
                caption = f"Analysis · {self.review_ply} of {len(self.game.moves)}"
        elif self.game.result:
            result = self.game.result
            winner = (
                "DRAW"
                if result.winner is None
                else ("WHITE WINS" if result.winner else "BLACK WINS")
            )
            caption = f"{winner} / {result.reason}"
        elif not clock.started:
            caption = "Ready · F2 to start"
        elif not clock.running:
            caption = "Paused · F2 to resume"
        else:
            if self.game.computer is None:
                caption = f"{self.game.side_to_move} to move"
            else:
                caption = "Stockfish thinking…" if self.game.computer_turn else "Your turn"
            if self.game.board.is_check():
                caption += " · Check"
        if not self.studying and not self.game.result:
            if self.game.draw_offer is not None:
                recipient = "BLACK" if self.game.draw_offer else "WHITE"
                caption = f"DRAW OFFER / {recipient}: F8 TO REPLY"
            elif claims:
                caption += " / F8 CLAIM DRAW"
        caption += self._analysis_caption()
        self.main_query("#board-caption", Static).update(Text(caption))
        button = self.main_query("#clock-button", Button)
        button.label = "Pause" if clock.running else ("Resume" if clock.started else "Start")
        button.disabled = self.game.result is not None or (clock.running and not clock.can_pause)
        self.main_query("#review-button", Button).label = (
            "Live board" if self.studying else "Review"
        )
        draw_button = self.main_query("#draw-button", Button)
        draw_button.label = (
            "Claim" if claims else ("Reply" if self.game.draw_offer is not None else "Draw")
        )
        draw_button.disabled = self.studying or self.game.result is not None
        draw_button.set_class(bool(claims), "draw-available")

    def refresh_game(self) -> None:
        computer = self.game.computer
        self.main_query("#edition", Static).update(
            f"{'PLAYER VS STOCKFISH' if computer else 'LOCAL TWO-PLAYER'}  /  v{__version__}"
        )
        board = self.display_board
        self.main_query("#board", ChessBoard).set_position(
            board, flipped=self.flipped, ascii_pieces=self.ascii_pieces
        )
        detail = (
            f"{self.game.format_label}  ·  {'Black' if self.flipped else 'White'} at bottom"
            f"  ·  {self.game.control.name}"
        )
        if self.studying:
            detail = f"{self.line}  ·  Ctrl+Left/Right to step  ·  "
            detail += "play a move to explore" if self.analyzing else "/branch name to explore"
        self.main_query("#board-detail", Static).update(Text(detail))
        self.main_query("#material", Static).update(material_summary(board, palette=self.palette))
        self.main_query("#score-title", Static).update(
            Text(self._history_title() if self.line == "main" else f"Line · {self.line}")
        )
        self.main_query("#score-sheet", MoveHistory).update_line(
            self.game, self.line, self.review_ply, self._review_marks()
        )
        self.main_query("#live-button", Button).display = self.studying
        self._sync_analysis()
        self.refresh_status()

    @on(Input.Submitted, "#move-input")
    def submit_move(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text:
            return
        try:
            if text.startswith("/"):
                self.run_command(text[1:])
            else:
                self.make_move(text)
        except (ValueError, OSError) as exc:
            self.say(str(exc), error=True)

    def make_move(self, text: str) -> None:
        if self.analyzing:
            self._explore(text)
        elif self.studying:
            if self.line == "main":
                raise ValueError(
                    "You are reviewing. Use /branch name to explore, or /live to return."
                )
            if self.review_ply != len(self.game.line_moves(self.line)):
                raise ValueError(
                    "Create a new /branch from this position before changing the line."
                )
            san = self.game.play_variation(self.line, text)
            self.review_ply = len(self.game.line_moves(self.line))
            self.say(f"{self.line} / {san}. Your actual game is preserved as main.")
        else:
            self._require_player_turn()
            record = self.game.play(text)
            if self.game.computer:
                self.say(f"You played {record.san}.")
            else:
                self.say(f"{record.san} played. {self.game.side_to_move} to move.")
        self._after_move()

    def _after_move(self) -> None:
        self.refresh_game()
        self._tick()
        self._persist(archive=True)

    def _require_player_turn(self) -> None:
        if not self.studying and self.game.computer_turn and not self.game.result:
            raise ValueError("It is Stockfish's turn.")

    @on(ChessBoard.SquareChosen)
    def choose_square(self, event: ChessBoard.SquareChosen) -> None:
        try:
            self._require_player_turn()
        except ValueError as exc:
            self.say(str(exc), error=True)
            return
        widget = self.main_query("#board", ChessBoard)
        board = self.display_board
        square = event.square
        if widget.selected == square:
            widget.action_deselect()
            return
        if widget.selected is not None:
            candidates = [
                move
                for move in board.legal_moves
                if move.from_square == widget.selected and move.to_square == square
            ]
            if candidates:
                start = widget.selected
                if candidates[0].promotion:

                    def promote(piece: str | None) -> None:
                        if piece:
                            self._play_from_board(
                                chess.square_name(start) + chess.square_name(square) + piece
                            )

                    self.push_screen(PromotionScreen(), promote)
                else:
                    self._play_from_board(candidates[0].uci())
                return
        piece = board.piece_at(square)
        selected = board.piece_at(widget.selected) if widget.selected is not None else None
        castle_attempt = (
            selected == chess.Piece(chess.KING, board.turn)
            and piece == chess.Piece(chess.ROOK, board.turn)
            and chess.square_rank(widget.selected) == chess.square_rank(square)
        )
        if widget.selected is not None and (
            not piece or piece.color != board.turn or castle_attempt
        ):
            move = chess.square_name(widget.selected) + chess.square_name(square)
            try:
                parsed = parse_move(board, move)
            except ValueError as exc:
                self.say(str(exc), error=True)
            else:
                self._play_from_board(parsed.uci())
            return
        if piece and piece.color == board.turn:
            widget.selected = square
            widget.refresh()
            self.say(
                f"{chess.piece_name(piece.piece_type).capitalize()} "
                f"on {chess.square_name(square)} selected. Choose a highlighted square."
            )
        else:
            reason = (
                f"{'White' if board.turn else 'Black'} to move; that is the opponent's piece."
                if piece
                else f"no piece on {chess.square_name(square)}."
            )
            self.say(f"Move not legal: {reason}", error=True)

    def _play_from_board(self, move: str) -> None:
        try:
            self.make_move(move)
        except ValueError as exc:
            self.say(str(exc), error=True)
        self.main_query("#board", ChessBoard).selected = None
        self.main_query("#board", ChessBoard).refresh()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        actions = {
            "new-button": self.action_new_game,
            "clock-button": self.action_toggle_clock,
            "review-button": self.action_review,
            "live-button": self.action_live,
            "history-button": self.toggle_history,
            "analyze-button": self.action_analyze,
            "game-review-button": self.action_game_review,
            "flip-button": self.action_flip,
            "save-button": self.action_save,
            "load-button": self.action_load,
            "help-button": self.action_help,
            "theme-button": self.action_theme,
            "draw-button": self.action_draw,
            "lichess-button": self.action_lichess,
        }
        action = actions.get(event.button.id)
        if action:
            action()

    def _show_history(self, show: bool) -> None:
        assert self._game_screen is not None
        self._game_screen.set_class(show, "history-open")
        self.main_query("#history-button", Button).label = "Hide moves" if show else "Show moves"

    def toggle_history(self) -> None:
        assert self._game_screen is not None
        show = not self._game_screen.has_class("history-open")
        self._show_history(show)
        if show and self.game.line_moves(self.line):
            self.main_query("#score-sheet", MoveHistory).focus()

    @on(OptionList.OptionSelected, "#score-sheet")
    def choose_history_move(self, event: OptionList.OptionSelected) -> None:
        self._enter_review(event.option_index + 1)

    def run_command(self, text: str) -> None:
        command, _, argument = text.partition(" ")
        command, argument = command.lower(), argument.strip()
        if command in {"start", "resume"}:
            self.action_live()
            self._start_game()
            self._persist()
        elif command == "pause":
            self.game.pause()
            self._persist()
            self.say("Paused · F2 to resume")
        elif command == "new":
            if argument:
                self._new_game(
                    NewGameOptions(
                        parse_control(argument),
                        self.game.players[chess.WHITE],
                        self.game.players[chess.BLACK],
                        self.game.variant,
                        computer=self.game.computer,
                    )
                )
            else:
                self.action_new_game()
        elif command in {"help", "?"}:
            self.action_help()
        elif command == "flip":
            self.action_flip()
        elif command == "ascii":
            self.action_toggle_pieces()
        elif command in {"theme", "themes"}:
            if argument:
                self._select_theme(argument)
            else:
                self.action_theme()
            self._tick()
            return
        elif command == "save":
            self.action_save(argument or "autosave")
        elif command == "export":
            self.action_export(argument or None)
        elif command == "load":
            if argument:
                path = Path(argument.strip('"').strip("'"))
                if path.suffix.lower() not in {".json", ".pgn"}:
                    path = self.store.directory / f"{argument}.json"
                self._load_game(path)
            else:
                self.action_load()
        elif command == "review" and argument.lower() == "game":
            self.action_game_review()
            return
        elif command == "review":
            self._enter_review()
        elif command in {"analyze", "analyse", "analysis"}:
            self.action_analyze()
            return
        elif command == "hint":
            self.action_hint()
            return
        elif command == "goto":
            ply = int(argument)
            self.game.board_at(ply, line=self.line)
            self._enter_review(ply)
        elif command == "back":
            self.action_step(-1)
        elif command == "forward":
            self.action_step(1)
        elif command == "live":
            self.action_live()
        elif command == "branch":
            self._enter_review()
            assert self.review_ply is not None
            self.game.branch(argument, self.review_ply, source=self.line)
            self.line = argument
            self.say(f"Variation '{argument}' created. Play moves normally; this line is untimed.")
            self._persist()
        elif command == "switch":
            moves = self.game.line_moves(argument)
            self._enter_review()
            self.line, self.review_ply = argument, len(moves)
            self.say(f"Reviewing '{argument}'. /live returns to the actual game.")
        elif command == "lines":
            self.say("Variations: " + ", ".join(["main", *self.game.variations]))
        elif command == "undo":
            if self.line == "main" or not self.game.variations[self.line]:
                raise ValueError(
                    "Undo is available in named variations. Use /review and /branch name."
                )
            self.game.variations[self.line].pop()
            self.review_ply = len(self.game.variations[self.line])
            self._persist()
        elif command == "draw":
            self._handle_draw_action(DrawAction("offer", color=self._draw_color(argument)))
            return
        elif command == "draws":
            self.action_draw()
            return
        elif command == "accept":
            color = (
                self._draw_color(argument)
                if argument
                else (None if self.game.draw_offer is None else not self.game.draw_offer)
            )
            self._handle_draw_action(DrawAction("accept", color=color))
            return
        elif command == "decline":
            color = (
                self._draw_color(argument)
                if argument
                else (None if self.game.draw_offer is None else not self.game.draw_offer)
            )
            self._handle_draw_action(DrawAction("decline", color=color))
            return
        elif command == "claim":
            self._handle_draw_action(DrawAction("claim", move=argument or None))
            return
        elif command in {"lichess", "puzzles"}:
            self._show_lichess(open_puzzles=command == "puzzles")
            return
        elif command == "resign":
            self._require_live()
            computer = self.game.computer
            side = ("Black" if computer.side else "White") if computer else self.game.side_to_move
            self.push_screen(ConfirmScreen(f"{side}: resign this game?", "Resign"), self._resign)
        elif command in {"quit", "exit"}:
            self.action_quit()
        elif command == "quit!":
            self.auto_save = False
            self._cancel_computer()
            self.exit()
        else:
            raise ValueError(f"Unknown command '/{command}'. Press F1 or type /help.")
        self.refresh_game()
        self._tick()

    def _require_live(self) -> None:
        if self.studying:
            raise ValueError("Return to /live before changing the actual game.")

    def _resign(self, confirmed: bool) -> None:
        if confirmed:
            try:
                self.game.resign()
                self._tick()
            except ValueError as exc:
                self.say(str(exc), error=True)

    def action_lichess(self) -> None:
        self._show_lichess()

    def _show_lichess(self, *, open_puzzles: bool = False) -> None:
        if self.analyzing:
            self.action_analyze()  # No engine may run beside an online game.
        if self.game.clock.running and self.game.clock.can_pause:
            self.game.pause()
            self.say("Local game paused. Press F2 to resume.")
            self._persist()
        self.push_screen(LichessScreen(open_puzzles=open_puzzles), self._load_game)

    def action_new_game(self) -> None:
        computer = self.game.computer
        names = self.game.players.copy()
        if computer is not None:
            names[computer.side] = computer.color
        self.push_screen(
            NewGameScreen(
                self.game.control,
                names[chess.WHITE],
                names[chess.BLACK],
                variant=self.game.variant,
                stockfish_available=self.stockfish is not None,
                computer=computer,
            ),
            self._new_game,
        )

    def _offer_resume(self) -> None:
        """Offer the interrupted game first, then fall through to a new one."""
        unfinished = self.store.unfinished()
        if unfinished is None:
            self.action_new_game()
            return

        def choose(path: Path | None) -> None:
            if path is None:
                self.action_new_game()
            else:
                self._load_game(path)

        self.push_screen(ResumeScreen(*unfinished), choose)

    def _new_game(self, selection: NewGameOptions | None) -> None:
        if selection is None:
            return
        try:
            if selection.computer is not None and self.stockfish is None:
                raise ValueError(MISSING_ENGINE)
            game = GameSession(
                selection.control,
                selection.white,
                selection.black,
                variant=selection.variant,
                chess960_position=selection.chess960_position,
                computer=selection.computer,
            )
        except ValueError as exc:
            self.say(str(exc), error=True)
            return
        if not self._persist(archive=True):
            return
        self._cancel_computer()
        self._reset_analysis()
        self.game = game
        if game.computer is not None:
            self.flipped = game.computer.side == chess.WHITE
        self.line, self.review_ply = "main", None
        self._show_history(False)
        self._shown_result = None
        self.game.start()
        self.refresh_game()
        self.say(f"{self.game.format_label}. {self.game.control.description}")
        self.main_query("#move-input", Input).focus()
        self._persist()
        self._tick()

    def _start_game(self) -> None:
        if self.game.computer is not None and self.stockfish is None:
            raise ValueError(MISSING_ENGINE)
        self.game.start()
        self.say("Game started." if self.game.computer else f"{self.game.side_to_move} to move.")

    def action_toggle_clock(self) -> None:
        try:
            if self.game.clock.running:
                self.game.pause()
                self.say("Paused · F2 to resume")
            else:
                self.action_live()
                self._start_game()
            self._tick()
            self._persist()
        except ValueError as exc:
            self.say(str(exc), error=True)

    def _enter_review(self, ply: int | None = None) -> None:
        if self.game.clock.can_pause:
            self.game.pause()
        if self._engine_worker is not None:
            self._cancel_computer()
        if ply is not None:
            self.review_ply = ply
        elif self.review_ply is None:
            self.review_ply = len(self.game.line_moves(self.line))
        self._show_history(True)
        self.say(
            "Clocks paused. Ctrl+Left/Right to step."
            if self.game.clock.can_pause
            else "Correspondence deadline is still running."
        )
        self.refresh_game()
        self._persist()

    def action_review(self) -> None:
        if self.studying:
            self.action_live()
        else:
            self._enter_review()

    def action_step(self, delta: int) -> None:
        if not self.studying:
            self._enter_review()
        assert self.review_ply is not None
        self.review_ply = max(0, min(len(self.game.line_moves(self.line)), self.review_ply + delta))
        self.refresh_game()

    def action_first(self) -> None:
        self._enter_review(0)

    def action_live(self) -> None:
        if self.studying:
            self._show_history(False)
            self.main_query("#move-input", Input).focus()
        self.line, self.review_ply = "main", None
        self.analyzing = False
        self.refresh_game()
        self.say(
            "Back to the game."
            + (
                " Press F2 to resume."
                if not self.game.clock.running and not self.game.result
                else ""
            )
        )

    def action_flip(self) -> None:
        self.flipped = not self.flipped
        self.refresh_game()

    def action_toggle_pieces(self) -> None:
        self.ascii_pieces = not self.ascii_pieces
        self.refresh_game()
        self.say(
            "ASCII pieces: uppercase White, lowercase Black."
            if self.ascii_pieces
            else "PNG pieces enabled. Enlarge the terminal for more detail."
        )

    def action_help(self) -> None:
        self.push_screen(HelpScreen())

    @staticmethod
    def _draw_color(argument: str) -> chess.Color | None:
        if not argument:
            return None
        if argument.lower() not in {"white", "black"}:
            raise ValueError("Choose a draw participant: white or black.")
        return argument.lower() == "white"

    def action_draw(self) -> None:
        try:
            self._require_live()
            self.game.tick()
            if self.game.result:
                raise ValueError(f"Game over: {self.game.result.reason}.")
            self.push_screen(DrawScreen(self.game), self._handle_draw_action)
        except ValueError as exc:
            self.say(str(exc), error=True)

    def _handle_draw_action(self, action: DrawAction | None) -> None:
        if action is None:
            return
        try:
            self._require_live()
            if self.game.computer is not None and action.command != "claim":
                raise ValueError("Draw by agreement is not available against Stockfish.")
            if action.command == "offer":
                self.game.offer_draw(action.color)
                offered = "White" if self.game.draw_offer else "Black"
                recipient = "Black" if self.game.draw_offer else "White"
                self.say(f"{offered} offers a draw. {recipient}: F8, /accept, or /decline.")
            elif action.command == "accept":
                self.game.accept_draw(action.color)
            elif action.command == "decline":
                self.game.decline_draw(action.color)
                self.say("Draw offer declined. Play continues.")
            elif action.command == "claim":
                self.game.claim_draw(action.move)
            else:
                raise ValueError("Unknown draw action.")
        except ValueError as exc:
            self.say(str(exc), error=True)
        self._tick()
        self._persist(archive=True)

    def action_theme(self) -> None:
        self.push_screen(ThemeScreen(self.palette.id, self.apply_color_theme), self._select_theme)

    def _select_theme(self, name: str | None) -> None:
        if name is not None:
            self.apply_color_theme(name)
            try:
                self.store.save_theme(self.palette.id)
                self.say(f"{self.palette.label} theme selected. Remembered for the next launch.")
            except (OSError, ValueError) as exc:
                self.say(f"Theme applied, but could not save the preference: {exc}", error=True)

    @property
    def _has_progress(self) -> bool:
        return bool(self.game.clock.started or self.game.moves or self.game.variations)

    def _persist(self, *, archive: bool = False) -> bool:
        # An untouched board must never replace the autosave of a real game.
        if not self.auto_save or not self._has_progress:
            return True
        try:
            self.store.save(self.game)
            if archive:
                self.store.archive(self.game)
            self._last_save_error = ""
            return True
        except (OSError, ValueError) as exc:
            if str(exc) != self._last_save_error:
                self.say(f"Could not save: {exc}", error=True)
                self._last_save_error = str(exc)
            return False

    def _periodic_save(self) -> None:
        if self._running and self.game.clock.running and not self.game.result:
            self._persist()

    def action_save(self, name: str = "autosave") -> None:
        try:
            path = self.store.save(self.game, name)
            self.say(
                f"Saved {path.name} in {path.parent}."
                + (" Clock keeps running." if self.game.clock.running else "")
            )
        except (ValueError, OSError) as exc:
            self.say(f"Could not save: {exc}", error=True)

    def action_export(self, name: str | None = None) -> None:
        try:
            path = self.store.export(self.game, name, annotate=self._annotator())
            self.say(f"PGN exported: {path}")
        except (ValueError, OSError) as exc:
            self.say(f"Could not export: {exc}", error=True)

    def action_load(self) -> None:
        self.push_screen(LoadScreen(self.store.directory), self._load_game)

    def _load_game(self, path: Path | None) -> None:
        if path is None:
            return
        try:
            game = load_game(path)
            if not self._persist(archive=True):
                return
            self._cancel_computer()
            self._reset_analysis()
            self.game = game
            if game.computer is not None:
                self.flipped = game.computer.side == chess.WHITE
            self._shown_result = game.result
            self.line, self.review_ply = "main", None
            self._show_history(False)
            self.refresh_game()
            self.say(
                f"Loaded {path.name}. "
                + (
                    "Correspondence deadline is running."
                    if game.clock.running
                    else "F2 to resume, F3 to review."
                )
            )
            if game.computer is not None and self.stockfish is None:
                self.say(MISSING_ENGINE + " You can still review this game.", error=True)
            self.main_query("#move-input", Input).focus()
        except (OSError, ValueError) as exc:
            self.say(f"Could not load: {exc}", error=True)

    def action_quit(self) -> None:
        if self.game.clock.can_pause:
            self.game.pause()
        if not self._persist(archive=True):
            self.say(
                "Could not save. Try /save again, or /quit! to exit without saving.", error=True
            )
            return
        self._quit_requested = True
        self._cancel_computer()
        self.exit()

    def on_unmount(self) -> None:
        self._cancel_computer()
        self._reset_analysis()
        if not self._quit_requested and self.auto_save and self._has_progress:
            if self.game.clock.can_pause:
                self.game.pause()
            try:
                self.store.save(self.game)
                self.store.archive(self.game)
            except (OSError, ValueError):
                pass
