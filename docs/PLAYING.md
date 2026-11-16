# Playing Chess Line Interface

[Back to the project](../README.md) · [Playing](PLAYING.md) · [Time controls](TIME_CONTROLS.md) · [Terminal setup](TERMINALS.md)

## Make your move

- Type **e4**, **Nf3**, **O-O**, or **e2e4**, then press Enter.
- Click a piece and a highlighted destination. Promotions open a piece chooser.
- Or Tab to the board, use the arrow keys, and press Enter/Space to select and move.
- **F5** flips the board. **F6** switches to ASCII pieces: uppercase White,
  lowercase Black. Use `--ascii` to choose letters from the command line.

Legal moves, checks, castling, en passant, promotions (including underpromotion),
checkmate, stalemate, and standard automatic draw conditions use python-chess.
Both humans share the keyboard; there is no computer opponent or online account.

## Choose a color theme

Press **F7**, click **Theme** in the toolbar, or enter `/theme` (also `/themes`).
Use Up/Down to preview a theme across the interface and board. Press **Enter** or
**Use theme** to keep it; **Escape** or **Cancel** restores your previous colors.
As with other dialogs, a running game clock continues while the picker is open.

| Theme ID | Appearance |
| --- | --- |
| `forest` | Original dark green interface, cream and green squares, golden accents |
| `midnight` | Navy interface, cool blue squares, icy blue accents |
| `walnut` | Warm brown interface, wood-toned squares, amber accents |
| `plum` | Violet interface, lavender squares, lilac accents |
| `parchment` | Light cream interface, brown text, sand-colored squares |
| `high-contrast` | Black interface, bright text, gray squares, yellow accents |

Select directly with `/theme midnight`, or choose at startup:

```sh
python play.py --theme midnight
python play.py --list-themes
```

The picker and `/theme NAME` remember your selection in
**`.cli-games/settings/preferences.json`**, using the same `--data-dir` as your
games. A startup `--theme` overrides that preference for the current launch.
Preferences are separate from saved games and PGN files. Theme changes preserve
your game, replay position, and selected piece, and work with PNG, text, and ASCII boards.

[View all six themes, exact palette swatches, and the picker →](THEMES.md)

## Save, resume, and export

Games autosave after moves, on relevant actions, and every five seconds during
play. Closing with **Ctrl+Q** saves first. Each game also has an archive named
`game-<id>.json`; starting another game preserves that archive.

```text
/save evening
/load evening
/export evening
```

Saves and PGNs go in **`.cli-games/` in the launch directory**. The included
launcher always uses this project folder. Installed commands use your current
directory. Override the location with `--data-dir PATH`.

```sh
chess-line --resume
chess-line --load .cli-games/evening.json
chess-line --load examples/opera-game.pgn
```

Local saved games reopen **paused**, preserving both remaining time and partially
used delay. Correspondence games restore their running deadline and can expire
while closed. JSON saves preserve the complete move history, which is needed for
repetition and castling rights, along with named variations and clock stages.

PGN export includes the original game, variations, clock comments, player names,
and result. PGN import opens the **first game** for untimed replay/practice;
resuming exact clocks requires the JSON save. Imported side lines receive names
such as `import-1`.

## Replay and explore

**F3** enters review. **Ctrl+Left/Right** steps a half-move. Move zero is the
starting position; move eight means eight half-moves, or four complete turns.

```text
/review
/goto 8
/branch another-plan
```

Now type moves to explore the new line. The actual game is still stored as `main`.

```text
/lines
/switch another-plan
/undo
/live
```

`/undo` removes a move from a named variation. To branch from an earlier position
in a variation, use `/goto` and create another named branch. Return with `/live`,
then press F2 to resume the actual game. Branches are untimed and saved with the game.

## Keys and commands

| Key | Action |
| --- | --- |
| F1 | Help |
| F2 | Start / pause / resume |
| F3 | Review / return to live board |
| F4 | New game and time settings |
| F5 | Flip board |
| F6 | PNG pieces / ASCII |
| F7 | Choose and preview a color theme |
| Ctrl+S | Save |
| Ctrl+O | Open a saved game |
| Ctrl+E | Export PGN |
| Ctrl+Left / Ctrl+Right | Previous / next half-move |
| Ctrl+Home / Ctrl+End | Starting position / live board |
| Ctrl+Q | Save and exit |

The same actions are available as slash commands. `/draw` offers a draw; after
the offering player moves, the opponent can `/accept` or decline by playing on.
`/claim` claims a threefold or fifty-move draw at the current position. For a
claim based on an intended move, use `/claim Nf3`. Fivefold repetition and the
75-move rule are automatic. `/resign` asks for confirmation.
