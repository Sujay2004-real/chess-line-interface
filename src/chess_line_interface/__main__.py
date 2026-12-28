"""Installed command: chess-line. Also supports python -m chess_line_interface."""

from __future__ import annotations

import argparse
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

from . import __version__
from .engine import DIFFICULTIES, MISSING_ENGINE, ComputerOpponent, find_stockfish
from .formats import FORMATS
from .game import GameSession
from .native import backend_name
from .paths import games_directory
from .stockfish_setup import ensure_stockfish
from .storage import GameStore, load_game
from .terminal_setup import (
    SetupError,
    desktop_blocker,
    doctor,
    ensure_terminal,
    relaunch_with_graphics,
    report_terminal_start,
    terminal_name,
    valid_terminal_request,
)
from .themes import THEMES
from .time_controls import PRESETS, parse_control


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="chess-line",
        description="Chess Line Interface — local chess, real clocks, and replay in your terminal.",
        epilog='Examples: chess-line --time "3+2" | chess-line --time "40/90+30;30+30"',
    )
    parser.add_argument(
        "--version", action="version", version=f"Chess Line Interface {__version__}"
    )
    parser.add_argument(
        "--time",
        metavar="CONTROL",
        help="Untimed, a preset ID, or a custom time control (e.g. 3+2).",
    )
    parser.add_argument(
        "--list-controls", action="store_true", help="List all time presets and custom clock rules."
    )
    parser.add_argument("--white", default="White", help="White player's name.")
    parser.add_argument("--black", default="Black", help="Black player's name.")
    parser.add_argument(
        "--variant",
        choices=tuple(format.id for format in FORMATS),
        help="Game format (default: standard).",
    )
    parser.add_argument(
        "--chess960-position",
        type=int,
        metavar="0-959",
        help="Scharnagl starting index; otherwise Chess960 chooses a random start.",
    )
    parser.add_argument(
        "--stockfish", type=Path, metavar="PATH", help="Stockfish executable to use."
    )
    parser.add_argument(
        "--computer", choices=("white", "black"), help="Which color Stockfish plays in a new game."
    )
    parser.add_argument(
        "--difficulty", choices=tuple(DIFFICULTIES), help="Stockfish difficulty (default: normal)."
    )
    parser.add_argument("--list-variants", action="store_true", help="List supported game formats.")
    parser.add_argument(
        "--ascii", action="store_true", help="Use uppercase/lowercase letters for pieces."
    )
    parser.add_argument(
        "--theme",
        choices=tuple(theme.id for theme in THEMES),
        help="Color theme for this launch (default: your remembered choice). F7 opens the picker.",
    )
    parser.add_argument(
        "--list-themes", action="store_true", help="List the available interface and board themes."
    )
    parser.add_argument(
        "--renderer",
        choices=("auto", "sixel", "kitty", "blocks"),
        default="auto",
        help="PNG renderer (default: detect terminal graphics support automatically).",
    )
    parser.add_argument(
        "--no-terminal-setup",
        action="store_true",
        help="Stay in this terminal; use a text board if PNG graphics are unavailable.",
    )
    setup = parser.add_mutually_exclusive_group()
    setup.add_argument(
        "--setup-terminal",
        action="store_true",
        help="Prepare a compatible terminal for later offline play, then exit.",
    )
    setup.add_argument(
        "--setup-stockfish",
        action="store_true",
        help="Download the official Stockfish for computer play and analysis, then exit.",
    )
    setup.add_argument(
        "--doctor",
        action="store_true",
        help="Check terminal graphics and setup without downloading.",
    )
    parser.add_argument("--_terminal-child", type=Path, help=argparse.SUPPRESS)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=games_directory(),
        help="Save directory (default: %(default)s).",
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--load", type=Path, metavar="FILE", help="Open a JSON save or PGN file.")
    source.add_argument("--resume", action="store_true", help="Open the last game you played.")
    source.add_argument(
        "--fen", metavar="FEN", help="Begin from a valid position in the chosen format."
    )
    args = parser.parse_args(arguments)
    if args.list_variants:
        print("CHESS LINE INTERFACE / GAME FORMATS\n")
        for format in FORMATS:
            print(f"{format.id:<12} {format.label:<12} {format.description}")
        return 0
    if args.list_themes:
        print("CHESS LINE INTERFACE / COLOR THEMES\n")
        for theme in THEMES:
            print(f"{theme.id:<16} {theme.label:<15} {theme.description}")
        print("\nUse --theme NAME at launch, or F7 / /theme while playing.")
        return 0
    if args.list_controls:
        print("CHESS LINE INTERFACE / TIME CONTROLS\n")
        print(f"{'ID':<18} {'CATEGORY':<16} CONTROL")
        for preset in PRESETS:
            print(f"{preset.id:<18} {preset.category:<16} {preset.spec}")
        print("\nCustom: 3+2, 30s, delay:5+5, bronstein:5+5, hourglass:3,")
        print("        permove:30s, correspondence:1d, 40/90+30;30+30")
        print("Base time is minutes; bonus/delay is seconds. Units: s, m, h, d.")
        return 0
    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    if args.doctor:
        from .artwork import resolve_renderer

        doctor(resolve_renderer() if interactive else None)
        print(f"Stockfish: {find_stockfish() or 'not installed (run --setup-stockfish)'}")
        print(f"Saved games: {args.data_dir.absolute()}")
        try:
            print(f"Chess960 starting positions: {backend_name()} backend")
        except ValueError as exc:
            print(f"Native core unavailable: {exc}")
        return 0
    if args.setup_terminal:
        try:
            terminal = ensure_terminal()
        except (
            SetupError,
            OSError,
            ValueError,
            subprocess.SubprocessError,
            zipfile.BadZipFile,
        ) as exc:
            print(f"PNG terminal setup failed: {exc}", file=sys.stderr)
            return 1
        print(f"PNG terminal ready: {terminal.executable}")
        return 0
    if args.setup_stockfish:
        try:
            engine = ensure_stockfish()
        except (SetupError, OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as exc:
            print(f"Stockfish setup failed: {exc}", file=sys.stderr)
            return 1
        except KeyboardInterrupt:
            print("\nSetup cancelled. Run it again to retry.")
            return 130
        print(f"Stockfish ready: {engine}")
        return 0
    try:
        stockfish = find_stockfish(args.stockfish)
        if args.difficulty and not args.computer:
            parser.error("--difficulty requires --computer when launching a new game.")
        if args.load or args.resume:
            if args.computer:
                parser.error("A saved game keeps its opponent; omit --computer.")
            if args.time:
                parser.error("A saved game keeps its original time control; omit --time.")
            if args.variant or args.chess960_position is not None:
                parser.error(
                    "A saved game keeps its original format; omit the variant/index options."
                )
            if args.load:
                game = load_game(args.load)
            else:
                latest = GameStore(args.data_dir).latest()
                if latest is None:
                    parser.error(f"No saved game to resume in {args.data_dir}.")
                game = latest[1]
        else:
            if args.fen is not None and args.chess960_position is not None:
                parser.error("Choose a FEN or a Chess960 starting index, not both.")
            game = GameSession(
                parse_control(args.time or "untimed"),
                args.white,
                args.black,
                fen=args.fen,
                variant=args.variant
                or ("chess960" if args.chess960_position is not None else "standard"),
                chess960_position=args.chess960_position,
                computer=(
                    ComputerOpponent(args.computer == "white", args.difficulty or "normal")
                    if args.computer
                    else None
                ),
            )
            if game.computer is not None and stockfish is None:
                parser.error(MISSING_ENGINE)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if not interactive:
        print(
            "Open an interactive terminal to play Chess Line Interface. Use --help for options.",
            file=sys.stderr,
        )
        return 2
    from .artwork import resolve_renderer

    renderer = resolve_renderer("blocks" if args.ascii else args.renderer)
    if args._terminal_child:
        if not valid_terminal_request(args._terminal_child):
            print("This terminal launch has expired. Start the game again.", file=sys.stderr)
            return 1
        # A child must prove support itself and can never open another terminal.
        renderer = resolve_renderer()
        if renderer == "blocks":
            report_terminal_start(args._terminal_child, renderer)
            print("The companion terminal could not enable PNG graphics.", file=sys.stderr)
            return 1
    elif (
        renderer == "blocks"
        and args.renderer == "auto"
        and not (args.ascii or args.no_terminal_setup)
    ):
        blocker = desktop_blocker()
        if blocker:
            print(f"{blocker} Using the text board.", flush=True)
        else:
            print(f"{terminal_name()} has no detected PNG graphics support.", flush=True)
            try:
                relaunch_with_graphics(arguments)
            except (
                SetupError,
                OSError,
                ValueError,
                subprocess.SubprocessError,
                zipfile.BadZipFile,
            ) as exc:
                print(f"PNG terminal setup failed: {exc}", file=sys.stderr)
                print(
                    "Retry with internet access, or use --no-terminal-setup to play here. "
                    "Use --doctor for setup details.",
                    file=sys.stderr,
                )
                return 1
            except KeyboardInterrupt:
                print("\nSetup cancelled. Run again to retry, or use --no-terminal-setup.")
                return 130
            return 0
    from .app import ChessApp

    app = ChessApp(
        game,
        data_dir=args.data_dir,
        ascii_pieces=args.ascii,
        color_theme=args.theme,
        renderer=renderer,
        stockfish=stockfish,
        show_setup=not (
            args.time
            or args.load
            or args.resume
            or args.fen
            or args.variant
            or args.computer
            or args.chess960_position is not None
        ),
        on_ready=(
            (lambda: report_terminal_start(args._terminal_child, renderer))
            if args._terminal_child
            else None
        ),
    )
    try:
        app.run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
