"""Versioned C-ABI bridge to optional Rust components."""

from __future__ import annotations

import ctypes
import os
import sys
from functools import lru_cache
from pathlib import Path

from .terminal_setup import tools_directory

ABI_VERSION = 1


def library_filename() -> str:
    if sys.platform == "win32":
        return "chess_line_core.dll"
    return "libchess_line_core.dylib" if sys.platform == "darwin" else "libchess_line_core.so"


def library_path() -> Path:
    override = os.environ.get("CHESS_LINE_NATIVE_LIBRARY")
    return (
        Path(override).expanduser().absolute()
        if override
        else (tools_directory() / "native" / library_filename())
    )


@lru_cache(maxsize=8)
def _load_library(path: str) -> ctypes.CDLL:
    try:
        library = ctypes.CDLL(path)
        library.chess_line_native_abi.argtypes = []
        library.chess_line_native_abi.restype = ctypes.c_uint32
        if library.chess_line_native_abi() != ABI_VERSION:
            raise ValueError("The native core uses an unsupported ABI version.")
        library.chess_line_chess960_rank.argtypes = [
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
        ]
        library.chess_line_chess960_rank.restype = ctypes.c_int32
        return library
    except (OSError, AttributeError) as exc:
        raise ValueError(f"Could not load the Rust native core: {exc}") from exc


def chess960_rank(position: int) -> str | None:
    if isinstance(position, bool) or not isinstance(position, int) or not 0 <= position < 960:
        raise ValueError("A Chess960 position must be an integer from 0 to 959.")
    path = library_path()
    if not path.is_file():
        if os.environ.get("CHESS_LINE_NATIVE_LIBRARY"):
            raise ValueError(f"The selected native library does not exist: {path}")
        return None
    library = _load_library(str(path))
    output = (ctypes.c_uint8 * 8)()
    if library.chess_line_chess960_rank(position, output, len(output)) != 0:
        raise ValueError("The Rust core rejected the Chess960 starting position.")
    try:
        return bytes(output).decode("ascii")
    except UnicodeDecodeError as exc:
        raise ValueError("The Rust core returned an invalid Chess960 rank.") from exc


def backend_name() -> str:
    path = library_path()
    if path.is_file():
        _load_library(str(path))
        return "Rust"
    if os.environ.get("CHESS_LINE_NATIVE_LIBRARY"):
        raise ValueError(f"The selected native library does not exist: {path}")
    return "Python"
