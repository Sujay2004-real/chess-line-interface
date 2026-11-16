# Changelog

## Unreleased

- Six coordinated color themes: Forest, Midnight, Walnut, Plum, Parchment, and High Contrast.
- A keyboard- and mouse-accessible theme picker with live previews, apply, and cancel.
  Open it with F7, the Theme toolbar button, or `/theme`.
- Remembered theme preferences, `/theme NAME`, and `--theme` / `--list-themes` startup options.
  Themes cover the interface, clocks, dialogs, board, and move highlights in every renderer.
- A dedicated visual theme gallery, complete labeled palette swatches with hex values,
  a picker preview, and a reproducible documentation media builder.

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
