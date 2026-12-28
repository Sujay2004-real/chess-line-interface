"""A widget that shows an image in the terminal and can redraw a small part of it."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from PIL import Image
from rich.console import Console
from rich.control import Control
from rich.segment import ControlType, Segment
from textual.app import ComposeResult
from textual.dom import NoScreen
from textual.geometry import Region
from textual.strip import Strip
from textual.widget import Widget

from . import sixel
from .artwork import Box
from .blocks import picture_rows

# WezTerm leaves out the last cell of the newest picture until another one follows, so an empty
# picture goes to the corner of the screen, where the app has a margin.
FINISH = "\x1b[1;1H" + '\x1bP0;1;0q"1;1;1;1?\x1b\\'


def cell_pixels() -> tuple[int, int]:
    """The size of a terminal cell, which was measured before the app started reading input."""
    from textual_image._terminal import get_cell_size

    size = get_cell_size()
    return size.width, size.height


class SentStrip(Strip):
    """A strip that reports when it goes to the terminal.

    Textual also renders strips that it then leaves out, for example to look up a style.
    """

    __slots__ = ["_on_sent"]

    def __init__(
        self, segments: list[Segment], cell_length: int, on_sent: Callable[[], None]
    ) -> None:
        super().__init__(segments, cell_length)
        self._on_sent = on_sent

    def render(self, console: Console) -> str:
        self._on_sent()
        return super().render(console)


class Picture(Widget):
    """Shows ``image``, which must be exactly as large as the widget in pixels.

    Terminals with Sixel graphics get changed parts written straight to the screen, because
    Textual can only repaint a whole widget. Kitty graphics use the image library's own widget.
    Other terminals, and pictures behind a dialog, show colored blocks.
    """

    def __init__(self, renderer: str, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.renderer = renderer
        self.image: Image.Image | None = None
        self._palette: Image.Image | None = None
        self._indexed: Image.Image | None = None
        self._bands: list[bytes] = []
        self._sequence: str | None = None
        self._shown_at: Region | None = None  # Where the terminal shows this picture, if it does.
        self._current = False  # Whether what it shows there is the latest version.
        self._together = False
        self._blocks: tuple[Image.Image, int, int, list[Strip]] | None = None
        self._kitty = None
        if renderer == "kitty":
            from textual_image.widget import TGPImage

            self._kitty = TGPImage()

    def compose(self) -> ComposeResult:
        if self._kitty is not None:
            yield self._kitty

    # Changing the picture

    def show(self, image: Image.Image, sample: Image.Image | None = None) -> None:
        """Replace the whole picture. ``sample`` holds the colors that later updates will use."""
        self.image = image
        self._blocks = None
        if self._kitty is not None:
            self._kitty.styles.width, self._kitty.styles.height = "100%", "100%"
            self._kitty.image = image
        elif self.renderer == "sixel":
            self._palette = sixel.make_palette(sample or image)
            self._indexed = sixel.to_palette(image, self._palette)
            self._bands = sixel.encode_bands(self._indexed)
            self._sequence = None
            self._current = False
        self.refresh()

    def patch(self, part: Image.Image, at: tuple[int, int]) -> None:
        """Replace the pixels from ``at`` on with ``part``."""
        if self.image is None:
            return
        # A new object, so that anyone holding the previous picture keeps it unchanged.
        self.image = self.image.copy()
        self.image.paste(part, at)
        self._blocks = None
        if self._kitty is not None:
            self._kitty.image = self.image
            return
        if self.renderer != "sixel":
            self.refresh()
            return
        assert self._palette is not None and self._indexed is not None
        self._indexed.paste(sixel.to_palette(part, self._palette), at)
        first, last = at[1] // sixel.BAND, -(-(at[1] + part.height) // sixel.BAND)
        self._bands[first:last] = sixel.encode_bands(self._indexed, first, last)
        self._sequence = None
        if self.can_draw:
            box = self.cell_box((at[0], at[1], at[0] + part.width, at[1] + part.height))
            self._write(self._indexed.crop(box), box)
        else:
            self._current = False
            self.refresh()

    def overlay(self, part: Image.Image, at: tuple[int, int]) -> None:
        """Show ``part`` for a moment, such as a frame of an animation, without keeping it."""
        if self.can_draw and self._palette is not None:
            box = (at[0], at[1], at[0] + part.width, at[1] + part.height)
            self._write(sixel.to_palette(part, self._palette), box)

    # Writing to the terminal

    @contextmanager
    def together(self) -> Iterator[None]:
        """Have the terminal show everything drawn in this block at the same moment."""
        driver = self.app._driver
        if self._together or driver is None:
            yield
            return
        self._together = True
        driver.write("\x1b[?2026h")
        try:
            yield
        finally:
            self._together = False
            driver.write("\x1b[?2026l")

    @property
    def can_draw(self) -> bool:
        """Whether parts can be written over a picture that is already on the screen."""
        if self.renderer != "sixel" or not self._current or not self.is_attached:
            return False
        try:
            if not self.screen.is_active or self.app._driver is None:
                return False
            found = self.screen.find_widget(self)
        except Exception:  # Not laid out, or the screen is closing.
            return False
        return found.region == found.visible_region == self._shown_at and self.display

    def forget(self) -> None:
        """Send the whole picture next time, because the terminal may have lost it."""
        self._shown_at, self._current = None, False

    def cell_box(self, box: Box) -> Box:
        """Grow a pixel box to whole cells, because terminals place images by cell."""
        width, height = cell_pixels()
        return (
            box[0] // width * width,
            box[1] // height * height,
            min(self.size.width * width, -(-box[2] // width) * width),
            min(self.size.height * height, -(-box[3] // height) * height),
        )

    def _write(self, part: Image.Image, box: Box) -> None:
        width, height = cell_pixels()
        region = self.region
        column, row = region.x + box[0] // width, region.y + box[1] // height
        driver = self.app._driver
        assert driver is not None
        driver.write(f"\x1b7\x1b[{row + 1};{column + 1}H{sixel.encode(part)}{FINISH}\x1b8")

    # Rendering

    def on_mount(self) -> None:
        # Another screen draws over the picture, and the app may not render it meanwhile.
        self.app.screen_change_signal.subscribe(self, lambda _: self.forget(), immediate=True)

    def on_resize(self) -> None:
        self.forget()

    def on_hide(self) -> None:
        self.forget()

    def render(self) -> str:
        return ""

    def render_lines(self, crop: Region) -> list[Strip]:
        if self.image is None or self._kitty is not None:
            return super().render_lines(crop)
        try:
            active = self.screen.is_active
        except NoScreen:
            active = False
        width, height = self.size
        if self.renderer != "sixel" or not active:
            self.forget()
            if self._blocks is None or self._blocks[:3] != (self.image, width, height):
                rows = picture_rows(self.image, width, height)
                self._blocks = (self.image, width, height, [Strip(row, width) for row in rows])
            strips = self._blocks[3][crop.y : crop.bottom]
            return [strip.crop(crop.x, crop.right) for strip in strips]
        if crop.height == 1 < height:
            # Textual asks for one row to find out what is under the mouse.
            return [Strip.blank(crop.width, self.rich_style)]
        region = self.region
        x, y = region.x + crop.x, region.y + crop.y
        # Blanks would erase the picture, which flickers until it has been sent again. Where the
        # terminal already shows it, the cursor passes over it instead.
        whole = crop.size == self.size
        if whole and self._shown_at == region:
            rows = [[Control.move_to(x + crop.width, y + row).segment] for row in range(height)]
            if self._current:
                return [Strip(row, width) for row in rows]
        else:
            rows = [[Segment(" " * crop.width, self.rich_style)] for _ in range(crop.height)]
        assert self._indexed is not None
        if whole:
            if self._sequence is None:
                self._sequence = sixel.assemble(self._indexed, self._bands)
            sequence = self._sequence
        else:
            pixel_width, pixel_height = cell_pixels()
            sequence = sixel.encode(
                self._indexed.crop(
                    (
                        crop.x * pixel_width,
                        crop.y * pixel_height,
                        crop.right * pixel_width,
                        crop.bottom * pixel_height,
                    )
                )
            )

        def sent() -> None:
            self._shown_at, self._current = (region, True) if whole else (None, False)

        # The picture comes after the last row, whose blanks would otherwise erase it. The
        # cursor then returns to where Textual expects it: right of the widget's last row.
        rows[-1] += [
            Control.move_to(x, y).segment,
            Segment(sequence + FINISH, None, ((ControlType.CURSOR_FORWARD, 0),)),
            Control.move_to(x + crop.width, y + crop.height - 1).segment,
        ]
        return [
            *(Strip(row, crop.width) for row in rows[:-1]),
            SentStrip(rows[-1], crop.width, sent),
        ]
