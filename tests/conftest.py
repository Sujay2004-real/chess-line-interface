import sys
from pathlib import Path

import chess.engine
import pytest

FAKE_ENGINE = Path(__file__).parent / "fixtures" / "fake_uci.py"


class FakeTime:
    def __init__(self):
        self.elapsed = 0.0
        self.wall = 1_800_000_000.0

    def now(self):
        return self.elapsed

    def wall_now(self):
        return self.wall

    def advance(self, seconds):
        self.elapsed += seconds
        self.wall += seconds


@pytest.fixture
def time_source():
    return FakeTime()


@pytest.fixture
def fake_engine(monkeypatch):
    """Run the scripted UCI engine through this Python, on every platform."""
    original = chess.engine.popen_uci
    extra: list[str] = []

    async def popen_uci(command, **kwargs):
        return await original([sys.executable, str(FAKE_ENGINE), *extra], **kwargs)

    monkeypatch.setattr(chess.engine, "popen_uci", popen_uci)
    return extra
