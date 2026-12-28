"""Drive the installed game in a real terminal: a Unix pty, or ConPTY on Windows."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable

COLUMNS, ROWS = 120, 44


class TerminalGame:
    def __init__(self, *arguments: str) -> None:
        command = [sys.executable, "-m", "chess_line_interface", *arguments]
        environment = {**os.environ, "TERM": "xterm-256color", "PYTHONUTF8": "1"}
        self.output = ""
        if sys.platform == "win32":
            from winpty import PtyProcess

            self._pty = PtyProcess.spawn(command, dimensions=(ROWS, COLUMNS), env=environment)
        else:
            import fcntl
            import pty
            import struct
            import termios

            self._master, child = pty.openpty()
            fcntl.ioctl(child, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLUMNS, 0, 0))
            self._process = subprocess.Popen(
                command,
                stdin=child,
                stdout=child,
                stderr=child,
                env=environment,
                start_new_session=True,
            )
            os.close(child)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        # The game blocks once an unread terminal fills up, so always drain it.
        while True:
            try:
                if sys.platform == "win32":
                    self.output += self._pty.read(65536)
                else:
                    self.output += os.read(self._master, 65536).decode("utf-8", "replace")
            except (EOFError, OSError):
                return

    def send(self, keys: str) -> None:
        if sys.platform == "win32":
            self._pty.write(keys)
        else:
            os.write(self._master, keys.encode())

    @property
    def running(self) -> bool:
        if sys.platform == "win32":
            return self._pty.isalive()
        return self._process.poll() is None

    def wait_for(self, condition: Callable[[], object], what: str, timeout: float = 30) -> None:
        deadline = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > deadline:
                raise AssertionError(f"Timed out waiting for {what}.\n{self.output[-3000:]!r}")
            time.sleep(0.02)

    def kill(self) -> None:
        """End the process at once, without giving the game a chance to save."""
        if not self.running:
            return
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(self._pty.pid)],
                stdout=subprocess.DEVNULL,
                check=False,
            )
        else:
            self._process.kill()
            self._process.wait()
        self.wait_for(lambda: not self.running, "the game to stop")
