"""Interrupted games stay on disk and are offered again on the next launch."""

import json
import os

import pytest
from textual.widgets import OptionList, Static

from chess_line_interface import __main__ as cli
from chess_line_interface import storage
from chess_line_interface.app import ChessApp
from chess_line_interface.game import GameSession
from chess_line_interface.screens import HomeScreen, NewGameScreen
from chess_line_interface.storage import GameStore, load_game
from chess_line_interface.time_controls import parse_control


def played(*moves, spec="3+2", **kwargs):
    game = GameSession(parse_control(spec), **kwargs)
    game.start()
    for move in moves:
        game.play(move)
    return game


async def until(pilot, condition):
    """Wait for the app to catch up, however slow the machine is."""
    for _ in range(200):
        if condition():
            return
        await pilot.pause(0.05)
    raise AssertionError(f"Timed out on {pilot.app.screen}.")


async def reach(pilot, screen):
    app = pilot.app
    await until(pilot, lambda: isinstance(app.screen, screen) and app.screen.focused)


async def test_next_launch_offers_the_interrupted_game(tmp_path):
    game = played("e4", "e5", "Nf3", white="Ana", black="Ben")
    GameStore(tmp_path).save(game)  # A crash leaves only the autosave behind.
    app = ChessApp(data_dir=tmp_path, renderer="blocks")
    async with app.run_test(size=(80, 24)) as pilot:
        await reach(pilot, HomeScreen)
        summary = str(app.screen.query_one("#resume-summary", Static).render())
        assert "Ana vs Ben" in summary
        assert "3 half-moves played, Black to move" in summary
        assert app.screen.query_one("#home-dialog").region.bottom <= 24
        await pilot.press("enter")
        await until(pilot, lambda: app.game.id == game.id)
        assert not app.game.clock.running
        await pilot.press("f2", "N", "c", "6", "enter")
        await until(pilot, lambda: app.game.moves[-1].san == "Nc6")


async def test_declining_keeps_the_interrupted_game(tmp_path):
    game = played("e4", "e5")
    game.branch("idea", 1)
    GameStore(tmp_path).save(game)
    app = ChessApp(data_dir=tmp_path, renderer="blocks")
    async with app.run_test(size=(120, 44)) as pilot:
        await reach(pilot, HomeScreen)
        await pilot.press("down", "enter")
        await reach(pilot, NewGameScreen)
        await pilot.click("#start-game")
        await until(pilot, lambda: app.game.id != game.id and app.game.clock.running)
    kept = load_game(tmp_path / f"game-{game.id}.json")
    assert len(kept.moves) == 2
    assert kept.variations == {"idea": ["e2e4"]}
    # Nothing was played in the newer game, so the older one is still the one to offer.
    assert GameStore(tmp_path).unfinished()[1].id == game.id


async def test_finished_games_are_not_offered(tmp_path):
    game = played("e4", "e5")
    game.resign()
    GameStore(tmp_path).save(game)
    app = ChessApp(data_dir=tmp_path, renderer="blocks")
    async with app.run_test(size=(120, 44)) as pilot:
        await reach(pilot, HomeScreen)
        menu = app.screen.query_one("#home-menu", OptionList)
        assert [option.id for option in menu.options] == ["new", "load", "theme", "help", "quit"]
        assert not app.screen.query("#resume-summary")


async def test_opening_and_quitting_keeps_the_last_autosave(tmp_path):
    game = played("e4")
    GameStore(tmp_path).save(game)
    before = (tmp_path / "autosave.json").read_bytes()
    app = ChessApp(data_dir=tmp_path, show_setup=False, renderer="blocks")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press("ctrl+q")
    assert (tmp_path / "autosave.json").read_bytes() == before
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_another_game_never_overwrites_newer_progress(tmp_path):
    first = played("e4")
    store = GameStore(tmp_path)
    store.save(first)
    store.archive(first)
    archive = tmp_path / f"game-{first.id}.json"
    os.utime(archive, (1, 1))
    first.play("e5")
    store.save(first)
    GameStore(tmp_path).save(played("d4"))
    assert len(load_game(archive).moves) == 2


def test_a_damaged_autosave_falls_back_to_the_archive(tmp_path):
    store = GameStore(tmp_path)
    game = played("e4", "e5")
    store.archive(game)
    store.autosave.write_text('{"schema": 2, "mov', encoding="utf-8")
    path, found = store.unfinished()
    assert (path.name, found.id) == (f"game-{game.id}.json", game.id)
    store.save(found)
    assert (tmp_path / "autosave.damaged").exists()
    assert json.loads(store.autosave.read_text(encoding="utf-8"))["id"] == game.id


def test_resume_without_a_saved_game_explains_itself(tmp_path, capsys):
    with pytest.raises(SystemExit):
        cli.main(["--resume", "--data-dir", str(tmp_path)])
    assert "No saved game to resume" in capsys.readouterr().err


def test_saving_waits_for_a_file_briefly_held_open_on_windows(tmp_path, monkeypatch):
    replace, failures = os.replace, [PermissionError(), PermissionError()]

    def held_open(source, target):
        if failures:
            raise failures.pop()
        replace(source, target)

    monkeypatch.setattr(storage, "WINDOWS", True)
    monkeypatch.setattr(storage.os, "replace", held_open)
    storage.atomic_write(tmp_path / "save.json", "saved")
    assert (tmp_path / "save.json").read_text(encoding="utf-8") == "saved"
    assert not failures
