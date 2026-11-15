# Wikipedia chess pieces

The 12 original, transparent, 80 × 80 PNG files in this directory were downloaded
from [chessboard.js](https://github.com/oakmac/chessboardjs/tree/bfb9315cd44d22c4a3ccc883ab4c0b42e902557e/website/img/chesspieces/wikipedia).
They are the **Cburnett** chess set, by **Colin M. L. Burnett**.

We use the artwork under **Creative Commons Attribution-ShareAlike 3.0 Unported**:
[license and legal terms](https://creativecommons.org/licenses/by-sa/3.0/).
The chessboard.js code's MIT license is separate from the artwork license.

Original artwork and licensing records:

| Piece | White | Black |
| --- | --- | --- |
| King | [Original](https://commons.wikimedia.org/wiki/File:Chess_klt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_kdt45.svg) |
| Queen | [Original](https://commons.wikimedia.org/wiki/File:Chess_qlt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_qdt45.svg) |
| Rook | [Original](https://commons.wikimedia.org/wiki/File:Chess_rlt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_rdt45.svg) |
| Bishop | [Original](https://commons.wikimedia.org/wiki/File:Chess_blt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_bdt45.svg) |
| Knight | [Original](https://commons.wikimedia.org/wiki/File:Chess_nlt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_ndt45.svg) |
| Pawn | [Original](https://commons.wikimedia.org/wiki/File:Chess_plt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_pdt45.svg) |

The downloaded PNGs are unmodified; `sources.json` records each pinned download
URL and SHA-256 digest. At runtime, the app trims transparent margins, scales
the pieces, and composites them onto colored board squares. The text fallback
reduces those images to colored blocks. Those rendered artwork adaptations and
the artwork in the documentation remain under CC BY-SA 3.0. The application code
is separately licensed under GPL-3.0-or-later. No endorsement is implied.
