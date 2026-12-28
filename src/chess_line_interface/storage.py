"""Portable, atomic saves. No accounts, network, or global configuration."""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Callable
from pathlib import Path

import chess.pgn

from .game import GameSession
from .themes import DEFAULT_THEME, get_color_theme

MAX_SAVE_BYTES = 8 * 1024 * 1024


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as file:
            temporary = file.name
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)


def load_game(path: Path) -> GameSession:
    if path.stat().st_size > MAX_SAVE_BYTES:
        raise ValueError("This file is too large to be a CLI saved game (limit: 8 MB).")
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".pgn":
        return GameSession.from_pgn(text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("This saved game is not valid JSON.") from exc
    return GameSession.from_dict(data)


class GameStore:
    def __init__(self, directory: Path) -> None:
        self.directory = directory

    @property
    def autosave(self) -> Path:
        return self.directory / "autosave.json"

    @property
    def preferences(self) -> Path:
        # A subdirectory keeps preferences out of the saved-game picker and named saves.
        return self.directory / "settings" / "preferences.json"

    def load_theme(self) -> str:
        try:
            data = json.loads(self.preferences.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("schema") == 1:
                name = data.get("theme")
                if isinstance(name, str):
                    return get_color_theme(name).id
        except (OSError, ValueError):
            pass
        return DEFAULT_THEME.id

    def save_theme(self, name: str) -> None:
        theme = get_color_theme(name)
        atomic_write(self.preferences, json.dumps({"schema": 1, "theme": theme.id}) + "\n")

    def save(self, session: GameSession, name: str = "autosave") -> Path:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name):
            raise ValueError(
                "Use a save name with letters, digits, '-' or '_' (at most 64 characters)."
            )
        path = self.directory / f"{name}.json"
        atomic_write(path, json.dumps(session.to_dict(), indent=2, ensure_ascii=False) + "\n")
        return path

    def archive(self, session: GameSession) -> Path:
        return self.save(session, f"game-{session.id}")

    def export(
        self,
        session: GameSession,
        name: str | None = None,
        *,
        annotate: Callable[[int, chess.pgn.ChildNode], object] | None = None,
    ) -> Path:
        filename = name or f"game-{session.id}"
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", filename):
            raise ValueError("Use a PGN name with letters, digits, '-' or '_'.")
        path = self.directory / f"{filename}.pgn"
        atomic_write(path, session.export_pgn(annotate))
        return path
