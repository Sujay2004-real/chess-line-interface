# Third-party notices

Chess Line Interface is licensed under **GPL-3.0-or-later**.

Its direct runtime dependencies are:

- [python-chess / chess](https://github.com/niklasf/python-chess), by Niklas Fiekas
  and contributors: GPL-3.0-or-later. Supplies board state, legal moves, game
  outcomes, repetition detection, and PGN support.
- [Textual](https://github.com/Textualize/textual), by Will McGugan and contributors:
  MIT. Supplies the terminal interface and headless interaction testing.
- [Pillow](https://github.com/python-pillow/Pillow): MIT-CMU. Loads and scales
  the transparent PNG pieces and draws the board.
- [textual-image](https://github.com/lnqs/textual-image): LGPL-3.0-or-later.
  Displays the board using Sixel or Kitty terminal graphics.

Bundled artwork and lettering:

- The **Cburnett chess set**, by **Colin M. L. Burnett**, from the vector drawings in
  python-chess. Used under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
  `scripts/build_board_art.py` renders them as PNGs: unchanged for the flat set, and
  shaped, stained, and lit as wood for the carved set. The app scales the pieces and draws
  them on the board. These artwork adaptations retain that license. See the
  [asset attribution](src/chess_line_interface/assets/pieces/README.md).
- **Spectral SemiBold**, by Production Type, under the
  [SIL Open Font License 1.1](src/chess_line_interface/assets/fonts/OFL.txt). Used for the
  board coordinates, clock numerals, and title. It was converted from WOFF to TrueType.

Dependencies retain their own notices and licenses in their installed packages.
No chess engine binaries or online chess services are included in this release.

Optional companion terminal:

- [WezTerm](https://github.com/wezterm/wezterm), by Wez Furlong and contributors:
  MIT. When necessary, the launcher downloads the official portable release
  `20240203-110809-5046fc22` into the game's local tools folder. The complete
  upstream archive is extracted, retaining its bundled notices. Terminal binaries
  are downloaded separately and are not redistributed in this project's release.
  URLs, sizes, and upstream SHA-256 hashes are pinned in
  `src/chess_line_interface/assets/terminal-downloads.json`.
- An already installed [Kitty](https://sw.kovidgoyal.net/kitty/) can be reused.
  Kitty is not downloaded or bundled by Chess Line Interface.
