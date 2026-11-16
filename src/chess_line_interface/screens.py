"""Small, keyboard-accessible dialogs used by the chess app."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from rich.style import Style
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Markdown, OptionList, Select, Static
from textual.widgets.option_list import Option

from .themes import THEMES, ColorTheme, get_color_theme
from .time_controls import PRESETS, TimeControl, parse_control

HELP = """
# Make your move

Type **e4**, **Nf3**, **O-O**, or **e2e4**, then press Enter. Promotions include the
piece: **e8=Q** or **e7e8n**. You can also click a piece and its destination, or
focus the board with Tab and use arrow keys and Enter/Space.

## Play and clocks

* **F2** starts, pauses, or resumes. **F4** opens a new game.
* **F5** flips the board. **F6** switches between PNG pieces and ASCII letters.
* **F7** or **/theme** opens the color picker. Browse to preview, Enter to keep,
  or Escape to cancel. **/theme midnight** selects a theme directly.
  Themes recolor the board and interface and are remembered for the next launch.
* **/draw** offers a draw; make your move, then your opponent can **/accept**.
* **/claim** claims a current threefold or fifty-move draw. **/claim Nf3** declares
  the intended move when that move would make the claim possible.
* **/resign** asks you to confirm resignation. **Ctrl+Q** saves and exits.
* Clocks keep running during move entry, invalid moves, and dialogs. Review
  deliberately pauses casual local games. Correspondence clocks cannot pause.

## Save and return

* **Ctrl+S** or **/save evening** saves a game. **Ctrl+O** opens your saves.
* **/load evening** opens a named save. **/load /path/to/game.pgn** imports PGN.
* **Ctrl+E** or **/export evening** exports a PGN with clocks and variations.
* Autosaves and archives live in **.cli-games** in your launch folder, or the
  directory chosen with **--data-dir**. Local games reopen paused.

## A little room to think

* **F3** or **/review** opens replay. **Ctrl+Left/Right** steps one half-move.
* **/goto 8** visits the position after eight half-moves (four full moves).
* **/branch sacrifice** keeps that position as a named, untimed variation.
  Play moves normally to explore it. Your actual game stays saved as **main**.
* **/lines** lists variations. **/switch sacrifice** opens one. **/undo** removes
  the last move of a variation. **/live** returns to the actual game.
* Resume the actual game with **F2** when you are ready.

## Custom time controls

* **untimed** — no clock.
* **3+2** — three minutes plus two seconds after each move.
* **30s** — thirty seconds per player; **0+1** starts with one second.
* **delay:5+5** — five minutes with a five-second simple delay.
* **bronstein:5+5** — five minutes with a five-second Bronstein delay.
  The display includes delay time and restores unused delay at move completion.
* **hourglass:3** — time transfers to your opponent as you use it.
* **permove:30s** — a fresh thirty seconds for each move.
* **40/90+30;30+30** — forty moves in ninety minutes, then thirty more
  minutes, with a thirty-second increment throughout.
* **correspondence:1d** — one day per move; time runs while the app is closed.

Bare base times mean minutes; bare increments/delays mean seconds. Explicit
**s**, **m**, **h**, and **d** units are supported, including **1h30m**.
"""


class NewGameScreen(ModalScreen[tuple[TimeControl, str, str] | None]):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, control: TimeControl, white: str, black: str) -> None:
        super().__init__()
        self.control, self.white, self.black = control, white, black

    def compose(self) -> ComposeResult:
        chosen = next(
            (p.id for p in PRESETS if parse_control(p.id).spec == self.control.spec), "custom"
        )
        with VerticalScroll(classes="dialog", id="new-dialog"):
            yield Static("A NEW GAME", classes="dialog-eyebrow")
            yield Static("Two players. One board.", classes="dialog-title")
            with Horizontal(classes="form-row"):
                with Vertical():
                    yield Label("White")
                    yield Input(self.white, id="white-name", max_length=32)
                with Vertical():
                    yield Label("Black")
                    yield Input(self.black, id="black-name", max_length=32)
            yield Label("Choose a time format")
            options = [(f"{p.category} / {p.label}", p.id) for p in PRESETS]
            yield Select(
                [*options, ("Custom time control", "custom")],
                value=chosen,
                allow_blank=False,
                id="preset",
            )
            yield Label("Time control — edit to customize")
            yield Input(self.control.spec, id="time-spec", placeholder="3+2")
            yield Static(self.control.description, id="control-preview", markup=False)
            yield Static(
                "Base time = minutes. Bonus = seconds. Explicit s / m / h / d also work.\n"
                "Examples: 5+3  |  delay:5+5  |  40/90+30;30+30",
                classes="form-hint",
            )
            with Horizontal(classes="dialog-buttons"):
                yield Button("Start game", variant="primary", id="start-game")
                yield Button("Cancel", id="cancel-game")

    def on_mount(self) -> None:
        self.query_one("#preset", Select).focus()

    @on(Select.Changed, "#preset")
    def choose_preset(self, event: Select.Changed) -> None:
        preset = next((p for p in PRESETS if p.id == event.value), None)
        if preset:
            self.query_one("#time-spec", Input).value = preset.spec

    @on(Input.Changed, "#time-spec")
    def preview_control(self, event: Input.Changed) -> None:
        preview = self.query_one("#control-preview", Static)
        try:
            control = parse_control(event.value)
            preview.update(Text(control.description))
            preview.remove_class("invalid-control")
            self.query_one("#start-game", Button).disabled = False
        except ValueError as exc:
            preview.update(Text(str(exc)))
            preview.add_class("invalid-control")
            self.query_one("#start-game", Button).disabled = True

    @on(Button.Pressed, "#start-game")
    def start_game(self) -> None:
        try:
            control = parse_control(self.query_one("#time-spec", Input).value)
            for preset in PRESETS:
                if parse_control(preset.id).spec == control.spec:
                    control = parse_control(preset.id)
                    break
        except ValueError as exc:
            self.query_one("#control-preview", Static).update(Text(str(exc)))
            return
        self.dismiss(
            (
                control,
                self.query_one("#white-name", Input).value,
                self.query_one("#black-name", Input).value,
            )
        )

    @on(Button.Pressed, "#cancel-game")
    def action_cancel(self) -> None:
        self.dismiss(None)


class ThemeScreen(ModalScreen[str | None]):
    BINDINGS = [("escape,f7", "cancel", "Cancel")]

    def __init__(self, current: str, on_preview: Callable[[str], None]) -> None:
        super().__init__()
        self.original = get_color_theme(current).id
        self._preview_callback = on_preview
        self._choice_finished = False

    def _option_prompt(self, theme: ColorTheme) -> Text:
        prompt = Text()
        prompt.append("  ", Style(bgcolor=theme.light_square))
        prompt.append("  ", Style(bgcolor=theme.dark_square))
        prompt.append(f"  {theme.label}", style="bold")
        prompt.append(" / dark" if theme.dark else " / light")
        if theme.id == self.original:
            prompt.append(" (current)")
        return prompt

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog", id="theme-dialog"):
            yield Static("MAKE IT YOURS", classes="dialog-eyebrow")
            yield Static("Choose a color theme.", classes="dialog-title")
            yield OptionList(
                *(Option(self._option_prompt(theme), id=theme.id) for theme in THEMES),
                id="theme-list",
            )
            yield Static("", id="theme-description", markup=False)
            yield Static("Up/Down preview  /  Enter apply  /  Esc cancel", classes="form-hint")
            with Horizontal(classes="dialog-buttons"):
                yield Button("Use theme", variant="primary", id="apply-theme")
                yield Button("Cancel", id="cancel-theme")

    def on_mount(self) -> None:
        options = self.query_one("#theme-list", OptionList)
        options.highlighted = options.get_option_index(self.original)
        options.focus()
        self.query_one("#theme-description", Static).update(
            get_color_theme(self.original).description
        )

    @on(OptionList.OptionHighlighted, "#theme-list")
    def preview_theme(self, event: OptionList.OptionHighlighted) -> None:
        event.stop()
        # Ignore an initial highlight superseded by the current-theme selection at mount.
        if self._choice_finished or event.option_index != event.option_list.highlighted:
            return
        assert event.option.id is not None
        theme = get_color_theme(event.option.id)
        self.query_one("#theme-description", Static).update(theme.description)
        self._preview_callback(theme.id)

    @on(OptionList.OptionSelected, "#theme-list")
    def select_theme(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self._choice_finished = True
        self.dismiss(event.option.id)

    @on(Button.Pressed, "#apply-theme")
    def apply_theme(self) -> None:
        options = self.query_one("#theme-list", OptionList)
        if options.highlighted is not None:
            self._choice_finished = True
            self.dismiss(options.get_option_at_index(options.highlighted).id)

    @on(Button.Pressed, "#cancel-theme")
    def action_cancel(self) -> None:
        self._choice_finished = True
        self._preview_callback(self.original)
        self.dismiss(None)


class HelpScreen(ModalScreen[None]):
    BINDINGS = [("escape,f1", "close", "Close")]

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog", id="help-dialog"):
            with VerticalScroll(id="help-scroll"):
                yield Markdown(HELP)
            yield Button("Back to the board", variant="primary", id="close-help")

    @on(Button.Pressed, "#close-help")
    def action_close(self) -> None:
        self.dismiss(None)


class PromotionScreen(ModalScreen[str | None]):
    BINDINGS = [
        ("q", "choose('q')", "Queen"),
        ("r", "choose('r')", "Rook"),
        ("b", "choose('b')", "Bishop"),
        ("n", "choose('n')", "Knight"),
        ("escape", "cancel", "Cancel"),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog", id="promotion-dialog"):
            yield Static("PROMOTION", classes="dialog-eyebrow")
            yield Static("Choose your new piece.", classes="dialog-title")
            yield Static("Your clock keeps running.", classes="form-hint")
            with Horizontal(classes="dialog-buttons"):
                for piece, name in (
                    ("q", "Queen"),
                    ("r", "Rook"),
                    ("b", "Bishop"),
                    ("n", "Knight"),
                ):
                    yield Button(f"{piece.upper()} / {name}", id=f"promote-{piece}")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id[-1])

    def action_choose(self, piece: str) -> None:
        self.dismiss(piece)

    def action_cancel(self) -> None:
        self.dismiss(None)


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, message: str, confirm: str = "Confirm") -> None:
        super().__init__()
        self.message, self.confirm = message, confirm

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog", id="confirm-dialog"):
            yield Static(Text(self.message), classes="dialog-title")
            with Horizontal(classes="dialog-buttons"):
                yield Button(self.confirm, variant="error", id="confirm-yes")
                yield Button("Keep playing", id="confirm-no")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "confirm-yes")

    def action_cancel(self) -> None:
        self.dismiss(False)


class LoadScreen(ModalScreen[Path | None]):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, directory: Path) -> None:
        super().__init__()
        self.files = sorted(
            directory.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )[:100]

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog", id="load-dialog"):
            yield Static("PICK UP WHERE YOU LEFT OFF", classes="dialog-eyebrow")
            yield Static("Saved games", classes="dialog-title")
            if self.files:
                yield OptionList(
                    *(Option(Text(path.stem), id=str(i)) for i, path in enumerate(self.files)),
                    id="save-list",
                )
            else:
                yield Static(
                    "No saves yet. Play a move or press Ctrl+S to save.", classes="form-hint"
                )
            yield Button("Cancel", id="cancel-load")

    @on(OptionList.OptionSelected, "#save-list")
    def select_game(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(self.files[int(event.option.id)])

    @on(Button.Pressed, "#cancel-load")
    def action_cancel(self) -> None:
        self.dismiss(None)
