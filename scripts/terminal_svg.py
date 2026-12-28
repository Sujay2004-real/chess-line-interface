"""Draw a Textual SVG screenshot's borders and blocks as shapes instead of font glyphs.

Terminals draw box and block characters edge to edge. SVG renderers take them from
a font whose glyphs are shorter than the terminal row, which leaves gaps in borders.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from itertools import groupby

SVG = "http://www.w3.org/2000/svg"
FONT_SIZE = 20  # Rich's SVG export places each baseline this far below the row's top.
FIRST_ROW = 1.5
STROKE = 1.6

# Blocks as (left, top, right, bottom) fractions of the cell.
BLOCKS = {
    "█": (0, 0, 1, 1),
    "▀": (0, 0, 1, 1 / 2),
    "▌": (0, 0, 1 / 2, 1),
    "▐": (1 / 2, 0, 1, 1),
    "▔": (0, 0, 1, 1 / 8),
    "▏": (0, 0, 1 / 8, 1),
    "▎": (0, 0, 1 / 4, 1),
    "▍": (0, 0, 3 / 8, 1),
    "▋": (0, 0, 5 / 8, 1),
    "▊": (0, 0, 3 / 4, 1),
    "▉": (0, 0, 7 / 8, 1),
    "▕": (7 / 8, 0, 1, 1),
    **{block: (0, 1 - i / 8, 1, 1) for i, block in enumerate("▁▂▃▄▅▆▇", start=1)},
}
# Quarter blocks as the halves and quarters they consist of.
_QUARTERS = {
    "▘": (0, 0, 1 / 2, 1 / 2),
    "▝": (1 / 2, 0, 1, 1 / 2),
    "▖": (0, 1 / 2, 1 / 2, 1),
    "▗": (1 / 2, 1 / 2, 1, 1),
}
QUADRANTS = {
    **{block: (part,) for block, part in _QUARTERS.items()},
    "▚": (_QUARTERS["▘"], _QUARTERS["▗"]),
    "▞": (_QUARTERS["▝"], _QUARTERS["▖"]),
    "▛": (BLOCKS["▀"], _QUARTERS["▖"]),
    "▜": (BLOCKS["▀"], _QUARTERS["▗"]),
    "▙": (BLOCKS["▄"], _QUARTERS["▘"]),
    "▟": (BLOCKS["▄"], _QUARTERS["▝"]),
}
# Light box-drawing characters as the cell edges their lines reach.
LINES = {
    "─": "LR",
    "│": "UD",
    "╭": "DR",
    "╮": "DL",
    "╰": "UR",
    "╯": "UL",
    "┌": "DR",
    "┐": "DL",
    "└": "UR",
    "┘": "UL",
    "├": "UDR",
    "┤": "UDL",
    "┬": "DLR",
    "┴": "ULR",
    "┼": "UDLR",
    "╴": "L",
    "╵": "U",
    "╶": "R",
    "╷": "D",
}
DRAWABLE = frozenset(BLOCKS) | frozenset(QUADRANTS) | frozenset(LINES)


def _shape(character: str, count: int, x: float, y: float, w: float, h: float) -> dict[str, str]:
    """Return the path for a run of one character whose first cell starts at x, y."""
    if character in BLOCKS:
        left, top, right, bottom = BLOCKS[character]
        repeats = 1 if left == 0 and right == 1 else count
        span = w * (count if repeats == 1 and count > 1 else 1)
        path = "".join(
            f"M{x + i * w + left * span:.2f} {y + top * h:.2f}"
            f"H{x + i * w + right * span:.2f}V{y + bottom * h:.2f}"
            f"H{x + i * w + left * span:.2f}Z"
            for i in range(repeats)
        )
        return {"d": path, "shape-rendering": "crispEdges"}
    path = ""
    if character in QUADRANTS:
        for i in range(count):
            for left, top, right, bottom in QUADRANTS[character]:
                path += (
                    f"M{x + (i + left) * w:.2f} {y + top * h:.2f}H{x + (i + right) * w:.2f}"
                    f"V{y + bottom * h:.2f}H{x + (i + left) * w:.2f}Z"
                )
        return {"d": path, "shape-rendering": "crispEdges"}
    for i in range(count):
        cx, cy = x + (i + 0.5) * w, y + h / 2
        half = STROKE / 2
        for edge in LINES[character]:
            # Each arm overlaps the center by half a stroke so that corners close.
            x1, x2, y1, y2 = {
                "L": (x + i * w, cx + half, cy - half, cy + half),
                "R": (cx - half, x + (i + 1) * w, cy - half, cy + half),
                "U": (cx - half, cx + half, y, cy + half),
                "D": (cx - half, cx + half, cy - half, y + h),
            }[edge]
            path += f"M{x1:.2f} {y1:.2f}H{x2:.2f}V{y2:.2f}H{x1:.2f}Z"
    return {"d": path}


def solid_borders(source: str) -> str:
    """Replace box and block characters in a Textual SVG screenshot with vector shapes."""
    ET.register_namespace("", SVG)
    root = ET.fromstring(source)
    for parent in list(root.iter(f"{{{SVG}}}g")):
        for element in list(parent):
            content = element.text or ""
            if element.tag != f"{{{SVG}}}text" or "clip-path" not in element.attrib:
                continue
            if DRAWABLE.isdisjoint(content):
                continue
            x = float(element.get("x"))
            row_top = float(element.get("y")) - FONT_SIZE + FIRST_ROW
            width = float(element.get("textLength")) / len(content)
            height = FONT_SIZE * 1.22
            position = list(parent).index(element)
            parent.remove(element)
            column = 0
            for key, run in groupby(content, lambda c: c if c in DRAWABLE else None):
                characters = "".join(run)
                left = x + column * width
                column += len(characters)
                if key:
                    shape = _shape(key, len(characters), left, row_top, width, height)
                    replacement = ET.Element(f"{{{SVG}}}path", shape)
                else:
                    replacement = ET.Element(element.tag, element.attrib)
                    replacement.set("x", f"{left:.2f}")
                    replacement.set("textLength", f"{len(characters) * width:.2f}")
                    replacement.text = characters
                replacement.set("class", element.get("class", ""))
                parent.insert(position, replacement)
                position += 1
    return ET.tostring(root, encoding="unicode")
