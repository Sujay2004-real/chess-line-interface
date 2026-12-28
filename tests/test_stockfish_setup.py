"""The engine download: right file per computer, verified, reused, and replaceable."""

import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path

import pytest

from chess_line_interface import __main__ as cli
from chess_line_interface import engine
from chess_line_interface import stockfish_setup as setup
from chess_line_interface.terminal_setup import SetupError

PROGRAM = "stockfish/engine"


def packed(kind, name=PROGRAM):
    output = io.BytesIO()
    if kind == "zip":
        with zipfile.ZipFile(output, "w") as bundle:
            bundle.writestr(name, b"engine")
    else:
        with tarfile.open(fileobj=output, mode="w:gz") as bundle:
            member = tarfile.TarInfo(name)
            member.size, member.mode = 6, 0o755
            bundle.addfile(member, io.BytesIO(b"engine"))
    return output.getvalue()


@pytest.fixture
def release(monkeypatch):
    """Serve a tiny release instead of the real one, and count its downloads."""
    monkeypatch.setattr(setup, "engine_platform", lambda: "here")
    monkeypatch.setattr(setup.shutil, "which", lambda name: None)
    monkeypatch.setattr(setup, "engine_works", lambda path: path.read_bytes() == b"engine")
    downloads = []

    def publish(version="2", kind="zip", name=PROGRAM, digest=None):
        data = packed(kind, name)
        manifest = {
            "version": version,
            "base_url": "https://example.test/",
            "platforms": {
                "here": {
                    "filename": "engine." + kind,
                    "bytes": len(data),
                    "sha256": digest or hashlib.sha256(data).hexdigest(),
                    "executable": PROGRAM,
                }
            },
        }

        def opening(request, timeout):
            downloads.append(request.full_url)
            return io.BytesIO(data)

        monkeypatch.setattr(setup, "engine_manifest", lambda: manifest)
        monkeypatch.setattr("urllib.request.urlopen", opening)
        return downloads

    return publish


def ensure(root):
    return setup.ensure_stockfish(root, progress=lambda message: None)


@pytest.mark.parametrize(
    "system, machine, expected",
    [
        ("win32", "AMD64", "windows-x86_64"),
        ("win32", "ARM64", "windows-arm64"),
        ("darwin", "arm64", "macos-universal"),
        ("darwin", "x86_64", "macos-universal"),
        ("linux", "x86_64", "linux-x86_64"),
        ("linux", "aarch64", "linux-arm64"),
    ],
)
def test_every_supported_computer_has_a_pinned_official_download(system, machine, expected):
    manifest = setup.engine_manifest()
    artifact = manifest["platforms"][setup.engine_platform(system, machine)]
    assert setup.engine_platform(system, machine) == expected
    assert manifest["base_url"].startswith(
        "https://github.com/official-stockfish/Stockfish/releases/download/"
    )
    assert len(artifact["sha256"]) == 64
    assert artifact["bytes"] > 10_000_000


def test_other_computers_get_instructions_instead_of_a_wrong_program():
    with pytest.raises(SetupError, match="--stockfish PATH"):
        setup.engine_platform("linux", "i686")


@pytest.mark.parametrize("kind", ["zip", "tar.gz"])
def test_setup_downloads_once_and_the_game_finds_it(tmp_path, monkeypatch, release, kind):
    downloads = release(kind=kind)
    monkeypatch.setenv("CHESS_LINE_TOOLS_DIR", str(tmp_path))
    first = ensure(tmp_path)
    assert first == tmp_path / "stockfish-2" / PROGRAM
    assert ensure(tmp_path) == first
    assert len(downloads) == 1
    monkeypatch.setattr(engine.shutil, "which", lambda name: "/elsewhere/stockfish")
    assert engine.find_stockfish() == first
    assert [item.name for item in tmp_path.iterdir()] == ["stockfish-2"]


def test_a_new_release_replaces_the_old_one_only_after_it_works(tmp_path, release):
    release("1")
    old = ensure(tmp_path)
    release("2", digest="0" * 64)
    with pytest.raises(SetupError, match="integrity"):
        ensure(tmp_path)
    assert setup.managed_stockfish(tmp_path) == old
    release("2")
    assert setup.managed_stockfish(tmp_path) == old  # Still playable before setup runs again.
    new = ensure(tmp_path)
    assert new != old
    assert not old.exists()


def test_a_damaged_install_is_repaired(tmp_path, release):
    release()
    program = ensure(tmp_path)
    program.write_bytes(b"broken")
    assert ensure(tmp_path).read_bytes() == b"engine"


def test_an_engine_that_cannot_run_is_not_installed(tmp_path, monkeypatch, release):
    release()
    monkeypatch.setattr(setup, "engine_works", lambda path: False)
    with pytest.raises(SetupError, match="does not run"):
        ensure(tmp_path)
    assert not list(tmp_path.iterdir())


def test_a_working_engine_on_path_is_kept(tmp_path, monkeypatch, release):
    downloads = release()
    existing = tmp_path / "bin" / "stockfish"
    existing.parent.mkdir()
    existing.write_bytes(b"engine")
    monkeypatch.setattr(setup.shutil, "which", lambda name: str(existing))
    assert ensure(tmp_path / "tools") == existing
    assert not downloads


def test_a_record_cannot_point_outside_its_folder(tmp_path):
    folder = tmp_path / "stockfish-19"
    folder.mkdir()
    (tmp_path / "other").write_bytes(b"")
    (folder / "install.json").write_text(json.dumps({"executable": "../other"}))
    assert setup.managed_stockfish(tmp_path) is None


def test_command_reports_success_and_failure(monkeypatch, capsys):
    monkeypatch.setattr(cli, "ensure_stockfish", lambda: Path("engine"))
    assert cli.main(["--setup-stockfish"]) == 0
    assert "Stockfish ready: engine" in capsys.readouterr().out

    def fail():
        raise SetupError("offline")

    monkeypatch.setattr(cli, "ensure_stockfish", fail)
    assert cli.main(["--setup-stockfish"]) == 1
    assert "Stockfish setup failed: offline" in capsys.readouterr().err
