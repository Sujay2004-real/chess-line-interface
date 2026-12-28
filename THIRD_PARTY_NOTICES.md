# Third-party notices

Chess Line Interface is licensed under **GPL-3.0-or-later**.

Its direct runtime dependencies are:

- [python-chess / chess](https://github.com/niklasf/python-chess), by Niklas Fiekas
  and contributors: GPL-3.0-or-later. Supplies board state, legal moves, game
  outcomes, repetition detection, and PGN support.
- [Textual](https://github.com/Textualize/textual), by Will McGugan and contributors:
  MIT. Supplies the terminal interface and headless interaction testing.
- [Pillow](https://github.com/python-pillow/Pillow): MIT-CMU. Loads and scales
  the transparent PNG pieces and composites board artwork.
- [textual-image](https://github.com/lnqs/textual-image): LGPL-3.0-or-later.
  Displays the board using Sixel or Kitty terminal graphics.

Bundled piece artwork:

- The **Cburnett / Wikipedia chess set**, by **Colin M. L. Burnett**, downloaded
  as PNGs from [chessboard.js](https://github.com/oakmac/chessboardjs/tree/bfb9315cd44d22c4a3ccc883ab4c0b42e902557e/website/img/chesspieces/wikipedia).
  Used under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
  The original PNGs are unchanged. Runtime and documentation renderings trim
  transparent margins, resize the artwork, and composite it onto board colors;
  these artwork adaptations retain that license. See the
  [asset attribution and source records](src/chess_line_interface/assets/pieces/README.md).

Dependencies retain their own notices and licenses in their installed packages.
No chess engine binaries or online chess services are included in this release.

Optional chess engine:

- [Stockfish](https://github.com/official-stockfish/Stockfish), by the Stockfish
  developers: GPL-3.0. `--setup-stockfish` and the one-command installers download the
  official Stockfish 19 release into the game's tools folder and run it as a separate
  program. The complete upstream archive is extracted, including its license and source.
  URLs, sizes, and SHA-256 hashes are pinned in
  `src/chess_line_interface/assets/stockfish-downloads.json`.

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
