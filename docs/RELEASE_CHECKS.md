# Release checks

## 0.3.0

Checked on **Linux with Python 3.13**, 2026-12-28. The release workflow also runs
the full suite on Windows, macOS, and Linux before it publishes.

- **319 tests passed** with one skip, the Rust parity test. This includes full games
  against a real **Stockfish 16**, and a game in a real terminal that is killed
  partway and resumed.
- The built wheel was installed into its own environment. In a terminal session the
  installed `chess-line` command played `e4` and `e5`, was killed, offered to resume
  that game on the next launch, and then analyzed the position with Stockfish.
- `twine check --strict` passed. The README images and demo were rebuilt from 0.3.0.

Not checked for this release: PNG graphics in a desktop terminal.

## 0.2.1

Checked on **Linux with Python 3.13**, 2026-12-28. The release workflow also runs
the full suite on Windows, macOS, and Linux before it publishes.

- The built wheel was installed with **pipx** into its own environment. The
  installed `chess-line` command started a 3+2 game in a terminal session, accepted
  `e4`, saved on exit, and reopened the game with `--resume` from another folder.
- New tests cover the save and tools folders for installed and project copies, and
  stop a release whose version has no changelog notes.
- `twine check --strict` passed, and the PyPI description uses full addresses for
  every image and link.

Not checked for this release: the companion terminal opening from an installed copy
on a desktop.

## 0.2.0

Checked on **Linux with Python 3.11**, 2026-12-20, and in GitHub Actions.

- **255 tests passed** with one skip: the Rust parity test, which runs only
  when a built library is provided. With the library built by
  `scripts/build_native.py` and set in `CHESS_LINE_NATIVE_LIBRARY`, all
  **256 passed**, including a comparison of all 960 Chess960 starting
  positions with python-chess.
- New tests cover the Stockfish opponent through a scripted stand-in engine
  (move selection, engines without skill levels, and the app playing the
  engine's reply automatically), Chess960 setup, castling, saves and PGN,
  loading 0.1.0 saves, illegal-move explanations, draw claims, and dead
  positions.
- `cargo fmt --check`, `cargo clippy --all-targets -D warnings`, and
  `cargo test --locked` passed.
- Ruff lint and formatting checks passed. The source distribution and wheel
  built as version 0.2.0, and `--version` reports 0.2.0.
- CI runs the Python suite on Windows, macOS, and Linux with Python 3.11 and
  3.14, and a separate job builds the Rust library on each OS and runs the full
  suite against it.

- A real **Stockfish 16** binary returned legal opening moves at Easy, Normal,
  and Hard, and in a headless app session it answered 1. e4 automatically
  under a 3+2 clock.

Not checked for this release: a desktop terminal session. The README
screenshots were not regenerated and still show the 0.1.0 header.

## 0.1.0

Checked locally on **Windows with Python 3.14.6 and 3.11.15**, 2026-11-15.

- **165 tests passed on Python 3.14**, with one Unix symlink check skipped on
  Windows: time-control parsing, all clock modes, flag fall, clock
  persistence, chess rules, draw handling, variations, PGN, file saves, and
  keyboard/mouse interaction, plus PNG integrity, artwork sizing, native image
  updates, Sixel output, board flips, resizing, and ASCII fallback.
- **58 setup and PNG tests passed on Python 3.11**, with the same Unix-only skip.
- Setup tests cover verified downloads, rejection of truncated/oversized or
  altered archives, cleanup after cancellation, safe extraction, reuse without
  a network connection, argument-preserving handoffs, startup acknowledgements,
  failure/timeout handling, diagnostics, text opt-outs, and remote/headless use.
- Ruff lint and formatting checks passed.
- The `play.py` launcher upgrades the existing project environment with Pillow
  and textual-image and prints the correct release version. A requirements
  fingerprint triggers dependency updates when `pyproject.toml` changes.
- The actual `play.py --setup-terminal` command downloaded and verified the
  Windows portable WezTerm archive, then extracted it into `.cli-tools/`.
  Subsequent setup and version commands succeeded with HTTP/HTTPS proxies set
  to an unreachable local port, without reinstalling dependencies.
- All three pinned terminal SHA-256 values were independently compared with the
  official upstream release checksum files and matched.
- A real Windows terminal session launched the app, started a 3+2 game, accepted
  `e4` and `e5`, saved the game, and exited successfully.
- The full and compact text layouts and the PNG board preview were rendered and
  visually checked. Automated
  layout checks cover 80×24, 80×30, 100×38, 120×44, and 160×50 terminals.
  In 80×24, compact controls leave two terminal rows per board square. Native
  image interaction checks also resize between 120×44, 160×50, and 80×24.
- The source distribution and Python wheel built successfully. The wheel includes
  the terminal stylesheet, all twelve PNG pieces, pinned source hashes, and
  artwork attribution, plus the terminal download manifest and game configuration.
  It is checked independently of the editable source. Downloaded terminals,
  virtual environments, and local games are excluded from release archives.
- The historical example PGN loads as a complete, 33-half-move game.

The GitHub Actions workflow is configured for Python 3.11 and 3.14 on Windows,
macOS, and Linux. Those hosted jobs run after the repository is pushed; the local
checks above were performed on Windows.

The test run includes one upstream `python-chess` deprecation warning about an
asyncio API scheduled for removal in Python 3.16. It does not affect this release
on the tested Python version.

Native image rendering was exercised through the actual Sixel and Kitty Textual
widgets in headless tests. The real Windows PTY smoke test uses its text fallback.
`docs/png-board.svg` and `.png` are explicitly labeled app-generated previews:
the export includes the exact PNG image from the mounted board widget because
Textual's normal SVG screenshot exporter cannot record native image protocols.
They are not screenshots from Windows Terminal. Full-resolution PNG display
requires a compatible terminal, which the new launcher detects or prepares.

The portable terminal's live desktop display could not be verified in the
restricted local test environment: its GUI exited before starting Python
(Windows status `0xC0000409`). This desktop integration check remains unverified;
the download, setup, protocol selection, image rendering, and handoff tests above
did run. macOS and Linux downloads are pinned and their selection/extraction
paths are tested, but those desktop platforms were not run locally.

The README media uses the same app widgets and bundled piece PNGs. Its animation
is a deterministic walkthrough, with checks for the played move sequence and
the final replay position. It is labeled as an app-rendered preview, and a
static alternative is provided. The cover and documentation images are stored
in the repository so they do not depend on external image hosting.

## Theme mini-update — unreleased

Checked locally on **Windows with Python 3.14.6**, 2026-11-16.

- **177 tests passed**, with the same Unix-only symlink check skipped on Windows.
  The added checks cover all six themes in text, Sixel, and Kitty boards,
  preservation of live game state and piece selection, keyboard and mouse
  confirmation, preview cancellation, saved preferences, unreadable preferences,
  write failures, and command-line theme options.
- The picker was exercised at **80×24** and **120×44**, including live clock
  updates while the dialog is open.
- Ruff lint and formatting checks passed, and both the source distribution and
  wheel built successfully.
- App-rendered PNG previews of all six color schemes and the light-theme picker
  were generated and visually checked. These are application previews using the
  mounted board image, rather than captures of a desktop terminal.
- The committed showcase includes six captioned board previews, a text-board
  picker preview, and SVG/PNG charts showing all **120 palette swatches** with
  their exact hex values. `scripts/build_theme_media.py` regenerates these assets
  and checks that the demonstration's moves, position, and clocks remain intact.
