"""Small, keyboard-accessible dialogs used by the chess app."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from rich.style import Style
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Input,
    Label,
    Markdown,
    OptionList,
    RadioButton,
    RadioSet,
    Select,
    Static,
)
from textual.widgets.option_list import Option

from . import __version__
from .artwork import title_picture
from .draw_rules import DrawAction
from .engine import DIFFICULTIES, MISSING_ENGINE, ComputerOpponent
from .formats import FORMATS, NewGameOptions, create_board, validate_position
from .game import GameSession
from .picture import Picture, cell_pixels
from .themes import THEMES, ColorTheme, get_color_theme
from .time_controls import PRESETS, ClockMode, TimeControl, parse_control

HELP = """
# Make your move

Type **e4**, **Nf3**, **O-O**, or **e2e4**, then press Enter. Promotions include the
piece: **e8=Q** or **e7e8n**. You can also click a piece and its destination, or
focus the board with Tab and use arrow keys and Enter/Space. Dragging a piece to
its square also works.

## Play and clocks

* Choose **Standard** or **Chess960** in New game. Chess960 accepts a starting
  index from **0 to 959**; leave it blank for a random position.
* In New game, choose **Play vs Computer** for Standard chess. Install Stockfish
  on PATH or launch with **--stockfish PATH**. Only your side accepts player moves.
* In Chess960, castle with **O-O** / **O-O-O**, or select the king and its
  highlighted rook. The king finishes on g/c and the rook on f/d.
  Coordinate castling uses king-to-rook input, such as **e1h1**.
* **F2** starts, pauses, or resumes. **F4** opens a new game.
* **F5** flips the board. **F6** switches between pictures and ASCII letters.
* **F12** or **/menu** opens the menu: new game, saves, theme, help, and quit.
* **F7** or **/theme** opens the color picker. Browse to preview, Enter to keep,
  or Escape to cancel. **/theme midnight** selects a theme directly.
  Themes recolor the board and interface and are remembered for the next launch.
* **F8** or **/draws** opens draw options. Eligible repetition/50-move claims are
  highlighted, including claims based on an intended move.
* **/draw** offers a draw; the opponent can **/accept** or **/decline** immediately.
  Agreement is available after both players have made an initial move.
* **/claim** claims a current threefold or fifty-move draw. **/claim Nf3** declares
  an intended move. Fivefold repetition and 75 moves are automatic, as are
  stalemate, insufficient material, and proven locked dead positions.
* **/resign** asks you to confirm resignation. **Ctrl+Q** saves and exits.
* Clocks keep running during move entry, invalid moves, and dialogs. Review
  deliberately pauses casual local games. Correspondence clocks cannot pause.

## Save and return

* **Ctrl+S** or **/save evening** saves a game. **Ctrl+O** opens your saves.
* **/load evening** opens a named save. **/load /path/to/game.pgn** imports PGN.
* **Ctrl+E** or **/export evening** exports a PGN with clocks and variations.
* Autosaves and archives live in your save folder, which **chess-line --doctor**
  shows. Choose another with **--data-dir**. Local games reopen paused.

## A little room to think

* Click a move on the score sheet, or use Tab to focus it, the arrow keys to
  choose a move, and Enter to jump to it.
* **F3** or **/review** opens replay. **Ctrl+Left/Right** steps one half-move.
* **/goto 8** visits the position after eight half-moves (four full moves).
* **/branch sacrifice** keeps that position as a named, untimed variation.
  Play moves normally to explore it. Your actual game stays saved as **main**.
* **/lines** lists variations. **/switch sacrifice** opens one. **/undo** removes
  the last move of a variation.
* Choose **Back to game**, press **F3**, or type **/live** to leave replay.
  Resume with **F2** when you are ready.

## Analyze and review with Stockfish

These use the same optional Stockfish as computer play and work in both formats.

* **F10** or **/analyze** turns on analysis. The bar shows who is better, the
  arrow on the board is the best move, and the side panel lists the top three lines.
  Play any move to explore it; your actual game stays unchanged.
* **Ctrl+T** or **/hint** suggests a piece to move. Press it again for the move.
* **Ctrl+R** or **/review game** checks every move and lists inaccuracies (**?!**),
  mistakes (**?**), and blunders (**??**) with the best move. **✓** marks moves
  that Stockfish would have played. Choose one to see it on the board.
* Scores are in pawns: **+1.50** favors White, **-1.50** favors Black, and
  **M3** means White can force mate in three.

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


class NewGameScreen(ModalScreen[NewGameOptions | None]):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(
        self,
        control: TimeControl,
        white: str,
        black: str,
        *,
        variant: str = "standard",
        stockfish_available: bool = False,
        computer: ComputerOpponent | None = None,
    ) -> None:
        super().__init__()
        self.control, self.white, self.black = control, white, black
        self.variant = variant
        self.stockfish_available = stockfish_available
        self.computer = computer if stockfish_available else None

    def compose(self) -> ComposeResult:
        chosen = next(
            (p.id for p in PRESETS if parse_control(p.id).spec == self.control.spec), "custom"
        )
        with VerticalScroll(classes="dialog", id="new-dialog"):
            yield Static("A NEW GAME", classes="dialog-eyebrow")
            yield Static("Choose your game", classes="dialog-title")
            yield Label("Opponent")
            yield RadioSet(
                RadioButton("Local two-player", value=self.computer is None),
                RadioButton(
                    "Play vs Computer", value=self.computer is not None, id="computer-opponent"
                ),
                compact=True,
                id="opponent",
            )
            with Horizontal(classes="form-row", id="computer-settings"):
                with Vertical():
                    yield Label("Play as")
                    yield Select(
                        [("White", "white"), ("Black", "black")],
                        value="black" if self.computer and self.computer.side else "white",
                        allow_blank=False,
                        id="player-color",
                    )
                with Vertical():
                    yield Label("Stockfish difficulty")
                    yield Select(
                        [(level.capitalize(), level) for level in DIFFICULTIES],
                        value=self.computer.difficulty if self.computer else "normal",
                        allow_blank=False,
                        id="difficulty",
                    )
            yield Static("", id="computer-note", markup=False)
            with Horizontal(classes="form-row"):
                with Vertical():
                    yield Label("White")
                    yield Input(self.white, id="white-name", max_length=32)
                with Vertical():
                    yield Label("Black")
                    yield Input(self.black, id="black-name", max_length=32)
            yield Label("Game format")
            yield Select(
                [(format.label, format.id) for format in FORMATS],
                value=self.variant,
                allow_blank=False,
                id="variant",
            )
            with Vertical(id="chess960-settings"):
                yield Label("Chess960 start — 0 to 959; blank for random")
                yield Input(
                    "",
                    id="chess960-position",
                    placeholder="Random position",
                    type="integer",
                    valid_empty=True,
                )
                yield Static("", id="position-preview", markup=False)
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
        self.query_one("#chess960-settings").display = self.variant == "chess960"
        self._validate_form()
        self.query_one("#opponent", RadioSet).focus()

    @on(RadioSet.Changed, "#opponent")
    def choose_opponent(self) -> None:
        self._validate_form()

    def _chosen_computer(self) -> ComputerOpponent | None:
        if not self.query_one("#computer-opponent", RadioButton).value:
            return None
        color = self.query_one("#player-color", Select).value
        difficulty = self.query_one("#difficulty", Select).value
        if color in ("white", "black") and isinstance(difficulty, str):
            return ComputerOpponent(color == "black", difficulty)
        return None

    @on(Select.Changed, "#variant")
    def choose_variant(self, event: Select.Changed) -> None:
        if event.value not in {format.id for format in FORMATS}:
            return
        self.variant = str(event.value)
        self.query_one("#chess960-settings").display = self.variant == "chess960"
        self._validate_form()

    def _chosen_position(self) -> int | None:
        text = self.query_one("#chess960-position", Input).value.strip()
        if not text:
            return None
        try:
            return validate_position(int(text))
        except ValueError as exc:
            raise ValueError("Choose a Chess960 index from 0 to 959, or leave it blank.") from exc

    @on(Select.Changed, "#preset")
    def choose_preset(self, event: Select.Changed) -> None:
        preset = next((p for p in PRESETS if p.id == event.value), None)
        if preset:
            self.query_one("#time-spec", Input).value = preset.spec

    @on(Input.Changed, "#time-spec")
    def preview_control(self, event: Input.Changed) -> None:
        self._validate_form()

    @on(Input.Changed, "#chess960-position")
    def preview_position(self, event: Input.Changed) -> None:
        self._validate_form()

    def _validate_form(self) -> None:
        preview = self.query_one("#control-preview", Static)
        valid = True
        control = None
        try:
            control = parse_control(self.query_one("#time-spec", Input).value)
            preview.update(Text(control.description))
            preview.remove_class("invalid-control")
        except ValueError as exc:
            preview.update(Text(str(exc)))
            preview.add_class("invalid-control")
            valid = False
        position_preview = self.query_one("#position-preview", Static)
        if self.variant == "chess960":
            try:
                position = self._chosen_position()
                if position is None:
                    position_preview.update(
                        "A fresh random back rank. Castling: king c/g, rook d/f."
                    )
                else:
                    board, _ = create_board("chess960", chess960_position=position)
                    rank = board.board_fen().split("/")[-1]
                    position_preview.update(
                        f"#{position}: {rank}  /  Castling: king c/g, rook d/f."
                    )
                position_preview.remove_class("invalid-position")
            except ValueError as exc:
                position_preview.update(str(exc))
                position_preview.add_class("invalid-position")
                valid = False
        wants_computer = self.query_one("#computer-opponent", RadioButton).value
        self.query_one("#computer-settings").display = wants_computer and self.stockfish_available
        note = ""
        if wants_computer:
            if not self.stockfish_available:
                note = f"{MISSING_ENGINE} Download: stockfishchess.org."
            elif self.variant != "standard":
                note = "Computer play is only available in Standard chess."
            elif control is not None and control.mode == ClockMode.CORRESPONDENCE:
                note = "Computer play does not support correspondence clocks."
        computer_note = self.query_one("#computer-note", Static)
        computer_note.update(note)
        computer_note.display = bool(note)
        self.query_one("#start-game", Button).disabled = not valid or bool(note)

    @on(Button.Pressed, "#start-game")
    def start_game(self) -> None:
        self._validate_form()
        if self.query_one("#start-game", Button).disabled:
            return
        try:
            control = parse_control(self.query_one("#time-spec", Input).value)
            for preset in PRESETS:
                if parse_control(preset.id).spec == control.spec:
                    control = parse_control(preset.id)
                    break
            position = self._chosen_position() if self.variant == "chess960" else None
        except ValueError as exc:
            self.query_one("#control-preview", Static).update(Text(str(exc)))
            return
        self.dismiss(
            NewGameOptions(
                control,
                self.query_one("#white-name", Input).value,
                self.query_one("#black-name", Input).value,
                self.variant,
                position,
                self._chosen_computer(),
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


class DrawScreen(ModalScreen[DrawAction | None]):
    BINDINGS = [("escape,f8", "close", "Close")]

    def __init__(self, game: GameSession) -> None:
        super().__init__()
        self.game = game
        self.claims = game.draw_claims()
        self.current = [claim for claim in self.claims if claim.move is None]
        self.intended = [claim for claim in self.claims if claim.move is not None]

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="dialog", id="draw-dialog"):
            yield Static("DRAW OPTIONS", classes="dialog-eyebrow")
            yield Static("Claims and agreement", classes="dialog-title")
            if self.current:
                yield Static(
                    "Available: " + ", ".join(claim.reason for claim in self.current),
                    classes="draw-status",
                    markup=False,
                )
                yield Button("Claim draw now", variant="primary", id="claim-current")
            elif not self.intended:
                yield Static(
                    "No repetition/50-move claim in this position yet.",
                    classes="draw-status",
                    markup=False,
                )
            if self.intended:
                yield Label("Claim with an intended move (the move is not played)")
                yield Select(
                    [(f"{claim.move} / {claim.reason}", claim.move) for claim in self.intended],
                    value=self.intended[0].move,
                    allow_blank=False,
                    id="draw-move",
                )
                yield Button("Claim with this move", variant="primary", id="claim-intended")
            yield Label("Draw by agreement")
            if self.game.computer is not None:
                yield Static("Not available against Stockfish.", classes="draw-status")
            elif self.game.draw_offer is not None:
                offered = "White" if self.game.draw_offer else "Black"
                recipient = "Black" if self.game.draw_offer else "White"
                yield Static(
                    f"{offered} offered. {recipient} may accept or decline.",
                    classes="draw-status",
                    markup=False,
                )
                with Horizontal(classes="dialog-buttons"):
                    yield Button(f"{recipient} accepts", variant="primary", id="accept-draw")
                    yield Button(f"{recipient} declines", id="decline-draw")
            else:
                if not self.game.agreement_available:
                    yield Static(
                        "Both players must make an initial move before agreeing a draw.",
                        classes="draw-status",
                        markup=False,
                    )
                with Horizontal(classes="dialog-buttons"):
                    yield Button(
                        "White offers", id="offer-white", disabled=not self.game.agreement_available
                    )
                    yield Button(
                        "Black offers", id="offer-black", disabled=not self.game.agreement_available
                    )
            yield Static(
                "Automatic: stalemate, dead positions, fivefold repetition, and 75 moves.\n"
                "Your clock continues while these options are open.",
                classes="form-hint",
            )
            with Horizontal(classes="dialog-buttons"):
                yield Button("Back to the board", id="close-draw")

    def on_mount(self) -> None:
        if self.current:
            self.query_one("#claim-current", Button).focus()
        elif self.intended:
            self.query_one("#draw-move", Select).focus()
        elif self.game.draw_offer is not None:
            self.query_one("#accept-draw", Button).focus()
        elif self.game.agreement_available:
            self.query_one("#offer-white", Button).focus()
        else:
            self.query_one("#close-draw", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        identifier = event.button.id
        if identifier == "close-draw":
            self.action_close()
        elif identifier == "claim-current":
            self.dismiss(DrawAction("claim"))
        elif identifier == "claim-intended":
            move = self.query_one("#draw-move", Select).value
            if isinstance(move, str):
                self.dismiss(DrawAction("claim", move=move))
        elif identifier in {"offer-white", "offer-black"}:
            self.dismiss(DrawAction("offer", color=identifier == "offer-white"))
        elif identifier in {"accept-draw", "decline-draw"}:
            self.dismiss(
                DrawAction(
                    "accept" if identifier == "accept-draw" else "decline",
                    color=not self.game.draw_offer,
                )
            )

    def action_close(self) -> None:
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


class HomeScreen(ModalScreen[str | None]):
    """The menu, shown at launch and whenever the player opens it. Returns the choice's name."""

    BINDINGS = [("escape,f12", "close", "Close")]

    def __init__(
        self,
        renderer: str,
        palette: ColorTheme,
        *,
        playing: bool = False,
        unfinished: tuple[Path, GameSession] | None = None,
    ) -> None:
        super().__init__()
        self.renderer, self.palette = renderer, palette
        self.playing, self.unfinished = playing, unfinished

    def _summary(self) -> str:
        assert self.unfinished is not None
        path, game = self.unfinished
        names = f"{game.players[True]} vs {game.players[False]}"
        lines = [f"{names}  ·  {game.format_label}  ·  {game.control.name}"]
        progress = f"{len(game.moves)} half-moves played, {game.side_to_move} to move"
        if game.control.timed:
            progress += f"  ·  White {game.clock_text(True)}, Black {game.clock_text(False)}"
        lines.append(progress)
        if game.clock.running:
            lines.append("The correspondence deadline is still running.")
            return "\n".join(lines)
        try:
            saved = datetime.fromtimestamp(path.stat().st_mtime)
            lines.append(f"Last saved {saved:%Y-%m-%d %H:%M}. It opens paused.")
        except OSError:
            pass
        return "\n".join(lines)

    def _options(self) -> list[Option]:
        rows = [
            ("new", "New game", "Two players, or against Stockfish"),
            ("load", "Load a game", "Your saves, archives, and PGN files"),
            ("theme", "Theme", self.palette.label),
            ("help", "Help", "Moves, clocks, and commands"),
            ("quit", "Quit", "Your game is saved"),
        ]
        if self.playing:
            rows.insert(0, ("back", "Back to the game", ""))
        elif self.unfinished is not None:
            rows.insert(0, ("resume", "Resume game", "Continue where you stopped"))
        options = []
        for name, label, note in rows:
            text = Text(f" {label:<20}", style="bold", no_wrap=True)
            text.append(note, Style(bold=False, dim=True))
            options.append(Option(text, id=name))
        return options

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog", id="home-dialog"):
            yield Picture(self.renderer, id="home-picture")
            yield Static("CHESS LINE INTERFACE", classes="dialog-eyebrow", id="home-title")
            if self.unfinished is not None:
                yield Static("You have an unfinished game.", classes="dialog-title")
                yield Static(self._summary(), id="resume-summary", markup=False)
            yield OptionList(*self._options(), id="home-menu")
            yield Static(
                f"Version {__version__}  ·  Up/Down and Enter, or click", classes="form-hint"
            )

    def on_mount(self) -> None:
        menu = self.query_one("#home-menu", OptionList)
        menu.highlighted = 0
        menu.focus()

    def on_resize(self) -> None:
        # The title is lettering in the picture, which color blocks are too coarse to show.
        images = self.renderer != "blocks"
        room = self.app.size.height >= 34
        picture = self.query_one("#home-picture", Picture)
        picture.display = room
        self.query_one("#home-title").display = not (room and images)
        self.call_after_refresh(self._draw)

    def _draw(self) -> None:
        picture = self.query_one("#home-picture", Picture)
        width, height = cell_pixels()
        size = picture.size.width * width, picture.size.height * height
        if picture.display and all(size) and (picture.image is None or picture.image.size != size):
            picture.show(title_picture(*size, self.palette, title=self.renderer != "blocks"))

    @on(OptionList.OptionSelected, "#home-menu")
    def choose(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self.dismiss(event.option.id)

    def action_close(self) -> None:
        self.dismiss(None)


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
