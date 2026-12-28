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
- [HTTPX](https://github.com/encode/httpx), by Encode OSS and contributors:
  BSD-3-Clause. Connects to Lichess for optional online play and puzzles.

Bundled piece artwork:

- The **Cburnett / Wikipedia chess set**, by **Colin M. L. Burnett**, downloaded
  as PNGs from [chessboard.js](https://github.com/oakmac/chessboardjs/tree/bfb9315cd44d22c4a3ccc883ab4c0b42e902557e/website/img/chesspieces/wikipedia).
  Used under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
  The original PNGs are unchanged. Runtime and documentation renderings trim
  transparent margins, resize the artwork, and composite it onto board colors;
  these artwork adaptations retain that license. See the
  [asset attribution and source records](src/chess_line_interface/assets/pieces/README.md).

Dependencies retain their own notices and licenses in their installed packages.
No chess engine binaries are included in this release. Online play and puzzles use
the public [Lichess](https://lichess.org) API; this project is not affiliated with Lichess.

Optional companion terminal:

- [WezTerm](https://github.com/wezterm/wezterm), by Wez Furlong and contributors:
  MIT. When necessary, the launcher downloads the official portable release
  `20240203-110809-5046fc22` into the local `.cli-tools/` directory. The complete
  upstream archive is extracted, retaining its bundled notices. Terminal binaries
  are downloaded separately and are not redistributed in this project's release.
  URLs, sizes, and upstream SHA-256 hashes are pinned in
  `src/chess_line_interface/assets/terminal-downloads.json`.
- An already installed [Kitty](https://sw.kovidgoyal.net/kitty/) can be reused.
  Kitty is not downloaded or bundled by Chess Line Interface.
