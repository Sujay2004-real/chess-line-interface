# Contributing

Use Python 3.11 or newer. From this folder:

```sh
python -m venv .venv
```

Activate `.venv` with the usual command for your shell, then:

```sh
python -m pip install -e ".[dev]"
ruff check .
ruff format --check .
pytest -q
python -m build
```

The rules, clock, and UI are separate modules. Clock tests inject a fake monotonic
and wall clock; avoid real sleeps in rule tests. UI tests use Textual's headless
Pilot to exercise the same event loop as the interactive application.

## Project structure

| Path | Responsibility |
| --- | --- |
| `src/chess_line_interface/time_controls.py` | Presets and custom clock parser |
| `src/chess_line_interface/clock.py` | Monotonic clocks, stages, and clock persistence |
| `src/chess_line_interface/game.py` | Legal play, results, review, and variations |
| `src/chess_line_interface/engine.py` | Stockfish process and computer opponent |
| `src/chess_line_interface/analysis.py` | Position evaluation and move judgements |
| `src/chess_line_interface/analysis_mode.py` | Analysis, hint, and game review controls |
| `src/chess_line_interface/analysis_widgets.py` | Evaluation bar, engine lines, and review dialog |
| `src/chess_line_interface/storage.py` | Atomic JSON saves, theme preferences, and PGN import/export |
| `src/chess_line_interface/themes.py` | Shared interface and board color palettes |
| `src/chess_line_interface/artwork.py` | PNG composition and terminal graphics selection |
| `src/chess_line_interface/terminal_setup.py` | Verified terminal setup and startup handoff |
| `src/chess_line_interface/widgets.py` | Board, clocks, and score sheet |
| `src/chess_line_interface/screens.py` | New game, help, load, and promotion dialogs |
| `src/chess_line_interface/app.py` | Keyboard and mouse interaction |
| `src/chess_line_interface/app.tcss` | Theme and responsive terminal layout |
| `tests/` | Rules, clocks, saves, graphics, setup, and interaction checks |
| `docs/` | Player guides and release validation |

Color schemes are defined in `themes.py` and shared by Textual CSS and the board
renderers. Use the theme variables in `app.tcss` rather than hard-coded UI colors.
The theme picker previews colors without modifying game state; only a confirmed
choice is written to the preferences file. The cover and walkthrough explicitly
use Forest, and the theme gallery explicitly applies each palette. Locally
remembered preferences do not affect the generated media.

## Update the visual documentation

The cover and animated walkthrough come from the actual app and its bundled PNG
pieces. Install the optional documentation renderer and run:

```sh
python -m pip install -e ".[dev,docs]"
python scripts/capture_demo.py
python scripts/build_media.py
python scripts/build_theme_media.py
```

`capture_demo.py` exports the terminal layouts as SVG. `build_media.py` renders
the README cover, captures eight scripted interaction states, and creates the
GIF plus a static alternative. It asserts the played moves and review position.
The GIF uses one palette to keep colors stable between frames.

`build_theme_media.py` creates six captioned board previews, the theme picker,
and SVG/PNG charts of every defined palette color in `docs/media/themes/`.
It reads the swatches directly from `themes.py` and asserts that theme changes
preserve the demonstration's moves, position, and clock readings. To render a
gallery elsewhere, pass `--output-dir PATH`. The player-facing showcase lives in
[Color themes](docs/THEMES.md) and the README's dedicated theme gallery section.

Use the captions and attribution in [docs/media/README.md](docs/media/README.md).
These app-generated previews include the native image layer that Textual's SVG
export cannot capture by itself. They should not be described as recordings of
a desktop terminal. Open the generated PNGs and GIF to check legibility before
committing them.

## Build the optional Rust core

Chess960 starting positions can come from a small Rust library in
`native/chess_line_core`. It is optional: without it, the game uses python-chess.
With a Rust toolchain installed:

```sh
cargo test --locked
python scripts/build_native.py
```

The script builds the library and copies it into `.cli-tools/native/`, where the
game finds it. To test the Python suite against a specific build, set
`CHESS_LINE_NATIVE_LIBRARY` to its path before running `pytest`; the Chess960
tests then compare all 960 positions with python-chess. CI does this on every OS.

## Build a release

```sh
python -m build
```

Build artifacts go into `dist/`. Keep `.venv/`, `.cli-tools/`, `.cli-games/`, and
local caches out of commits and source archives. When changing the portable
terminal version, update its URLs, byte lengths, and SHA-256 hashes from the
official release, exercise setup again, and update the validation record.

## Propose a change

For a behavior change, explain the player-visible problem and add a focused
test when it protects clock correctness, chess rules, persistence, or input.
Keep changes focused on local play in the terminal.

Changes are contributed under GPL-3.0-or-later.
