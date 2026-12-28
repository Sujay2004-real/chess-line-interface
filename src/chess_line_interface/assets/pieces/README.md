# Chess pieces

These are the **Cburnett** chess set, by **Colin M. L. Burnett**, rendered at 240 × 240
pixels from the vector drawings in [python-chess](https://github.com/niklasf/python-chess).

- `flat/` keeps the drawings unchanged. The High Contrast theme uses it.
- `carved/` shapes, stains, and lights the drawings as wood. Every other theme uses it.

We use the artwork under **Creative Commons Attribution-ShareAlike 3.0 Unported**:
[license and legal terms](https://creativecommons.org/licenses/by-sa/3.0/).

Original artwork and licensing records:

| Piece | White | Black |
| --- | --- | --- |
| King | [Original](https://commons.wikimedia.org/wiki/File:Chess_klt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_kdt45.svg) |
| Queen | [Original](https://commons.wikimedia.org/wiki/File:Chess_qlt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_qdt45.svg) |
| Rook | [Original](https://commons.wikimedia.org/wiki/File:Chess_rlt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_rdt45.svg) |
| Bishop | [Original](https://commons.wikimedia.org/wiki/File:Chess_blt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_bdt45.svg) |
| Knight | [Original](https://commons.wikimedia.org/wiki/File:Chess_nlt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_ndt45.svg) |
| Pawn | [Original](https://commons.wikimedia.org/wiki/File:Chess_plt45.svg) | [Original](https://commons.wikimedia.org/wiki/File:Chess_pdt45.svg) |

`scripts/build_board_art.py` makes both sets, and `sources.json` records the SHA-256 digest
of each file. At runtime, the app scales the pieces and draws them on colored board squares;
terminals without graphics get them as colored blocks. Those rendered artwork adaptations and
the artwork in the documentation remain under CC BY-SA 3.0. The application code
is separately licensed under GPL-3.0-or-later. No endorsement is implied.
