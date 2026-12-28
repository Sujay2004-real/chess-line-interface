"""Optional Stockfish opponent, connected as a separate UCI process."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import chess
import chess.engine

from .stockfish_setup import managed_stockfish

# Stockfish skill level and maximum search seconds for each preset.
DIFFICULTIES = {"easy": (0, 0.25), "normal": (8, 0.5), "hard": (20, 1.0)}
MISSING_ENGINE = "Stockfish not found. Quit, then run: chess-line --setup-stockfish"


@dataclass(frozen=True)
class ComputerOpponent:
    side: chess.Color
    difficulty: str = "normal"

    def __post_init__(self) -> None:
        if type(self.side) is not bool:
            raise ValueError("Choose White or Black for Stockfish.")
        if not isinstance(self.difficulty, str) or self.difficulty not in DIFFICULTIES:
            raise ValueError("Choose easy, normal, or hard Stockfish difficulty.")

    @property
    def color(self) -> str:
        return "White" if self.side else "Black"

    def to_dict(self) -> dict[str, str]:
        return {"side": self.color.lower(), "difficulty": self.difficulty}

    @classmethod
    def from_dict(cls, value: object) -> ComputerOpponent | None:
        if value is None:
            return None
        if not isinstance(value, dict) or value.get("side") not in ("white", "black"):
            raise ValueError("Invalid computer opponent in saved game.")
        return cls(value["side"] == "white", value.get("difficulty", "normal"))


def find_stockfish(explicit: Path | None = None) -> Path | None:
    if explicit is None:
        managed = managed_stockfish()
        if managed:
            return managed
        located = shutil.which("stockfish")
        return Path(located).absolute() if located else None
    path = explicit.expanduser().absolute()
    if not path.is_file() or not os.access(path, os.X_OK):
        raise ValueError(f"Not a Stockfish executable file: {path}")
    return path


async def open_engine(
    executable: Path,
) -> tuple[asyncio.SubprocessTransport, chess.engine.UciProtocol]:
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    async with asyncio.timeout(5):
        return await chess.engine.popen_uci([str(executable)], creationflags=flags)


class Stockfish:
    def __init__(self, executable: Path) -> None:
        self.executable = executable
        self._transport: asyncio.SubprocessTransport | None = None
        self._protocol: chess.engine.UciProtocol | None = None

    async def move(
        self,
        board: chess.Board,
        difficulty: str,
        *,
        game_id: str,
        available_seconds: float | None = None,
    ) -> chess.Move:
        skill, seconds = DIFFICULTIES[difficulty]
        if available_seconds is not None:
            seconds = min(seconds, max(0.001, available_seconds - 0.05))
        if self._protocol is None:
            self._transport, self._protocol = await open_engine(self.executable)
            if "Skill Level" not in self._protocol.options:
                raise chess.engine.EngineError(
                    "The selected engine does not support Stockfish skill levels."
                )
        async with asyncio.timeout(seconds + 2):
            result = await self._protocol.play(
                board,
                chess.engine.Limit(time=seconds),
                game=game_id,
                options={"Skill Level": skill},
            )
        if result.move is None or result.move not in board.legal_moves:
            raise chess.engine.EngineError("Stockfish did not return a legal move.")
        return result.move

    def close(self) -> None:
        if self._transport is not None:
            self._transport.close()
            self._transport = None
            self._protocol = None
