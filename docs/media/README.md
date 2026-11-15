# Visual assets

[Back to the project](../../README.md)

| Asset | Contents |
| --- | --- |
| `cover.png` | Project cover using the game's palette and actual starting board artwork |
| `demo.gif` | Eight app-rendered states: ready, start, piece selection, e4, e5, Nf3, board flip, and replay |
| `demo-still.png` | Static alternative to the animation, after 1. e4 e5 2. Nf3 |
| `time-settings.png` | The new-game dialog with presets and custom clock entry |
| `compact.png` | The text fallback in an 80-column × 24-row terminal layout |

The screenshots and animation are **app-rendered previews**, not recordings of a
desktop terminal emulator. The board and surrounding controls come from mounted
Textual widgets. The PNG board layer is composited into the export because SVG
screenshots do not record Sixel or Kitty graphics. The demonstration uses a
deterministic clock so its states can be reproduced.

Regenerate the cover and walkthrough with:

```sh
python -m pip install -e ".[docs]"
python scripts/build_media.py
```

For the full rendering workflow, see [Contributing](../../CONTRIBUTING.md).
The README supplies a static image for browsers that prefer reduced motion and
links to that still image separately.

The chess pieces are Colin M. L. Burnett's Cburnett/Wikipedia set, obtained from
chessboard.js and used under **CC BY-SA 3.0**. The cover and previews resize and
composite this artwork; those artwork adaptations retain that license. The
project's source and interface are GPL-3.0-or-later. Full attribution and original
source hashes are in the [piece credits](../../src/chess_line_interface/assets/pieces/README.md)
and [third-party notices](../../THIRD_PARTY_NOTICES.md).
