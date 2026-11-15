"""Detect terminal support and provision a project-local graphics terminal."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path, PurePosixPath

from . import __version__


class SetupError(RuntimeError):
    """Setup failed without starting another game or changing system configuration."""


@dataclass(frozen=True)
class Terminal:
    kind: str
    executable: Path


def tools_directory() -> Path:
    return Path(os.environ.get("CHESS_LINE_TOOLS_DIR", Path.cwd() / ".cli-tools")).absolute()


def terminal_name(environ: dict[str, str] | None = None, system: str | None = None) -> str:
    env = os.environ if environ is None else environ
    program = env.get("TERM_PROGRAM", "")
    names = {
        "vscode": "VS Code terminal",
        "Apple_Terminal": "macOS Terminal",
        "iTerm.app": "iTerm2",
    }
    if program in names:
        return names[program]
    if env.get("WEZTERM_PANE"):
        return "WezTerm"
    if env.get("KITTY_WINDOW_ID"):
        return "Kitty"
    if env.get("WT_SESSION"):
        return "Windows Terminal"
    return program or ("Windows console" if (system or sys.platform) == "win32" else "terminal")


def desktop_blocker(environ: dict[str, str] | None = None, system: str | None = None) -> str:
    env = os.environ if environ is None else environ
    if any(env.get(key) for key in ("SSH_CONNECTION", "SSH_TTY", "SSH_CLIENT")):
        return "This is an SSH session. PNG support must be available in your client terminal."
    if (system or sys.platform) == "linux" and not (
        env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")
    ):
        return "This session has no desktop display for a graphics terminal."
    return ""


def platform_key(system: str | None = None, machine: str | None = None) -> str:
    system, machine = system or sys.platform, (machine or platform.machine()).lower()
    if system == "darwin" and machine in {"x86_64", "amd64", "arm64", "aarch64"}:
        return "macos-universal"
    if machine in {"amd64", "x86_64"} and system in {"win32", "linux"}:
        return ("windows" if system == "win32" else "linux") + "-x86_64"
    raise SetupError(
        f"Automatic terminal downloads are not available for {system}/{machine}. "
        "Use a graphics-capable terminal such as Kitty, or launch with --no-terminal-setup."
    )


def download_manifest() -> dict:
    resource = files("chess_line_interface").joinpath("assets", "terminal-downloads.json")
    return json.loads(resource.read_text(encoding="utf-8"))


def _managed_terminal(root: Path) -> Terminal | None:
    try:
        manifest = download_manifest()
        key = platform_key()
        folder = root / f"wezterm-{manifest['version']}-{key}"
        record = json.loads((folder / "install.json").read_text(encoding="utf-8"))
        executable = folder / record["executable"]
        if (
            record["sha256"] == manifest["platforms"][key]["sha256"]
            and executable.resolve().is_relative_to(folder.resolve())
            and executable.is_file()
        ):
            return Terminal("wezterm", executable)
    except (OSError, ValueError, KeyError, TypeError, SetupError):
        pass
    return None


def find_terminal(root: Path) -> Terminal | None:
    managed = _managed_terminal(root)
    if managed:
        return managed
    candidates: list[tuple[str, Path]] = []
    for command, kind in (("wezterm", "wezterm"), ("kitty", "kitty")):
        located = shutil.which(command)
        if located:
            candidates.append((kind, Path(located)))
    if sys.platform == "win32":
        for variable, suffix in (("ProgramFiles", "WezTerm"), ("LOCALAPPDATA", "Programs/WezTerm")):
            if os.environ.get(variable):
                candidates.append(("wezterm", Path(os.environ[variable]) / suffix / "wezterm.exe"))
    elif sys.platform == "darwin":
        for directory in (Path("/Applications"), Path.home() / "Applications"):
            candidates.extend(
                [
                    ("wezterm", directory / "WezTerm.app/Contents/MacOS/wezterm"),
                    ("kitty", directory / "kitty.app/Contents/MacOS/kitty"),
                ]
            )
    for kind, executable in candidates:
        if not executable.is_file():
            continue
        try:
            result = subprocess.run(
                [str(executable), "--version"],
                capture_output=True,
                text=True,
                errors="replace",
                timeout=5,
                **_background_flags(),
            )
            version = result.stdout + result.stderr
            match = (
                re.search(r"wezterm (\d{8})-", version)
                if kind == "wezterm"
                else re.search(r"kitty (\d+)\.(\d+)\.(\d+)", version)
            )
            supported = match is not None and (
                int(match[1]) >= 20240203
                if kind == "wezterm"
                else tuple(map(int, match.groups())) >= (0, 28, 0)
            )
            if result.returncode == 0 and supported:
                gui = executable.with_name("wezterm-gui.exe")
                if kind == "wezterm" and sys.platform == "win32" and gui.is_file():
                    executable = gui
                return Terminal(kind, executable.absolute())
        except (OSError, subprocess.TimeoutExpired):
            continue
    return None


def _background_flags() -> dict:
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}


def download_verified(
    url: str, target: Path, size: int, digest: str, progress: Callable[[str], None]
) -> None:
    """Verify the bytes against the SHA-256 pinned in the application, before extraction."""
    request = urllib.request.Request(
        url, headers={"User-Agent": f"Chess-Line-Interface/{__version__}"}
    )
    hasher, received, last_percent = hashlib.sha256(), 0, -10
    created = False
    try:
        with target.open("xb") as output:
            created = True
            with urllib.request.urlopen(request, timeout=30) as response:
                while chunk := response.read(1024 * 1024):
                    received += len(chunk)
                    if received > size:
                        raise SetupError("Terminal download exceeded its expected size.")
                    output.write(chunk)
                    hasher.update(chunk)
                    percent = received * 100 // size
                    if percent >= last_percent + 10:
                        progress(f"Downloading PNG terminal: {percent}%")
                        last_percent = percent
        if received != size or hasher.hexdigest() != digest:
            raise SetupError("Terminal download failed its integrity check. Please retry setup.")
    except BaseException:
        if created:
            target.unlink(missing_ok=True)
        raise


def extract_zip(archive: Path, destination: Path) -> None:
    """Extract files and internal macOS symlinks, rejecting paths outside the bundle."""
    root = destination.resolve()
    links: list[tuple[Path, str]] = []
    with zipfile.ZipFile(archive) as bundle:
        entries = bundle.infolist()
        if len(entries) > 20_000 or sum(item.file_size for item in entries) > 1024**3:
            raise SetupError("Terminal archive is unexpectedly large.")
        for entry in entries:
            path = PurePosixPath(entry.filename)
            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in entry.filename
                or ":" in entry.filename
            ):
                raise SetupError("Terminal archive contains an unsafe path.")
            target = destination.joinpath(*path.parts)
            if not target.resolve().is_relative_to(root):
                raise SetupError("Terminal archive path leaves the install directory.")
            mode = entry.external_attr >> 16
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            elif stat.S_ISLNK(mode):
                if entry.file_size > 4096:
                    raise SetupError("Invalid link in terminal archive.")
                link = bundle.read(entry).decode("utf-8")
                if Path(link).is_absolute() or "\\" in link or ":" in link:
                    raise SetupError("Terminal archive contains an unsafe link.")
                if not (target.parent / link).resolve().is_relative_to(root):
                    raise SetupError("Terminal archive link leaves the install directory.")
                links.append((target, link))
            elif stat.S_IFMT(mode) not in {0, stat.S_IFREG}:
                raise SetupError("Terminal archive contains an unsupported file type.")
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(entry) as source, target.open("xb") as output:
                    shutil.copyfileobj(source, output)
                if os.name != "nt" and mode & 0o777:
                    target.chmod(mode & 0o777)
        for target, link in links:
            target.parent.mkdir(parents=True, exist_ok=True)
            if not (target.parent / link).resolve().is_relative_to(root):
                raise SetupError("Terminal archive contains an unsafe link chain.")
            target.symlink_to(link)


def ensure_terminal(
    root: Path | None = None, *, progress: Callable[[str], None] | None = None
) -> Terminal:
    root = (root or tools_directory()).absolute()
    progress = progress or (lambda message: print(message, flush=True))
    existing = find_terminal(root)
    if existing:
        return existing
    key = platform_key()
    manifest = download_manifest()
    artifact = manifest["platforms"][key]
    root.mkdir(parents=True, exist_ok=True)
    destination = root / f"wezterm-{manifest['version']}-{key}"
    if destination.exists():
        raise SetupError(
            f"Incomplete terminal setup at {destination}. Rename that folder and retry."
        )
    progress(f"Setting up portable WezTerm for PNG pieces ({artifact['bytes'] / 1024**2:.0f} MB).")
    with tempfile.TemporaryDirectory(prefix="terminal-setup-", dir=root) as temporary:
        staging = Path(temporary)
        archive = staging / artifact["filename"]
        payload = staging / "bundle"
        payload.mkdir()
        download_verified(
            manifest["base_url"] + artifact["filename"],
            archive,
            artifact["bytes"],
            artifact["sha256"],
            progress,
        )
        progress("Preparing PNG terminal...")
        if artifact["format"] == "zip":
            extract_zip(archive, payload)
        elif artifact["format"] == "appimage":
            # Extract the verified AppImage once, so normal launches don't require FUSE.
            archive.chmod(0o755)
            subprocess.run(
                [str(archive), "--appimage-extract"],
                cwd=payload,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=120,
            )
        else:
            raise SetupError("Unsupported terminal archive format.")
        matches = [path for path in payload.glob("**/" + artifact["executable"]) if path.is_file()]
        if len(matches) != 1 or not matches[0].resolve().is_relative_to(payload.resolve()):
            raise SetupError("The terminal archive did not contain its expected executable.")
        relative = matches[0].relative_to(payload)
        (payload / "install.json").write_text(
            json.dumps({"executable": relative.as_posix(), "sha256": artifact["sha256"]}),
            encoding="utf-8",
        )
        try:
            payload.rename(destination)
        except OSError:
            # A simultaneous first launch may have completed the same verified install.
            completed = _managed_terminal(root)
            if completed:
                return completed
            raise
    return Terminal("wezterm", destination / relative)


def terminal_command(terminal: Terminal, program: list[str], cwd: Path, root: Path) -> list[str]:
    if terminal.kind == "kitty":
        return [str(terminal.executable), "--directory", str(cwd), "--", *program]
    config = root / "chess-line.wezterm.lua"
    content = (
        files("chess_line_interface").joinpath("assets", "chess-line.wezterm.lua").read_bytes()
    )
    if not config.is_file() or config.read_bytes() != content:
        config.write_bytes(content)
    return [
        str(terminal.executable),
        "--config-file",
        str(config),
        "start",
        "--always-new-process",
        "--no-auto-connect",
        "--cwd",
        str(cwd),
        "--",
        *program,
    ]


def valid_terminal_request(request: Path) -> bool:
    """Only acknowledge a pending launch in this installation's private directory."""
    root = tools_directory().resolve() / "launches"
    request = request.absolute()
    return (
        request.parent.resolve() == root
        and re.fullmatch(r"[0-9a-f]{32}\.request", request.name) is not None
        and not request.is_symlink()
        and request.is_file()
    )


def report_terminal_start(request: Path, renderer: str) -> bool:
    """A child reports its renderer after mounting and painting the initial board."""
    if not valid_terminal_request(request):
        return False
    response = request.with_suffix(".ready")
    payload = {"renderer": renderer, "ok": renderer in {"sixel", "kitty"}}
    with response.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream)
    return payload["ok"]


def relaunch_with_graphics(
    arguments: list[str], *, root: Path | None = None, timeout: float = 25
) -> None:
    """Keep the Python environment, working directory, and arguments across the handoff."""
    root = (root or tools_directory()).absolute()
    terminal = ensure_terminal(root)
    launches = root / "launches"
    launches.mkdir(parents=True, exist_ok=True)
    request = launches / f"{uuid.uuid4().hex}.request"
    response = request.with_suffix(".ready")
    program = [
        sys.executable,
        "-m",
        "chess_line_interface",
        *arguments,
        "--_terminal-child",
        str(request),
    ]
    command = terminal_command(terminal, program, Path.cwd(), root)
    environment = os.environ.copy()
    # These describe the old terminal or multiplexer, not the fresh window.
    for key in (
        "TERM",
        "TERM_PROGRAM",
        "TERM_PROGRAM_VERSION",
        "WT_SESSION",
        "WEZTERM_PANE",
        "KITTY_WINDOW_ID",
        "TMUX",
        "TMUX_PANE",
        "STY",
        "VTE_VERSION",
        "TEXTUAL_CELL_WIDTH",
        "TEXTUAL_CELL_HEIGHT",
    ):
        environment.pop(key, None)
    environment["CHESS_LINE_TOOLS_DIR"] = str(root)
    log_path = root / "terminal-launch.log"
    print(
        f"Opening Chess Line Interface in {terminal.kind.title()} for full-resolution PNGs...",
        flush=True,
    )
    request.touch(mode=0o600, exist_ok=False)
    try:
        with log_path.open("ab") as log:
            process = subprocess.Popen(
                command,
                cwd=Path.cwd(),
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                start_new_session=os.name != "nt",
            )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if response.is_file():
                try:
                    status = json.loads(response.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    time.sleep(0.05)
                    continue
                if status.get("ok") is True and status.get("renderer") in {"sixel", "kitty"}:
                    return
                raise SetupError(
                    "The new terminal did not report PNG support. Use --doctor to inspect it."
                )
            returncode = process.poll()
            if returncode not in (None, 0):
                raise SetupError(
                    f"The graphics terminal exited with code {returncode}. Details: {log_path}"
                )
            time.sleep(0.1)
        raise SetupError(f"The graphics terminal did not finish starting. Details: {log_path}")
    finally:
        request.unlink(missing_ok=True)
        response.unlink(missing_ok=True)


def doctor(renderer: str | None) -> None:
    root = tools_directory()
    existing = find_terminal(root)
    print(
        f"Chess Line Interface / setup check\nPython: {platform.python_version()}\n"
        f"Terminal: {terminal_name()}"
    )
    print(
        "PNG support: "
        + (
            {"sixel": "Sixel", "kitty": "Kitty graphics", "blocks": "text fallback"}.get(renderer)
            if renderer
            else "not probed (run this in an interactive terminal)"
        )
    )
    print(f"Companion terminal: {existing.executable if existing else 'not installed'}")
    print(f"Managed downloads: {root}")
    print(desktop_blocker() or "Desktop terminal setup is available.")
