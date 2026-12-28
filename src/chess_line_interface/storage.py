"""Portable, atomic saves. No accounts, network, or global configuration."""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

import chess.pgn

from .game import GameSession
from .themes import DEFAULT_THEME, get_color_theme

MAX_SAVE_BYTES = 8 * 1024 * 1024
WINDOWS = os.name == "nt"


def _replace(source: str | Path, target: Path) -> None:
    """Replace a file, waiting out programs that briefly hold it open on Windows."""
    for delay in (0.01, 0.03, 0.1, 0.2):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if not WINDOWS:
                raise
            time.sleep(delay)
    os.replace(source, target)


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
        _replace(temporary, path)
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
        self._autosave_id: str | None = None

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
        if path == self.autosave and self._autosave_id != session.id:
            self._keep_previous_autosave(session)
        atomic_write(path, json.dumps(session.to_dict(), indent=2, ensure_ascii=False) + "\n")
        if path == self.autosave:
            self._autosave_id = session.id
        return path

    def _keep_previous_autosave(self, session: GameSession) -> None:
        """Keep the last game's newest state before another game takes over the autosave."""
        try:
            previous = load_game(self.autosave)
        except FileNotFoundError:
            return
        except ValueError:
            _replace(self.autosave, self.directory / "autosave.damaged")
            return
        if previous.id == session.id or not (previous.moves or previous.variations):
            return
        archive = self.directory / f"game-{previous.id}.json"
        if archive.exists() and archive.stat().st_mtime_ns >= self.autosave.stat().st_mtime_ns:
            return
        atomic_write(archive, self.autosave.read_text(encoding="utf-8-sig"))

    def latest(self) -> tuple[Path, GameSession] | None:
        """Find the last game played, falling back to archives if the autosave is unusable."""

        def modified(path: Path) -> int:
            try:
                return path.stat().st_mtime_ns
            except OSError:
                return 0

        archives = sorted(self.directory.glob("game-*.json"), key=modified, reverse=True)
        empty = None
        for path in (self.autosave, *archives):
            try:
                game = load_game(path)
            except (OSError, ValueError):
                continue
            if game.moves or game.variations:
                return path, game
            empty = empty or (path, game)
        return empty

    def unfinished(self) -> tuple[Path, GameSession] | None:
        """Return the last game if it was interrupted before reaching a result."""
        found = self.latest()
        if found is None or found[1].result or not (found[1].moves or found[1].variations):
            return None
        return found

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
