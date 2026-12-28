"""The drawing behind the board: Sixel encoding, partial redraws, blocks, and movement."""

import re

import chess
import chess.engine
import pytest
from PIL import Image, ImageChops
from textual import events

from chess_line_interface import sixel
from chess_line_interface.analysis import GameReview, ReviewedMove
from chess_line_interface.analysis_widgets import evaluation_graph, white_share
from chess_line_interface.app import ChessApp
from chess_line_interface.artwork import BoardPainter, BoardView
from chess_line_interface.blocks import DIGITS, big_digits, picture_rows, quadrants_supported
from chess_line_interface.game import GameSession
from chess_line_interface.themes import THEMES, get_color_theme
from chess_line_interface.time_controls import parse_control
from chess_line_interface.widgets import ChessBoard, ClockCard, MoveHistory, moved_pieces

WALNUT = get_color_theme("walnut")


def decode(sequence):
    """Read a Sixel sequence back into rows of color numbers, as a terminal would."""
    body = re.fullmatch(r"\x1bP0;1;0q(.*)\x1b\\", sequence, re.DOTALL).group(1)
    width, height = map(int, re.match(r'"1;1;(\d+);(\d+)', body).groups())
    rows = [[None] * width for _ in range(height)]
    body = re.sub(r'^"[\d;]+', "", body)
    colors = {}
    x = band = color = 0
    for token in re.finditer(r"#(\d+)(;2;(\d+);(\d+);(\d+))?|!(\d+)([?-~])|([?-~])|([$-])", body):
        if token.group(1):
            color = int(token.group(1))
            if token.group(2):
                colors[color] = tuple(int(token.group(i)) for i in (3, 4, 5))
        elif token.group(9):
            x = 0
            band += token.group(9) == "-"
        else:
            bits = ord(token.group(7) or token.group(8)) - 63
            for _ in range(int(token.group(6) or 1)):
                for bit in range(6):
                    if bits >> bit & 1:
                        rows[band * 6 + bit][x] = color
                x += 1
    return rows, colors


@pytest.mark.parametrize("size", [(1, 1), (14, 28), (37, 20)])
def test_sixel_pictures_decode_to_the_same_pixels(size):
    image = Image.new("RGB", size)
    image.putdata([(x * 6, y * 9, (x + y) * 3) for y in range(size[1]) for x in range(size[0])])
    indexed = sixel.to_palette(image, sixel.make_palette(image))
    rows, colors = decode(sixel.encode(indexed))
    assert [index for row in rows for index in row] == list(indexed.tobytes())
    palette = indexed.getpalette()
    for index in {index for row in rows for index in row}:
        expected = [round(value * 100 / 255) for value in palette[index * 3 : index * 3 + 3]]
        assert list(colors[index]) == expected


def view_of(board, **kwargs):
    pieces = {square: piece.symbol() for square, piece in board.piece_map().items()}
    return BoardView(pieces, {}, **kwargs)


@pytest.mark.parametrize("theme", THEMES, ids=lambda theme: theme.id)
@pytest.mark.parametrize("flipped", [False, True])
def test_redrawing_changed_squares_gives_the_whole_new_board(theme, flipped):
    painter = BoardPainter(400, 392, theme)
    board = chess.Board()
    before = view_of(board, flipped=flipped)
    board.push_san("e4")
    after = view_of(board, flipped=flipped)
    after.colors[chess.E4] = theme.last_light
    changed = after.changes(before)
    assert {chess.E2, chess.E4} <= changed
    picture = painter.paint(before)
    box = painter.box(changed, flipped)
    picture.paste(painter.paint(after, box), box[:2])
    assert ImageChops.difference(picture, painter.paint(after)).getbbox() is None


@pytest.mark.parametrize("flipped", [False, True])
def test_every_square_is_found_where_it_is_drawn(flipped):
    painter = BoardPainter(410, 400, WALNUT)
    for square in chess.SQUARES:
        x, y = painter.corner(square, flipped)
        assert painter.square_at(x, y, flipped) == square
        assert painter.square_at(x + painter.square - 1, y + painter.square - 1, flipped) == square
    assert painter.square_at(0, 0, flipped) is None


@pytest.mark.parametrize(
    "setup, move, expected",
    [
        (chess.STARTING_FEN, "e2e4", [("P", chess.E2, chess.E4)]),
        ("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", "e4d5", [("P", chess.E4, chess.D5)]),
        ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6", [("P", chess.E5, chess.D6)]),
        ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a7a8q", [("Q", chess.A7, chess.A8)]),
        (
            "4k3/8/8/8/8/8/8/4K2R w K - 0 1",
            "e1g1",
            [("R", chess.H1, chess.F1), ("K", chess.E1, chess.G1)],
        ),
    ],
)
def test_the_pieces_that_moved_are_found_forwards_and_backwards(setup, move, expected):
    board = chess.Board(setup)
    before = view_of(board).pieces
    board.push_uci(move)
    after = view_of(board).pieces
    assert sorted(moved_pieces(before, after)) == sorted(expected)
    back = [(before[start], end, start) for _, start, end in expected]
    assert sorted(moved_pieces(after, before)) == sorted(back)


async def test_a_move_slides_and_ends_on_the_finished_board(tmp_path, monkeypatch):
    # Without this, Textual leaves out everything that a terminal would receive.
    monkeypatch.setattr(ChessApp, "is_headless", False)
    app = ChessApp(show_setup=False, auto_save=False, data_dir=tmp_path, renderer="sixel")
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2")
        await pilot.pause()
        board = app.query_one(ChessBoard)
        frames = []
        overlay = board.picture.overlay
        monkeypatch.setattr(
            board.picture, "overlay", lambda part, at: (frames.append(at), overlay(part, at))
        )
        await pilot.press("e", "4", "enter")
        await pilot.pause(0.6)
        assert len(set(frames)) > 1
        assert board._animation is None
        assert ImageChops.difference(board.picture.image, board.board_png()).getbbox() is None

        # A new position during a movement finishes that movement at once.
        app.make_move("e5")
        app.make_move("Nf3")
        app.action_flip()
        await pilot.pause(0.6)
        assert ImageChops.difference(board.picture.image, board.board_png()).getbbox() is None


async def test_the_mouse_only_redraws_what_changed(tmp_path, monkeypatch):
    monkeypatch.setattr(ChessApp, "is_headless", False)
    game = GameSession(parse_control("untimed"))
    game.start()
    app = ChessApp(game, show_setup=False, auto_save=False, data_dir=tmp_path, renderer="sixel")
    async with app.run_test(size=(120, 44)) as pilot:
        written = []
        monkeypatch.setattr(app._driver, "write", written.append)
        board, sheet = app.query_one(ChessBoard), app.query_one(MoveHistory)
        width, height = board.picture.image.size

        def pictures():
            sizes = re.findall(r'\x1bP0;1;0q"1;1;(\d+);(\d+)', "".join(written))
            written.clear()
            return [(int(w), int(h)) for w, h in sizes if (w, h) != ("1", "1")]

        def mouse(event, x, y, button=0):
            app.post_message(event(None, x, y, 0, 0, button, False, False, False, x, y))

        app.refresh()
        for _ in range(100):  # A slow computer is still drawing the first screen.
            await pilot.pause(0.1)
            if not pictures() and board.picture.can_draw:
                break

        # Moving over the board and the panel, then dragging from the panel over the board.
        for x in range(2, 118, 4):
            mouse(events.MouseMove, x, 20)
        mouse(events.MouseDown, *sheet.region.offset, 1)
        for x in range(sheet.region.x, 10, -6):
            mouse(events.MouseMove, x, 20, 1)
        mouse(events.MouseUp, 10, 20, 1)
        await pilot.pause(0.2)
        assert pictures() == []

        # Selecting a knight redraws its square, its two targets, and the old cursor.
        x, y = board.region.offset + board.square_offset(chess.G1)
        mouse(events.MouseDown, x, y, 1)
        mouse(events.MouseUp, x, y, 1)
        await pilot.pause(0.2)
        assert board.selected == chess.G1
        sent = pictures()
        assert sent and sum(w * h for w, h in sent) < width * height / 6

        # A dialog covers the board, so closing it needs the whole picture again.
        await pilot.press("f7", "escape")
        await pilot.pause(0.2)
        assert (width, height) in pictures()


async def test_dragging_a_piece_plays_the_move(tmp_path):
    app = ChessApp(show_setup=False, auto_save=False, data_dir=tmp_path, renderer="blocks")
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("f2")
        board = app.query_one(ChessBoard)
        # Sent the way a terminal driver does, because the pilot always clicks in one place.
        for event, square in ((events.MouseDown, chess.G1), (events.MouseUp, chess.F3)):
            x, y = board.region.offset + board.square_offset(square)
            app.post_message(event(None, x, y, 0, 0, 1, False, False, False, x, y))
        await pilot.pause()
        assert [move.san for move in app.game.moves] == ["Nf3"]


async def test_score_sheet_opens_the_clicked_move(tmp_path):
    game = GameSession(parse_control("untimed"))
    game.start()
    for move in ("e4", "e5", "Nf3", "Nc6"):
        game.play(move)
    app = ChessApp(game, show_setup=False, auto_save=False, data_dir=tmp_path, renderer="blocks")
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.pause()
        sheet = app.query_one(MoveHistory)
        assert sheet.moves == ("e4", "e5", "Nf3", "Nc6")
        text = "\n".join(sheet.render_line(y).text for y in range(4))
        assert re.search(r"1 +e4 +e5", text) and re.search(r"2 +Nf3 +Nc6", text)
        await pilot.click("#score-sheet", offset=(8, 2))
        await pilot.pause()
        assert app.review_ply == 3
        sheet.focus()
        await pilot.press("left", "enter")
        assert app.review_ply == 2


async def test_captured_pieces_and_the_lead_are_shown(tmp_path):
    game = GameSession(parse_control("untimed"))
    game.start()
    for move in ("e4", "d5", "exd5", "Qxd5", "Nc3", "Qxg2", "Bxg2"):
        game.play(move)
    app = ChessApp(game, show_setup=False, auto_save=False, data_dir=tmp_path, renderer="blocks")
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.pause()

        def captures(color):
            card = app.query_one(f"#{color}-clock", ClockCard)
            return str(card.query_one(".clock-captures").render())

        assert "♟" in captures("white") and "♛" in captures("white")
        assert "+8" in captures("white")
        assert captures("black").count("♟") == 2 and "+" not in captures("black")


@pytest.mark.parametrize("quadrants", [False, True])
def test_block_pictures_keep_flat_areas_and_edges(quadrants):
    image = Image.new("RGB", (160, 80), "#102030")
    image.paste("#F0E0D0", (80, 0, 160, 80))
    rows = picture_rows(image, 16, 2, quadrants=quadrants)
    assert [len(row) for row in rows] == [16, 16]
    assert rows[0][0].style.bgcolor.name == "#102030"
    assert rows[0][15].style.bgcolor.name == "#f0e0d0"
    used = {segment.text for row in rows for segment in row}
    assert quadrants or used == {"▀"}


def test_quarter_blocks_need_a_modern_windows_terminal():
    assert quadrants_supported({}, "linux")
    assert quadrants_supported({"WT_SESSION": "1"}, "win32")
    assert not quadrants_supported({}, "win32")


def test_big_digits_line_up():
    assert set("0123456789:") <= set(DIGITS)
    rows = big_digits("12:34").plain.split("\n")
    assert len(rows) == 3 and len({len(row) for row in rows}) == 1
    assert big_digits("1d 4h") is None


def test_evaluation_graph_rises_with_white_and_marks_mistakes():
    def move(ply, centipawns, judgement="good"):
        score, best = chess.engine.Cp(centipawns), chess.Move.from_uci("e2e4")
        return ReviewedMove(
            ply, chess.WHITE, f"{ply}.", "e4", judgement, score, score, 0, best, "e4"
        )

    review = GameReview("id", (), (move(1, 0), move(2, -900, "blunder"), move(3, 900)))
    rows = evaluation_graph(review, 30, 6, marks="red").plain.split("\n")

    def filled(column):
        return sum(row[column] == "█" for row in rows[:-1])

    assert rows[-1].strip() == "▲" and rows[-1].index("▲") == 15
    assert filled(12) < filled(2) < filled(27)
    assert white_share(chess.engine.Cp(0)) == 50
    assert white_share(chess.engine.Mate(3)) == 100
    assert white_share(chess.engine.Mate(-3)) == 0
