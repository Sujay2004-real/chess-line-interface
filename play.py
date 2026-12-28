#!/usr/bin/env python3
"""Create a local environment on first run, then launch Chess Line Interface."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    if sys.version_info < (3, 11):  # noqa: UP036 -- bootstrap runs before package requirements apply.
        print("Chess Line Interface needs Python 3.11 or newer.")
        return 1
    project = Path(__file__).resolve().parent
    environment = project / ".venv"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    try:
        fingerprint = hashlib.sha256((project / "pyproject.toml").read_bytes()).hexdigest()
        installed = environment / ".chess-line-dependencies"
        if not python.exists():
            print("Creating the local Chess Line Interface environment...", flush=True)
            subprocess.run([sys.executable, "-m", "venv", str(environment)], check=True)
        ready = (
            installed.is_file()
            and installed.read_text(encoding="ascii") == fingerprint
            and (
                subprocess.run(
                    [
                        str(python),
                        "-c",
                        "import chess, textual, PIL, textual_image, httpx, chess_line_interface",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                ).returncode
                == 0
            )
        )
        if not ready:
            print("Installing chess and PNG support (first setup needs internet)...", flush=True)
            subprocess.run(
                [
                    str(python),
                    "-m",
                    "pip",
                    "install",
                    "--disable-pip-version-check",
                    "--no-input",
                    "--cache-dir",
                    str(environment / "pip-cache"),
                    "-e",
                    str(project),
                ],
                check=True,
            )
            installed.write_text(fingerprint, encoding="ascii")
        return subprocess.call(
            [str(python), "-m", "chess_line_interface", *sys.argv[1:]], cwd=project
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Could not start Chess Line Interface: {exc}", file=sys.stderr)
        print("See README.md for the manual installation steps.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
