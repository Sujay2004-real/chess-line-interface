import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from terminal_svg import SVG, solid_borders  # noqa: E402


def svg(content: str) -> str:
    return (
        f'<svg xmlns="{SVG}"><g><text class="r1" x="0" y="20" '
        f'textLength="{len(content) * 12}" clip-path="url(#line-0)">{content}</text></g></svg>'
    )


def test_borders_become_shapes_and_text_keeps_its_place():
    group = ET.fromstring(solid_borders(svg("│e4│"))).find(f"{{{SVG}}}g")
    assert [element.tag.rpartition("}")[2] for element in group] == ["path", "text", "path"]
    label = group[1]
    assert (label.text, label.get("x"), label.get("textLength")) == ("e4", "12.00", "24.00")
    assert {element.get("class") for element in group} == {"r1"}


def test_vertical_border_fills_the_whole_row():
    path = ET.fromstring(solid_borders(svg("▊"))).find(f".//{{{SVG}}}path")
    assert path.get("d") == "M0.00 1.50H9.00V25.90H0.00Z"


def test_partial_block_fills_from_the_bottom():
    path = ET.fromstring(solid_borders(svg("▆"))).find(f".//{{{SVG}}}path")
    assert path.get("d") == "M0.00 7.60H12.00V25.90H0.00Z"


def test_quarter_blocks_become_shapes():
    path = ET.fromstring(solid_borders(svg("▗"))).find(f".//{{{SVG}}}path")
    assert path.get("d") == "M6.00 13.70H12.00V25.90H6.00Z"


def test_plain_text_is_untouched():
    text = ET.fromstring(solid_borders(svg("Move history"))).find(f".//{{{SVG}}}text")
    assert text.text == "Move history" and text.get("x") == "0"
