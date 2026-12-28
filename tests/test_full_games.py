"""Complete games, from the first move to the result, including one resumed after a crash."""

import io
import json
import os
import random
from pathlib import Path

import chess
import chess.pgn
import pytest
from fixtures.terminal import TerminalGame

from chess_line_interface.app import ChessApp
from chess_line_interface.engine import ComputerOpponent
from chess_line_interface.game import GameSession
from chess_line_interface.storage import load_game
from chess_line_interface.time_controls import parse_control

OPERA = Path(__file__).parent.parent / "examples" / "opera-game.pgn"


@pytest.mark.parametrize(
    "seed, variant, spec",
    [
        (5, "chess960", "correspondence:1d"),
        (6, "standard", "3+2"),
        (13, "chess960", "delay:5+5"),
        (14, "standard", "40/90+30;30+30"),
    ],
)
async def test_random_games_reach_a_result_and_survive_saving(
    time_source, tmp_path, seed, variant, spec
):
    choices = random.Random(seed)
    game = GameSession(
        parse_control(spec),
        variant=variant,
        chess960_position=choices.randrange(960) if variant == "chess960" else None,
        now=time_source.now,
        wall_now=time_source.wall_now,
    )
    app = ChessApp(game, data_dir=tmp_path, show_setup=False, renderer="blocks")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press("f2")
        while not game.result:
            time_source.advance(0.5)
            legal = sorted(game.board.legal_moves, key=chess.Move.uci)
            app.make_move(game.board.san(choices.choice(legal)))
            if len(game.moves) % 25 == 0:
                await pilot.pause()
                saved = load_game(app.store.autosave)
                assert saved.board.fen() == game.board.fen()
    archived = load_game(tmp_path / f"game-{game.id}.json")
    assert archived.result == game.result
    assert archived.moves == game.moves
    replay = chess.pgn.read_game(io.StringIO(game.export_pgn()))
    assert replay.end().board().fen() == game.board.fen()
    assert replay.headers["Result"] == game.result.score


def saved_moves(path: Path) -> int:
    try:
        return len(json.loads(path.read_text(encoding="utf-8"))["moves"])
    except (OSError, ValueError):
        return -1


def test_a_killed_terminal_game_resumes_and_finishes(tmp_path):
    """Play in a real terminal, kill the process mid-game, relaunch, and play to checkmate."""
    with OPERA.open(encoding="utf-8") as file:
        moves = [move.uci() for move in chess.pgn.read_game(file).mainline_moves()]
    options = ["--renderer", "blocks", "--no-terminal-setup", "--data-dir", str(tmp_path)]
    autosave = tmp_path / "autosave.json"

    def play(terminal, start, end):
        for ply in range(start, end):
            terminal.send(moves[ply] + "\r")
            terminal.wait_for(lambda ply=ply: saved_moves(autosave) == ply + 1, f"move {ply + 1}")

    terminal = TerminalGame("--time", "15+10", *options)
    try:
        terminal.wait_for(lambda: "to start" in terminal.output, "the board")
        terminal.send("/start\r")
        play(terminal, 0, 17)
    finally:
        terminal.kill()
    assert load_game(autosave).result is None

    terminal = TerminalGame(*options)
    try:
        terminal.wait_for(lambda: "unfinished" in terminal.output, "the offer to resume")
        terminal.send("\r")
        terminal.wait_for(lambda: "Loaded" in terminal.output, "the restored game")
        terminal.send("/start\r")
        play(terminal, 17, len(moves))
        terminal.send("/quit\r")
        terminal.wait_for(lambda: not terminal.running, "the game to close")
    finally:
        terminal.kill()
    finished = load_game(autosave)
    assert [move.uci for move in finished.moves] == moves
    assert finished.result.reason == "Checkmate"
    assert (tmp_path / f"game-{finished.id}.json").exists()


@pytest.mark.skipif(
    not os.environ.get("CHESS_LINE_STOCKFISH"), reason="Set CHESS_LINE_STOCKFISH to an engine."
)
@pytest.mark.parametrize("side", [chess.WHITE, chess.BLACK])
async def test_a_full_game_against_real_stockfish(tmp_path, side):
    game = GameSession(parse_control("3+2"), computer=ComputerOpponent(side, "easy"))
    app = ChessApp(
        game,
        data_dir=tmp_path,
        show_setup=False,
        renderer="blocks",
        stockfish=Path(os.environ["CHESS_LINE_STOCKFISH"]),
    )
    choices = random.Random(1)
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2")
        for _ in range(12000):
            if game.result:
                break
            assert game.clock.running, "Stockfish stopped responding."
            if not game.computer_turn:
                legal = sorted(game.board.legal_moves, key=chess.Move.uci)
                app.make_move(choices.choice(legal).uci())
            await pilot.pause(0.01)
        assert game.result, "The game did not finish."
        assert game.result.reason != "Time expired"
    assert load_game(app.store.autosave).result == game.result
