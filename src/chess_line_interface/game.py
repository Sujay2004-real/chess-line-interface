"""Standard/Chess960 games, results, and variations independent of the terminal UI."""

from __future__ import annotations

import io
import math
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

import chess
import chess.pgn

from .clock import COLORS, GameClock
from .draw_rules import DrawClaim, available_claims, is_dead_position
from .engine import ComputerOpponent
from .formats import create_board
from .move_validation import parse_move
from .time_controls import ClockMode, TimeControl, format_clock, parse_control


@dataclass(frozen=True)
class GameResult:
    score: str
    reason: str
    winner: chess.Color | None


@dataclass(frozen=True)
class MoveRecord:
    uci: str
    san: str
    white_seconds: float
    black_seconds: float


class GameSession:
    def __init__(
        self,
        control: TimeControl,
        white: str = "White",
        black: str = "Black",
        *,
        fen: str | None = None,
        variant: str = "standard",
        chess960_position: int | None = None,
        computer: ComputerOpponent | None = None,
        now: Callable[[], float] = time.monotonic,
        wall_now: Callable[[], float] = time.time,
    ) -> None:
        if computer is not None:
            if variant != "standard":
                raise ValueError("Computer play is only available in Standard chess.")
            if control.mode == ClockMode.CORRESPONDENCE:
                raise ValueError("Computer play does not support correspondence clocks.")
        self.computer = computer
        self.board, self.chess960_position = create_board(
            variant, fen=fen, chess960_position=chess960_position
        )
        self.variant = variant
        if not self.board.is_valid():
            raise ValueError(f"The starting position is not valid for {self.format_label}.")
        self.root_fen = self.board.fen()
        self.control = control
        self.players = {
            chess.WHITE: white.strip()[:32] or "White",
            chess.BLACK: black.strip()[:32] or "Black",
        }
        if computer is not None:
            self.players[computer.side] = "Stockfish"
        self.clock = GameClock(control, now=now, wall_now=wall_now, active=self.board.turn)
        self.moves: list[MoveRecord] = []
        self.variations: dict[str, list[str]] = {}
        self.result: GameResult | None = None
        self.draw_offer: chess.Color | None = None
        self._draw_claim_key: tuple[str, bool, int] | None = None
        self._draw_claim_cache: tuple[DrawClaim, ...] = ()
        self.id = uuid.uuid4().hex[:12]
        self.created_at = datetime.now(UTC).isoformat()
        self._finish_if_over()

    @property
    def computer_turn(self) -> bool:
        return self.computer is not None and self.board.turn == self.computer.side

    @property
    def side_to_move(self) -> str:
        return "White" if self.board.turn else "Black"

    @property
    def format_label(self) -> str:
        if self.variant == "standard":
            return "Standard"
        return (
            f"Chess960 #{self.chess960_position}"
            if self.chess960_position is not None
            else "Chess960 / custom position"
        )

    def root_board(self) -> chess.Board:
        return chess.Board(self.root_fen, chess960=self.variant == "chess960")

    def start(self) -> None:
        if self.result:
            raise ValueError("This game has ended. Start a new game or review a variation.")
        self.clock.start()

    def tick(self) -> GameResult | None:
        flagged = self.clock.tick()
        if flagged is not None and self.result is None:
            winner = not flagged
            if self.board.has_insufficient_material(winner):
                self._finish(None, "Time expired; opponent has insufficient mating material")
            else:
                self._finish(winner, "Time expired")
        return self.result

    def pause(self) -> None:
        self.tick()
        if not self.result:
            self.clock.pause()

    def play(self, text: str) -> MoveRecord:
        self.tick()
        if self.result:
            raise ValueError(f"Game over: {self.result.reason}.")
        if not self.clock.running:
            raise ValueError("Start or resume the game first (F2 or /start).")
        move = parse_move(self.board, text)
        san = self.board.san(move)
        mover = self.board.turn
        if self.clock.complete_move() is not None:
            self.tick()
            raise ValueError("Time expired before the move was completed.")
        self.board.push(move)
        record = MoveRecord(
            move.uci(), san, self.clock.remaining[chess.WHITE], self.clock.remaining[chess.BLACK]
        )
        self.moves.append(record)
        if self.draw_offer is not None and self.draw_offer != mover:
            self.draw_offer = None
        self._finish_if_over()
        return record

    def _finish(self, winner: chess.Color | None, reason: str) -> None:
        self.clock.stop()
        score = "1/2-1/2" if winner is None else ("1-0" if winner else "0-1")
        self.result = GameResult(score, reason, winner)
        self.draw_offer = None

    def _finish_if_over(self) -> None:
        outcome = self.board.outcome(claim_draw=False)
        if outcome:
            self._finish(outcome.winner, outcome.termination.name.replace("_", " ").capitalize())
        elif is_dead_position(self.board):
            self._finish(None, "Dead position")

    def draw_claims(self) -> tuple[DrawClaim, ...]:
        if self.result or self.computer_turn:
            return ()
        key = (self.board.fen(), self.board.chess960, len(self.board.move_stack))
        if key != self._draw_claim_key:
            self._draw_claim_cache = available_claims(self.board)
            self._draw_claim_key = key
        return self._draw_claim_cache

    @property
    def agreement_available(self) -> bool:
        return (
            self.computer is None
            and self.result is None
            and self.clock.started
            and len(self.moves) >= 2
        )

    def resign(self) -> None:
        self.tick()
        if self.result:
            raise ValueError("The game has already ended.")
        resigning = not self.computer.side if self.computer is not None else self.board.turn
        self._finish(not resigning, f"{'White' if resigning else 'Black'} resigned")

    def offer_draw(self, color: chess.Color | None = None) -> None:
        if self.computer is not None:
            raise ValueError("Draw by agreement is not available against Stockfish.")
        self.tick()
        if self.result:
            raise ValueError("The game has already ended.")
        if not self.agreement_available:
            raise ValueError("Both players must make an initial move before agreeing a draw.")
        if self.draw_offer is not None:
            raise ValueError("A draw offer is already pending.")
        if color is not None and type(color) is not bool:
            raise ValueError("Choose a draw participant: White or Black.")
        self.draw_offer = self.board.turn if color is None else color

    def accept_draw(self, color: chess.Color | None = None) -> None:
        self.tick()
        if self.result:
            raise ValueError("The game has already ended.")
        if self.draw_offer is None:
            raise ValueError("There is no draw offer to accept.")
        if color is not None and type(color) is not bool:
            raise ValueError("Choose a draw participant: White or Black.")
        recipient = self.board.turn if color is None else color
        if recipient == self.draw_offer:
            raise ValueError("Only the opponent can accept this draw offer.")
        if not self.agreement_available:
            raise ValueError("Both players must make an initial move before agreeing a draw.")
        self._finish(None, "Draw by agreement")

    def decline_draw(self, color: chess.Color | None = None) -> None:
        self.tick()
        if self.result:
            raise ValueError("The game has already ended.")
        if self.draw_offer is None:
            raise ValueError("There is no draw offer to decline.")
        if color is not None and type(color) is not bool:
            raise ValueError("Choose a draw participant: White or Black.")
        recipient = self.board.turn if color is None else color
        if recipient == self.draw_offer:
            raise ValueError("Only the opponent can decline this draw offer.")
        self.draw_offer = None

    def claim_draw(self, intended_move: str | None = None) -> None:
        if self.computer_turn:
            raise ValueError("You can claim a draw on your turn, not Stockfish's.")
        self.tick()
        if self.result:
            raise ValueError("The game has already ended.")
        board = self.board.copy()
        if intended_move:
            board.push(parse_move(board, intended_move))
        if board.is_repetition(3):
            self._finish(None, "Threefold repetition claimed")
        elif board.is_fifty_moves():
            self._finish(None, "Fifty-move rule claimed")
        else:
            raise ValueError("No draw claim here. F8 shows eligible repetition/50-move claims.")

    def line_moves(self, name: str = "main") -> list[str]:
        if name == "main":
            return [move.uci for move in self.moves]
        if name not in self.variations:
            raise ValueError(f"No variation named '{name}'. Use /lines to see saved variations.")
        return self.variations[name].copy()

    def board_at(self, ply: int | None = None, *, line: str = "main") -> chess.Board:
        moves = self.line_moves(line)
        end = len(moves) if ply is None else ply
        if not 0 <= end <= len(moves):
            raise ValueError(f"Choose a half-move from 0 to {len(moves)}.")
        board = self.root_board()
        for move in moves[:end]:
            board.push_uci(move)
        return board

    def branch(self, name: str, ply: int, *, source: str = "main") -> None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", name) or name == "main":
            raise ValueError(
                "Use 1–32 letters, digits, '-' or '_' for a variation name; 'main' is reserved."
            )
        if name in self.variations:
            raise ValueError("That variation already exists. Choose another name or /switch to it.")
        moves = self.line_moves(source)
        if not 0 <= ply <= len(moves):
            raise ValueError("That position is outside the selected variation.")
        if len(self.variations) >= 128:
            raise ValueError("A game can contain at most 128 named variations.")
        self.variations[name] = moves[:ply]

    def play_variation(self, name: str, text: str) -> str:
        if name == "main":
            raise ValueError("Create a named variation before exploring a different move.")
        board = self.board_at(line=name)
        if board.is_game_over() or is_dead_position(board):
            raise ValueError("This variation has ended. Rewind and create another branch.")
        move = parse_move(board, text)
        san = board.san(move)
        self.variations[name].append(move.uci())
        return san

    def export_pgn(
        self, annotate: Callable[[int, chess.pgn.ChildNode], object] | None = None
    ) -> str:
        """Export the game; ``annotate`` may add evaluations to each main-line move by ply."""
        game = chess.pgn.Game()
        if self.root_fen != chess.STARTING_FEN or self.variant == "chess960":
            game.setup(self.root_board())
        game.headers.update(
            Event="Chess Line Interface / Local game",
            Site="Local terminal",
            Date=self.created_at[:10].replace("-", "."),
            White=self.players[chess.WHITE],
            Black=self.players[chess.BLACK],
            Result=self.result.score if self.result else "*",
            TimeControl=self.control.pgn,
            CLITimeControl=self.control.spec,
        )
        if self.result:
            game.headers["Termination"] = self.result.reason
        node: chess.pgn.GameNode = game
        board = self.root_board()
        for ply, record in enumerate(self.moves, 1):
            mover = board.turn
            move = chess.Move.from_uci(record.uci)
            node = node.add_variation(move)
            if self.control.timed:
                node.set_clock(record.white_seconds if mover else record.black_seconds)
            if annotate is not None:
                annotate(ply, node)
            board.push(move)
        for name, moves in self.variations.items():
            node = game
            for text in moves:
                move = chess.Move.from_uci(text)
                node = (
                    node.variation(move) if node.has_variation(move) else node.add_variation(move)
                )
            node.comment = (node.comment + f" [CLI variation: {name}]").strip()
        return str(game) + "\n"

    def to_dict(self) -> dict[str, Any]:
        self.tick()
        clock = self.clock.snapshot()
        self.tick()
        if self.result:
            clock = self.clock.snapshot()
        return {
            "schema": 2,
            "variant": self.variant,
            "chess960_position": self.chess960_position,
            **({"computer": self.computer.to_dict()} if self.computer is not None else {}),
            "id": self.id,
            "created_at": self.created_at,
            "control": self.control.spec,
            "control_name": self.control.name,
            "players": [self.players[color] for color in COLORS],
            "root_fen": self.root_fen,
            "moves": [
                {"uci": move.uci, "clocks": [move.white_seconds, move.black_seconds]}
                for move in self.moves
            ],
            "variations": self.variations,
            "clock": clock,
            "draw_offer": None
            if self.draw_offer is None
            else ("white" if self.draw_offer else "black"),
            "result": None
            if not self.result
            else {"score": self.result.score, "reason": self.result.reason},
        }

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        *,
        now: Callable[[], float] = time.monotonic,
        wall_now: Callable[[], float] = time.time,
    ) -> GameSession:
        try:
            schema = data["schema"]
            if type(schema) is not int or schema not in {1, 2}:
                raise ValueError("This save uses an unsupported format version.")
            control = replace(parse_control(data["control"]), name=str(data["control_name"])[:120])
            players = data["players"]
            if (
                not isinstance(players, list)
                or len(players) != 2
                or not all(isinstance(p, str) for p in players)
            ):
                raise ValueError("The save must contain two player names.")
            session = cls(
                control,
                *players,
                fen=data["root_fen"],
                variant=data["variant"] if schema == 2 else "standard",
                chess960_position=data.get("chess960_position") if schema == 2 else None,
                computer=ComputerOpponent.from_dict(data.get("computer")) if schema == 2 else None,
                now=now,
                wall_now=wall_now,
            )
            if not re.fullmatch(r"[a-f0-9]{12}", data["id"]):
                raise ValueError("Invalid game identifier.")
            session.id = data["id"]
            datetime.fromisoformat(data["created_at"])
            session.created_at = data["created_at"]
            if not isinstance(data["moves"], list) or len(data["moves"]) > 20000:
                raise ValueError("The saved game has too many moves.")
            for entry in data["moves"]:
                if session.board.is_game_over() or is_dead_position(session.board):
                    raise ValueError("The move history continues after the game ended.")
                move = parse_move(session.board, entry["uci"])
                san = session.board.san(move)
                values = entry["clocks"]
                if len(values) != 2 or any(
                    isinstance(value, bool)
                    or not isinstance(value, (float, int))
                    or not math.isfinite(value)
                    or value < 0
                    for value in values
                ):
                    raise ValueError("Invalid clock values in move history.")
                session.moves.append(MoveRecord(move.uci(), san, *values))
                session.board.push(move)
            variations = data.get("variations", {})
            if not isinstance(variations, dict) or len(variations) > 128:
                raise ValueError("Too many saved variations.")
            for name, moves in variations.items():
                if not isinstance(moves, list) or len(moves) > 20000:
                    raise ValueError("Invalid variation.")
                session.branch(name, 0)
                board = session.root_board()
                for text in moves:
                    if board.is_game_over() or is_dead_position(board):
                        raise ValueError("A saved variation continues after its result.")
                    board.push(parse_move(board, text))
                session.variations[name] = moves.copy()
            session.clock = GameClock.restore(control, data["clock"], now=now, wall_now=wall_now)
            if session.clock.active != session.board.turn:
                raise ValueError("The saved clock and board disagree about whose turn it is.")
            saved_result = data.get("result")
            if saved_result is not None:
                if saved_result["score"] not in {"1-0", "0-1", "1/2-1/2"}:
                    raise ValueError("Invalid result in saved game.")
                score = saved_result["score"]
                winner = None if score == "1/2-1/2" else score == "1-0"
                session.result = GameResult(score, str(saved_result["reason"])[:160], winner)
                session.clock.running = False
            else:
                session._finish_if_over()
            offer = data.get("draw_offer")
            if offer not in (None, "white", "black") or (offer is not None and session.computer):
                raise ValueError("Invalid draw offer.")
            session.draw_offer = None if offer is None or session.result else offer == "white"
            session.tick()
            return session
        except (KeyError, TypeError, IndexError, AttributeError, ValueError) as exc:
            raise ValueError(f"Could not read saved game: {exc}") from exc

    @classmethod
    def from_pgn(cls, text: str) -> GameSession:
        game = chess.pgn.read_game(io.StringIO(text))
        if game is None or game.errors:
            raise ValueError("Could not read a valid PGN game.")
        starting_board = game.board()
        if type(starting_board) is not chess.Board or game.headers.is_wild():
            raise ValueError(
                "This PGN's variant is not supported yet. Choose Standard or Chess960."
            )
        session = cls(
            parse_control("untimed"),
            game.headers.get("White", "White"),
            game.headers.get("Black", "Black"),
            fen=starting_board.fen(),
            variant="chess960" if starting_board.chess960 else "standard",
        )
        for move in game.mainline_moves():
            if len(session.moves) >= 20000:
                raise ValueError("The PGN has too many moves (limit: 20,000 half-moves).")
            if session.board.is_game_over() or is_dead_position(session.board):
                raise ValueError("The PGN continues after an automatic game result.")
            if not move or move not in session.board.legal_moves:
                raise ValueError("The PGN contains a move that is not legal in this game format.")
            san = session.board.san(move)
            session.board.push(move)
            session.moves.append(MoveRecord(move.uci(), san, 0, 0))
        session.clock.active = session.board.turn
        session.clock.started = True
        result = game.headers.get("Result", "*")
        if result in {"1-0", "0-1", "1/2-1/2"}:
            session._finish(None if result == "1/2-1/2" else result == "1-0", "Imported game")
        else:
            session._finish_if_over()

        # Preserve side lines when importing a PGN, with deterministic local names.
        pending: list[tuple[chess.pgn.GameNode, list[str]]] = [(game, [])]
        while pending:
            node, path = pending.pop()
            for i, child in enumerate(node.variations):
                child_path = path + [child.move.uci()]
                if i > 0 and len(session.variations) < 128:
                    leaf = child
                    extension = child_path.copy()
                    while leaf.variations:
                        leaf = leaf.variations[0]
                        extension.append(leaf.move.uci())
                    session.variations[f"import-{len(session.variations) + 1}"] = extension
                if not child.move:
                    raise ValueError("PGN variations cannot contain analysis null moves.")
                pending.append((child, child_path))
        for moves in session.variations.values():
            if len(moves) > 20000:
                raise ValueError("The PGN variation has too many moves.")
            board = session.root_board()
            for text in moves:
                if board.is_game_over() or is_dead_position(board):
                    raise ValueError("A PGN variation continues after an automatic result.")
                board.push(parse_move(board, text))
        return session

    def clock_text(self, color: chess.Color) -> str:
        return format_clock(self.clock.remaining[color]) if self.control.timed else "UNTIMED"
