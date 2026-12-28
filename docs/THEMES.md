# Color themes

[Back to the project](../README.md) · [Playing](PLAYING.md) ·
[Time controls](TIME_CONTROLS.md) · [Terminal setup](TERMINALS.md)

Six coordinated color schemes change the interface, board, move highlights,
clocks, and dialogs together. Each theme stains the
same wood in its own colors, except High Contrast, which uses flat squares and plain
pieces. Themes also work with the colored-block and ASCII boards.

## Choose your look

Press **F7**, choose **Theme** in the menu (**F12**), or enter `/theme` (also `/themes`).
Browse with **Up/Down** to preview the full interface. Press **Enter** or
**Use theme** to remember your choice. **Escape**, **F7**, or **Cancel** restores
the colors you had when you opened the picker.

| Theme ID | Appearance |
| --- | --- |
| `walnut` | Dark wood interface, maple and walnut squares, brass accents |
| `forest` | Dark green interface, cream and green squares, golden accents |
| `midnight` | Navy interface, cool blue squares, icy blue accents |
| `plum` | Violet interface, lavender squares, lilac accents |
| `parchment` | Light cream interface, brown text, pale oak squares |
| `high-contrast` | Black interface, bright text, flat gray squares, yellow accents |

Select directly with `/theme midnight`, or choose at launch:

```sh
chess-line --theme midnight
chess-line --time "3+2" --theme forest
chess-line --list-themes
```

From a project copy, run `python play.py` with the same options. A running game clock
continues while the picker is open, as it does in other dialogs. Changing a theme
preserves the game, replay position, variation, and selected piece.

## Visual gallery

Every preview uses **1. e4 e5 2. Nf3** and identical clock readings, so you can
compare the colors directly. Each app-rendered image includes the actual pictures
from the mounted Textual widgets. Click an image for the full-size view.

| Walnut | Forest |
| :---: | :---: |
| [![Walnut interface and wooden board](media/themes/walnut.png)](media/themes/walnut.png) | [![Forest interface and board](media/themes/forest.png)](media/themes/forest.png) |

| Midnight | Plum |
| :---: | :---: |
| [![Midnight interface and board](media/themes/midnight.png)](media/themes/midnight.png) | [![Plum interface and board](media/themes/plum.png)](media/themes/plum.png) |

| Parchment — light | High Contrast |
| :---: | :---: |
| [![Parchment light interface and PNG board](media/themes/parchment.png)](media/themes/parchment.png) | [![High Contrast interface and PNG board](media/themes/high-contrast.png)](media/themes/high-contrast.png) |

## Every palette color

Each card shows **all 24 colors defined for that theme**, with labels and hex
values. The chart is generated directly from
[`src/chess_line_interface/themes.py`](../src/chess_line_interface/themes.py).

[![All six themes with labeled interface and board color swatches and hex values](media/themes/palettes.png)](media/themes/palettes.svg)

[Open the scalable SVG chart](media/themes/palettes.svg) ·
[Open the full-resolution PNG](media/themes/palettes.png)

- **Background, surface, panel:** The screen, scrollbars, and dialog backgrounds.
- **Text, muted text:** Main content and secondary labels.
- **Accent, accent text, border:** Focus, active controls, and borders.
- **Button, button hover:** Interactive states.
- **Error / low time:** Input errors and clocks with little time remaining.
- **Light/dark squares:** The two board colors.
- **Board frame, inlay:** The wood around the board and clocks, and the lines set into it.
- **Score sheet, line, text:** The paper that lists the moves.
- **Selected, last move, cursor, check, legal target:** The board's interaction highlights.

## The live picker

[![Parchment theme picker showing all six choices, color chips, and apply/cancel controls](media/themes/picker.png)](media/themes/picker.png)

*Parchment picker over a colored-block board. The dialog and its background are
captured together from the application's widgets.*

## Remembered preferences

Walnut is the default. A confirmed picker choice or `/theme NAME` is stored in
**`settings/preferences.json`** and restored on later launches.
It lives inside your [save folder](PLAYING.md#save-resume-and-export), so it
follows the `--data-dir` option.

`--theme NAME` overrides the remembered choice for the current launch. Preferences
are separate from saved games and PGN exports, so loading a game keeps your
preferred colors. Canceling a preview does not change the stored preference.

## Regenerate the visuals

In the project's Python environment:

```sh
python -m pip install -e ".[docs]"
python scripts/build_theme_media.py
```

The builder writes the six board previews, picker, and palette SVG/PNG to
`docs/media/themes/`. It uses a deterministic clock, explicitly applies each
theme, and asserts that the played moves, board, and remaining time stay intact.
Use `--output-dir PATH` to render into another folder.

See [Contributing](../CONTRIBUTING.md) for the complete development workflow and
[visual asset credits](media/README.md) for the artwork attribution.
