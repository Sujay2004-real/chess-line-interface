"""An in-memory Lichess: canned answers, live streams, and a record of every request."""

import asyncio
import json
from urllib.parse import parse_qsl

import httpx

from chess_line_interface.lichess.client import LichessClient

PUZZLE = {  # The example from the Lichess API reference.
    "game": {
        "id": "AHGPPS44",
        "pgn": "d4 d5 Bf4 Bf5 Nf3 e6 c4 Nf6 Nc3 Bd6 Bg3 Nbd7 e3 O-O c5 Bxg3 hxg3 h6 Bd3 Ne4 "
        "Qc2 Ndf6 Nd2 Nxc3 Bxf5 exf5 bxc3 Ne4 Nxe4 fxe4 Rb1 b6 Rh5 bxc5 Rb5 cxd4 cxd4 c6 "
        "Qxc6 Rc8 Qxd5 Qf6 Qxe4 Rc1+ Ke2 Qa6 Qd5 Rc2+ Kf3 g6 Rxh6 Qf6+ Ke4",
    },
    "puzzle": {
        "id": "PSjmf",
        "rating": 2694,
        "plays": 882,
        "solution": ["g8g7", "d5e5", "f6e5"],
        "themes": ["endgame", "masterVsMaster"],
        "fen": "5rk1/p4p2/5qpR/1R1Q4/3PK3/4P1P1/P1r2PP1/8 b - - 1 1",
        "initialPly": 52,
    },
}


def game_state(moves="", **changes):
    return {
        "type": "gameState",
        "moves": moves,
        "wtime": 600000,
        "btime": 600000,
        "winc": 0,
        "binc": 0,
        "status": "started",
        **changes,
    }


def game_full(moves="", *, me="black", **changes):
    players = [{"id": "sam", "name": "Sam", "rating": 1500}, {"id": "ann", "name": "Ann"}]
    white, black = players if me == "white" else reversed(players)
    return {
        "type": "gameFull",
        "id": "abcd1234",
        "variant": {"key": "standard", "name": "Standard"},
        "speed": "rapid",
        "rated": False,
        "createdAt": 1796185037532,
        "white": white,
        "black": black,
        "initialFen": "startpos",
        "clock": {"initial": 600000, "increment": 0},
        "state": game_state(moves),
        **changes,
    }


class LiveStream(httpx.AsyncByteStream):
    def __init__(self):
        self.lines = asyncio.Queue()
        self.closed = False

    def send(self, data):
        self.lines.put_nowait(json.dumps(data).encode() + b"\n")

    def end(self):
        self.lines.put_nowait(None)

    def drop(self):
        self.lines.put_nowait(httpx.ReadError("connection reset"))

    async def __aiter__(self):
        yield b"\n"  # The keep-alive line Lichess sends.
        while (line := await self.lines.get()) is not None:
            if isinstance(line, Exception):
                raise line
            yield line

    async def aclose(self):
        self.closed = True


class FakeLichess:
    def __init__(self):
        self.requests = []
        self.streams = {}
        self.answers = {
            ("GET", "/api/account"): {"id": "sam", "username": "Sam"},
            ("GET", "/api/puzzle/daily"): PUZZLE,
            ("GET", "/api/puzzle/next"): PUZZLE,
        }
        self.delays = []

    async def _sleep(self, seconds):
        self.delays.append(seconds)
        await asyncio.sleep(0)

    def client(self, token="lip_test1234"):
        return LichessClient(token, transport=httpx.MockTransport(self._handle), sleep=self._sleep)

    async def _handle(self, request):
        path = request.url.path
        form = dict(parse_qsl((await request.aread()).decode()))
        self.requests.append((request.method, path, form, request.headers))
        answer = self.answers.get((request.method, path), {"ok": True})
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, httpx.Response):
            return answer
        live = path.startswith(("/api/stream/", "/api/board/game/stream/")) or (
            path == "/api/board/seek" and "days" not in form or "keepAliveStream" in form
        )
        if live and (request.method, path) not in self.answers:
            stream = LiveStream()
            self.streams.setdefault(path, []).append(stream)
            return httpx.Response(200, stream=stream)
        return httpx.Response(200, json=answer)

    def stream(self, path):
        return self.streams[path][-1]

    def sent(self, path):
        return [form for _, requested, form, _ in self.requests if requested == path]
