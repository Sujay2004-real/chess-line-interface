"""Exercise first-launch installation and terminal handoffs without real downloads."""

import hashlib
import io
import json
import stat
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from chess_line_interface import terminal_setup as setup


@pytest.mark.parametrize(
    ("system", "machine", "expected"),
    [
        ("win32", "AMD64", "windows-x86_64"),
        ("linux", "x86_64", "linux-x86_64"),
        ("darwin", "arm64", "macos-universal"),
        ("darwin", "x86_64", "macos-universal"),
    ],
)
def test_supported_download_platforms(system, machine, expected):
    assert setup.platform_key(system, machine) == expected


def test_unsupported_architecture_does_not_get_an_incompatible_binary():
    with pytest.raises(setup.SetupError, match="linux/aarch64"):
        setup.platform_key("linux", "aarch64")


def test_terminal_names_follow_the_window_and_not_the_shell():
    assert setup.terminal_name({"WT_SESSION": "id", "SHELL": "pwsh"}) == "Windows Terminal"
    assert setup.terminal_name({"WT_SESSION": "id", "TERM_PROGRAM": "vscode"}) == "VS Code terminal"
    assert setup.terminal_name({"WT_SESSION": "id", "WEZTERM_PANE": "0"}) == "WezTerm"
    assert setup.terminal_name({"KITTY_WINDOW_ID": "1", "SHELL": "/bin/bash"}) == "Kitty"


def test_remote_and_headless_sessions_do_not_launch_a_desktop_window():
    assert "SSH" in setup.desktop_blocker({"SSH_CONNECTION": "remote"}, "linux")
    assert "no desktop" in setup.desktop_blocker({}, "linux")
    assert not setup.desktop_blocker({"WAYLAND_DISPLAY": "wayland-0"}, "linux")
    assert not setup.desktop_blocker({}, "win32")


def test_download_is_verified_and_existing_files_are_never_overwritten(tmp_path, monkeypatch):
    payload = b"verified terminal archive"
    opening = Mock(side_effect=lambda *args, **kwargs: io.BytesIO(payload))
    monkeypatch.setattr(setup.urllib.request, "urlopen", opening)
    target = tmp_path / "terminal.zip"
    progress = []
    setup.download_verified(
        "https://example.test/terminal.zip",
        target,
        len(payload),
        hashlib.sha256(payload).hexdigest(),
        progress.append,
    )
    assert target.read_bytes() == payload
    assert progress[-1].endswith("100%")
    with pytest.raises(FileExistsError):
        setup.download_verified(
            "https://example.test/terminal.zip", target, len(payload), "0" * 64, progress.append
        )
    assert target.read_bytes() == payload
    assert opening.call_count == 1


@pytest.mark.parametrize("failure", ["truncated", "oversized", "checksum", "offline", "cancelled"])
def test_failed_downloads_leave_no_executable_or_partial_file(tmp_path, monkeypatch, failure):
    payload = b"archive"
    size, digest = len(payload), hashlib.sha256(payload).hexdigest()
    if failure == "truncated":
        size += 1
    elif failure == "oversized":
        size -= 1
    elif failure == "checksum":
        digest = "0" * 64
    opening = Mock(return_value=io.BytesIO(payload))
    if failure in {"offline", "cancelled"}:
        opening.side_effect = OSError("offline") if failure == "offline" else KeyboardInterrupt()
    monkeypatch.setattr(setup.urllib.request, "urlopen", opening)
    target = tmp_path / "terminal.zip"
    with pytest.raises((setup.SetupError, OSError, KeyboardInterrupt)):
        setup.download_verified(
            "https://example.test/terminal.zip", target, size, digest, lambda _: None
        )
    assert not target.exists()


@pytest.mark.parametrize(
    "name", ["../escape", "/absolute", "C:/escape", "folder\\..\\..\\escape", "folder/../../escape"]
)
def test_archive_paths_cannot_escape_the_managed_install(tmp_path, name):
    archive = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(name, b"not an executable")
    destination = tmp_path / "install"
    destination.mkdir()
    with pytest.raises(setup.SetupError, match="unsafe|leaves"):
        setup.extract_zip(archive, destination)
    assert list(destination.iterdir()) == []


def test_archive_symlinks_cannot_escape_the_managed_install(tmp_path):
    archive = tmp_path / "unsafe-link.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        entry = zipfile.ZipInfo("bundle/link")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        bundle.writestr(entry, "../../escape")
    destination = tmp_path / "install"
    destination.mkdir()
    with pytest.raises(setup.SetupError, match="link leaves"):
        setup.extract_zip(archive, destination)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows may require admin for symlinks")
def test_unix_zip_preserves_executables_and_internal_links(tmp_path):
    archive = tmp_path / "macos.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        binary = zipfile.ZipInfo("WezTerm.app/Contents/MacOS/wezterm")
        binary.create_system = 3
        binary.external_attr = (stat.S_IFREG | 0o755) << 16
        bundle.writestr(binary, b"executable")
        link = zipfile.ZipInfo("WezTerm.app/current")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        bundle.writestr(link, "Contents/MacOS/wezterm")
    destination = tmp_path / "install"
    destination.mkdir()
    setup.extract_zip(archive, destination)
    executable = destination / "WezTerm.app/Contents/MacOS/wezterm"
    assert executable.stat().st_mode & stat.S_IXUSR
    assert (destination / "WezTerm.app/current").read_bytes() == b"executable"


def test_first_install_is_verified_atomic_and_reused_offline(tmp_path, monkeypatch):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("WezTerm/wezterm-gui.exe", b"test executable")
    payload = archive.getvalue()
    manifest = {
        "version": "test-release",
        "base_url": "https://example.test/",
        "platforms": {
            "windows-x86_64": {
                "filename": "terminal.zip",
                "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "format": "zip",
                "executable": "wezterm-gui.exe",
            }
        },
    }
    monkeypatch.setattr(setup, "download_manifest", lambda: manifest)
    monkeypatch.setattr(setup, "platform_key", lambda: "windows-x86_64")
    monkeypatch.setattr(setup, "find_terminal", setup._managed_terminal)
    opening = Mock(side_effect=lambda *args, **kwargs: io.BytesIO(payload))
    monkeypatch.setattr(setup.urllib.request, "urlopen", opening)
    root = tmp_path / "tools with spaces"
    terminal = setup.ensure_terminal(root, progress=lambda _: None)
    assert terminal.executable.read_bytes() == b"test executable"
    assert terminal.executable.is_relative_to(root)
    assert not list(root.glob("terminal-setup-*"))
    assert opening.call_count == 1
    opening.side_effect = AssertionError("An installed terminal must work offline")
    assert setup.ensure_terminal(root) == terminal


def test_reuse_an_installed_terminal_without_creating_a_download_folder(tmp_path, monkeypatch):
    terminal = setup.Terminal("kitty", tmp_path / "installed kitty")
    monkeypatch.setattr(setup, "find_terminal", lambda root: terminal)
    root = tmp_path / "not-created"
    assert setup.ensure_terminal(root) == terminal
    assert not root.exists()


def test_launch_preserves_arguments_and_waits_for_graphics_confirmation(tmp_path, monkeypatch):
    root = tmp_path / "tools with spaces"
    terminal = setup.Terminal("wezterm", tmp_path / "WezTerm/wezterm")
    monkeypatch.setattr(setup, "ensure_terminal", lambda root: terminal)
    monkeypatch.setenv("CHESS_LINE_TOOLS_DIR", str(root))
    monkeypatch.setenv("TMUX", "old-multiplexer")
    monkeypatch.setenv("WT_SESSION", "old-window")
    arguments = ["--time", "40/90+30;30+30", "--white", "Alice A", "--data-dir", "saved games"]
    captured = {}

    def start(command, **kwargs):
        captured.update(command=command, options=kwargs)
        assert setup.report_terminal_start(Path(command[-1]), "sixel")
        return SimpleNamespace(poll=lambda: None)

    monkeypatch.setattr(setup.subprocess, "Popen", start)
    setup.relaunch_with_graphics(arguments, root=root)
    command = captured["command"]
    index = command.index(sys.executable)
    assert command[index : index + 4] == [sys.executable, "-P", "-m", "chess_line_interface"]
    assert command[index + 3 : -2] == arguments
    assert captured["options"]["cwd"] == Path.cwd()
    assert captured["options"]["env"]["CHESS_LINE_TOOLS_DIR"] == str(root)
    assert "TMUX" not in captured["options"]["env"]
    assert "WT_SESSION" not in captured["options"]["env"]
    assert not captured["options"].get("shell")
    assert not list((root / "launches").iterdir())
    assert (root / "chess-line.wezterm.lua").is_file()


@pytest.mark.parametrize("failure", ["no-graphics", "exit", "timeout"])
def test_failed_handoffs_do_not_report_success_or_leave_pending_requests(
    tmp_path, monkeypatch, failure
):
    root = tmp_path / "tools"
    monkeypatch.setenv("CHESS_LINE_TOOLS_DIR", str(root))
    monkeypatch.setattr(
        setup, "ensure_terminal", lambda root: setup.Terminal("kitty", Path("kitty"))
    )

    def start(command, **kwargs):
        if failure == "no-graphics":
            assert not setup.report_terminal_start(Path(command[-1]), "blocks")
        return SimpleNamespace(poll=lambda: 1 if failure == "exit" else None)

    monkeypatch.setattr(setup.subprocess, "Popen", start)
    with pytest.raises(setup.SetupError, match="terminal"):
        setup.relaunch_with_graphics([], root=root, timeout=0 if failure == "timeout" else 1)
    assert not list((root / "launches").iterdir())


def test_child_cannot_acknowledge_an_expired_or_unrelated_request(tmp_path, monkeypatch):
    monkeypatch.setenv("CHESS_LINE_TOOLS_DIR", str(tmp_path / "tools"))
    unrelated = tmp_path / ("a" * 32 + ".request")
    unrelated.touch()
    assert not setup.valid_terminal_request(unrelated)
    assert not setup.report_terminal_start(unrelated, "sixel")
    assert not unrelated.with_suffix(".ready").exists()
    request = tmp_path / "tools/launches" / ("b" * 32 + ".request")
    request.parent.mkdir(parents=True)
    assert not setup.valid_terminal_request(request)
    request.touch()
    assert setup.valid_terminal_request(request)
    assert setup.report_terminal_start(request, "kitty")
    assert json.loads(request.with_suffix(".ready").read_text())["ok"] is True
