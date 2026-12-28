"""The full-screen view of one online game. No engine help is available here."""

from __future__ import annotations

import math
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import chess
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Static

from ..screens import ConfirmScreen
from ..storage import atomic_write
from ..widgets import MoveHistory
from .board import OnlineBoardScreen
from .client import LichessClient, LichessError
from .game import OnlineGame


class OnlineGameScreen(OnlineBoardScreen):
    """Dismisses with the finished game's PGN file when the player wants to review it."""

    heading = "LICHESS  /  ONLINE GAME"
    placeholder = "Your move: e4, Nf3, O-O...   /draw  /takeback  /resign  /leave"
    BINDINGS = [
        ("f8", "draw", "Draw"),
        ("ctrl+q", "quit_online", "Quit"),
    ]
    # The app lets this screen ask before Ctrl+Q abandons a running clock.
    confirms_quit = True

    def __init__(self, client: LichessClient, game_id: str, user_id: str) -> None:
        super().__init__()
        self.client = client
        self.game_id = game_id
        self.user_id = user_id
        self.game: OnlineGame | None = None
        self.pending: chess.Move | None = None
        self.connected = False
        self._oriented = False
        self._announced = False
        self._rating_change: int | None = None

    def compose_side(self) -> ComposeResult:
        yield Static("", classes="player-card", id="online-top", markup=False)
        yield MoveHistory(id="online-history")
        yield Static("", classes="player-card", id="online-bottom", markup=False)
        with Horizontal(classes="online-buttons"):
            yield Button("Offer draw", id="online-draw", compact=True)
            yield Button("Take back", id="online-takeback", compact=True)
            yield Button("Resign", id="online-resign", compact=True)
            yield Button("Review", id="online-review", compact=True)
        with Horizontal(classes="online-buttons"):
            yield Button("Decline", id="online-decline", compact=True)
            yield Button("Claim win", id="online-claim", compact=True)

    def on_mount(self) -> None:
        self._refresh_buttons()
        self.say("Connecting to the game...")
        self.run_worker(self._follow(), group="stream")
        self.set_interval(0.1, self._refresh_clocks)

    # Incoming

    async def _follow(self) -> None:
        def lost(problem: LichessError) -> None:
            self.connected = False
            self.say(f"{problem} Reconnecting...", error=True)

        try:
            async for event in self.client.game_stream(
                self.game_id,
                on_lost=lost,
                finished=lambda: self.game is not None and self.game.over,
            ):
                self._receive(event)
        except LichessError as exc:
            self.say(str(exc), error=True)
        except (KeyError, TypeError, ValueError) as exc:
            self.say(f"Could not show this game: {exc}", error=True)

    def _receive(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "gameFull":
            reconnected = self.game is not None and not self.connected
            self.game = OnlineGame(event, self.user_id)
            self.connected = True
            if not self._oriented:
                self.flipped = self.game.color == chess.BLACK
                self._oriented = True
                self.app.bell()
            if reconnected:
                self.say("Connected again.")
            elif not self.game.over:
                self.say(f"You play {'White' if self.game.color else 'Black'}.")
        elif self.game is None:
            return
        elif kind == "gameState":
            before = self.game
            offered, takeback = before.draw_offer, before.takeback_offer
            self.game.update(event)
            opponent = not self.game.color
            if self.game.draw_offer == opponent and offered != opponent:
                self.say("Your opponent offers a draw. F8 to accept, or play on.")
            elif self.game.takeback_offer == opponent and takeback != opponent:
                self.say("Your opponent asks to take back a move.")
        elif kind == "opponentGone":
            self.game.opponent_gone(event)
            if self.game.claim_at is not None:
                self.say("Your opponent left the game.")
        elif kind == "chatLine":
            sender = str(event.get("username", ""))
            if event.get("room") == "player" and sender.lower() != self.user_id:
                self.say(f"{sender}: {event.get('text', '')}")
            return
        self.pending = None
        self._refresh()
        if self.game.over and not self._announced:
            self._announced = True
            self._announce()

    def rating_change(self, change: int) -> None:
        """Lichess reports the new rating separately, just after the game ends."""
        self._rating_change = change
        if self._announced:
            self._announce()

    def _announce(self) -> None:
        assert self.game is not None
        rating = f" Rating {self._rating_change:+d}." if self._rating_change is not None else ""
        review = " Choose Review to replay it." if self.game.moves else ""
        self.say(f"{self.game.result_text}.{rating}{review}")

    # Display

    def current_board(self) -> chess.Board | None:
        if self.game is None:
            return None
        board = self.game.board.copy()
        if self.pending is not None:
            board.push(self.pending)
        return board

    def _refresh(self) -> None:
        game = self.game
        if game is None or not self.is_running:
            return
        if game.over:
            caption = game.result_text
        elif self.pending is not None:
            caption = "Sending your move..."
        else:
            caption = "Your turn" if game.my_turn else "Waiting for your opponent"
            if game.board.is_check():
                caption += " · Check"
            if game.draw_offer is not None:
                caption += " · Draw offered"
            if game.takeback_offer is not None:
                caption += " · Takeback asked"
        self.show_position(caption, game.format_label, game)
        self._refresh_clocks()
        self._refresh_buttons()

    def _refresh_clocks(self) -> None:
        game = self.game
        if game is None or not self.is_running:
            return
        top = game.color if self.flipped == (game.color == chess.WHITE) else not game.color
        for color, name in ((top, "#online-top"), (not top, "#online-bottom")):
            card = self.query_one(name, Static)
            turn = not game.over and game.board.turn == color and self.pending is None
            text = Text(
                f"{'White' if color else 'Black'} · {game.players[color].label}", no_wrap=True
            )
            text.append(f"\n{game.clock_text(color)}", "bold")
            if color == game.color:
                text.append("  you")
            if turn:
                text.append("  to move")
            card.update(text)
            card.set_class(turn, "active-player")
            card.set_class(
                game.clock is not None and not game.over and game.remaining(color) < 20, "low-time"
            )
        claim = self.query_one("#online-claim", Button)
        seconds = None if game.over else game.claim_in
        claim.display = seconds is not None
        if seconds is not None:
            claim.label = "Claim win" if seconds <= 0 else f"Claim win in {math.ceil(seconds)}s"
            claim.disabled = seconds > 0

    def _refresh_buttons(self) -> None:
        game = self.game
        live = game is not None and not game.over
        opponent = None if game is None else not game.color
        draw_offered = live and game.draw_offer == opponent
        takeback_offered = live and game.takeback_offer == opponent
        draw = self.query_one("#online-draw", Button)
        draw.display = live and not game.can_abort
        mine = live and game.draw_offer == game.color
        draw.label = "Accept" if draw_offered else ("Offered" if mine else "Offer draw")
        takeback = self.query_one("#online-takeback", Button)
        takeback.display = live and not game.can_abort
        takeback.label = "Allow" if takeback_offered else "Take back"
        resign = self.query_one("#online-resign", Button)
        resign.display = live
        resign.label = "Abort" if live and game.can_abort else "Resign"
        self.query_one("#online-decline", Button).display = draw_offered or takeback_offered
        self.query_one("#online-review", Button).display = (
            game is not None and game.over and bool(game.moves)
        )

    # Outgoing

    def refuse_move(self) -> str | None:
        assert self.game is not None
        if self.game.over:
            return "This game is over."
        if self.pending is not None:
            return "Your last move is still being sent."
        if not self.connected:
            return "Reconnecting to Lichess. Try again in a moment."
        return None if self.game.my_turn else "It is your opponent's turn."

    def submit_move(self, move: chess.Move) -> None:
        self.pending = move
        self._refresh()
        self.run_worker(self._send_move(move), group="send")

    async def _send_move(self, move: chess.Move) -> None:
        try:
            await self.client.move(self.game_id, move.uci())
        except LichessError as exc:
            # If the move did arrive, the stream already replaced the pending one.
            if self.pending == move:
                self.pending = None
                self._refresh()
                self.say(str(exc), error=True)

    def _act(self, request: Callable[[], Awaitable[None]], done: str) -> None:
        async def act() -> None:
            try:
                await request()
            except LichessError as exc:
                self.say(str(exc), error=True)
            else:
                if done and self.game is not None and not self.game.over:
                    self.say(done)

        self.run_worker(act(), group="send")

    def _live_game(self) -> OnlineGame:
        if self.game is None:
            raise ValueError("The game is still loading.")
        if self.game.over:
            raise ValueError("This game is over.")
        return self.game

    def action_draw(self) -> None:
        self._command("draw")

    def _command(self, command: str) -> None:
        try:
            self.run_command(command)
        except ValueError as exc:
            self.say(str(exc), error=True)

    def run_command(self, command: str) -> None:
        if command in {"leave", "back"}:
            self.action_leave()
            return
        if command == "flip":
            self.action_flip()
            return
        if command == "review":
            self._review()
            return
        game = self._live_game()
        opponent = not game.color
        if command in {"draw", "accept"}:
            if command == "accept" and game.draw_offer != opponent:
                raise ValueError("There is no draw offer to accept.")
            if game.can_abort:
                raise ValueError("Both players must move before a draw can be offered.")
            accepting = game.draw_offer == opponent
            self._act(
                lambda: self.client.draw(self.game_id), "" if accepting else "Draw offer sent."
            )
        elif command == "takeback":
            if game.can_abort:
                raise ValueError("There is no move to take back yet.")
            allowing = game.takeback_offer == opponent
            self._act(
                lambda: self.client.takeback(self.game_id),
                "Move taken back." if allowing else "Asked your opponent to undo the last move.",
            )
        elif command == "decline":
            if game.draw_offer == opponent:
                self._act(lambda: self.client.draw(self.game_id, accept=False), "Draw declined.")
            elif game.takeback_offer == opponent:
                self._act(
                    lambda: self.client.takeback(self.game_id, accept=False), "Takeback declined."
                )
            else:
                raise ValueError("There is nothing to decline.")
        elif command == "claim":
            if game.claim_in is None or game.claim_in > 0:
                raise ValueError("You can claim the win once your opponent has been away a while.")
            self._act(lambda: self.client.claim_victory(self.game_id), "")
        elif command in {"resign", "abort"}:
            if game.can_abort:
                self._confirm("Abort this game?", "Abort", self.client.abort)
            elif command == "abort":
                raise ValueError("It is too late to abort. Use /resign.")
            else:
                self._confirm("Resign this game?", "Resign", self.client.resign)
        else:
            raise ValueError(f"Unknown command '/{command}'.")

    def _confirm(self, question: str, label: str, action: Callable[[str], Awaitable[None]]) -> None:
        def answered(confirmed: bool | None) -> None:
            if confirmed and self.game is not None and not self.game.over:
                self._act(lambda: action(self.game_id), "")

        self.app.push_screen(ConfirmScreen(question, label), answered)

    def press(self, button: str) -> None:
        self._command(
            {
                "online-draw": "draw",
                "online-takeback": "takeback",
                "online-resign": "resign",
                "online-decline": "decline",
                "online-claim": "claim",
                "online-review": "review",
            }[button]
        )

    def _review(self) -> None:
        game = self.game
        if game is None or not game.over or not game.moves:
            raise ValueError("You can review the game once it is over.")
        path: Path = self.app.store.directory / f"lichess-{game.id}.pgn"
        try:
            atomic_write(path, game.export_pgn())
        except OSError as exc:
            raise ValueError(f"Could not save the game: {exc}") from exc
        self.dismiss(path)

    # Leaving

    def _confirm_leaving(self, then: Callable[[], object]) -> None:
        game = self.game
        if game is None or game.over or game.clock is None:
            then()
            return

        def answered(confirmed: bool | None) -> None:
            if confirmed:
                then()

        self.app.push_screen(
            ConfirmScreen("Leave this game? Your clock keeps running on Lichess.", "Leave"),
            answered,
        )

    def action_leave(self) -> None:
        self._confirm_leaving(lambda: self.dismiss(None))

    def action_quit_online(self) -> None:
        self._confirm_leaving(self.app.action_quit)
