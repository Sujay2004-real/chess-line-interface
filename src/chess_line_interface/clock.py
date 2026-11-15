"""A monotonic chess clock independent of rendering and input events."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from typing import Any

import chess

from .time_controls import ClockMode, TimeControl

COLORS = (chess.WHITE, chess.BLACK)


class GameClock:
    def __init__(
        self,
        control: TimeControl,
        *,
        now: Callable[[], float] = time.monotonic,
        wall_now: Callable[[], float] = time.time,
        active: chess.Color = chess.WHITE,
    ) -> None:
        self.control = control
        self.now = now
        self.wall_now = wall_now
        initial = 0.0
        if control.timed:
            stage = control.stages[0]
            initial = stage.seconds
            if control.mode == ClockMode.BRONSTEIN or initial == 0:
                initial += stage.bonus
        self.remaining = dict.fromkeys(COLORS, initial)
        self.stage_index = dict.fromkeys(COLORS, 0)
        self.moves_in_stage = dict.fromkeys(COLORS, 0)
        self.active = active
        self.started = False
        self.running = False
        self.flagged: chess.Color | None = None
        self.turn_elapsed = 0.0
        self._last_tick = now()

    @property
    def can_pause(self) -> bool:
        return self.control.mode != ClockMode.CORRESPONDENCE

    @property
    def delay_left(self) -> float:
        if self.control.mode not in {ClockMode.DELAY, ClockMode.BRONSTEIN}:
            return 0.0
        stage = self.control.stages[self.stage_index[self.active]]
        return max(0, stage.bonus - self.turn_elapsed)

    def start(self) -> None:
        if self.flagged is not None or self.running:
            return
        self.started = True
        self.running = True
        self._last_tick = self.now()

    def pause(self) -> None:
        if not self.can_pause:
            raise ValueError(
                "Correspondence deadlines keep running. You can save and close the app."
            )
        self.tick()
        self.running = False

    def stop(self) -> None:
        self.tick()
        self.running = False

    def tick(self) -> chess.Color | None:
        if self.running:
            current = self.now()
            elapsed = max(0.0, current - self._last_tick)
            self._last_tick = current
            self._consume(elapsed)
        return self.flagged

    def _consume(self, elapsed: float) -> None:
        if not self.control.timed:
            return
        mode = self.control.mode
        delay = self.delay_left if mode == ClockMode.DELAY else 0.0
        charged = max(0.0, elapsed - delay)
        spent = min(self.remaining[self.active], charged)
        self.remaining[self.active] = max(0.0, self.remaining[self.active] - charged)
        if mode == ClockMode.HOURGLASS:
            # A delayed UI tick must not transfer time beyond the flag fall.
            self.remaining[not self.active] += spent
        self.turn_elapsed += elapsed
        if self.remaining[self.active] <= 0:
            self.flagged = self.active
            self.running = False

    def complete_move(self) -> chess.Color | None:
        """Settle elapsed time before awarding any bonus or changing the active player."""
        self.tick()
        if self.flagged is not None:
            return self.flagged
        if not self.running:
            raise ValueError("Start or resume the game before making a move.")
        color = self.active
        if self.control.timed:
            stage = self.control.stages[self.stage_index[color]]
            if self.control.mode == ClockMode.INCREMENT:
                self.remaining[color] += stage.bonus
            elif self.control.mode == ClockMode.BRONSTEIN:
                self.remaining[color] += min(stage.bonus, self.turn_elapsed)
            elif self.control.mode in {ClockMode.PER_MOVE, ClockMode.CORRESPONDENCE}:
                self.remaining[color] = stage.seconds
            self.moves_in_stage[color] += 1
            if stage.moves is not None and self.moves_in_stage[color] >= stage.moves:
                self.stage_index[color] += 1
                self.moves_in_stage[color] = 0
                self.remaining[color] += self.control.stages[self.stage_index[color]].seconds
        self.active = not color
        self.turn_elapsed = 0
        self._last_tick = self.now()
        return None

    def snapshot(self) -> dict[str, Any]:
        self.tick()
        return {
            "remaining": [self.remaining[color] for color in COLORS],
            "stage_index": [self.stage_index[color] for color in COLORS],
            "moves_in_stage": [self.moves_in_stage[color] for color in COLORS],
            "active": "white" if self.active else "black",
            "started": self.started,
            "running": self.running,
            "flagged": None if self.flagged is None else ("white" if self.flagged else "black"),
            "turn_elapsed": self.turn_elapsed,
            "saved_at": self.wall_now(),
        }

    @classmethod
    def restore(
        cls,
        control: TimeControl,
        data: dict[str, Any],
        *,
        now: Callable[[], float] = time.monotonic,
        wall_now: Callable[[], float] = time.time,
    ) -> GameClock:
        clock = cls(control, now=now, wall_now=wall_now)

        def number(value: Any) -> float:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("Invalid clock data in saved game.")
            if not math.isfinite(value) or value < 0:
                raise ValueError("Clock values must be finite and nonnegative.")
            return float(value)

        for key in ("remaining", "stage_index", "moves_in_stage"):
            values = data[key]
            if not isinstance(values, list) or len(values) != 2:
                raise ValueError("A saved clock needs exactly two player values.")
            for color, value in zip(COLORS, values, strict=True):
                parsed = number(value)
                if key != "remaining":
                    if parsed != int(parsed):
                        raise ValueError("Stage and move counters must be integers.")
                    parsed = int(parsed)
                getattr(clock, key)[color] = parsed
        for color in COLORS:
            if clock.stage_index[color] >= max(1, len(control.stages)):
                raise ValueError("The saved clock refers to a missing tournament stage.")
        if data["active"] not in {"white", "black"}:
            raise ValueError("Invalid player in saved clock.")
        clock.active = data["active"] == "white"
        if type(data["started"]) is not bool or type(data["running"]) is not bool:
            raise ValueError("Invalid saved clock state.")
        clock.started = data["started"]
        clock.turn_elapsed = number(data["turn_elapsed"])
        flag = data.get("flagged")
        if flag not in {None, "white", "black"}:
            raise ValueError("Invalid flag in saved clock.")
        clock.flagged = None if flag is None else flag == "white"
        # Casual local games reopen paused. Correspondence preserves the actual deadline.
        if control.mode == ClockMode.CORRESPONDENCE and data["running"]:
            if not clock.started or clock.flagged is not None:
                raise ValueError("Invalid running correspondence clock.")
            clock.running = True
            clock._consume(max(0.0, wall_now() - number(data["saved_at"])))
        return clock
