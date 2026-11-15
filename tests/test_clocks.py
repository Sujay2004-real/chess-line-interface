import chess
import pytest

from chess_line_interface.clock import GameClock
from chess_line_interface.time_controls import PRESETS, format_clock, parse_control


def clock_for(spec, time_source):
    clock = GameClock(parse_control(spec), now=time_source.now, wall_now=time_source.wall_now)
    clock.start()
    return clock


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.id)
def test_every_preset_has_a_lossless_clock_spec(preset):
    control = parse_control(preset.id)
    restored = parse_control(control.spec)
    assert restored.mode == control.mode
    assert restored.stages == control.stages


@pytest.mark.parametrize(
    "spec",
    [
        "",
        "nan",
        "inf",
        "-1",
        "0",
        "5+-2",
        "5+2+1",
        "40/90",
        "90;30",
        "delay:5",
        "permove:5+2",
        "hourglass:3+1",
        "0/90;30",
        "invalid:5",
        "untimed:5",
        "delay:2/5+2;5+2",
    ],
)
def test_invalid_controls_fail_clearly(spec):
    with pytest.raises(ValueError):
        parse_control(spec)


def test_explicit_units_and_increment_only(time_source):
    assert parse_control("1h30m+2s").stages[0].seconds == 5400
    clock = clock_for("0+1", time_source)
    assert clock.remaining[chess.WHITE] == 1
    time_source.advance(0.3)
    clock.complete_move()
    assert clock.remaining[chess.WHITE] == pytest.approx(1.7)


def test_sudden_death_charges_only_the_player_to_move(time_source):
    clock = clock_for("3", time_source)
    time_source.advance(10)
    clock.complete_move()
    assert clock.remaining == {chess.WHITE: 170, chess.BLACK: 180}
    time_source.advance(3)
    clock.tick()
    assert clock.remaining[chess.WHITE] == 170
    assert clock.remaining[chess.BLACK] == 177


def test_increment_is_awarded_once_after_a_completed_move(time_source):
    clock = clock_for("3+2", time_source)
    time_source.advance(1)
    clock.complete_move()
    assert clock.remaining[chess.WHITE] == 181
    clock.tick()
    clock.tick()
    assert clock.remaining[chess.WHITE] == 181


def test_increment_cannot_rescue_a_late_move(time_source):
    clock = clock_for("1s+10", time_source)
    time_source.advance(1)
    assert clock.complete_move() == chess.WHITE
    assert clock.active == chess.WHITE
    assert clock.remaining[chess.WHITE] == 0


def test_simple_delay_and_pause_preserve_the_partially_used_delay(time_source):
    clock = clock_for("delay:1+5", time_source)
    time_source.advance(3)
    clock.pause()
    assert clock.remaining[chess.WHITE] == 60
    time_source.advance(100)
    clock.start()
    time_source.advance(4)
    clock.complete_move()
    assert clock.remaining[chess.WHITE] == 58
    assert clock.delay_left == 5


@pytest.mark.parametrize("duration", [1, 5, 8, 12])
def test_bronstein_and_simple_delay_offer_the_same_time(duration, time_source):
    simple = clock_for("delay:10s+5", time_source)
    bronstein = clock_for("bronstein:10s+5", time_source)
    assert bronstein.remaining[chess.WHITE] == 15
    time_source.advance(duration)
    simple.complete_move()
    bronstein.complete_move()
    assert bronstein.remaining[chess.WHITE] - 5 == simple.remaining[chess.WHITE]
    assert simple.flagged is None
    assert bronstein.flagged is None


@pytest.mark.parametrize("mode", ["delay", "bronstein"])
def test_delays_include_the_full_allowance_before_flagging(mode, time_source):
    clock = clock_for(f"{mode}:2s+5", time_source)
    time_source.advance(6.9)
    assert clock.tick() is None
    time_source.advance(0.1)
    assert clock.tick() == chess.WHITE


def test_hourglass_conserves_time_even_when_ui_misses_the_flag_tick(time_source):
    clock = clock_for("hourglass:10s", time_source)
    time_source.advance(3)
    clock.complete_move()
    assert clock.remaining == {chess.WHITE: 7, chess.BLACK: 13}
    time_source.advance(20)
    assert clock.tick() == chess.BLACK
    assert clock.remaining == {chess.WHITE: 20, chess.BLACK: 0}


def test_per_move_resets_each_players_allowance(time_source):
    clock = clock_for("permove:30s", time_source)
    time_source.advance(21)
    clock.complete_move()
    assert clock.remaining[chess.WHITE] == 30
    time_source.advance(29)
    clock.complete_move()
    assert clock.remaining[chess.BLACK] == 30
    assert clock.active == chess.WHITE


def test_tournament_stages_advance_for_each_player_independently(time_source):
    clock = clock_for("2/10s+1;20s+2", time_source)
    for _ in range(3):
        time_source.advance(2)
        clock.complete_move()
    assert clock.stage_index[chess.WHITE] == 1
    assert clock.stage_index[chess.BLACK] == 0
    assert clock.remaining[chess.WHITE] == 28
    assert clock.remaining[chess.BLACK] == 9
    time_source.advance(2)
    clock.complete_move()
    assert clock.remaining[chess.BLACK] == 28
    time_source.advance(1)
    clock.complete_move()
    assert clock.remaining[chess.WHITE] == 29


def test_local_save_restores_paused_with_no_new_delay(time_source):
    clock = clock_for("delay:1+5", time_source)
    time_source.advance(3)
    snapshot = clock.snapshot()
    time_source.advance(1000)
    restored = GameClock.restore(
        clock.control, snapshot, now=time_source.now, wall_now=time_source.wall_now
    )
    assert not restored.running
    assert restored.delay_left == 2
    restored.start()
    time_source.advance(4)
    restored.tick()
    assert restored.remaining[chess.WHITE] == 58


def test_correspondence_deadline_survives_closing_the_app(time_source):
    clock = clock_for("correspondence:1d", time_source)
    time_source.advance(30)
    snapshot = clock.snapshot()
    time_source.advance(3600)
    restored = GameClock.restore(
        clock.control, snapshot, now=time_source.now, wall_now=time_source.wall_now
    )
    assert restored.running
    assert restored.remaining[chess.WHITE] == 86400 - 3630
    assert restored.remaining[chess.BLACK] == 86400
    with pytest.raises(ValueError, match="deadlines"):
        restored.pause()


def test_correspondence_can_expire_while_closed(time_source):
    clock = clock_for("correspondence:1d", time_source)
    snapshot = clock.snapshot()
    time_source.advance(86401)
    restored = GameClock.restore(
        clock.control, snapshot, now=time_source.now, wall_now=time_source.wall_now
    )
    assert restored.flagged == chess.WHITE
    assert not restored.running


def test_wall_clock_changes_do_not_change_a_live_local_clock(time_source):
    clock = clock_for("5", time_source)
    time_source.wall += 100000
    clock.tick()
    assert clock.remaining[chess.WHITE] == 300


def test_untimed_games_never_flag(time_source):
    clock = clock_for("untimed", time_source)
    time_source.advance(10000000)
    assert clock.complete_move() is None
    assert clock.active == chess.BLACK


@pytest.mark.parametrize(
    "seconds, expected",
    [
        (300, "05:00"),
        (19.91, "00:20.0"),
        (0.01, "00:00.1"),
        (0, "00:00.0"),
        (3600, "1:00:00"),
        (86400, "1d 00:00"),
    ],
)
def test_readable_clock_format(seconds, expected):
    assert format_clock(seconds) == expected
