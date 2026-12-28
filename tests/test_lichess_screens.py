import chess
import httpx
import pytest
from fake_lichess import FakeLichess, game_full, game_state
from textual.widgets import Button, Input, OptionList, Select, Static

from chess_line_interface.app import ChessApp
from chess_line_interface.game import GameSession
from chess_line_interface.lichess import lobby as lobby_module
from chess_line_interface.lichess import puzzle_screen
from chess_line_interface.lichess.auth import TokenStore
from chess_line_interface.lichess.game_screen import OnlineGameScreen
from chess_line_interface.lichess.lobby import LichessScreen
from chess_line_interface.lichess.puzzle_screen import PuzzleScreen
from chess_line_interface.screens import ConfirmScreen, PromotionScreen
from chess_line_interface.time_controls import parse_control
from chess_line_interface.widgets import ChessBoard

EVENTS = "/api/stream/event"
GAME = "/api/board/game/stream/abcd1234"
PLAY = "/api/board/game/abcd1234"


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.delenv("LICHESS_TOKEN", raising=False)
    monkeypatch.setattr(lobby_module, "PAIRING_GRACE", 0)
    monkeypatch.setattr(puzzle_screen, "REPLY_DELAY", 0.01)


class Table:
    """The app with its Lichess dialog open against a fake server."""

    def __init__(self, tmp_path, *, signed_in=True):
        self.lichess = FakeLichess()
        self.tokens = TokenStore(tmp_path / "config")
        if signed_in:
            self.tokens.save("lip_test1234")
        self.app = ChessApp(
            GameSession(parse_control("untimed")), data_dir=tmp_path / "games", show_setup=False
        )
        self.opened = []

    def open(self, pilot):
        self.pilot = pilot
        self.lobby = LichessScreen(
            tokens=self.tokens,
            client=self.lichess.client(None),
            open_browser=lambda url: self.opened.append(url) or True,
        )
        self.app.push_screen(self.lobby, self.app._load_game)

    async def until(self, condition):
        for _ in range(200):
            await self.pilot.pause(0.01)
            if condition():
                return
        raise AssertionError("The expected state was not reached.")

    def text(self, selector):
        return str(self.app.screen.query_one(selector, Static).render())

    async def ready(self):
        await self.until(lambda: EVENTS in self.lichess.streams)

    async def start_game(self, full):
        self.lobby._open_game("abcd1234")
        await self.until(lambda: GAME in self.lichess.streams)
        self.lichess.stream(GAME).send(full)
        await self.until(lambda: self.app.screen.game is not None)
        return self.app.screen


async def enter(table, text):
    table.app.screen.query_one(Input).value = text
    await table.pilot.press("enter")
    await table.pilot.pause()


async def test_a_token_signs_in_is_saved_and_can_be_removed(tmp_path):
    table = Table(tmp_path, signed_in=False)
    async with table.app.run_test(size=(110, 44)) as pilot:
        table.open(pilot)
        await pilot.pause()
        assert table.lobby.query_one("#lichess-signed-out").display
        field = table.lobby.query_one("#lichess-token", Input)
        field.focus()
        field.value = "nonsense!"
        await pilot.press("enter")
        assert "not a Lichess token" in table.text("#lichess-status")
        field.value = "lip_abcdefgh"
        await pilot.press("enter")
        await table.ready()
        assert table.tokens.load() == "lip_abcdefgh"
        assert "Signed in as Sam" in table.text("#lichess-account")
        table.lobby.query_one("#sign-out", Button).press()
        await table.until(lambda: table.lobby.account is None)
        assert table.tokens.load() is None
        assert ("DELETE", "/api/token") in [request[:2] for request in table.lichess.requests]


async def test_browser_sign_in_from_the_dialog(tmp_path):
    table = Table(tmp_path, signed_in=False)
    table.lichess.answers["POST", "/api/token"] = {"access_token": "lio_browser1"}
    async with table.app.run_test(size=(110, 44)) as pilot:
        table.open(pilot)
        await pilot.pause()
        table.lobby.query_one("#sign-in", Button).press()
        await table.until(lambda: table.opened)
        query = httpx.URL(table.opened[0]).params
        async with httpx.AsyncClient(trust_env=False) as browser:
            await browser.get(query["redirect_uri"], params={"code": "ok", "state": query["state"]})
        await table.ready()
        assert table.tokens.load() == "lio_browser1"


async def test_an_expired_sign_in_is_forgotten_but_an_outage_is_not(tmp_path):
    table = Table(tmp_path)
    table.lichess.answers["GET", "/api/account"] = httpx.Response(503)
    async with table.app.run_test(size=(110, 44)) as pilot:
        table.open(pilot)
        await table.until(lambda: "having trouble" in table.text("#lichess-status"))
        assert table.tokens.load() == "lip_test1234"
        await pilot.press("escape")
        table.lichess.answers["GET", "/api/account"] = httpx.Response(401, json={})
        table.open(pilot)
        await table.until(lambda: "Sign in again" in table.text("#lichess-status"))
        assert table.tokens.load() is None


async def test_a_seek_opens_the_game_and_moves_reach_lichess(tmp_path):
    table = Table(tmp_path)
    async with table.app.run_test(size=(120, 44)) as pilot:
        table.open(pilot)
        await table.ready()
        events = table.lichess.stream(EVENTS)
        events.send({"type": "gameStart", "game": {"gameId": "old00000", "speed": "rapid"}})
        await table.until(lambda: table.lobby.games)
        assert table.app.screen is table.lobby  # An older game never opens by itself.
        table.lobby.query_one("#find-game", Button).press()
        await table.until(lambda: "/api/board/seek" in table.lichess.streams)
        assert table.lobby.query_one("#cancel-search").display
        events.send({"type": "gameStart", "game": {"gameId": "abcd1234", "speed": "rapid"}})
        await table.until(lambda: GAME in table.lichess.streams)
        table.lichess.stream("/api/board/seek").end()
        screen = table.app.screen
        assert isinstance(screen, OnlineGameScreen)
        stream = table.lichess.stream(GAME)
        stream.send(game_full("e2e4"))
        await table.until(lambda: screen.game is not None)
        assert screen.flipped and screen.game.color == chess.BLACK
        await enter(table, "e5")
        await table.until(lambda: table.lichess.sent(f"{PLAY}/move/e7e5"))
        assert screen.current_board().piece_at(chess.E5)
        await enter(table, "d5")
        assert "still being sent" in table.text(".online-message")
        stream.send(game_state("e2e4 e7e5"))
        await table.until(lambda: screen.pending is None and len(screen.game.moves) == 2)
        await enter(table, "d5")
        assert "opponent's turn" in table.text(".online-message")
        assert not table.app.game.moves  # The local game is untouched.


async def test_a_refused_move_is_put_back(tmp_path):
    table = Table(tmp_path)
    table.lichess.answers["POST", f"{PLAY}/move/e2e4"] = httpx.Response(
        400, json={"error": "Not your turn, or game already over"}
    )
    async with table.app.run_test(size=(120, 44)) as pilot:
        table.open(pilot)
        await table.ready()
        screen = await table.start_game(game_full(me="white"))
        await enter(table, "e4")
        await table.until(lambda: screen.pending is None)
        assert "already over" in table.text(".online-message")
        assert screen.current_board().fen() == chess.STARTING_FEN


async def test_the_mouse_moves_and_promotes(tmp_path):
    table = Table(tmp_path)
    fen = "7k/P7/8/8/8/8/8/7K w - - 0 1"
    async with table.app.run_test(size=(120, 44)) as pilot:
        table.open(pilot)
        await table.ready()
        screen = await table.start_game(game_full(me="white", initialFen=fen))
        board = screen.query_one(ChessBoard)
        for square in (chess.A7, chess.A8):
            board.post_message(ChessBoard.SquareChosen(square))
            await pilot.pause()
        assert isinstance(table.app.screen, PromotionScreen)
        await pilot.press("n")
        await table.until(lambda: table.lichess.sent(f"{PLAY}/move/a7a8n"))


async def test_a_lost_connection_blocks_moves_then_recovers(tmp_path):
    table = Table(tmp_path)
    async with table.app.run_test(size=(120, 44)) as pilot:
        table.open(pilot)
        await table.ready()
        screen = await table.start_game(game_full(me="white"))
        table.lichess.stream(GAME).drop()
        await table.until(lambda: len(table.lichess.streams[GAME]) == 2)
        await enter(table, "e4")
        assert "Reconnecting" in table.text(".online-message")
        table.lichess.stream(GAME).send(game_full("d2d4 d7d5", me="white"))
        await table.until(lambda: screen.connected)
        assert len(screen.game.moves) == 2


async def test_draws_resignation_and_review(tmp_path):
    table = Table(tmp_path)
    async with table.app.run_test(size=(120, 44)) as pilot:
        table.open(pilot)
        await table.ready()
        screen = await table.start_game(game_full("e2e4 e7e5"))
        stream = table.lichess.stream(GAME)
        stream.send(game_state("e2e4 e7e5", wdraw=True))
        await table.until(lambda: screen.query_one("#online-decline").display)
        assert str(screen.query_one("#online-draw", Button).label) == "Accept"
        screen.query_one("#online-decline", Button).press()
        await table.until(lambda: table.lichess.sent(f"{PLAY}/draw/no"))
        await enter(table, "/resign")
        assert isinstance(table.app.screen, ConfirmScreen)
        await pilot.click("#confirm-yes")
        await table.until(lambda: table.lichess.sent(f"{PLAY}/resign"))
        stream.send(game_state("e2e4 e7e5", status="resign", winner="white"))
        stream.end()
        await table.until(lambda: screen.game.over)
        table.lichess.stream(EVENTS).send(
            {"type": "gameFinish", "game": {"gameId": "abcd1234", "ratingDiff": -6}}
        )
        await table.until(lambda: "Rating -6" in table.text(".online-message"))
        screen.query_one("#online-review", Button).press()
        await table.until(lambda: table.app.game.moves)
        assert [move.san for move in table.app.game.moves] == ["e4", "e5"]
        assert len(table.lichess.streams[GAME]) == 1  # A finished game is not reconnected.


async def test_leaving_or_quitting_a_running_game_asks_first(tmp_path):
    table = Table(tmp_path)
    async with table.app.run_test(size=(120, 44)) as pilot:
        table.open(pilot)
        await table.ready()
        screen = await table.start_game(game_full("e2e4 e7e5"))
        for key in ("escape", "ctrl+q"):
            await pilot.press(key)
            await pilot.pause()
            assert isinstance(table.app.screen, ConfirmScreen), key
            await pilot.click("#confirm-no")
            await pilot.pause()
            assert table.app.screen is screen
        assert not table.app._quit_requested
        await pilot.press("ctrl+q")
        await pilot.pause()
        await pilot.click("#confirm-yes")
        await pilot.pause()
        assert table.app._quit_requested


async def test_incoming_challenges_can_be_accepted(tmp_path):
    table = Table(tmp_path)
    challenge = {
        "id": "abcd1234",
        "challenger": {"id": "ann", "name": "Ann", "rating": 1400},
        "variant": {"key": "standard", "name": "Standard"},
        "timeControl": {"type": "clock", "show": "10+0"},
        "rated": False,
    }
    async with table.app.run_test(size=(120, 44)) as pilot:
        table.open(pilot)
        await table.ready()
        table.lichess.stream(EVENTS).send({"type": "challenge", "challenge": challenge})
        await table.until(lambda: table.lobby.challenges)
        games = table.lobby.query_one("#lichess-games", OptionList)
        assert "Ann (1400)" in str(games.get_option_at_index(0).prompt)
        games.focus()
        games.highlighted = 0
        await pilot.press("enter")
        await pilot.pause()
        await pilot.click("#challenge-accept")
        await table.until(lambda: GAME in table.lichess.streams)
        assert table.lichess.sent("/api/challenge/abcd1234/accept") == [{}]


async def test_cancelling_a_challenge_withdraws_it(tmp_path):
    table = Table(tmp_path)
    async with table.app.run_test(size=(120, 44)) as pilot:
        table.open(pilot)
        await table.ready()
        table.lobby.query_one("#online-opponent", Select).value = "friend"
        await pilot.pause()
        table.lobby.query_one("#friend-name", Input).value = "Ann"
        table.lobby.query_one("#find-game", Button).press()
        await table.until(lambda: "/api/challenge/Ann" in table.lichess.streams)
        table.lichess.stream("/api/challenge/Ann").send({"id": "abcd1234"})
        await table.until(lambda: "Waiting" in table.text("#lichess-status"))
        table.lobby.query_one("#cancel-search", Button).press()
        await table.until(lambda: table.lichess.sent("/api/challenge/abcd1234/cancel"))
        assert table.lichess.stream("/api/challenge/Ann").closed
        assert not table.lobby.query_one("#find-game", Button).disabled


async def test_playing_the_lichess_computer(tmp_path):
    table = Table(tmp_path)
    table.lichess.answers["POST", "/api/challenge/ai"] = {"id": "abcd1234"}
    async with table.app.run_test(size=(120, 44)) as pilot:
        table.open(pilot)
        await table.ready()
        table.lobby.query_one("#online-time", Select).value = "3+2"
        await pilot.pause()
        assert table.lobby.query_one("#find-game", Button).disabled  # Too fast for strangers.
        table.lobby.query_one("#online-opponent", Select).value = "computer"
        await pilot.pause()
        table.lobby.query_one("#find-game", Button).press()
        await table.until(lambda: GAME in table.lichess.streams)
        assert table.lichess.sent("/api/challenge/ai")[0]["level"] == "3"


async def test_puzzles_need_no_account(tmp_path):
    table = Table(tmp_path, signed_in=False)
    async with table.app.run_test(size=(120, 44)) as pilot:
        table.open(pilot)
        await pilot.pause()
        await pilot.click("#open-puzzles")
        await table.until(lambda: getattr(table.app.screen, "puzzle", None))
        screen = table.app.screen
        assert screen.flipped
        await enter(table, "Kg7")
        await table.until(lambda: screen.puzzle.step == 2)
        await enter(table, "Qxe5+")
        assert screen.puzzle.solved and (screen.solved, screen.streak) == (1, 1)
        assert not table.app.game.moves
        await pilot.press("f4")
        await table.until(lambda: not screen.puzzle.solved)
        await enter(table, "Qe6+")
        assert "not the best move" in table.text(".online-message")
        await pilot.press("f2")
        assert screen.query_one(ChessBoard).selected == chess.G8
        await pilot.press("f3")
        await table.until(lambda: screen.puzzle.step == 2)
        await pilot.press("f3")
        assert screen.puzzle.solved
        assert (screen.solved, screen.attempted, screen.streak) == (1, 2, 0)


async def test_puzzles_can_be_retried_without_a_connection(tmp_path):
    table = Table(tmp_path, signed_in=False)
    table.lichess.answers["GET", "/api/puzzle/daily"] = httpx.ConnectError("offline")
    async with table.app.run_test(size=(120, 44)) as pilot:
        table.open(pilot)
        await pilot.pause()
        await pilot.click("#open-daily")
        await table.until(lambda: "Could not reach Lichess" in table.text(".online-message"))
        await pilot.press("f4")
        await table.until(lambda: table.app.screen.puzzle)


@pytest.mark.parametrize("size", [(80, 24), (100, 38), (120, 44)])
async def test_online_boards_fit_the_terminal(tmp_path, size):
    table = Table(tmp_path)
    async with table.app.run_test(size=size) as pilot:
        table.open(pilot)
        await table.ready()
        screen = await table.start_game(game_full("e2e4 e7e5"))
        await pilot.pause()
        board, side = screen.query_one(ChessBoard).region, screen.query_one(".online-side").region
        assert board.x >= 0 and board.right <= side.x and side.right <= size[0]
        assert board.bottom <= screen.query_one(Input).region.y
        for name in ("#online-draw", "#online-takeback", "#online-resign"):
            region = screen.query_one(name).region
            assert region.width and region.right <= size[0]


async def test_f9_pauses_the_local_game_and_opens_the_dialog(tmp_path, monkeypatch):
    monkeypatch.setattr(lobby_module, "TokenStore", lambda: TokenStore(tmp_path / "config"))
    app = ChessApp(GameSession(parse_control("3+2")), data_dir=tmp_path, show_setup=False)
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2")
        assert app.game.clock.running
        app.analyzing = True
        await pilot.press("f9")
        await pilot.pause()
        assert isinstance(app.screen, LichessScreen)
        assert not app.game.clock.running and not app.analyzing
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1


async def test_the_puzzle_command_opens_puzzles(tmp_path, monkeypatch):
    fake = FakeLichess()
    monkeypatch.setattr(lobby_module, "TokenStore", lambda: TokenStore(tmp_path / "config"))
    monkeypatch.setattr(lobby_module, "LichessClient", lambda: fake.client(None))
    app = ChessApp(GameSession(parse_control("untimed")), data_dir=tmp_path, show_setup=False)
    async with app.run_test(size=(120, 44)) as pilot:
        app.run_command("puzzles")
        for _ in range(3):
            await pilot.pause()
        assert isinstance(app.screen, PuzzleScreen)
