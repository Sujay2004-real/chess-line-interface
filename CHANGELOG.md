# Changelog

## Unreleased

### New

- **A wooden board.** Carved pieces on maple and walnut, in a frame with an inlaid line,
  drawn at your screen's full resolution and as large as the window allows.
- **Pieces move.** They slide to their squares in terminals with Sixel graphics, which
  include the companion terminal. You can also drag a piece to its square.
- **A home screen.** Resume, start, or load a game, choose a theme, or open the help.
  F12 or `/menu` opens it at any time.
- **Clocks and score sheet.** A twin chess clock with moving hands, large digits, the
  pieces each player has taken, and a paper score sheet where you can click any move.
- **Livelier analysis.** The evaluation bar glides to each new evaluation, an arrow shows
  the best move, and the game review draws White's chances over the whole game.

### Improved

- Every theme has the same wooden board and carved pieces. The colors around it change.
- Only the squares that change are redrawn, instead of the whole board. Moving the mouse,
  clicking, and dragging no longer make the board and the clocks flicker.
- The board for terminals without graphics shows more detail, and the clocks have
  large digits there too.

### Changed

- Walnut is the default theme. A theme you chose earlier is kept; press F7 to change it.
- The toolbar is gone. Its actions are in the menu, the function keys, and the buttons
  beside the board.

## 0.3.0 — 2026-12-28

### New

- **Analysis mode.** F10 shows an evaluation bar, the best move, and Stockfish's
  top three lines for any position. Play a move to explore it without changing
  the actual game.
- **Hints.** Ctrl+T points to a piece worth moving, then shows the move.
- **Game review.** Ctrl+R checks every move, marks best moves, inaccuracies,
  mistakes, and blunders in the move history, and shows each player's accuracy.
  PGN exports include the marks and evaluations.
- **Unfinished games come back.** If the game is closed or crashes before a
  result, the next launch offers to resume it, with its moves, clocks, and
  variations. Starting a new game instead keeps the old one under Load.

### Fixed

- Moves typed faster than the app responds are now played one by one. Before,
  the next move could run into the previous one and both were rejected.
- Opening the app and quitting without playing no longer replaces the last
  autosave with an empty board.
- `--resume` uses the newest saved copy of a game when the autosave is damaged.
- Saving retries when another Windows program briefly holds the file open.

## 0.2.1 — 2026-12-28

### New

- **Install with one command.** `pipx install chess-line-interface` adds the
  `chess-line` command, and `pipx upgrade chess-line-interface` updates it.

### Improved

- The installed `chess-line` command keeps games, preferences, and the companion
  terminal in one folder for your user account, so `--resume` works from any folder.
  An existing `.cli-games` folder where you launch is still used. Copies started
  with `play.py` keep everything in the project folder, as before.
- `--doctor` shows where your games are saved.

### Development

- Merging a new version publishes it to PyPI and creates its GitHub release.

## 0.2.0 — 2026-12-20

### New

- **Chess960.** Choose it in New Game or launch with `--variant chess960`. Pick
  a starting index from 0 to 959 with `--chess960-position`, or get a random one.
  Castling follows Chess960 rules, and saves and PGN exports keep the start.
- **Play against Stockfish.** An optional offline opponent at Easy, Normal, or
  Hard, chosen in New Game or with `--computer` and `--difficulty`. Stockfish is
  not bundled: install it on PATH or pass `--stockfish PATH`. The game pauses
  safely if the engine stops responding. Standard chess only.
- An optional Rust library that generates Chess960 starting positions, built
  with `scripts/build_native.py`. Without it, the game uses python-chess.
- Six coordinated color themes: Forest, Midnight, Walnut, Plum, Parchment, and High Contrast.
- A keyboard- and mouse-accessible theme picker with live previews, apply, and cancel.
  Open it with F7, the Theme toolbar button, or `/theme`.
- Remembered theme preferences, `/theme NAME`, and `--theme` / `--list-themes` startup options.
  Themes cover the interface, clocks, dialogs, board, and move highlights in every renderer.
- A dedicated visual theme gallery, complete labeled palette swatches with hex values,
  a picker preview, and a reproducible documentation media builder.

### Improved

- Illegal moves now explain why they were rejected, such as a blocked path, a
  pin, or a missing castling right.
- Draw claims list each eligible repetition or fifty-move claim, including a
  claim made with your next move, and locked positions that no one can win end
  as dead draws.
- Compact boards get more room, and the move history can be browsed with the
  mouse and keyboard.

### Saves

- Saves now use format version 2 to record the game format and the computer
  opponent. Saves from 0.1.0 still load.

### Development

- Tests for the Stockfish opponent (using a scripted stand-in engine), Chess960,
  illegal-move explanations, and draw claims.
- CI builds and tests the Rust library on Windows, macOS, and Linux and runs the
  full test suite against it.

## 0.1.0 — 2026-11-15

The first playable release of **Chess Line Interface (CLI)**.

- Local two-player chess with a visible terminal board, mouse or keyboard moves,
  algebraic or coordinate input, board flipping, and ASCII pieces.
- Large bundled PNG pieces, automatic Sixel/Kitty graphics support, a labeled
  text fallback, and a board that resizes with the terminal window.
- Automatic project-local Python dependencies and portable WezTerm setup when
  the current terminal cannot display PNGs; existing compatible terminals are reused.
- Verified terminal downloads, offline reuse, safe argument-preserving relaunch,
  setup diagnostics, and an explicit option to stay in the current terminal.
- Thirty presets spanning untimed, hyperbullet, bullet, blitz, rapid, classical,
  tournament, delay, hourglass, per-move, and correspondence games.
- Custom durations, Fischer increments, simple and Bronstein delay, and up to
  eight tournament stages, with separate progress tracking for each player.
- Monotonic local clocks, pause/resume, flag fall, and material-based timeout draws.
- Castling, en passant, underpromotion, checkmate, stalemate, repetition and move-rule draws.
- Atomic saves, autosave, game archives, and PGN import/export.
- Replay and named, untimed variations that preserve the actual game.
- Automated clock, rules, persistence, and terminal interaction tests.
- Python packaging, launchers, and a Windows/macOS/Linux CI matrix.
- A visual README, app-rendered animated walkthrough, static previews, and
  focused guides for play, clocks, and automatic PNG setup.
