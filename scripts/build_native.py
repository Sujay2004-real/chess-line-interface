"""Build the optional Rust core into the local tools directory."""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from chess_line_interface.native import ABI_VERSION, library_filename
from chess_line_interface.terminal_setup import tools_directory

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cargo", type=Path, help="Path to Cargo (default: find it on PATH).")
    parser.add_argument("--output-dir", type=Path, default=tools_directory() / "native")
    args = parser.parse_args()
    cargo = str(args.cargo) if args.cargo else shutil.which("cargo")
    if not cargo:
        parser.error("Install a Rust toolchain, or provide its Cargo path with --cargo.")
    environment = os.environ.copy()
    environment["PATH"] = (
        str(Path(cargo).absolute().parent) + os.pathsep + environment.get("PATH", "")
    )
    result = subprocess.run(
        [
            cargo,
            "build",
            "--release",
            "--locked",
            "--message-format=json-render-diagnostics",
            "--manifest-path",
            str(ROOT / "Cargo.toml"),
            "--package",
            "chess-line-core",
        ],
        cwd=ROOT,
        env=environment,
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    artifacts = []
    for line in result.stdout.splitlines():
        message = json.loads(line)
        if message.get("reason") == "compiler-artifact":
            artifacts.extend(
                Path(filename)
                for filename in message.get("filenames", [])
                if Path(filename).name == library_filename()
            )
    if len(artifacts) != 1:
        raise ValueError("Cargo did not report the expected native library artifact.")
    source = artifacts[0]
    destination = args.output_dir.absolute()
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="native-build-", dir=destination) as temporary:
        staged = Path(temporary) / library_filename()
        shutil.copy2(source, staged)
        os.replace(staged, destination / library_filename())
    library = ctypes.CDLL(str(destination / library_filename()))
    library.chess_line_native_abi.argtypes = []
    library.chess_line_native_abi.restype = ctypes.c_uint32
    if library.chess_line_native_abi() != ABI_VERSION:
        raise ValueError("The built library has an unexpected ABI version.")
    print(f"Rust native core ready: {destination / library_filename()} (ABI {ABI_VERSION})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
