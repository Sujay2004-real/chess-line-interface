"""A minimal UCI engine for tests: it wins the most material it can in one move.

Among equal moves it plays the first in sorted UCI order. The evaluation is the material
balance after its move, so tests can predict which moves are blunders.

Pass --no-skill to omit the "Skill Level" option, imitating a non-Stockfish engine.
"""

import sys

import chess

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def search(board: chess.Board) -> tuple[str, int]:
    side = board.turn
    best = ("0000", 0)
    for move in sorted(board.legal_moves, key=chess.Move.uci):
        board.push(move)
        score = 100 * sum(
            value * (len(board.pieces(piece, side)) - len(board.pieces(piece, not side)))
            for piece, value in VALUES.items()
        )
        board.pop()
        if best[0] == "0000" or score > best[1]:
            best = (move.uci(), score)
    return best


def main() -> None:
    skill = "--no-skill" not in sys.argv
    board = chess.Board()
    for line in sys.stdin:
        words = line.split()
        if not words:
            continue
        command = words[0]
        if command == "uci":
            print("id name FakeFish")
            if skill:
                print("option name Skill Level type spin default 20 min 0 max 20")
            print("uciok")
        elif command == "isready":
            print("readyok")
        elif command == "position":
            moves = words.index("moves") if "moves" in words else len(words)
            if words[1] == "startpos":
                board = chess.Board()
            else:
                board = chess.Board(" ".join(words[2:moves]))
            for move in words[moves + 1 :]:
                board.push_uci(move)
        elif command == "go":
            move, score = search(board)
            print(f"info depth 1 score cp {score} pv {move}")
            print(f"bestmove {move}")
        elif command == "quit":
            break
        sys.stdout.flush()


if __name__ == "__main__":
    main()
