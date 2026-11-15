# PNG graphics and terminal setup

[Back to the project](../README.md) · [Playing](PLAYING.md) · [Time controls](TIME_CONTROLS.md) · [Terminal setup](TERMINALS.md)

Requires **Python 3.11+** and an interactive terminal. Start from PowerShell,
Command Prompt, macOS Terminal, or your usual Linux terminal. Use at
least **80 columns × 24 rows**; **120 × 44** or larger gives the board and clocks more room.

## Large PNG pieces

All twelve pieces are bundled as transparent PNG artwork and fill their board
squares. First-launch setup installs the Python image libraries and, if needed,
a compatible terminal. Afterwards, local play works offline. The board grows with the terminal
window and keeps mouse targets, selection, last-move, and check highlights aligned.
At 80 × 24, the toolbar collapses and move entry uses one line so the board can
keep two terminal rows per square. Use the footer shortcuts, including **F4**
for a new game and **F1** for help.

The launcher probes the terminal window for **Sixel or Kitty graphics** before
opening the board. PowerShell, Command Prompt, Bash, and Zsh are shells; graphics
support comes from the terminal window hosting them.

| Current terminal | What happens |
| --- | --- |
| Reports Sixel or Kitty graphics | The PNG board opens in the same window |
| Cannot display PNGs; compatible WezTerm or Kitty is already installed | The game opens there with the same options and save directory |
| Cannot display PNGs; no compatible terminal is installed | A verified portable WezTerm is downloaded into `.cli-tools/`, then the game opens there |
| SSH session or Linux without a graphical desktop | Play continues in the client terminal using the text board if needed |

Automatic downloads cover **Windows x64**, **macOS Intel / Apple Silicon**, and
**Linux x64**. The pinned official WezTerm release is approximately 63 MB on
Windows, 98 MB on macOS, or 47 MB on Linux; its size and SHA-256 are checked before
extraction. Downloads and the game's terminal configuration stay in `.cli-tools/`.
No administrator access, default-terminal changes, or system package manager is
needed. Linux still needs its normal graphical desktop libraries; the AppImage
is extracted so FUSE is not required. Other platforms can use an existing
compatible terminal or text mode.

The new window checks PNG support again and acknowledges that the board has
started. A failed or interrupted setup prints an error and can be retried. To
prepare the terminal ahead of time, check support, or keep your current window:

```sh
python play.py --setup-terminal
python play.py --doctor
python play.py --no-terminal-setup
```

After the Python dependencies are installed, `--doctor` only inspects setup and
never downloads anything. `CHESS_LINE_TOOLS_DIR` can override the tools folder.
Both `.venv/` and `.cli-tools/` are ignored by Git and excluded from releases.

`--no-terminal-setup` uses a labeled, image-derived text preview when PNGs are
unavailable. Compact text-only windows use letters for clarity. **F6** or
`--ascii` switches to letters; uppercase is White and lowercase is Black.
`--renderer blocks` explicitly chooses the text preview. For terminals whose
auto-detection needs an override, use `--renderer sixel` or `--renderer kitty`
only with the corresponding supported protocol. Explicit renderer choices and
`--ascii` never trigger a terminal download or relaunch.

## Common setup problems

| Symptom | Next step |
| --- | --- |
| `python` or `python3` is missing | Install Python 3.11 or newer from [python.org](https://www.python.org/downloads/), then reopen your terminal |
| First setup cannot reach the internet | Retry online; use `--setup-terminal` ahead of time to prepare the companion terminal |
| You want to play without opening another window | Use `python play.py --no-terminal-setup` or `python play.py --ascii` |
| The companion window cannot start | Run `python play.py --doctor`; inspect `.cli-tools/terminal-launch.log` and use text mode while investigating |
| The installed terminal folder is incomplete | Rename that version's folder inside `.cli-tools/`, then rerun `--setup-terminal` |
| Pieces look cramped | Enlarge the window to at least 120 columns × 44 rows |
| You're connected over SSH | Graphics must be supported by the terminal on your own computer; the launcher does not install a desktop terminal on the server |
| Your platform has no automatic download | Run in an existing Sixel/Kitty terminal, or choose text mode |

## Where the files go

| Folder | Purpose |
| --- | --- |
| `.venv/` | Python and image dependencies for this copy of the project |
| `.cli-tools/` | Verified companion terminal, its game configuration, and startup log |
| `.cli-games/` | Local saves and PGN exports |

The included launchers use the project folder. Installed `chess-line` commands
use the current directory. Override tools with `CHESS_LINE_TOOLS_DIR` and saves
with `--data-dir PATH`. These local folders are ignored by Git.

## What has been checked

The Python app, image widgets, setup logic, and packaged assets are covered by
automated tests. Desktop graphics depend on the terminal and operating system.
See the [release validation record](RELEASE_CHECKS.md) for the tests that ran and
the desktop checks that remain unverified.
