<p align="center">
  <img src="docs/media/cover.png" alt="Chess Line Interface — a friend, a board, your terminal" width="1000">
</p>

# Chess Line Interface

**CLI — chess at the speed of your terminal.** Play a friend on one computer
or an offline Stockfish opponent, with large PNG pieces, real clocks, and room to
explore the game afterwards.

[![Tests](https://github.com/Sujay2004-real/chess-line-interface/actions/workflows/ci.yml/badge.svg)](https://github.com/Sujay2004-real/chess-line-interface/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-7F9B85)](https://www.python.org/downloads/)
[![PyPI version](https://img.shields.io/pypi/v/chess-line-interface?color=E6B967)](https://pypi.org/project/chess-line-interface/)
[![GPL 3.0 or later](https://img.shields.io/badge/license-GPL--3.0--or--later-7F9B85)](LICENSE)

[Start playing](#start-playing) · [Watch the demo](#see-it-in-action) ·
[Theme gallery](#theme-gallery) · [Time controls](docs/TIME_CONTROLS.md) ·
[Controls and saves](docs/PLAYING.md) ·
[PNG setup](docs/TERMINALS.md) ·
[What's next](#whats-next)

## Start playing

One command installs the game, Python if you don't have it, and the Stockfish engine.
Paste it into a terminal:

**Windows — PowerShell**

```powershell
irm https://raw.githubusercontent.com/Sujay2004-real/chess-line-interface/HEAD/install.ps1 | iex
```

**macOS / Linux**

```sh
curl -LsSf https://raw.githubusercontent.com/Sujay2004-real/chess-line-interface/HEAD/install.sh | sh
```

Then type `chess-line` to play. Run the same command again to update. It needs no
administrator access and stays in your user folders; read
[install.ps1](install.ps1) or [install.sh](install.sh) first if you like, or see
[what it installs and how to remove it](docs/TERMINALS.md#the-one-command-installer).

*Stockfish setup needs the next release. With 0.2.1, the command installs the game
without it.*

### Install with pipx or uv

With **[Python 3.11+](https://www.python.org/downloads/)** and
**[pipx](https://pipx.pypa.io/stable/installation/)**:

```sh
pipx install chess-line-interface
chess-line --setup-stockfish
```

The second command is optional and downloads Stockfish *(next release)*. Update later with
`pipx upgrade chess-line-interface`. If you use [uv](https://docs.astral.sh/uv/),
`uvx chess-line-interface` plays without installing.

### Your first game

Choose a time format and select **Start game**. Type `e4` and press Enter, or click
a piece and its destination. **F2** starts or pauses the clock; **F1** opens help.

If your terminal cannot display PNGs, the game reuses an installed compatible
terminal or downloads a verified portable WezTerm and opens there. That first
download needs internet; later local games work offline. To stay in your current
terminal with a text board, use `chess-line --no-terminal-setup`.
See [supported platforms and setup options](docs/TERMINALS.md).

### Run without installing

You only need Python 3.11+. [Download the project ZIP](https://github.com/Sujay2004-real/chess-line-interface/archive/HEAD.zip)
and extract it, or clone the repository:

```sh
git clone https://github.com/Sujay2004-real/chess-line-interface.git
cd chess-line-interface
```

**Windows — PowerShell or Command Prompt**

```powershell
.\play.cmd
```

**macOS / Linux**

```sh
python3 play.py
```

The first launch installs the Python dependencies into `.venv/`, which needs
internet. Everything else stays in this folder too. The rest of this page uses the
installed `chess-line` command; from a project copy, use `.\play.cmd` or
`python3 play.py` with the same options.

## See it in action

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/demo-still.png">
  <img src="docs/media/demo.gif" alt="A 3+2 game: start the clock, click a pawn to play e4, type e5, Nf3, and Nc6, flip the board, step back through the replay, then analyze and review a famous game with Stockfish" width="1000">
</picture>

*A 24-second app-rendered walkthrough with the actual PNG image layer. It shows the
application's layout and interactions; it is not a recording of a desktop
terminal. Analysis and game review arrive in the [next release](#whats-next).
[View the still image](docs/media/demo-still.png).*

| Pick your pace | Fit your terminal |
| :---: | :---: |
| [![New game and clock settings](docs/media/time-settings.png)](docs/media/time-settings.png) | [![Compact text board at 80 columns and 24 rows](docs/media/compact.png)](docs/media/compact.png) |
| Thirty presets and custom clock rules | PNG graphics when available; a readable text fallback |

## What you can do

| Feature | What you can do |
| --- | --- |
| Local two-player chess | Share a keyboard; use algebraic moves, coordinates, or the mouse |
| A visible board | Large bundled PNG pieces, legal-move highlights, board flipping, and resizing |
| Your kind of clock | Untimed, bullet, blitz, rapid, classical, tournament stages, increments, delays, hourglass, per-move, and correspondence |
| Standard chess rules | Castling, en passant, underpromotion, checkmate, stalemate, and draw handling |
| Chess960 | Any of the 960 starting positions, by number or at random, with Chess960 castling |
| Play the computer | An optional offline Stockfish opponent at three difficulty levels |
| Analyze and review | An evaluation bar, best moves, hints, and a game review that finds blunders, using Stockfish *(next release)* |
| Save the game | Autosave, named JSON saves, and PGN import/export |
| Pick up where you left off | After quitting or a crash, the next launch offers to resume your unfinished game *(next release)* |
| Explore another line | Replay moves and create untimed variations while preserving the original game |

Play locally against another person, or use the optional Stockfish opponent.
Online multiplayer is not included.

## Play against Stockfish

Choose **Play vs Computer** in New Game. The
one-command installer includes [Stockfish](https://stockfishchess.org/). Otherwise,
`chess-line --setup-stockfish` downloads the official build for your computer
*(next release)*, or put your own `stockfish` on your PATH. You can also start directly from
the command line:

```sh
chess-line --computer black --difficulty easy --time untimed
```

`--computer black` means **you play White**. Press **F2** to start. To use
a particular engine, give its path:

```powershell
chess-line --stockfish "C:\Games\Stockfish\stockfish.exe" --computer black --difficulty easy
```

Computer play is offline and currently limited to **Standard chess**. Stockfish
is not required for local two-player games.
[Computer play details →](docs/PLAYING.md#play-against-the-computer)

## Learn from your games

With Stockfish installed, press **F10** for an evaluation bar and the best move in
any position, **Ctrl+T** for a hint, or **Ctrl+R** to review a whole game and find
the inaccuracies, mistakes, and blunders. Everything runs offline.
[Analysis and game review →](docs/PLAYING.md#analyze-a-position)

| See who is winning | Find the mistakes |
| :---: | :---: |
| [![Analysis of a famous game: an evaluation bar, the best move, and three engine lines](docs/media/analysis.png)](docs/media/analysis.png) | [![Game review with each player's accuracy and the moves that hurt most](docs/media/game-review.png)](docs/media/game-review.png) |

*Not in version 0.2.1. To use it today, [run the project copy](#run-without-installing).*

## Play Chess960

Choose **Chess960** in New Game and enter a starting number from 0 to 959, or
leave it blank for a random position. From the command line:

```sh
chess-line --variant chess960
chess-line --variant chess960 --chess960-position 518
```

Castle with **O-O** / **O-O-O**, or select the king and then its rook. The king
finishes on g/c and the rook on f/d, as in standard chess.
[Chess960 details →](docs/PLAYING.md#play-chess960)

## Choose your pace

```sh
chess-line --time untimed
chess-line --time "3+2" --white Alice --black Bob
chess-line --time "delay:5+5"
chess-line --time "40/90+30;30+30"
chess-line --list-controls
```

With `--time`, the board opens ready; press **F2** when both players are ready. Base numbers mean
**minutes** and bonuses mean **seconds**: `3+2` is three minutes plus two seconds
after each completed move. [All presets and clock rules →](docs/TIME_CONTROLS.md)

## Make it yours

Press **F7**, click **Theme**, or type `/theme` to choose a color scheme.
Browse to preview it, press Enter to keep it, or Escape to cancel.

Choose **Forest**, **Midnight**, **Walnut**, **Plum**, **Parchment** (a light theme),
or **High Contrast**. Each theme coordinates the board, highlights, clocks, and
dialogs, including text and ASCII boards. Your choice is remembered for later launches.

```sh
chess-line --theme midnight
chess-line --list-themes
```

`--theme` overrides the remembered choice for that launch.
[Theme controls, color swatches, and preferences →](docs/THEMES.md)

## Theme gallery

### Color palettes

All **20 interface and board colors** for each theme, with labeled swatches and
exact hex values. Click the chart for a scalable view.

[![All six themes with complete labeled color palettes and hex values](docs/media/themes/palettes.png)](docs/media/themes/palettes.svg)

### Board previews

See every color scheme on the same board, after **1. e4 e5 2. Nf3**.
These are app-rendered previews with the actual bundled PNG pieces.
Click a preview to view it at full size.

| Forest — green and gold | Midnight — navy and blue |
| :---: | :---: |
| [![Forest theme: green board and golden accents](docs/media/themes/forest.png)](docs/media/themes/forest.png) | [![Midnight theme: cool blue board and navy panels](docs/media/themes/midnight.png)](docs/media/themes/midnight.png) |

| Walnut — wood and amber | Plum — violet and lavender |
| :---: | :---: |
| [![Walnut theme: warm brown panels and wood-toned squares](docs/media/themes/walnut.png)](docs/media/themes/walnut.png) | [![Plum theme: violet panels and lavender squares](docs/media/themes/plum.png)](docs/media/themes/plum.png) |

| Parchment — light cream and brown | High Contrast — black and yellow |
| :---: | :---: |
| [![Parchment light theme: cream panels and sand-colored squares](docs/media/themes/parchment.png)](docs/media/themes/parchment.png) | [![High Contrast theme: black panels, bright text, and gray squares](docs/media/themes/high-contrast.png)](docs/media/themes/high-contrast.png) |

**[Compare every palette color →](docs/THEMES.md#every-palette-color)** —
labeled swatches and exact hex values for backgrounds, text, buttons, clocks,
board squares, and move highlights. **F7** opens the live picker in the app.

## A few keys to remember

| Key | Action | Key | Action |
| --- | --- | --- | --- |
| F1 | Help | F4 | New game |
| F2 | Start / pause / resume | F5 | Flip board |
| F3 | Replay / live board | F6 | PNG pieces / letters |
| F8 | Offer or claim a draw | Ctrl+E | Export PGN |
| Ctrl+S | Save | Ctrl+Q | Save and quit |
| F7 | Choose theme | Ctrl+O | Load |
| F10 | Analyze | Ctrl+T | Hint |
| Ctrl+R | Review the game | | |

Use `/save evening` and `/export evening` to keep a game, or launch with
`chess-line --resume`. [Moves, saves, draws, and replay →](docs/PLAYING.md)

## Documentation

- [Playing](docs/PLAYING.md) — moves, shortcuts, saves, PGN, and variations.
- [Color themes](docs/THEMES.md) — visual gallery, exact palette swatches, picker, and preferences.
- [Time controls](docs/TIME_CONTROLS.md) — presets, custom syntax, and exact clock behavior.
- [PNG and terminal setup](docs/TERMINALS.md) — automatic installation, diagnostics, and troubleshooting.
- [Contributing](CONTRIBUTING.md) — reporting bugs, setup, your first change, tests, and releases.
- [Release notes](CHANGELOG.md) and [validation](docs/RELEASE_CHECKS.md).

## What's next

**Finished, and coming in the next release.** `pipx` installs version 0.2.1, which does
not have these yet. [Run the project copy](#run-without-installing) to try them now.

- **Resuming unfinished games** after quitting or a crash.
- **Analysis, hints, and game review** with Stockfish.

**In progress**

- **Lichess** — online games and puzzles. ([#6](https://github.com/Sujay2004-real/chess-line-interface/pull/6))

Have another idea? [Suggest a feature](https://github.com/Sujay2004-real/chess-line-interface/issues/new/choose).

## Development

In an activated Python 3.11+ virtual environment:

```sh
python -m pip install -e ".[dev]"
ruff check .
ruff format --check .
pytest -q
```

The GitHub Actions workflow runs tests and builds packages on Windows, macOS,
and Linux with Python 3.11 and 3.14. See [the validation record](docs/RELEASE_CHECKS.md)
for local results and the limits of desktop graphics verification.
New here? Start with the [contributing guide](CONTRIBUTING.md).

## License and credits

**[GPL-3.0-or-later](LICENSE).** Built with [python-chess](https://github.com/niklasf/python-chess),
[Textual](https://github.com/Textualize/textual), [Pillow](https://github.com/python-pillow/Pillow),
and [textual-image](https://github.com/lnqs/textual-image).

The Cburnett chess artwork is by Colin M. L. Burnett, used under CC BY-SA 3.0.
See [third-party notices](THIRD_PARTY_NOTICES.md) and [visual asset credits](docs/media/README.md).
