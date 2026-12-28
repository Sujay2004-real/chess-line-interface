import asyncio
import os
import sys
from urllib.parse import parse_qs, urlsplit

import chess
import httpx
import pytest
from fake_lichess import PUZZLE, FakeLichess, game_full, game_state

from chess_line_interface.game import GameSession
from chess_line_interface.lichess.auth import BrowserSignIn, TokenStore, config_directory
from chess_line_interface.lichess.client import TIME_CHOICES, LichessError, TimeChoice
from chess_line_interface.lichess.game import OnlineGame
from chess_line_interface.lichess.puzzles import Puzzle


@pytest.fixture
def lichess():
    return FakeLichess()


# Client


async def test_requests_identify_the_app_and_carry_the_token(lichess):
    client = lichess.client()
    await client.account()
    headers = lichess.requests[0][3]
    assert headers["user-agent"].startswith("chess-line-interface/")
    assert headers["authorization"] == "Bearer lip_test1234"
    anonymous = lichess.client(None)
    await anonymous.daily_puzzle()
    assert "authorization" not in lichess.requests[1][3]


@pytest.mark.parametrize(
    ("status", "body", "message", "permanent"),
    [
        (400, {"error": "Not your turn"}, "Lichess: Not your turn", True),
        (400, {"error": {"time": ["Too fast"]}}, "Lichess: time: Too fast", True),
        (401, {"error": "No such token"}, "Sign in again", True),
        (429, {}, "Wait a minute", False),
        (502, {}, "having trouble", False),
    ],
)
async def test_failures_are_explained(lichess, status, body, message, permanent):
    lichess.answers["GET", "/api/account"] = httpx.Response(status, json=body)
    with pytest.raises(LichessError, match=message) as caught:
        await lichess.client().account()
    assert caught.value.permanent is permanent


async def test_an_unreachable_or_unreadable_server_is_explained(lichess):
    lichess.answers["GET", "/api/account"] = httpx.ConnectError("no route")
    with pytest.raises(LichessError, match="Could not reach"):
        await lichess.client().account()
    lichess.answers["GET", "/api/account"] = httpx.Response(200, text="<html>")
    with pytest.raises(LichessError, match="could not read"):
        await lichess.client().account()


async def test_a_dropped_stream_reconnects_and_a_refused_one_does_not(lichess):
    client = lichess.client()
    lost = []
    events = client.events(on_lost=lost.append)
    first = asyncio.create_task(anext(events))
    await asyncio.sleep(0.01)
    lichess.stream("/api/stream/event").send({"type": "one"})
    assert (await first)["type"] == "one"
    second = asyncio.create_task(anext(events))
    lichess.stream("/api/stream/event").drop()
    await asyncio.sleep(0.01)
    assert len(lichess.streams["/api/stream/event"]) == 2
    assert len(lost) == 1 and lichess.delays == [1.0]
    lichess.answers["GET", "/api/stream/event"] = httpx.Response(401, json={})
    lichess.stream("/api/stream/event").end()
    with pytest.raises(LichessError, match="Sign in again"):
        await second


async def test_a_rate_limited_stream_waits_a_full_minute(lichess):
    lichess.answers["GET", "/api/stream/event"] = httpx.Response(429, json={})
    task = asyncio.create_task(anext(lichess.client().events()))
    await asyncio.sleep(0.01)
    task.cancel()
    assert lichess.delays[0] == 60


async def test_cancelling_a_seek_closes_its_connection(lichess):
    task = asyncio.create_task(lichess.client().seek(TimeChoice(10, 5), rated=True))
    await asyncio.sleep(0.01)
    assert lichess.sent("/api/board/seek") == [
        {"rated": "true", "variant": "standard", "time": "10", "increment": "5"}
    ]
    stream = lichess.stream("/api/board/seek")
    assert not stream.closed
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert stream.closed


async def test_a_live_challenge_reports_its_answer(lichess):
    created = []
    task = asyncio.create_task(
        lichess.client().challenge("Ann", TimeChoice(3, 2), on_created=created.append)
    )
    await asyncio.sleep(0.01)
    form = lichess.sent("/api/challenge/Ann")[0]
    assert (form["clock.limit"], form["clock.increment"]) == ("180", "2")
    stream = lichess.stream("/api/challenge/Ann")
    stream.send({"id": "abcd1234"})
    stream.send({"done": "declined"})
    assert await task == "declined"
    assert created == ["abcd1234"]


def test_only_rapid_and_slower_times_are_offered_to_strangers():
    speeds = {choice.id: choice.speed for choice in TIME_CHOICES}
    assert speeds["3+2"] == speeds["5+3"] == "Blitz"
    assert speeds["10+0"] == speeds["15+10"] == "Rapid"
    assert speeds["30+0"] == "Classical"
    assert not TimeChoice(5, 3).open_to_strangers
    assert TimeChoice(10, 0).open_to_strangers and TimeChoice(days=3).open_to_strangers


# Sign-in


async def visit(uri, query):
    async with httpx.AsyncClient(trust_env=False) as browser:
        return await browser.get(uri, params=query)


async def test_browser_sign_in_checks_the_state_and_trades_the_code(lichess):
    lichess.answers["POST", "/api/token"] = {"access_token": "lio_secret99"}
    async with BrowserSignIn() as attempt:
        query = {key: value[0] for key, value in parse_qs(urlsplit(attempt.url).query).items()}
        assert query["code_challenge_method"] == "S256"
        assert attempt.verifier not in attempt.url
        waiting = asyncio.create_task(attempt.finish(lichess.client(None)))
        forged = await visit(attempt.redirect_uri, {"code": "evil", "state": "guess"})
        assert forged.status_code == 400
        assert not waiting.done()
        page = await visit(attempt.redirect_uri, {"code": "good", "state": query["state"]})
        assert "signed in" in page.text
        assert await waiting == "lio_secret99"
    form = lichess.sent("/api/token")[0]
    assert form["code"] == "good" and form["code_verifier"] == attempt.verifier
    assert form["redirect_uri"] == attempt.redirect_uri


async def test_a_refused_or_abandoned_sign_in_is_reported(lichess):
    async with BrowserSignIn() as attempt:
        waiting = asyncio.create_task(attempt.finish(lichess.client(None)))
        await visit(attempt.redirect_uri, {"error": "access_denied", "state": attempt.state})
        with pytest.raises(LichessError, match="cancelled"):
            await waiting
    async with BrowserSignIn() as attempt:
        with pytest.raises(LichessError, match="timed out"):
            await attempt.finish(lichess.client(None), timeout=0.01)


def test_the_token_is_private_and_can_be_forgotten(tmp_path, monkeypatch):
    monkeypatch.delenv("LICHESS_TOKEN", raising=False)
    store = TokenStore(tmp_path / "config")
    assert store.load() is None
    store.save(" lip_abcdefgh \n")
    assert store.load() == "lip_abcdefgh"
    if os.name == "posix":
        assert store.path.stat().st_mode & 0o077 == 0
    with pytest.raises(ValueError):
        store.save("not a token")
    monkeypatch.setenv("LICHESS_TOKEN", "lip_fromenvironment")
    assert store.load() == "lip_fromenvironment"
    monkeypatch.delenv("LICHESS_TOKEN")
    store.path.write_text("[]")
    assert store.load() is None
    store.clear()
    store.clear()
    assert not store.path.exists()


@pytest.mark.skipif(sys.platform in {"win32", "darwin"}, reason="XDG folders are for Linux")
def test_the_token_folder_follows_the_system_convention(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert config_directory() == tmp_path / "chess-line-interface"


# Online games


def test_the_clock_waits_for_both_first_moves_and_then_runs(time_source):
    game = OnlineGame(game_full("e2e4"), "sam", now=time_source.now)
    assert game.color == chess.BLACK and game.my_turn and game.can_abort
    time_source.advance(5)
    assert game.remaining(chess.BLACK) == 600
    game.update(game_state("e2e4 e7e5", wtime=590000))
    time_source.advance(5)
    assert game.remaining(chess.WHITE) == 585
    assert game.remaining(chess.BLACK) == 600
    assert not game.my_turn and not game.can_abort


def test_a_takeback_shortens_the_game_and_offers_name_their_side():
    game = OnlineGame(game_full("e2e4 e7e5 g1f3"), "sam")
    game.update(game_state("e2e4 e7e5 g1f3", wdraw=True, wtakeback=True))
    assert game.draw_offer == game.takeback_offer == chess.WHITE
    game.update(game_state("e2e4 e7e5"))
    assert game.moves == ["e2e4", "e7e5"]
    assert game.draw_offer is None and game.takeback_offer is None


def test_a_win_can_be_claimed_only_after_the_countdown(time_source):
    game = OnlineGame(game_full("e2e4 e7e5"), "sam", now=time_source.now)
    game.opponent_gone({"gone": True, "claimWinInSeconds": 30})
    time_source.advance(10)
    assert game.claim_in == 20
    time_source.advance(30)
    assert game.claim_in == 0
    game.opponent_gone({"gone": False})
    assert game.claim_in is None


def test_chess960_castling_uses_king_to_rook_moves():
    full = game_full(
        "e1h1",
        me="white",
        variant={"key": "chess960", "name": "Chess960"},
        initialFen="4k3/8/8/8/8/8/8/4K2R w K - 0 1",
    )
    game = OnlineGame(full, "sam")
    assert game.board.king(chess.WHITE) == chess.G1
    assert game.color == chess.WHITE
    # Standard games may use the same notation.
    standard = OnlineGame({**full, "variant": {"key": "standard"}}, "sam")
    assert standard.board.king(chess.WHITE) == chess.G1


def test_unsupported_variants_are_refused():
    with pytest.raises(ValueError, match="Atomic can only be played on"):
        OnlineGame(game_full(variant={"key": "atomic", "name": "Atomic"}), "sam")


@pytest.mark.parametrize(
    ("state", "score", "text"),
    [
        ({"status": "resign", "winner": "black"}, "0-1", "You won · Resignation"),
        ({"status": "outoftime", "winner": "white"}, "1-0", "You lost · Time expired"),
        ({"status": "draw"}, "1/2-1/2", "Draw"),
        ({"status": "stalemate"}, "1/2-1/2", "Draw · Stalemate"),
        ({"status": "aborted"}, "*", "Game aborted"),
    ],
)
def test_results(state, score, text):
    game = OnlineGame(game_full("e2e4 e7e5"), "sam")
    game.update(game_state("e2e4 e7e5", **state))
    assert game.over and game.score == score and game.result_text == text


def test_a_finished_game_opens_in_local_review():
    game = OnlineGame(game_full("e2e4 e7e5"), "sam")
    game.update(game_state("e2e4 e7e5 g1f3", status="resign", winner="white"))
    session = GameSession.from_pgn(game.export_pgn())
    assert [move.san for move in session.moves] == ["e4", "e5", "Nf3"]
    assert session.result.score == "1-0"
    assert session.players[chess.BLACK] == "Sam"


# Puzzles


def test_a_puzzle_accepts_its_solution_and_undoes_other_moves():
    puzzle = Puzzle(PUZZLE)
    assert puzzle.color == chess.BLACK and puzzle.my_turn
    before = puzzle.board.fen()
    assert puzzle.play("Qe6+") == ("Qe6+", False)
    assert puzzle.board.fen() == before and puzzle.failed
    with pytest.raises(ValueError, match="not legal"):
        puzzle.play("Qa1a8")
    assert puzzle.play("Kg7") == ("Kg7", True)
    with pytest.raises(ValueError, match="Wait"):
        puzzle.play("Qxe5+")
    assert puzzle.reply() == "Qe5"
    assert puzzle.play("f6e5")[1] and puzzle.solved
    assert puzzle.line_moves() == PUZZLE["puzzle"]["solution"]


def test_any_checkmate_solves_a_puzzle():
    data = {
        "game": {"pgn": "f3 e5 g4"},
        "puzzle": {"id": "x", "rating": 800, "solution": ["b8c6", "a2a3", "d8h4"]},
    }
    puzzle = Puzzle(data)
    assert puzzle.play("Qh4#") == ("Qh4#", True)
    assert puzzle.solved and not puzzle.failed


@pytest.mark.parametrize(
    "change", [{"solution": []}, {"solution": ["a1a8"]}, {"fen": chess.STARTING_FEN}]
)
def test_a_damaged_puzzle_is_refused(change):
    with pytest.raises(ValueError, match="Could not read this puzzle"):
        Puzzle({**PUZZLE, "puzzle": {**PUZZLE["puzzle"], **change}})
