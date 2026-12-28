"""Lichess sign-in: OAuth with PKCE through the player's own browser, and token storage."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import re
import secrets
import sys
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from ..storage import atomic_write
from .client import LICHESS_URL, LichessClient, LichessError

CLIENT_ID = "chess-line-interface"
SCOPES = ("board:play", "puzzle:read")
SIGN_IN_TIMEOUT = 300.0
TOKEN_VARIABLE = "LICHESS_TOKEN"
TOKEN_PAGE = f"{LICHESS_URL}/account/oauth/token/create?" + urlencode(
    [*(("scopes[]", scope) for scope in SCOPES), ("description", "Chess Line Interface")]
)


def config_directory() -> Path:
    """A per-user folder: a sign-in must not end up in a shared or copied game folder."""
    if sys.platform == "win32":
        root = os.environ.get("APPDATA")
        base = Path(root) if root else Path.home() / "AppData" / "Roaming"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        root = os.environ.get("XDG_CONFIG_HOME")
        base = Path(root) if root else Path.home() / ".config"
    return base / "chess-line-interface"


def check_token(token: str) -> str:
    token = token.strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{8,1024}", token):
        raise ValueError("That is not a Lichess token. Copy it again from the token page.")
    return token


class TokenStore:
    def __init__(self, directory: Path | None = None) -> None:
        self.path = (directory or config_directory()) / "lichess.json"

    @property
    def from_environment(self) -> bool:
        return bool(os.environ.get(TOKEN_VARIABLE, "").strip())

    def load(self) -> str | None:
        try:
            if self.from_environment:
                return check_token(os.environ[TOKEN_VARIABLE])
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return check_token(data["token"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def save(self, token: str) -> None:
        # The temporary file behind an atomic write is created readable by its owner only.
        atomic_write(self.path, json.dumps({"schema": 1, "token": check_token(token)}) + "\n")

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)


class BrowserSignIn:
    """One sign-in attempt. Lichess sends the browser back to a page served on this computer."""

    def __init__(self, base_url: str = LICHESS_URL) -> None:
        self.base_url = base_url
        self.verifier = secrets.token_urlsafe(64)
        self.state = secrets.token_urlsafe(24)
        self.redirect_uri = ""
        self._server: asyncio.Server | None = None
        self._answer: asyncio.Future[str] | None = None

    async def __aenter__(self) -> BrowserSignIn:
        self._answer = asyncio.get_running_loop().create_future()
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        port = self._server.sockets[0].getsockname()[1]
        self.redirect_uri = f"http://127.0.0.1:{port}/"
        return self

    async def __aexit__(self, *error: object) -> None:
        assert self._server is not None and self._answer is not None
        self._server.close()
        if self._answer.done() and not self._answer.cancelled():
            self._answer.exception()  # Mark a refusal as seen if nobody waited for it.
        self._answer.cancel()

    @property
    def url(self) -> str:
        digest = hashlib.sha256(self.verifier.encode()).digest()
        return f"{self.base_url}/oauth?" + urlencode(
            {
                "response_type": "code",
                "client_id": CLIENT_ID,
                "redirect_uri": self.redirect_uri,
                "code_challenge_method": "S256",
                "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
                "scope": " ".join(SCOPES),
                "state": self.state,
            }
        )

    async def finish(self, client: LichessClient, *, timeout: float = SIGN_IN_TIMEOUT) -> str:
        """Wait for the browser to return, then trade its code for a token."""
        assert self._answer is not None
        try:
            code = await asyncio.wait_for(asyncio.shield(self._answer), timeout)
        except TimeoutError as exc:
            raise LichessError("Sign-in timed out. Try again.") from exc
        return await client.exchange_code(
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": self.verifier,
                "redirect_uri": self.redirect_uri,
                "client_id": CLIENT_ID,
            }
        )

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            async with asyncio.timeout(10):
                request = await reader.readline()
                while (await reader.readline()).strip():
                    pass
            status, message = self._receive(request.decode("latin-1"))
            page = (
                "<!doctype html><meta charset=utf-8><title>Chess Line Interface</title>"
                "<body style='font:18px system-ui;margin:15vh auto;max-width:32em;padding:0 1em'>"
                f"<h1>Chess Line Interface</h1><p>{escape(message)}</p>"
            ).encode()
            writer.write(
                f"HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\n"
                f"Content-Length: {len(page)}\r\nCache-Control: no-store\r\n"
                "Referrer-Policy: no-referrer\r\nConnection: close\r\n\r\n".encode()
                + page
            )
            await writer.drain()
        except (OSError, TimeoutError, ValueError):
            pass
        finally:
            writer.close()

    def _receive(self, request: str) -> tuple[str, str]:
        assert self._answer is not None
        parts = request.split()
        target = urlsplit(parts[1]) if len(parts) == 3 and parts[0] == "GET" else None
        if target is None or target.path != "/":
            return "404 Not Found", "There is nothing here."
        query = {key: values[0] for key, values in parse_qs(target.query).items()}
        if not secrets.compare_digest(query.get("state", "").encode(), self.state.encode()):
            return "400 Bad Request", "This is not the sign-in the app started. Try again."
        code = query.get("code")
        if not code:
            if not self._answer.done():
                self._answer.set_exception(LichessError("Sign-in was cancelled on Lichess."))
            return "200 OK", "Sign-in was cancelled. You can close this tab."
        if not self._answer.done():
            self._answer.set_result(code)
        return "200 OK", "You're signed in. Close this tab and go back to your terminal."
