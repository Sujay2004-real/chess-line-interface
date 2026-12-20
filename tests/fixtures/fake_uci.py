"""A minimal UCI engine for tests: it plays the first legal move in sorted UCI order.

Pass --no-skill to omit the "Skill Level" option, imitating a non-Stockfish engine.
"""

import sys

import chess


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
            legal = sorted(move.uci() for move in board.legal_moves)
            print(f"bestmove {legal[0] if legal else '0000'}")
        elif command == "quit":
            break
        sys.stdout.flush()


if __name__ == "__main__":
    main()
