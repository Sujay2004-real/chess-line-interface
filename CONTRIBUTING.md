# Contributing

Bug reports, ideas, documentation fixes, and code are all welcome. This page takes
you from a fresh clone to a pull request.

- [Report a bug or suggest an idea](#report-a-bug-or-suggest-an-idea)
- [Set up the project](#set-up-the-project)
- [Make a change](#make-a-change)
- [Write tests](#write-tests)
- [Project structure](#project-structure)
- [Update the visual documentation](#update-the-visual-documentation)
- [Build the optional Rust core](#build-the-optional-rust-core)
- [Release a new version](#release-a-new-version)
- [Propose a change](#propose-a-change)

## Report a bug or suggest an idea

Open an [issue](https://github.com/Sujay2004-real/chess-line-interface/issues/new/choose)
and choose a form. For a bug, include the launch command, your operating system and
terminal, and the moves that led to it. For a graphics or setup problem, also paste
the output of `chess-line --doctor`.

For a large change, open an issue before you write the code, so we can agree on the
approach first. Small fixes can go straight to a pull request.

## Set up the project

You need Git and Python 3.11 or newer. Fork the repository on GitHub, then:

```sh
git clone https://github.com/YOUR-USERNAME/chess-line-interface.git
cd chess-line-interface
python -m venv .venv
```

Activate the environment:

| Shell | Command |
| --- | --- |
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |
| Windows Command Prompt | `.venv\Scripts\activate.bat` |
| macOS / Linux | `source .venv/bin/activate` |

Install the project with its development tools, and start the game from your copy:

```sh
python -m pip install -e ".[dev]"
chess-line
```

Stockfish and Rust are both optional. The tests use a scripted stand-in engine, and
the game falls back to python-chess without the Rust library.

## Make a change

1. Create a branch: `git switch -c fix-clock-display`.
2. Make one focused change. Unrelated fixes are easier to review separately.
3. Add a test when the change affects chess rules, clocks, saves, or input.
4. Update the guide in `docs/` if players will notice the change, and add a line under
   `## Unreleased` at the top of [CHANGELOG.md](CHANGELOG.md). Create that heading if
   it is missing.
5. Run the same checks as CI:

   ```sh
   ruff check .
   ruff format --check .
   pytest -q
   python -m build
   ```

   `ruff format .` and `ruff check --fix .` correct most style problems for you.
6. Push the branch to your fork and open a pull request against the default branch.
   Describe the problem a player would see and how you checked the fix. For a
   visible change, include a screenshot and the terminal size.

Leave `__version__` alone unless the pull request is a release. Merging a new version
publishes it to PyPI straight away; see [Release a new version](#release-a-new-version).

CI runs the tests on Windows, macOS, and Linux with Python 3.11 and 3.14, and tests
the Rust core on all three systems.

## Write tests

Run one file with `pytest tests/test_clocks.py`, or matching tests with
`pytest -k castling`.

- **Rules and clocks:** use the `time_source` fixture in `tests/conftest.py` and call
  `time_source.advance(seconds)`. Avoid real sleeps.
- **Interface:** use Textual's headless Pilot, as in `tests/test_app.py`. It runs the
  same event loop as the real application without needing a terminal.
- **Computer play:** use the scripted engine in `tests/fixtures/fake_uci.py`, so that
  tests do not depend on an installed Stockfish.
- **Saves:** write to `tmp_path`, never to your real saves folder.

## Project structure

| Path | Responsibility |
| --- | --- |
| `src/chess_line_interface/time_controls.py` | Presets and custom clock parser |
| `src/chess_line_interface/formats.py` | Standard, Chess960, and computer game options |
| `src/chess_line_interface/move_validation.py` | Move parsing and illegal-move explanations |
| `src/chess_line_interface/draw_rules.py` | Draw claims and dead positions |
| `src/chess_line_interface/native.py` | Loading the optional Rust library |
| `src/chess_line_interface/clock.py` | Monotonic clocks, stages, and clock persistence |
| `src/chess_line_interface/game.py` | Legal play, results, review, and variations |
| `src/chess_line_interface/engine.py` | Stockfish process and computer opponent |
| `src/chess_line_interface/analysis.py` | Position evaluation and move judgements |
| `src/chess_line_interface/analysis_mode.py` | Analysis, hint, and game review controls |
| `src/chess_line_interface/analysis_widgets.py` | Evaluation bar, engine lines, and review dialog |
| `src/chess_line_interface/storage.py` | Atomic JSON saves, theme preferences, and PGN import/export |
| `src/chess_line_interface/paths.py` | Save and tools folders for installed and project copies |
| `src/chess_line_interface/themes.py` | Shared interface and board color palettes |
| `src/chess_line_interface/artwork.py` | Drawing the board, clocks, and title, and choosing terminal graphics |
| `src/chess_line_interface/picture.py` | The widget that shows a picture and redraws parts of it |
| `src/chess_line_interface/sixel.py` | Sixel encoding |
| `src/chess_line_interface/blocks.py` | Pictures made of colored block characters |
| `src/chess_line_interface/terminal_setup.py` | Verified terminal setup and startup handoff |
| `src/chess_line_interface/widgets.py` | Board, clocks, and score sheet |
| `src/chess_line_interface/screens.py` | Menu, new game, help, load, and promotion dialogs |
| `src/chess_line_interface/app.py` | Keyboard and mouse interaction |
| `src/chess_line_interface/app.tcss` | Theme and responsive terminal layout |
| `scripts/` | Board artwork, documentation images, and the Rust build |
| `tests/` | Rules, clocks, saves, graphics, setup, and interaction checks |
| `docs/` | Player guides and release validation |

Color schemes are defined in `themes.py` and shared by Textual CSS and the board
renderers. Use the theme variables in `app.tcss` rather than hard-coded UI colors.
The theme picker previews colors without modifying game state; only a confirmed
choice is written to the preferences file.

## Update the visual documentation

Every image in the README and the guides, including the demo recording, is generated
from the real app and its bundled artwork. Install the documentation renderer and
build a copy to look at first:

```sh
python -m pip install -e ".[dev,docs]"
python scripts/build_media.py --output-dir build/media-preview
```

Open the images to check that they are legible, then run
`python scripts/build_media.py` to update `docs/`. It takes about three minutes. The analysis
scenes need [Stockfish](https://stockfishchess.org/download/) on your PATH, or pass
`--stockfish PATH`.

| Script | What it makes |
| --- | --- |
| `build_media.py` | The pictures below, plus the cover, the screenshots, and the demo GIF |
| `capture_demo.py` | Terminal layouts as SVG |
| `build_theme_media.py` | Board previews, theme picker, and palette charts |
| `build_board_art.py` | The app's own pieces and wood grain, only needed when changing them |
| `terminal_svg.py` | Not run directly; draws borders without gaps between rows |

To show a new feature in the demo, add a scene to `record_demo` in `build_media.py`:
set a `caption`, then drive the app with `press`, `enter_move`, `click_square`, and
`think`. Each call records what changed. Use `evaluated` to wait for Stockfish. Keep the recording under 30 seconds. The
clock is simulated, so the moves and clock readings are the same on every run;
Stockfish scores can vary slightly. Fonts
differ between systems, so build all the images on one computer.

`build_theme_media.py` reads colors directly from `themes.py` and checks that theme
changes preserve the moves, position, and clocks. Images always use an explicit
theme, so your own saved preference does not affect them.

These are app-rendered previews and should not be described as recordings of a
desktop terminal. Use the captions and attribution in
[docs/media/README.md](docs/media/README.md).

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

## Test full games

`tests/test_full_games.py` plays complete games, including one in a real terminal
that is killed partway and resumed. To also play full games against Stockfish, set
`CHESS_LINE_STOCKFISH` to its path before running `pytest`. CI does this on every OS.

## Release a new version

In one pull request:

1. Change `__version__` in `src/chess_line_interface/__init__.py`. Nothing else
   stores the version.
2. Rename `## Unreleased` in `CHANGELOG.md` to `## X.Y.Z — YYYY-MM-DD`, or add that
   section at the top. It becomes the release notes.

Merging it runs `.github/workflows/release.yml`, which tests on every OS, publishes
to [PyPI](https://pypi.org/project/chess-line-interface/), and then creates the tag
and GitHub release. Merges that keep the version release nothing. If a step fails,
fix the cause and use **Re-run failed jobs** on that run. PyPI never accepts the same
version twice, so a bad release needs a new number.

PyPI trusts the workflow through a
[trusted publisher](https://docs.pypi.org/trusted-publishers/): owner `Sujay2004-real`,
repository `chess-line-interface`, workflow `release.yml`, environment `pypi`. No
token is stored. Renaming any of these means updating the publisher on PyPI. If the
default branch is renamed, update the branch in `release.yml`.

To build locally, run `python -m build`. Build artifacts go into `dist/`. Keep `.venv/`, `.cli-tools/`, `.cli-games/`, and
local caches out of commits and source archives. When changing the portable
terminal version, update its URLs, byte lengths, and SHA-256 hashes from the
official release, exercise setup again, and update the validation record.

## Propose a change

For a behavior change, explain the player-visible problem and add a focused
test when it protects clock correctness, chess rules, persistence, or input.
Keep changes focused on local play in the terminal.

Changes are contributed under GPL-3.0-or-later.
