"""Human-readable chess time controls. Bare base times are minutes; bonuses are seconds."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import StrEnum


class ClockMode(StrEnum):
    UNTIMED = "untimed"
    INCREMENT = "increment"
    DELAY = "delay"
    BRONSTEIN = "bronstein"
    HOURGLASS = "hourglass"
    PER_MOVE = "permove"
    CORRESPONDENCE = "correspondence"


@dataclass(frozen=True)
class Stage:
    seconds: float
    bonus: float = 0
    moves: int | None = None


@dataclass(frozen=True)
class TimeControl:
    mode: ClockMode
    stages: tuple[Stage, ...] = ()
    name: str = "Custom"

    @property
    def timed(self) -> bool:
        return self.mode != ClockMode.UNTIMED

    @property
    def spec(self) -> str:
        if not self.timed:
            return "untimed"
        stages = []
        for stage in self.stages:
            text = f"{stage.moves}/" if stage.moves else ""
            text += f"{stage.seconds:g}s"
            if stage.bonus:
                text += f"+{stage.bonus:g}s"
            stages.append(text)
        prefix = "" if self.mode == ClockMode.INCREMENT else f"{self.mode.value}:"
        return prefix + ";".join(stages)

    @property
    def description(self) -> str:
        if not self.timed:
            return "No clocks. Take your time."
        if len(self.stages) > 1:
            parts = []
            for stage in self.stages:
                part = f"{short_duration(stage.seconds)} for "
                part += f"{stage.moves} moves" if stage.moves else "the rest"
                if stage.bonus:
                    part += f", +{short_duration(stage.bonus)}/move"
                parts.append(part)
            return "Then: ".join(p + ". " for p in parts).strip()
        stage = self.stages[0]
        base = short_duration(stage.seconds)
        bonus = short_duration(stage.bonus)
        if self.mode == ClockMode.HOURGLASS:
            return f"{base} each. Time you use goes to your opponent."
        if self.mode == ClockMode.PER_MOVE:
            return f"{base} for every move. The clock resets each turn."
        if self.mode == ClockMode.CORRESPONDENCE:
            return f"{base} per move. The deadline keeps running while closed."
        if self.mode == ClockMode.DELAY:
            return f"{base} each, with a {bonus} delay before time is deducted."
        if self.mode == ClockMode.BRONSTEIN:
            return f"{base} + {bonus} delay. Display includes delay; unused delay is restored."
        if stage.seconds == 0:
            return f"Start with {bonus}; add {bonus} after each move."
        if stage.bonus:
            return f"{base} each, plus {bonus} after every move."
        return f"{base} per player for the whole game."

    @property
    def pgn(self) -> str:
        if not self.timed:
            return "-"
        if self.mode != ClockMode.INCREMENT:
            return "?"
        return ":".join(
            (f"{stage.moves}/" if stage.moves else "")
            + f"{stage.seconds:g}"
            + (f"+{stage.bonus:g}" if stage.bonus else "")
            for stage in self.stages
        )


@dataclass(frozen=True)
class Preset:
    id: str
    category: str
    label: str
    spec: str


PRESETS = (
    Preset("untimed", "Casual", "Untimed", "untimed"),
    Preset("hyper-15", "Hyperbullet", "15 seconds", "15s"),
    Preset("hyper-30", "Hyperbullet", "30 seconds", "30s"),
    Preset("bullet-1", "Bullet", "1 + 0", "1+0"),
    Preset("bullet-1-1", "Bullet", "1 + 1", "1+1"),
    Preset("bullet-2-1", "Bullet", "2 + 1", "2+1"),
    Preset("blitz-3", "Blitz", "3 + 0", "3+0"),
    Preset("blitz-3-2", "Blitz", "3 + 2", "3+2"),
    Preset("blitz-5", "Blitz", "5 + 0", "5+0"),
    Preset("blitz-5-3", "Blitz", "5 + 3", "5+3"),
    Preset("blitz-5-5", "Blitz", "5 + 5", "5+5"),
    Preset("rapid-10", "Rapid", "10 + 0", "10+0"),
    Preset("rapid-10-5", "Rapid", "10 + 5", "10+5"),
    Preset("rapid-15-10", "Rapid", "15 + 10", "15+10"),
    Preset("rapid-20", "Rapid", "20 + 0", "20+0"),
    Preset("rapid-25-10", "Rapid", "25 + 10", "25+10"),
    Preset("rapid-30", "Rapid", "30 + 0", "30+0"),
    Preset("classical-30-20", "Classical", "30 + 20", "30+20"),
    Preset("classical-45-15", "Classical", "45 + 15", "45+15"),
    Preset("classical-60", "Classical", "60 + 0", "60+0"),
    Preset("classical-90-30", "Classical", "90 + 30", "90+30"),
    Preset("tournament", "Tournament", "40/90 + 30, then 30 + 30", "40/90+30;30+30"),
    Preset("tournament-3", "Tournament", "40/120, 20/60, then 15 + 30", "40/120;20/60;15+30"),
    Preset("delay-5", "Delay", "5 minutes, 5-second delay", "delay:5+5"),
    Preset("bronstein-5", "Bronstein", "5 minutes, 5-second delay", "bronstein:5+5"),
    Preset("hourglass-3", "Hourglass", "3 minutes each", "hourglass:3"),
    Preset("permove-30", "Per move", "30 seconds per move", "permove:30s"),
    Preset("daily-1", "Correspondence", "1 day per move", "correspondence:1d"),
    Preset("daily-3", "Correspondence", "3 days per move", "correspondence:3d"),
    Preset("daily-7", "Correspondence", "7 days per move", "correspondence:7d"),
)


def short_duration(seconds: float) -> str:
    for unit, amount in (("d", 86400), ("h", 3600), ("m", 60)):
        if seconds and seconds % amount == 0:
            return f"{seconds / amount:g}{unit}"
    return f"{seconds:g}s"


def parse_duration(value: str, *, default_unit: str = "m") -> float:
    value = value.strip().lower().replace(" ", "")
    if re.fullmatch(r"\d+(?:\.\d+)?|\.\d+", value):
        value += default_unit
    tokens = list(re.finditer(r"(\d+(?:\.\d+)?|\.\d+)([smhd])", value))
    if not tokens or "".join(token.group() for token in tokens) != value:
        raise ValueError("Use a duration such as 5, 30s, 1h30m, or 1d.")
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    seconds = sum(float(token[1]) * units[token[2]] for token in tokens)
    if not math.isfinite(seconds) or seconds > 365 * 86400:
        raise ValueError("A time period must be finite and no longer than 365 days.")
    return seconds


def parse_control(spec: str) -> TimeControl:
    """Parse presets or forms like 3+2, delay:5+5, 40/90+30;30+30."""
    text = spec.strip().lower().replace(" ", "")
    name = "Custom"
    for preset in PRESETS:
        if text == preset.id:
            text = preset.spec
            name = preset.label if preset.id == "untimed" else f"{preset.category} / {preset.label}"
            break
    if text in {"untimed", "none", "infinite"}:
        return TimeControl(ClockMode.UNTIMED, name="Untimed")
    mode = ClockMode.INCREMENT
    if ":" in text:
        prefix, text = text.split(":", 1)
        try:
            mode = ClockMode(prefix)
        except ValueError as exc:
            raise ValueError(
                "Clock rule: increment, delay, bronstein, hourglass, or permove."
            ) from exc
        if mode == ClockMode.UNTIMED:
            raise ValueError("Use 'untimed' on its own.")
    pieces = re.split(r"[;,]", text)
    if len(pieces) > 8:
        raise ValueError("Use at most eight tournament stages.")
    if len(pieces) > 1 and mode != ClockMode.INCREMENT:
        raise ValueError("Tournament stages support sudden death and Fischer increments.")
    stages = []
    for i, piece in enumerate(pieces):
        moves = None
        if "/" in piece:
            count, piece = piece.split("/", 1)
            if not count.isdigit() or not 1 <= int(count) <= 1000:
                raise ValueError("A stage must specify 1–1000 moves before the slash.")
            moves = int(count)
        split = piece.split("+")
        if len(split) > 2:
            raise ValueError("Use base+bonus, for example 5+3.")
        seconds = parse_duration(split[0])
        bonus = parse_duration(split[1], default_unit="s") if len(split) == 2 else 0
        if bonus > 86400:
            raise ValueError("A move bonus or delay cannot exceed one day.")
        if seconds == 0 and not (mode == ClockMode.INCREMENT and bonus > 0):
            raise ValueError("Starting time must be positive, or use an increment such as 0+1.")
        if mode in {ClockMode.HOURGLASS, ClockMode.PER_MOVE, ClockMode.CORRESPONDENCE}:
            if bonus or moves is not None:
                raise ValueError("This clock rule takes one time limit and no bonus or move count.")
        if mode in {ClockMode.DELAY, ClockMode.BRONSTEIN} and bonus == 0:
            raise ValueError("Specify a positive delay, for example delay:5+5.")
        if i < len(pieces) - 1 and moves is None:
            raise ValueError("Every stage except the last needs a move count, e.g. 40/90;30.")
        if i == len(pieces) - 1 and moves is not None:
            raise ValueError("The final stage must cover the rest of the game, e.g. 40/90;30.")
        stages.append(Stage(seconds, bonus, moves))
    if name == "Custom":
        name = spec.strip()
    return TimeControl(mode, tuple(stages), name)


def format_clock(seconds: float, *, tenths: bool = True) -> str:
    """Round up so a positive allowance never appears as a fallen flag."""
    if seconds <= 0:
        return "00:00.0" if tenths else "00:00"
    if seconds < 20 and tenths:
        ticks = math.ceil(seconds * 10 - 1e-8)
        return f"00:{ticks // 10:02}.{ticks % 10}"
    total = math.ceil(seconds - 1e-8)
    days, total = divmod(total, 86400)
    hours, total = divmod(total, 3600)
    minutes, secs = divmod(total, 60)
    if days:
        return f"{days}d {hours:02}:{minutes:02}"
    if hours:
        return f"{hours}:{minutes:02}:{secs:02}"
    return f"{minutes:02}:{secs:02}"
