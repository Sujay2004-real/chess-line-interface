import pytest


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
