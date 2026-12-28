"""The Lichess dialog: sign in, find a game, answer challenges, or open puzzles."""

from __future__ import annotations

import asyncio
import os
import sys
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rich.style import Style
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, OptionList, Select, Static
from textual.widgets.option_list import Option
from textual.worker import Worker

from .auth import TOKEN_PAGE, TOKEN_VARIABLE, BrowserSignIn, TokenStore, check_token
from .client import TIME_CHOICES, LichessClient, LichessError, TimeChoice
from .game import SUPPORTED_VARIANTS
from .game_screen import OnlineGameScreen
from .puzzle_screen import PuzzleScreen

# How long a game may take to appear after Lichess closes an accepted seek.
PAIRING_GRACE = 4.0


def open_in_browser(url: str) -> bool:
    """Open a graphical browser. A text browser would take over this terminal."""
    if (
        sys.platform.startswith("linux")
        and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
        and "WSL_DISTRO_NAME" not in os.environ
    ):
        return False
    try:
        return webbrowser.open(url)
    except (webbrowser.Error, OSError):
        return False


def challenge_time(challenge: dict[str, Any]) -> str:
    control = challenge.get("timeControl") or {}
    if control.get("type") == "clock":
        return str(control.get("show") or "Live")
    if control.get("type") == "correspondence":
        return f"{control.get('daysPerTurn')} days per move"
    return "Unlimited"


class ChallengeScreen(ModalScreen[bool | None]):
    BINDINGS = [("escape", "later", "Not now")]

    def __init__(self, summary: str) -> None:
        super().__init__()
        self.summary = summary

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static("CHALLENGE", classes="dialog-eyebrow")
            yield Static(self.summary, classes="dialog-title", markup=False)
            with Horizontal(classes="dialog-buttons"):
                yield Button("Accept", variant="primary", id="challenge-accept")
                yield Button("Decline", id="challenge-decline")
                yield Button("Not now", id="challenge-later")

    @on(Button.Pressed)
    def _answer(self, event: Button.Pressed) -> None:
        event.stop()
        answers = {"challenge-accept": True, "challenge-decline": False}
        self.dismiss(answers.get(event.button.id or ""))

    def action_later(self) -> None:
        self.dismiss(None)


class LichessScreen(ModalScreen[Path | None]):
    """Dismisses with a PGN file when the player wants to review a finished game."""

    DEFAULT_CSS = """
    LichessScreen #lichess-puzzles,
    LichessScreen #lichess-account-row {
        height: 3;
        margin: 0 0 1 0;
    }
    LichessScreen #lichess-puzzles Button { margin-right: 1; }
    LichessScreen #lichess-account { width: 1fr; height: 3; content-align-vertical: middle; }
    LichessScreen #lichess-signed-out, LichessScreen #lichess-signed-in { height: auto; }
    LichessScreen #lichess-sign-in-row { height: 3; margin-bottom: 1; }
    LichessScreen #lichess-sign-in-row Button { margin-right: 1; }
    LichessScreen #lichess-link { height: auto; margin-bottom: 1; }
    LichessScreen .form-row { height: 5; }
    LichessScreen #lichess-status { height: auto; min-height: 1; color: $accent; margin-bottom: 1; }
    LichessScreen #lichess-status.lichess-error { color: $error; }
    LichessScreen #lichess-games { height: auto; max-height: 8; margin-bottom: 1; }
    """
    BINDINGS = [("escape", "close", "Close")]

    def __init__(
        self,
        *,
        open_puzzles: bool = False,
        tokens: TokenStore | None = None,
        client: LichessClient | None = None,
        open_browser: Callable[[str], bool] = open_in_browser,
    ) -> None:
        super().__init__()
        self.tokens = tokens or TokenStore()
        self.client = client or LichessClient()
        self.open_browser = open_browser
        self.open_puzzles = open_puzzles
        self.account: dict[str, Any] | None = None
        self.games: dict[str, dict[str, Any]] = {}
        self.challenges: dict[str, dict[str, Any]] = {}
        self._seen: set[str] = set()
        self._expected: set[str] = set()
        self._seeking = False
        self._search: Worker[None] | None = None
        self._sign_in_url = ""

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="dialog", id="lichess-dialog"):
            yield Static("LICHESS", classes="dialog-eyebrow")
            yield Static("Solve puzzles, or play real people.", classes="dialog-title")
            yield Static("", id="lichess-status", markup=False)
            with Horizontal(id="lichess-puzzles"):
                yield Button("Practice puzzles", variant="primary", id="open-puzzles")
                yield Button("Puzzle of the day", id="open-daily")
                yield Button("Close", id="close-lichess")
            with Horizontal(id="lichess-account-row"):
                yield Static("", id="lichess-account", markup=False)
                yield Button("Sign out", id="sign-out")
            with Vertical(id="lichess-signed-out"):
                with Horizontal(id="lichess-sign-in-row"):
                    yield Button("Sign in with your browser", variant="primary", id="sign-in")
                    yield Button("Copy link", id="copy-link")
                yield Static("", id="lichess-link")
                yield Label("Or paste a personal access token")
                yield Input(password=True, id="lichess-token", placeholder="lip_...")
            with Vertical(id="lichess-signed-in"):
                yield Label("Your games and challenges", id="lichess-games-label")
                yield OptionList(id="lichess-games")
                with Horizontal(classes="form-row"):
                    with Vertical():
                        yield Label("Opponent")
                        yield Select(
                            [
                                ("Anyone", "anyone"),
                                ("A player I choose", "friend"),
                                ("Lichess computer", "computer"),
                            ],
                            value="anyone",
                            allow_blank=False,
                            id="online-opponent",
                        )
                    with Vertical(id="friend-field"):
                        yield Label("Lichess username")
                        yield Input(id="friend-name", max_length=30)
                    with Vertical(id="level-field"):
                        yield Label("Computer level")
                        yield Select(
                            [(f"Level {level}", level) for level in range(1, 9)],
                            value=3,
                            allow_blank=False,
                            id="computer-level",
                        )
                with Horizontal(classes="form-row"):
                    with Vertical():
                        yield Label("Time")
                        yield Select(
                            [(choice.label, choice.id) for choice in TIME_CHOICES],
                            value=TIME_CHOICES[0].id,
                            allow_blank=False,
                            id="online-time",
                        )
                    with Vertical():
                        yield Label("Game")
                        yield Select(
                            [
                                ("Standard, casual", "standard"),
                                ("Standard, rated", "standard rated"),
                                ("Chess960, casual", "chess960"),
                                ("Chess960, rated", "chess960 rated"),
                            ],
                            value="standard",
                            allow_blank=False,
                            id="online-kind",
                        )
                with Horizontal(classes="dialog-buttons"):
                    yield Button("Find a game", variant="primary", id="find-game")
                    yield Button("Cancel search", id="cancel-search")

    def on_mount(self) -> None:
        self.query_one("#copy-link").display = False
        self._show_account()
        self._update_form()
        self.query_one("#open-puzzles", Button).focus()
        token = self.tokens.load()
        if token:
            self.say("Signing in to Lichess...")
            self.run_worker(self._use_token(token, save=False), group="account", exclusive=True)
        if self.open_puzzles:
            self.call_after_refresh(self._open_puzzles)

    async def on_unmount(self) -> None:
        await self.client.close()

    def say(self, message: str, *, error: bool = False) -> None:
        if self.is_running:
            status = self.query_one("#lichess-status", Static)
            status.set_class(error, "lichess-error")
            status.update(Text(message))

    # Account

    def _show_account(self) -> None:
        signed_in = self.account is not None
        self.query_one("#lichess-signed-out").display = not signed_in
        self.query_one("#lichess-signed-in").display = signed_in
        self.query_one("#sign-out").display = signed_in
        self.query_one("#lichess-account", Static).update(
            f"Signed in as {self.account['username']}"
            if self.account
            else "Sign in with a free Lichess account to play online."
        )
        self._show_games()

    async def _use_token(self, token: str, *, save: bool) -> None:
        self.client.token = token
        try:
            account = await self.client.account()
            if not account.get("id") or not account.get("username"):
                raise LichessError("Lichess sent an answer this app could not read.")
        except LichessError as exc:
            self.client.token = None
            if exc.status == 401 and not save and not self.tokens.from_environment:
                self.tokens.clear()
            self.say(str(exc), error=True)
            return
        message = "Choose an opponent and a time, then find a game."
        if save:
            try:
                self.tokens.save(token)
            except (OSError, ValueError) as exc:
                message = f"Signed in for now, but the sign-in could not be saved: {exc}"
        self.account = account
        self._show_account()
        self._update_form()
        self.say(message)
        self.run_worker(self._follow_events(), group="events", exclusive=True)

    async def _browser_sign_in(self) -> None:
        link = self.query_one("#lichess-link", Static)
        copy = self.query_one("#copy-link", Button)
        try:
            async with BrowserSignIn(self.client.base_url) as attempt:
                self._sign_in_url = attempt.url
                copy.display = True
                link.update(Text("Sign-in page", Style(link=attempt.url, underline=True)))
                opened = await asyncio.to_thread(self.open_browser, attempt.url)
                self.say(
                    "Approve the sign-in in your browser, then come back here."
                    if opened
                    else "Open the sign-in page on this computer: use Copy link, then paste it "
                    "into a browser. If that is not possible, paste a token instead."
                )
                token = await attempt.finish(self.client)
        except LichessError as exc:
            self.say(str(exc), error=True)
            return
        except OSError as exc:
            self.say(f"Could not start the sign-in: {exc}", error=True)
            return
        finally:
            self._sign_in_url = ""
            if self.is_running:
                copy.display = False
                link.update("")
        await self._use_token(token, save=True)

    async def _sign_out(self) -> None:
        self._cancel_search()
        self.workers.cancel_group(self, "events")
        problem = ""
        if not self.tokens.from_environment:
            try:
                await self.client.revoke()
            except LichessError as exc:
                if exc.status != 401:
                    problem = " Lichess could not be told; you can revoke it in your settings."
            try:
                self.tokens.clear()
            except OSError as exc:
                problem = f" The saved sign-in could not be deleted: {exc}"
        else:
            problem = f" {TOKEN_VARIABLE} is set and signs you in next time."
        self.client.token = None
        self.account = None
        self.games.clear()
        self.challenges.clear()
        self._show_account()
        self.say("Signed out." + problem)

    @on(Input.Submitted, "#lichess-token")
    def _token_entered(self, event: Input.Submitted) -> None:
        event.stop()
        try:
            token = check_token(event.value)
        except ValueError as exc:
            self.say(f"{exc} {TOKEN_PAGE}", error=True)
            return
        event.input.value = ""
        self.say("Signing in to Lichess...")
        self.run_worker(self._use_token(token, save=True), group="account", exclusive=True)

    # Events from Lichess

    async def _follow_events(self) -> None:
        def opened() -> None:
            # Lichess repeats every current game and challenge when the stream opens.
            self.games.clear()
            self.challenges.clear()
            self._show_games()

        def lost(problem: LichessError) -> None:
            self.say(f"{problem} Reconnecting...", error=True)

        try:
            async for event in self.client.events(on_open=opened, on_lost=lost):
                self._receive(event)
        except LichessError as exc:
            self.say(str(exc), error=True)

    def _receive(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        game, challenge = event.get("game"), event.get("challenge")
        if kind in {"gameStart", "gameFinish"} and isinstance(game, dict):
            game_id = str(game.get("gameId") or game.get("id") or "")
            if kind == "gameStart":
                self.games[game_id] = game
                wanted = game_id in self._expected or (
                    self._seeking
                    and game_id not in self._seen
                    and game.get("speed") != "correspondence"
                )
                new = game_id not in self._seen
                self._seen.add(game_id)
                if wanted:
                    self._open_game(game_id)
                elif new and game.get("speed") != "correspondence":
                    self.say("You have a live game in progress. Choose it from the list.")
            else:
                self.games.pop(game_id, None)
                screen = self.app.screen
                change = game.get("ratingDiff")
                if (
                    isinstance(screen, OnlineGameScreen)
                    and screen.game_id == game_id
                    and isinstance(change, int)
                ):
                    screen.rating_change(change)
        elif isinstance(challenge, dict):
            challenge_id = str(challenge.get("id", ""))
            challenger = challenge.get("challenger") or {}
            incoming = self.account is not None and challenger.get("id") != self.account["id"]
            if kind == "challenge" and incoming:
                challenge["playable"] = (event.get("compat") or {}).get("board", True)
                self.challenges[challenge_id] = challenge
                self.app.bell()
                if not self.is_current:
                    self.app.notify(f"{challenger.get('name', 'A player')} challenges you.")
            else:
                self.challenges.pop(challenge_id, None)
                if kind == "challengeDeclined" and not incoming:
                    reason = challenge.get("declineReason") or "Your challenge was declined."
                    self.say(str(reason))
        self._show_games()

    def _challenge_summary(self, challenge: dict[str, Any]) -> str:
        player = challenge.get("challenger") or {}
        rating = f" ({player['rating']})" if player.get("rating") else ""
        variant = (challenge.get("variant") or {}).get("name", "Standard")
        rated = "Rated" if challenge.get("rated") else "Casual"
        name = player.get("name", "Anonymous")
        return f"{name}{rating}  ·  {variant}  ·  {challenge_time(challenge)}  ·  {rated}"

    def _show_games(self) -> None:
        if not self.is_running:
            return
        options = [
            Option(Text(f"Challenge  {self._challenge_summary(item)}"), id=f"challenge:{key}")
            for key, item in self.challenges.items()
        ]
        for key, game in self.games.items():
            opponent = (game.get("opponent") or {}).get("username", "Opponent")
            turn = "Your move" if game.get("isMyTurn") else "Their move"
            speed = str(game.get("speed", "")).capitalize()
            options.append(Option(Text(f"{turn}  {opponent}  ·  {speed}"), id=f"game:{key}"))
        widget = self.query_one("#lichess-games", OptionList)
        widget.set_options(options)
        widget.display = self.query_one("#lichess-games-label").display = bool(options)

    @on(OptionList.OptionSelected, "#lichess-games")
    def _choose_game(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        kind, _, key = (event.option.id or "").partition(":")
        if kind == "game":
            self._open_game(key)
            return
        challenge = self.challenges.get(key)
        if challenge is None:
            return
        variant = (challenge.get("variant") or {}).get("key", "standard")
        if not challenge["playable"] or variant not in SUPPORTED_VARIANTS:
            self.say("This kind of game can only be played on lichess.org.", error=True)
            return

        def answered(accept: bool | None) -> None:
            if accept is not None:
                self.run_worker(self._answer(key, accept), group="answer")

        self.app.push_screen(ChallengeScreen(self._challenge_summary(challenge)), answered)

    async def _answer(self, challenge_id: str, accept: bool) -> None:
        if accept:
            self._expected.add(challenge_id)
        try:
            await self.client.answer_challenge(challenge_id, accept=accept)
        except LichessError as exc:
            self._expected.discard(challenge_id)
            self.say(str(exc), error=True)
            return
        self.challenges.pop(challenge_id, None)
        self._show_games()
        if accept:
            self._open_game(challenge_id)

    # Finding a game

    def _time(self) -> TimeChoice:
        chosen = self.query_one("#online-time", Select).value
        return next(choice for choice in TIME_CHOICES if choice.id == chosen)

    @on(Select.Changed)
    def _form_changed(self, event: Select.Changed) -> None:
        event.stop()
        self._update_form()

    def _update_form(self) -> None:
        opponent = self.query_one("#online-opponent", Select).value
        self.query_one("#friend-field").display = opponent == "friend"
        self.query_one("#level-field").display = opponent == "computer"
        searching = self._search is not None
        blocked = opponent == "anyone" and not self._time().open_to_strangers
        find = self.query_one("#find-game", Button)
        find.disabled = searching or blocked
        find.label = "Find a game" if opponent == "anyone" else "Start a game"
        if opponent == "friend":
            find.label = "Send challenge"
        self.query_one("#cancel-search").display = searching
        if blocked and self.account and not searching:
            self.say("Lichess pairs strangers from other apps at Rapid or slower: pick 10+0 or up.")

    @on(Input.Submitted, "#friend-name")
    def _friend_entered(self, event: Input.Submitted) -> None:
        event.stop()
        self._start_search()

    def _start_search(self) -> None:
        if self._search is not None or self.account is None:
            return
        opponent = str(self.query_one("#online-opponent", Select).value)
        name = self.query_one("#friend-name", Input).value.strip().lstrip("@")
        if opponent == "friend" and not name:
            self.say("Enter your opponent's Lichess username.", error=True)
            self.query_one("#friend-name", Input).focus()
            return
        variant, _, rated = str(self.query_one("#online-kind", Select).value).partition(" ")
        self._search = self.run_worker(
            self._find(opponent, name, self._time(), variant, bool(rated)), group="search"
        )
        self._update_form()

    async def _find(
        self, opponent: str, name: str, time: TimeChoice, variant: str, rated: bool
    ) -> None:
        challenge_id = ""

        def created(identifier: str) -> None:
            nonlocal challenge_id
            challenge_id = identifier
            if not time.days:
                self._expected.add(identifier)
            self.say(f"Challenge sent to {name}. Waiting for an answer...")

        try:
            if opponent == "computer":
                level = self.query_one("#computer-level", Select).value
                self.say("Starting the game...")
                self._open_game(await self.client.challenge_ai(int(level), time, variant=variant))
                self.say("")
            elif opponent == "friend":
                self.say(f"Challenging {name}...")
                result = await self.client.challenge(
                    name, time, rated=rated, variant=variant, on_created=created
                )
                if result == "accepted":
                    self._open_game(challenge_id)
                    self.say("")
                elif result == "sent":
                    self.say(f"Challenge sent. The game appears here once {name} accepts.")
                elif result == "declined":
                    self.say(f"{name} declined the challenge.")
                else:
                    self.say(f"{name} did not answer.")
            elif time.days:
                await self.client.seek(time, rated=rated, variant=variant)
                self.say("Your game is listed on Lichess. It appears here once someone joins.")
            else:
                self.say(f"Looking for an opponent at {time.label}... You can solve puzzles.")
                self._seeking = True
                known = set(self._seen)
                await self.client.seek(time, rated=rated, variant=variant)
                await asyncio.sleep(PAIRING_GRACE)
                if self._seen == known:
                    self.say("Nobody joined this time. Try again, or pick another time.")
                else:
                    self.say("")
        except LichessError as exc:
            self.say(str(exc), error=True)
        except asyncio.CancelledError:
            if challenge_id:
                self._expected.discard(challenge_id)
                if self.is_running:
                    self.run_worker(self._withdraw(challenge_id), group="answer")
            raise
        finally:
            self._seeking = False
            self._search = None
            if self.is_running:
                self._update_form()

    async def _withdraw(self, challenge_id: str) -> None:
        try:
            await self.client.cancel_challenge(challenge_id)
        except LichessError:
            pass  # An unanswered live challenge expires by itself within seconds.

    def _cancel_search(self) -> None:
        if self._search is not None:
            self._search.cancel()
            self.say("Search cancelled.")

    # Opening other screens

    def _open_puzzles(self, *, daily: bool = False) -> None:
        self.app.push_screen(PuzzleScreen(self.client, daily=daily))

    def _open_game(self, game_id: str) -> None:
        if self.account is None or not game_id:
            return
        top = self.app.screen
        if isinstance(top, OnlineGameScreen):
            if top.game_id != game_id:
                self.app.notify("Another game started. Find it in the Lichess dialog.")
            return
        if isinstance(top, PuzzleScreen):
            top.dismiss(None)
        self._seen.add(game_id)
        self._expected.discard(game_id)

        def closed(path: Path | None) -> None:
            if path is not None:
                self.dismiss(path)

        self.app.push_screen(
            OnlineGameScreen(self.client, game_id, str(self.account["id"])), closed
        )

    @on(Button.Pressed)
    def _button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        button = event.button.id
        if button == "open-puzzles":
            self._open_puzzles()
        elif button == "open-daily":
            self._open_puzzles(daily=True)
        elif button == "sign-in":
            self.run_worker(self._browser_sign_in(), group="account", exclusive=True)
        elif button == "copy-link":
            self.app.copy_to_clipboard(self._sign_in_url)
            self.say("Link copied. Open it in a browser on this computer.")
        elif button == "sign-out":
            self.run_worker(self._sign_out(), group="account", exclusive=True)
        elif button == "find-game":
            self._start_search()
        elif button == "cancel-search":
            self._cancel_search()
        elif button == "close-lichess":
            self.action_close()

    def action_close(self) -> None:
        self.dismiss(None)
