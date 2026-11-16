"""Keep terminal provisioning out of text commands, remote sessions, and child launches."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from chess_line_interface import __main__ as cli
from chess_line_interface import app, artwork
from chess_line_interface.terminal_setup import SetupError


@pytest.fixture
def launch(monkeypatch):
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(
        artwork,
        "resolve_renderer",
        lambda requested="auto": "blocks" if requested == "auto" else requested,
    )
    monkeypatch.setattr(cli, "desktop_blocker", lambda: "")
    relaunch = Mock()
    application = Mock()
    monkeypatch.setattr(cli, "relaunch_with_graphics", relaunch)
    monkeypatch.setattr(app, "ChessApp", application)
    return relaunch, application


def test_unsupported_terminal_automatically_reopens_the_same_game(launch):
    relaunch, application = launch
    arguments = [
        "--time",
        "40/90+30;30+30",
        "--white",
        "Alice A",
        "--black",
        "Bob B",
        "--data-dir",
        "saved games",
        "--theme",
        "parchment",
    ]
    assert cli.main(arguments) == 0
    relaunch.assert_called_once_with(arguments)
    application.assert_not_called()


def test_relative_save_paths_survive_the_handoff(launch, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    save = tmp_path / "my game.pgn"
    save.write_text('[Event "Test"]\n\n1. e4 e5 *\n', encoding="utf-8")
    arguments = ["--load", "my game.pgn"]
    assert cli.main(arguments) == 0
    launch[0].assert_called_once_with(arguments)


@pytest.mark.parametrize("renderer", ["sixel", "kitty"])
def test_graphics_terminals_play_in_the_current_window(launch, monkeypatch, renderer):
    monkeypatch.setattr(artwork, "resolve_renderer", lambda requested="auto": renderer)
    assert cli.main(["--time", "3+2"]) == 0
    relaunch, application = launch
    relaunch.assert_not_called()
    application.return_value.run.assert_called_once()
    assert application.call_args.kwargs["renderer"] == renderer


@pytest.mark.parametrize(
    "options", [["--ascii"], ["--renderer", "blocks"], ["--no-terminal-setup"]]
)
def test_explicit_text_modes_never_install_or_open_a_terminal(launch, options):
    assert cli.main(["--time", "untimed", *options]) == 0
    relaunch, application = launch
    relaunch.assert_not_called()
    application.return_value.run.assert_called_once()
    assert application.call_args.kwargs["renderer"] == "blocks"


def test_ssh_uses_the_client_terminal_without_installing_on_the_server(launch, monkeypatch):
    monkeypatch.setattr(cli, "desktop_blocker", lambda: "This is an SSH session.")
    assert cli.main(["--time", "3+2"]) == 0
    launch[0].assert_not_called()
    launch[1].return_value.run.assert_called_once()


def test_noninteractive_play_does_not_download_or_probe_a_terminal(launch, monkeypatch):
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    probe = Mock(side_effect=AssertionError("Cannot probe redirected input"))
    monkeypatch.setattr(artwork, "resolve_renderer", probe)
    assert cli.main([]) == 2
    launch[0].assert_not_called()
    launch[1].assert_not_called()


def test_invalid_game_options_are_rejected_before_any_download(launch):
    with pytest.raises(SystemExit) as error:
        cli.main(["--time", "not-a-clock"])
    assert error.value.code == 2
    launch[0].assert_not_called()


def test_download_failure_provides_an_actionable_text_mode_escape(launch, capsys, monkeypatch):
    # capsys replaces stdout between fixture setup and the test call.
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: True)
    launch[0].side_effect = SetupError("offline")
    assert cli.main(["--time", "3+2"]) == 1
    launch[1].assert_not_called()
    error = capsys.readouterr().err
    assert "offline" in error
    assert "--no-terminal-setup" in error


def test_doctor_reports_without_installing_or_launching(launch, monkeypatch):
    report = Mock()
    installer = Mock(side_effect=AssertionError("Doctor must not install"))
    monkeypatch.setattr(cli, "doctor", report)
    monkeypatch.setattr(cli, "ensure_terminal", installer)
    assert cli.main(["--doctor"]) == 0
    report.assert_called_once_with("blocks")
    installer.assert_not_called()
    launch[0].assert_not_called()
    launch[1].assert_not_called()


def test_explicit_setup_prepares_offline_play_without_starting_a_game(launch, monkeypatch):
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    terminal = Mock(executable=Path("prepared terminal"))
    installer = Mock(return_value=terminal)
    monkeypatch.setattr(cli, "ensure_terminal", installer)
    assert cli.main(["--setup-terminal"]) == 0
    installer.assert_called_once_with()
    launch[0].assert_not_called()
    launch[1].assert_not_called()


def test_child_failure_cannot_create_an_infinite_terminal_loop(launch, monkeypatch):
    monkeypatch.setattr(cli, "valid_terminal_request", lambda _: True)
    ready = Mock()
    monkeypatch.setattr(cli, "report_terminal_start", ready)
    request = Path("pending.request")
    assert cli.main(["--_terminal-child", str(request)]) == 1
    ready.assert_called_once_with(request, "blocks")
    launch[0].assert_not_called()
    launch[1].assert_not_called()


def test_child_reports_ready_only_after_the_application_renders(launch, monkeypatch):
    monkeypatch.setattr(cli, "valid_terminal_request", lambda _: True)
    monkeypatch.setattr(artwork, "resolve_renderer", lambda requested="auto": "sixel")
    ready = Mock()
    monkeypatch.setattr(cli, "report_terminal_start", ready)
    request = Path("pending.request")
    assert cli.main(["--_terminal-child", str(request)]) == 0
    ready.assert_not_called()
    launch[1].call_args.kwargs["on_ready"]()
    ready.assert_called_once_with(request, "sixel")
    launch[0].assert_not_called()


def test_theme_override_is_passed_to_the_application(launch):
    assert cli.main(["--ascii", "--theme", "midnight"]) == 0
    assert launch[1].call_args.kwargs["color_theme"] == "midnight"


def test_theme_listing_works_without_a_terminal_or_graphics_probe(launch, monkeypatch, capsys):
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    probe = Mock(side_effect=AssertionError("A theme list must not probe the terminal"))
    monkeypatch.setattr(artwork, "resolve_renderer", probe)
    assert cli.main(["--list-themes"]) == 0
    output = capsys.readouterr().out
    assert "forest" in output and "parchment" in output and "high-contrast" in output
    probe.assert_not_called()
    launch[0].assert_not_called()
    launch[1].assert_not_called()


def test_unknown_theme_is_rejected_before_terminal_setup(launch):
    with pytest.raises(SystemExit) as error:
        cli.main(["--theme", "missing"])
    assert error.value.code == 2
    launch[0].assert_not_called()
