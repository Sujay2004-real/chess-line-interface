"""Evaluations, move judgements, and the analysis, hint, and review controls."""

import asyncio
import io
from pathlib import Path

import chess
import chess.pgn
import pytest
from chess.engine import Cp, EngineError, Mate, MateGiven
from textual.widgets import Static

from chess_line_interface.analysis import (
    Analyst,
    Evaluation,
    GameReview,
    Line,
    finished_evaluation,
    judge_move,
    review_game,
    score_label,
    win_chance,
)
from chess_line_interface.analysis_widgets import EvalBar, GameReviewScreen, fill_rows
from chess_line_interface.app import ChessApp
from chess_line_interface.engine import MISSING_ENGINE, ComputerOpponent
from chess_line_interface.game import GameSession
from chess_line_interface.time_controls import parse_control
from chess_line_interface.widgets import ChessBoard

# 2. Qg4 hangs the queen to 2... Bxg4.
QUEEN_BLUNDER = ("e4", "d5", "Qg4", "Bxg4", "Nc3", "Nf6")


def evaluation(score, move="e2e4"):
    return Evaluation((Line(score, (chess.Move.from_uci(move),)),))


def played(time_source, *moves, spec="untimed", **kwargs):
    game = GameSession(
        parse_control(spec), now=time_source.now, wall_now=time_source.wall_now, **kwargs
    )
    game.start()
    for move in moves:
        game.play(move)
    return game


def app_for(game, tmp_path, stockfish=Path("fake")):
    return ChessApp(game, data_dir=tmp_path, show_setup=False, auto_save=False, stockfish=stockfish)


async def until(pilot, condition):
    for _ in range(200):
        if condition():
            return
        await pilot.pause(0.05)
    raise AssertionError("The app did not reach the expected state.")


def message(app):
    return str(app.main_query("#activity", Static).content)


@pytest.mark.parametrize(
    "score, label",
    [
        (Cp(35), "+0.35"),
        (Cp(-120), "-1.20"),
        (Cp(0), "0.00"),
        (Mate(3), "M3"),
        (Mate(-2), "-M2"),
        (MateGiven, "1-0"),
        (Mate(0), "0-1"),
    ],
)
def test_scores_have_short_labels(score, label):
    assert score_label(score) == label


def test_win_chance_is_symmetric_and_capped():
    assert win_chance(Cp(0)) == 50
    assert win_chance(Cp(150)) + win_chance(Cp(-150)) == pytest.approx(100)
    assert win_chance(Mate(4)) == win_chance(MateGiven) == win_chance(Cp(5000))


@pytest.mark.parametrize(
    "fen, label",
    [
        ("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3", "0-1"),
        ("R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1", "1-0"),
        ("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", "0.00"),
        ("7k/8/6K1/8/8/8/8/8 b - - 0 1", "0.00"),
    ],
)
def test_finished_positions_need_no_engine(fen, label):
    result = finished_evaluation(chess.Board(fen))
    assert result.best is None
    assert score_label(result.score) == label


def test_unfinished_positions_need_the_engine():
    assert finished_evaluation(chess.Board()) is None


@pytest.mark.parametrize(
    "after, judgement",
    [(0, "good"), (-60, "inaccuracy"), (-120, "mistake"), (-200, "blunder"), (50, "good")],
)
def test_moves_are_judged_by_lost_winning_chances(after, judgement):
    board = chess.Board()
    move = chess.Move.from_uci("d2d4")
    judged = judge_move(board, move, evaluation(Cp(0)), evaluation(Cp(after)))
    assert judged.judgement == judgement
    assert judged.best_san == "e4"
    # The same loss for Black has the opposite sign.
    board.push_san("e4")
    move = chess.Move.from_uci("a7a6")
    judged = judge_move(board, move, evaluation(Cp(0), "e7e5"), evaluation(Cp(-after)))
    assert judged.judgement == judgement
    assert judged.color == chess.BLACK
    assert judged.number == "1..."


def test_the_same_pawn_matters_less_in_a_decided_game():
    move = chess.Move.from_uci("d2d4")
    judged = judge_move(chess.Board(), move, evaluation(Cp(900)), evaluation(Cp(780)))
    assert judged.judgement == "good"


def test_best_forced_and_mating_moves_never_lose_anything():
    board = chess.Board()
    best = judge_move(board, chess.Move.from_uci("e2e4"), evaluation(Cp(30)), evaluation(Cp(-90)))
    assert (best.judgement, best.lost) == ("best", 0)

    board = chess.Board("k7/8/1K6/8/8/8/8/7R b - - 0 1")
    only = chess.Move.from_uci("a8b8")
    forced = judge_move(board, only, evaluation(Cp(500), "a8b8"), evaluation(Mate(1)))
    assert (forced.judgement, forced.symbol, forced.lost) == ("forced", "", 0)

    board = chess.Board("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1")
    mate = chess.Move.from_uci("a1a8")
    after = finished_evaluation(chess.Board("R5k1/5ppp/8/8/8/8/8/6K1 b - - 1 1"))
    assert judge_move(board, mate, evaluation(Cp(500), "a1b1"), after).best_san == "Ra8#"


def test_accuracy_is_missing_for_a_player_without_moves():
    review = GameReview("id", (), ())
    assert review.accuracy(chess.WHITE) is None
    assert review.key_moments == ()


def test_the_bar_puts_the_bottom_player_at_the_bottom():
    blocks = [cell[0] for cell in fill_rows(75, 4, flipped=False)]
    assert blocks == [" ", "█", "█", "█"]
    assert [cell[0] for cell in fill_rows(75, 4, flipped=True)] == [" ", " ", " ", "█"]
    assert fill_rows(75, 4, flipped=False)[0][2] == fill_rows(75, 4, flipped=True)[3][1]
    assert [cell[0] for cell in fill_rows(0, 2, flipped=False)] == [" ", " "]


async def test_review_finds_the_hanging_queen(fake_engine, time_source):
    game = played(time_source, *QUEEN_BLUNDER)
    analyst = Analyst(Path("fake"))
    progress = []
    try:
        review = await review_game(
            analyst,
            game.root_board(),
            game.line_moves(),
            game_id=game.id,
            on_progress=progress.append,
        )
    finally:
        analyst.close()
    assert progress == [1, 2, 3, 4, 5, 6]
    queen = review.moves[2]
    assert (queen.number, queen.san, queen.ply) == ("2.", "Qg4", 3)
    assert queen.judgement == "blunder"
    assert review.moves[3].judgement == "best"
    assert review.count(chess.WHITE, "blunder") == 1
    assert review.accuracy(chess.BLACK) > review.accuracy(chess.WHITE)
    assert review.covers(game.id, game.line_moves())
    assert not review.covers(game.id, game.line_moves()[:-1])


async def test_analysis_shows_the_evaluation_and_explores_without_changing_the_game(
    fake_engine, time_source, tmp_path
):
    app = app_for(played(time_source, "e4", "d5", spec="3+2"), tmp_path)
    async with app.run_test(size=(120, 44)) as pilot:
        bar = app.query_one(EvalBar)
        assert not bar.display
        await pilot.press("f10")
        assert app.analyzing and app.studying and bar.display
        assert not app.game.clock.running
        await until(pilot, lambda: app.evaluation is not None)
        assert app.evaluation.best == chess.Move.from_uci("e4d5")
        assert app.query_one(ChessBoard)._hint == (chess.E4, chess.D5)
        assert "best exd5" in str(app.main_query("#board-caption", Static).content)

        app.make_move("Nf3")
        assert app.line == "analysis-1"
        app.make_move("dxe4")
        assert app.game.line_moves("analysis-1") == ["e2e4", "d7d5", "g1f3", "d5e4"]
        await pilot.press("ctrl+left")
        app.make_move("dxe4")  # Following the line again does not copy it.
        assert (app.line, app.review_ply) == ("analysis-1", 4)
        await pilot.press("ctrl+left")
        app.make_move("a6")
        assert app.line == "analysis-2"
        assert [move.san for move in app.game.moves] == ["e4", "d5"]

        await pilot.press("f3")
        assert not app.analyzing and not bar.display
        assert app.evaluation is None
        assert app.query_one(ChessBoard)._hint == ()


async def test_analysis_handles_a_finished_position(fake_engine, time_source, tmp_path):
    app = app_for(played(time_source, "f3", "e5", "g4", "Qh4#"), tmp_path)
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f10")
        assert score_label(app.evaluation.score) == "0-1"
        with pytest.raises(ValueError, match="has ended"):
            app.make_move("a3")
        assert not app.game.variations


async def test_hints_show_the_piece_first_and_then_the_move(fake_engine, time_source, tmp_path):
    app = app_for(played(time_source, "e4", "d5"), tmp_path)
    async with app.run_test(size=(120, 44)) as pilot:
        board = app.query_one(ChessBoard)
        await pilot.press("ctrl+t")
        await until(pilot, lambda: board._hint)
        assert board._hint == (chess.E4,)
        assert "pawn on e4" in message(app)
        assert app.game.clock.running and not app.studying
        await pilot.press("ctrl+t")
        assert board._hint == (chess.E4, chess.D5)
        assert "exd5" in message(app)
        app.make_move("Nc3")
        assert board._hint == ()


async def test_no_hints_on_the_computers_turn(fake_engine, time_source, tmp_path):
    game = played(time_source, computer=ComputerOpponent(chess.WHITE, "easy"))
    game.pause()
    app = app_for(game, tmp_path)
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("ctrl+t")
        assert message(app) == "It is Stockfish's turn."


async def test_game_review_marks_the_moves_and_opens_the_mistake(
    fake_engine, time_source, tmp_path
):
    game = played(time_source, *QUEEN_BLUNDER)
    game.resign()
    app = app_for(game, tmp_path)
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("ctrl+r")
        await until(pilot, lambda: isinstance(app.screen, GameReviewScreen))
        ply = app.review.key_moments[0].ply
        await pilot.press("enter")
        assert app.review_ply == ply
        history = app.main_query("#score-sheet", object)
        assert str(history.get_option_at_index(2).prompt) == "2. Qg4 ??"
        await pilot.press("ctrl+home")
        for _ in range(3):
            await pilot.press("ctrl+right")
        assert message(app).startswith("2. Qg4 was a blunder")

        app.run_command("export reviewed")
        exported = chess.pgn.read_game(io.StringIO((tmp_path / "reviewed.pgn").read_text()))
        node = list(exported.mainline())[2]
        assert chess.pgn.NAG_BLUNDER in node.nags
        assert node.eval() is not None

        await pilot.press("ctrl+r")  # The finished review opens again without a new search.
        assert isinstance(app.screen, GameReviewScreen)


async def test_loading_another_game_cancels_the_review(fake_engine, time_source, tmp_path):
    app = app_for(played(time_source, *QUEEN_BLUNDER), tmp_path)
    async with app.run_test(size=(120, 44)) as pilot:
        app.run_command("save first")
        await pilot.press("f10", "ctrl+r")
        app.run_command("load first")
        assert app._review_worker is None and app.review is None
        assert not app.analyzing
        await pilot.pause(0.3)
        assert app.review is None and app.evaluation is None


async def test_analysis_explains_a_missing_engine(time_source, tmp_path):
    app = app_for(played(time_source, "e4"), tmp_path, stockfish=None)
    async with app.run_test(size=(120, 44)) as pilot:
        for key in ("f10", "ctrl+t", "ctrl+r"):
            app.say("")
            await pilot.press(key)
            assert message(app) == MISSING_ENGINE
        assert not app.studying


async def test_analysis_recovers_from_an_engine_that_will_not_start(
    monkeypatch, time_source, tmp_path
):
    async def fail(*args, **kwargs):
        raise EngineError("broken")

    monkeypatch.setattr(chess.engine, "popen_uci", fail)
    app = app_for(played(time_source, "e4"), tmp_path)
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f10")
        await until(pilot, lambda: not app.analyzing)
        assert message(app) == "Analysis stopped: broken"
        await pilot.press("ctrl+r")
        await until(pilot, lambda: app._review_worker is None)
        assert message(app) == "Game review stopped: broken"


@pytest.mark.parametrize("size", [(80, 24), (80, 30), (100, 38), (120, 44), (160, 50)])
async def test_the_bar_and_board_fit_supported_terminal_sizes(
    fake_engine, time_source, tmp_path, size
):
    app = app_for(played(time_source, "e4"), tmp_path)
    async with app.run_test(size=size) as pilot:
        await pilot.press("f10")
        await until(pilot, lambda: app.evaluation is not None)
        await pilot.pause()
        bar, board = app.query_one(EvalBar), app.query_one(ChessBoard)
        frame = app.query_one("#board-frame")
        assert bar.region.x >= frame.region.x
        assert bar.region.right <= board.region.x
        assert board.region.right <= frame.region.right
        assert bar.region.height == board.region.height
        assert board.region.bottom <= app.query_one("#move-input").region.y


async def test_stepping_faster_than_the_engine_can_answer(fake_engine):
    analyst = Analyst(Path("fake"))
    board = chess.Board()
    try:
        await analyst.evaluate(board, game_id="warm-up", seconds=0.1)
        for _ in range(5):
            search = asyncio.ensure_future(analyst.evaluate(board, game_id="game", seconds=5))
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            search.cancel()
        board.push_san("e4")
        result = await analyst.evaluate(board, game_id="game", seconds=0.1)
        assert result.best == chess.Move.from_uci("a7a5")
    finally:
        analyst.close()
