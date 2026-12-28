"""Where saves and managed tools live for project copies and installed commands."""

from __future__ import annotations

import os
from pathlib import Path

from platformdirs import user_data_path


def is_project_copy() -> bool:
    """True when running from a cloned or extracted project, including editable installs."""
    return (Path(__file__).resolve().parents[2] / "play.py").is_file()


def user_directory() -> Path:
    return user_data_path("chess-line-interface", appauthor=False)


def games_directory() -> Path:
    local = Path.cwd() / ".cli-games"
    # Installed copies before 0.2.1 saved in the launch folder; keep opening those games.
    if is_project_copy() or local.is_dir():
        return local
    return user_directory() / "games"


def tools_directory() -> Path:
    override = os.environ.get("CHESS_LINE_TOOLS_DIR")
    if override:
        return Path(override).absolute()
    # An installed command can start in any folder, so never run programs found there.
    return Path.cwd() / ".cli-tools" if is_project_copy() else user_directory() / "tools"
