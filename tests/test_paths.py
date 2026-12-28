"""Installed commands keep games together; project copies keep them in the project."""

from pathlib import Path

import pytest

from chess_line_interface import paths


@pytest.fixture
def folders(monkeypatch, tmp_path):
    launch, user = tmp_path / "launch", tmp_path / "user"
    launch.mkdir()
    monkeypatch.chdir(launch)
    monkeypatch.delenv("CHESS_LINE_TOOLS_DIR", raising=False)
    monkeypatch.setattr(paths, "user_directory", lambda: user)
    return launch, user


def test_project_copies_use_the_launch_folder(folders, monkeypatch):
    launch, _ = folders
    monkeypatch.setattr(paths, "is_project_copy", lambda: True)
    assert paths.games_directory() == launch / ".cli-games"
    assert paths.tools_directory() == launch / ".cli-tools"


def test_installed_commands_find_the_same_games_from_any_folder(folders, monkeypatch):
    _, user = folders
    monkeypatch.setattr(paths, "is_project_copy", lambda: False)
    assert paths.games_directory() == user / "games"
    assert paths.tools_directory() == user / "tools"


def test_installed_commands_open_existing_local_games_but_not_local_programs(folders, monkeypatch):
    launch, user = folders
    monkeypatch.setattr(paths, "is_project_copy", lambda: False)
    (launch / ".cli-games").mkdir()
    (launch / ".cli-tools").mkdir()
    assert paths.games_directory() == launch / ".cli-games"
    assert paths.tools_directory() == user / "tools"


def test_tools_folder_can_be_overridden(folders, monkeypatch):
    monkeypatch.setenv("CHESS_LINE_TOOLS_DIR", "custom")
    assert paths.tools_directory() == Path.cwd() / "custom"
