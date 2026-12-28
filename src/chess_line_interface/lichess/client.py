"""A small asynchronous client for the parts of the Lichess API this app uses."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

from .. import __version__

LICHESS_URL = "https://lichess.org"
USER_AGENT = (
    f"chess-line-interface/{__version__} (+https://github.com/Sujay2004-real/chess-line-interface)"
)
# Lichess sends an empty keep-alive line every few seconds; silence means a lost connection.
STREAM_SILENCE = 30.0
RETRY_DELAYS = (1.0, 2.0, 5.0, 10.0, 20.0)
RATE_LIMIT_DELAY = 60.0


class LichessError(Exception):
    """A failed request, described for the player."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status

    @property
    def permanent(self) -> bool:
        """Retrying cannot help: the request itself was refused."""
        return self.status is not None and 400 <= self.status < 500 and self.status != 429


@dataclass(frozen=True)
class TimeChoice:
    """A Lichess clock, or a number of days per move."""

    minutes: int = 0
    increment: int = 0
    days: int | None = None

    @property
    def id(self) -> str:
        return f"{self.days}d" if self.days else f"{self.minutes}+{self.increment}"

    @property
    def speed(self) -> str:
        if self.days:
            return "Correspondence"
        estimate = self.minutes * 60 + 40 * self.increment
        if estimate < 180:
            return "Bullet"
        if estimate < 480:
            return "Blitz"
        return "Rapid" if estimate < 1500 else "Classical"

    @property
    def label(self) -> str:
        if self.days:
            return f"{self.days} day{'s' if self.days > 1 else ''} per move"
        return f"{self.id}  {self.speed}"

    @property
    def open_to_strangers(self) -> bool:
        """Lichess only pairs strangers through this API at Rapid speed or slower."""
        return self.speed not in {"Bullet", "Blitz"}

    def challenge_form(self) -> dict[str, Any]:
        if self.days:
            return {"days": self.days}
        return {"clock.limit": self.minutes * 60, "clock.increment": self.increment}


TIME_CHOICES = (
    TimeChoice(10, 0),
    TimeChoice(10, 5),
    TimeChoice(15, 10),
    TimeChoice(30, 0),
    TimeChoice(30, 20),
    TimeChoice(3, 2),
    TimeChoice(5, 0),
    TimeChoice(5, 3),
    TimeChoice(days=1),
    TimeChoice(days=3),
    TimeChoice(days=7),
)


def _error_text(body: bytes) -> str:
    try:
        data = json.loads(body)
    except ValueError:
        return ""
    if not isinstance(data, dict):
        return ""
    error = data.get("error") or data.get("error_description")
    if isinstance(error, dict):  # Form errors arrive as {"field": ["reason", ...]}.
        error = "; ".join(
            f"{field}: {', '.join(map(str, reasons)) if isinstance(reasons, list) else reasons}"
            for field, reasons in error.items()
        )
    return str(error)[:200] if error else ""


def _response_error(response: httpx.Response) -> LichessError:
    status = response.status_code
    reason = _error_text(response.content)
    if status == 401:
        message = "Lichess did not accept your sign-in. Sign in again."
    elif status == 403 and not reason:
        message = "Your Lichess sign-in does not allow this. Sign out, then sign in again."
    elif status == 429:
        message = "Lichess asked for a break after too many requests. Wait a minute and retry."
    elif status >= 500:
        message = "Lichess is having trouble right now. Try again shortly."
    elif reason:
        message = f"Lichess: {reason}"
    elif status == 404:
        message = "Lichess could not find that."
    else:
        message = f"Lichess refused the request (HTTP {status})."
    return LichessError(message, status=status)


class LichessClient:
    def __init__(
        self,
        token: str | None = None,
        *,
        base_url: str = LICHESS_URL,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Any] = asyncio.sleep,
    ) -> None:
        self.token = token
        self.base_url = base_url
        self.sleep = sleep
        self._http = httpx.AsyncClient(
            base_url=base_url,
            transport=transport,
            timeout=httpx.Timeout(15.0),
            headers={"User-Agent": USER_AGENT},
        )

    async def close(self) -> None:
        await self._http.aclose()

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = await self._http.request(method, path, headers=self._headers(), **kwargs)
        except httpx.HTTPError as exc:
            raise LichessError("Could not reach Lichess. Check your connection.") from exc
        if not response.is_success:
            raise _response_error(response)
        if not response.content.strip():
            return {}
        try:
            data = response.json()
        except ValueError as exc:
            raise LichessError("Lichess sent an answer this app could not read.") from exc
        if not isinstance(data, dict):
            raise LichessError("Lichess sent an answer this app could not read.")
        return data

    @asynccontextmanager
    async def _stream(
        self, method: str, path: str, **kwargs: Any
    ) -> AsyncIterator[AsyncIterator[dict[str, Any]]]:
        """Open an ND-JSON stream and yield its non-empty objects."""
        try:
            async with self._http.stream(
                method,
                path,
                headers=self._headers(),
                timeout=httpx.Timeout(15.0, read=STREAM_SILENCE),
                **kwargs,
            ) as response:
                if not response.is_success:
                    await response.aread()
                    raise _response_error(response)
                yield self._objects(response)
        except httpx.HTTPError as exc:
            raise LichessError("The connection to Lichess was lost.") from exc

    @staticmethod
    async def _objects(response: httpx.Response) -> AsyncIterator[dict[str, Any]]:
        async for line in response.aiter_lines():
            if not line.strip():
                continue
            try:
                data = json.loads(line)
            except ValueError as exc:
                raise LichessError("Lichess sent an answer this app could not read.") from exc
            if isinstance(data, dict):
                yield data

    async def follow(
        self,
        path: str,
        *,
        on_open: Callable[[], object] | None = None,
        on_lost: Callable[[LichessError], object] | None = None,
        finished: Callable[[], bool] = lambda: False,
    ) -> AsyncIterator[dict[str, Any]]:
        """Read a stream, reconnecting after dropped connections until ``finished``."""
        failures = 0
        while True:
            problem = LichessError("The connection to Lichess was lost.")
            try:
                async with self._stream("GET", path) as objects:
                    if on_open is not None:
                        on_open()
                    async for data in objects:
                        failures = 0
                        yield data
            except LichessError as exc:
                if exc.permanent:
                    raise
                problem = exc
            if finished():
                return
            if on_lost is not None:
                on_lost(problem)
            if problem.status == 429:
                delay = RATE_LIMIT_DELAY
            else:
                delay = RETRY_DELAYS[min(failures, len(RETRY_DELAYS) - 1)]
            failures += 1
            await self.sleep(delay)

    # Account

    async def account(self) -> dict[str, Any]:
        return await self._request("GET", "/api/account")

    async def exchange_code(self, form: dict[str, str]) -> str:
        data = await self._request("POST", "/api/token", data=form)
        token = data.get("access_token")
        if not isinstance(token, str) or not token:
            raise LichessError("Lichess did not return a sign-in token. Try again.")
        return token

    async def revoke(self) -> None:
        await self._request("DELETE", "/api/token")

    # Finding a game

    def events(self, **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        return self.follow("/api/stream/event", **kwargs)

    async def seek(
        self, time: TimeChoice, *, rated: bool = False, variant: str = "standard"
    ) -> None:
        """Look for a stranger. A live seek lasts exactly as long as this call."""
        form: dict[str, Any] = {"rated": str(rated).lower(), "variant": variant}
        if time.days:
            await self._request("POST", "/api/board/seek", data={**form, "days": time.days})
            return
        form |= {"time": time.minutes, "increment": time.increment}
        async with self._stream("POST", "/api/board/seek", data=form) as objects:
            async for _ in objects:
                pass

    async def challenge(
        self,
        username: str,
        time: TimeChoice,
        *,
        rated: bool = False,
        variant: str = "standard",
        color: str = "random",
        on_created: Callable[[str], object] | None = None,
    ) -> str:
        """Challenge a player. Returns "sent" (correspondence), "accepted", or "declined"."""
        path = f"/api/challenge/{quote(username, safe='')}"
        form = {
            "rated": str(rated).lower(),
            "variant": variant,
            "color": color,
            **time.challenge_form(),
        }
        if time.days:
            data = await self._request("POST", path, data=form)
            if on_created is not None:
                on_created(self._challenge_id(data))
            return "sent"
        form["keepAliveStream"] = "true"
        async with self._stream("POST", path, data=form) as objects:
            async for data in objects:
                if "done" in data:
                    return str(data["done"])
                if on_created is not None:
                    on_created(self._challenge_id(data))
        return "expired"

    @staticmethod
    def _challenge_id(data: dict[str, Any]) -> str:
        nested = data.get("challenge")
        return str((nested if isinstance(nested, dict) else data).get("id", ""))

    async def challenge_ai(
        self, level: int, time: TimeChoice, *, variant: str = "standard", color: str = "random"
    ) -> str:
        form = {"level": level, "variant": variant, "color": color, **time.challenge_form()}
        data = await self._request("POST", "/api/challenge/ai", data=form)
        if not isinstance(data.get("id"), str):
            raise LichessError("Lichess did not start the game. Try again.")
        return data["id"]

    async def answer_challenge(self, challenge_id: str, *, accept: bool) -> None:
        action = "accept" if accept else "decline"
        await self._request("POST", f"/api/challenge/{challenge_id}/{action}")

    async def cancel_challenge(self, challenge_id: str) -> None:
        await self._request("POST", f"/api/challenge/{challenge_id}/cancel")

    # Playing

    def game_stream(self, game_id: str, **kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        return self.follow(f"/api/board/game/stream/{game_id}", **kwargs)

    async def move(self, game_id: str, uci: str) -> None:
        await self._game_action(game_id, f"move/{uci}")

    async def draw(self, game_id: str, *, accept: bool = True) -> None:
        await self._game_action(game_id, f"draw/{'yes' if accept else 'no'}")

    async def takeback(self, game_id: str, *, accept: bool = True) -> None:
        await self._game_action(game_id, f"takeback/{'yes' if accept else 'no'}")

    async def resign(self, game_id: str) -> None:
        await self._game_action(game_id, "resign")

    async def abort(self, game_id: str) -> None:
        await self._game_action(game_id, "abort")

    async def claim_victory(self, game_id: str) -> None:
        await self._game_action(game_id, "claim-victory")

    async def _game_action(self, game_id: str, action: str) -> None:
        await self._request("POST", f"/api/board/game/{game_id}/{action}")

    # Puzzles

    async def daily_puzzle(self) -> dict[str, Any]:
        return await self._request("GET", "/api/puzzle/daily")

    async def next_puzzle(self, angle: str = "mix", difficulty: str = "normal") -> dict[str, Any]:
        params = {"angle": angle, "difficulty": difficulty}
        return await self._request("GET", "/api/puzzle/next", params=params)
