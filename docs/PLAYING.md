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
In a local two-player game, both humans share the keyboard. No account is needed.

## Play against the computer

Open **F4 / New Game** and choose **Play vs Computer**. If the engine is missing,
the dialog shows setup instructions and local play is still available. Install
[Stockfish](https://stockfishchess.org/download/) separately and add it to PATH,
or relaunch with `--stockfish PATH`. Then choose your color and difficulty:
Easy, Normal, or Hard. To skip the dialog, launch with `--computer black` (you
play White) or `--computer white` (you play Black), then press **F2** to start.

Stockfish plays automatically when its turn starts and uses its own clock.
The normal pause and review controls also stop a search. If Stockfish fails to
respond, the game pauses without losing moves; press **F2** to retry. The human
player may resign at any time or claim a draw when eligible on their turn.
Draw by agreement and correspondence clocks are not available in this mode.

JSON saves remember Stockfish's side and difficulty, but not the executable
path. Use `--stockfish PATH` again when resuming if needed. You can still open a
save to review it without Stockfish. PGN exports name Stockfish as the player;
PGN imports are for local play or review, not resuming the opponent configuration.

## Play online with Lichess

Press **F9**, choose **Lichess** in the toolbar, or launch with `--lichess`.
A running local game pauses first.

**Sign in.** Choose **Sign in with your browser** and approve the app on
lichess.org. The app never sees your password. If the browser is on another
computer, paste a [personal access token](https://lichess.org/account/oauth/token/create?scopes[]=board:play&scopes[]=puzzle:read&description=Chess+Line+Interface)
instead, or set `LICHESS_TOKEN`. The sign-in is stored for your user only, in
`lichess.json` under `%APPDATA%\chess-line-interface` on Windows,
`~/Library/Application Support/chess-line-interface` on macOS, or
`~/.config/chess-line-interface` on Linux. **Sign out** deletes it and revokes it
on Lichess.

**Find a game.** Choose **Anyone**, **A player I choose**, or **Lichess computer**,
then a time and Standard or Chess960. Lichess pairs strangers from other apps only
at Rapid speed or slower; challenges can also be Blitz. You can solve puzzles
while you wait, and the game opens when it starts. Closing the dialog cancels the
search. Current games and incoming challenges are listed in the dialog.

| During the game | Action |
| --- | --- |
| `e4`, `Nf3`, or the mouse | Move |
| F8 or `/draw` | Offer or accept a draw |
| `/takeback` | Ask for a takeback, or allow your opponent's |
| `/decline` | Decline a draw or a takeback |
| `/claim` | Claim the win after your opponent has been away long enough |
| `/abort`, `/resign` | End the game; abort works until both sides have moved |
| Esc or `/leave` | Back to the dialog; the clock keeps running on Lichess |

If the connection drops, the app reconnects by itself. When the game ends,
**Review** saves it as a PGN and opens it on the local board.

Lichess forbids engine help and any other outside assistance in online games. Chat
from your opponent is shown, but the app cannot send messages.

## Solve puzzles

Choose **Practice puzzles** or **Puzzle of the day** in the Lichess dialog, type
`/puzzles`, or launch with `--puzzles`. Pick a theme and difficulty, then find the
best move; the app plays the replies. **F2** gives a hint, **F3** plays the next
solution move, and **F4** loads another puzzle. A mistake or a hint ends your
streak. Results are not sent to Lichess, so your puzzle rating does not change.

## Play Chess960

Open **F4 / New Game**, choose **Chess960** as the game format, and enter a
starting index from **0 to 959**, or leave it blank for a random start. Index
518 is the standard setup. From the command line, use `--variant chess960` and,
optionally, `--chess960-position N`. `--list-variants` lists the formats.

To castle, type **O-O** or **O-O-O**, or click the king and then its highlighted
rook. The king always finishes on g1/c1 (g8/c8) and the rook on f1/d1 (f8/d8).
Coordinate input uses king-to-rook moves, such as **b1h1**, because the king's
destination square alone can be ambiguous in Chess960.

Saves and PGN exports keep the starting position (PGN uses the `Variant` and
`FEN` headers). Computer play is available only in Standard chess.

An optional Rust library can generate the starting positions; without it the
game uses python-chess, with identical results. See
[Contributing](../CONTRIBUTING.md#build-the-optional-rust-core).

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
chess-line --theme midnight
chess-line --list-themes
```

The picker and `/theme NAME` remember your selection in
**`settings/preferences.json`**, inside the same save folder as your
games. A startup `--theme` overrides that preference for the current launch.
Preferences are separate from saved games and PGN files. Theme changes preserve
your game, replay position, and selected piece, and work with PNG, text, and ASCII boards.

[View all six themes, exact palette swatches, and the picker →](THEMES.md)

## Save, resume, and export

Games autosave after moves, on relevant actions, and every five seconds during
play. Closing with **Ctrl+Q** saves first. Each game also has an archive named
`game-<id>.json`; starting another game preserves that archive.

If the last game has no result, because you quit or the app or computer stopped,
the next launch offers to **resume** it. It opens paused, with at most the last five
seconds of clock time missing. Choose **New game** to leave it for later; it stays
under **Load**. A launch option that sets up a game, such as `--time`, skips the offer.

```text
/save evening
/load evening
/export evening
```

The installed `chess-line` command keeps saves and PGNs in one folder for your user
account, so `--resume` works from anywhere. A copy started with `play.py` keeps them
in the project's `.cli-games/` folder, and a `.cli-games/` folder that already exists
where you launch is still used. Run `chess-line --doctor` to see the folder in use, or
choose another with `--data-dir PATH`.

```sh
chess-line --resume
chess-line --load path/to/evening.json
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

Click a move in **Move history** to jump straight to that position. With the
keyboard, Tab to the list, use Up/Down to highlight a move, and press Enter.
On compact terminals, choose **Show moves** to open the list without pausing
play. Selecting a move enters review and pauses pausable clocks.

**F3** also enters review. **Ctrl+Left/Right** steps a half-move. Move zero is
the starting position; move eight means eight half-moves, or four complete turns.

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
in a variation, pick a move or use `/goto`, then create another named branch.
Choose **Back to live game**, press **F3**, or type `/live` to leave review.
Press **F2** to resume a paused clock. Branches are untimed and saved with the game.

## Analyze a position

Analysis, hints, and game review use the same optional Stockfish as
[computer play](#play-against-the-computer), run entirely on your computer, and
work for Standard and Chess960 games.

Press **F10**, or type `/analyze`, to turn on analysis. Pausable clocks pause, and
you see:

- An **evaluation bar** beside the board. The more White is winning, the more of
  it is white. The score above it is in pawns: `+1.50` favors White, `-1.50`
  favors Black, and `M3` means White can force mate in three.
- The **best move**, highlighted on the board and named above it.
- Stockfish's **top three lines** above the move history. On compact terminals,
  choose **Show moves** if the list is hidden.

Step through the game with **Ctrl+Left/Right**, or play any move to explore it.
New moves go into a variation named `analysis-1`, `analysis-2`, and so on, so your
actual game never changes. Press **F10** again to turn analysis off, or **F3** to
return to the game.

## Get a hint

Press **Ctrl+T**, or type `/hint`, on your turn. The first press highlights a piece
worth moving; the second shows the move. Your clock keeps running.

## Review a game

Press **Ctrl+R**, or type `/review game`, to have Stockfish check every move. A
typical game takes about half a minute, and you can keep looking around meanwhile.
The summary shows each player's accuracy and lists the moves that hurt most.
Choose one to see it on the board with the move Stockfish preferred.

| Mark | Meaning | Winning chances lost |
| --- | --- | --- |
| ✓ | Stockfish's own choice | none |
| ?! | Inaccuracy | 5 points or more |
| ? | Mistake | 10 points or more |
| ?? | Blunder | 15 points or more |

Winning chances run from 0 to 100, so the same slip counts for less once a game is
already decided. The curve, limits, and per-move accuracy formula are the ones
Lichess publishes; a player's accuracy here is the plain average of their moves,
and searches are short, so numbers can differ a little from other sites and
between runs.

The marks stay in the move history while the game is open, and `/export` adds them
and the evaluations to the PGN. JSON saves do not store a review; press **Ctrl+R**
to run it again.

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
| F10 | Turn analysis on / off |
| Ctrl+T | Hint |
| Ctrl+R | Review the whole game |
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
