"""Download the official Stockfish engine into the game's tools folder."""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Callable
from importlib.resources import files
from pathlib import Path

from .paths import tools_directory
from .terminal_setup import SetupError, background_flags, download_verified, extract_zip


def engine_platform(system: str | None = None, machine: str | None = None) -> str:
    system, machine = system or sys.platform, (machine or platform.machine()).lower()
    if system == "darwin":
        return "macos-universal"
    architecture = {
        "amd64": "x86_64",
        "x86_64": "x86_64",
        "arm64": "arm64",
        "aarch64": "arm64",
    }.get(machine)
    if architecture and system in {"win32", "linux"}:
        return f"{'windows' if system == 'win32' else 'linux'}-{architecture}"
    raise SetupError(
        f"There is no automatic Stockfish download for {system}/{machine}. "
        "Install Stockfish yourself, then launch with --stockfish PATH."
    )


def engine_manifest() -> dict:
    resource = files("chess_line_interface").joinpath("assets", "stockfish-downloads.json")
    return json.loads(resource.read_text(encoding="utf-8"))


def _installed(folder: Path) -> Path | None:
    try:
        record = json.loads((folder / "install.json").read_text(encoding="utf-8"))
        executable = folder / record["executable"]
        if executable.resolve().is_relative_to(folder.resolve()) and executable.is_file():
            return executable.absolute()
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def managed_stockfish(root: Path | None = None) -> Path | None:
    """The engine this game downloaded, including one from an earlier app version."""
    root = root or tools_directory()
    current = _installed(root / f"stockfish-{engine_manifest()['version']}")
    if current:
        return current
    found = (_installed(folder) for folder in sorted(root.glob("stockfish-*"), reverse=True))
    return next((engine for engine in found if engine), None)


def engine_works(executable: Path) -> bool:
    try:
        result = subprocess.run(
            [str(executable)],
            input="uci\nquit\n",
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,  # Virus scanners can hold up the first start of a new program.
            **background_flags(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "uciok" in result.stdout and "Skill Level" in result.stdout


def ensure_stockfish(
    root: Path | None = None, *, progress: Callable[[str], None] | None = None
) -> Path:
    """Reuse a working engine, or install the pinned official release after verifying it."""
    root = (root or tools_directory()).absolute()
    progress = progress or (lambda message: print(message, flush=True))
    manifest = engine_manifest()
    destination = root / f"stockfish-{manifest['version']}"
    existing = _installed(destination)
    if existing and engine_works(existing):
        return existing
    located = shutil.which("stockfish")
    if located and engine_works(Path(located)) and managed_stockfish(root) is None:
        return Path(located).absolute()
    artifact = manifest["platforms"][engine_platform()]
    root.mkdir(parents=True, exist_ok=True)
    progress(
        f"Downloading Stockfish {manifest['version']} from its official release "
        f"({artifact['bytes'] / 1024**2:.0f} MB)."
    )
    with tempfile.TemporaryDirectory(prefix="engine-setup-", dir=root) as temporary:
        archive = Path(temporary) / artifact["filename"]
        payload = Path(temporary) / "bundle"
        payload.mkdir()
        download_verified(
            manifest["base_url"] + artifact["filename"],
            archive,
            artifact["bytes"],
            artifact["sha256"],
            progress,
            name="Stockfish",
        )
        if archive.suffix == ".zip":
            extract_zip(archive, payload)
        else:
            with tarfile.open(archive) as bundle:
                # Early Python 3.11 has no filters; the archive's pinned hash is already checked.
                safe = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
                bundle.extractall(payload, **safe)
        executable = payload / artifact["executable"]
        if not executable.is_file():
            raise SetupError("The Stockfish archive did not contain its expected program.")
        if not engine_works(executable):
            raise SetupError("The downloaded Stockfish does not run on this computer.")
        (payload / "install.json").write_text(
            json.dumps({"executable": artifact["executable"], "sha256": artifact["sha256"]}),
            encoding="utf-8",
        )
        if destination.exists():
            # Damaged or incomplete: this folder only ever holds this downloaded release.
            shutil.rmtree(destination)
        payload.rename(destination)
    for old in root.glob("stockfish-*"):
        if old != destination and _installed(old):
            shutil.rmtree(old, ignore_errors=True)  # Windows keeps an engine that is in use.
    return destination / artifact["executable"]
