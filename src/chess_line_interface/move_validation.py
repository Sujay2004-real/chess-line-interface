"""Legal move parsing with brief, position-specific rejection reasons."""

from __future__ import annotations

import re

import chess

COORDINATES = re.compile(r"^([a-h][1-8])([a-h][1-8])([nbrqkp])?$", re.IGNORECASE)
CASTLING = re.compile(r"^[o0]-[o0](?:-[o0])?[+#]?$", re.IGNORECASE)


def parse_move(board: chess.Board, text: str) -> chess.Move:
    move_text = text.strip()
    if CASTLING.fullmatch(move_text):
        move_text = move_text.upper().replace("0", "O")
    try:
        move = board.parse_san(move_text)
    except chess.AmbiguousMoveError as exc:
        raise ValueError("Move not legal: ambiguous move; add the starting file/rank.") from exc
    except ValueError:
        try:
            move = board.parse_uci(move_text.lower())
        except ValueError as exc:
            raise ValueError(f"Move not legal: {illegal_move_reason(board, move_text)}") from exc
    if not move:
        raise ValueError("Move not legal: passing a turn is not allowed.")
    if move not in board.legal_moves:
        raise ValueError(f"Move not legal: {candidate_reason(board, move)}")
    return move


def _has_geometry(piece: chess.Piece, start: chess.Square, end: chess.Square) -> bool:
    df = abs(chess.square_file(end) - chess.square_file(start))
    dr = abs(chess.square_rank(end) - chess.square_rank(start))
    if piece.piece_type == chess.KNIGHT:
        return (df, dr) in {(1, 2), (2, 1)}
    if piece.piece_type == chess.BISHOP:
        return df == dr and df > 0
    if piece.piece_type == chess.ROOK:
        return (df == 0) != (dr == 0)
    if piece.piece_type == chess.QUEEN:
        return (df == dr and df > 0) or ((df == 0) != (dr == 0))
    if piece.piece_type == chess.KING:
        return max(df, dr) == 1
    direction = 1 if piece.color else -1
    distance = (chess.square_rank(end) - chess.square_rank(start)) * direction
    return (df == 0 and distance in {1, 2}) or (df == 1 and distance == 1)


def castling_reason(board: chess.Board, kingside: bool, rook_square: int | None = None) -> str:
    king = board.king(board.turn)
    if king is None:
        return "there is no king to castle."
    if board.is_check():
        return "cannot castle while in check."
    rank = 0 if board.turn else 7
    rooks = [
        square
        for square in board.pieces(chess.ROOK, board.turn)
        if chess.square_rank(square) == rank and (square > king) == kingside
    ]
    if not rooks:
        return "the castling rook is missing."
    rights = [
        square for square in rooks if chess.BB_SQUARES[square] & board.clean_castling_rights()
    ]
    if rook_square is not None:
        rights = [square for square in rights if square == rook_square]
    if not rights:
        return "no castling rights on that side."
    rook = max(rights) if kingside else min(rights)
    king_to = chess.square(6 if kingside else 2, rank)
    rook_to = chess.square(5 if kingside else 3, rank)
    king_path = chess.between(king, king_to)
    rook_path = chess.between(rook, rook_to)
    occupied = board.occupied & ~chess.BB_SQUARES[king] & ~chess.BB_SQUARES[rook]
    needed = king_path | rook_path | chess.BB_SQUARES[king_to] | chess.BB_SQUARES[rook_to]
    if occupied & needed:
        return "the castling path is blocked."
    transit_occupied = board.occupied & ~chess.BB_SQUARES[king]
    if any(
        board.is_attacked_by(not board.turn, square, transit_occupied)
        for square in chess.SquareSet(king_path)
    ):
        return "cannot castle through an attacked square."
    final_occupied = occupied | chess.BB_SQUARES[rook_to]
    if board.is_attacked_by(not board.turn, king_to, final_occupied):
        return "cannot castle into check."
    return "castling is unavailable in this position."


def candidate_reason(board: chess.Board, move: chess.Move) -> str:
    piece = board.piece_at(move.from_square)
    if piece is None:
        return f"no piece on {chess.square_name(move.from_square)}."
    if piece.color != board.turn:
        return f"{'White' if board.turn else 'Black'} to move; that is the opponent's piece."
    if move.from_square == move.to_square:
        return "choose a different destination."
    same_rank = chess.square_rank(move.from_square) == chess.square_rank(move.to_square)
    if piece.piece_type == chess.KING and same_rank:
        rook = board.piece_at(move.to_square)
        rook_target = rook == chess.Piece(chess.ROOK, board.turn)
        backrank = 0 if board.turn else 7
        conventional = (
            chess.square_rank(move.from_square) == backrank
            and chess.square_file(move.to_square) in {0, 2, 6, 7}
            and abs(chess.square_file(move.to_square) - chess.square_file(move.from_square)) > 1
        )
        if rook_target or (not board.chess960 and conventional):
            return castling_reason(
                board,
                board.is_kingside_castling(move),
                move.to_square if rook_target else None,
            )
        if board.chess960 and conventional:
            return "Chess960 castling uses king-to-rook squares."
    target = board.piece_at(move.to_square)
    if target and target.color == board.turn:
        return f"your own piece occupies {chess.square_name(move.to_square)}."
    if move.promotion:
        if piece.piece_type != chess.PAWN:
            return "only pawns can promote."
        if move.promotion not in {chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT}:
            return "promote only to Q, R, B, or N."
        if chess.square_rank(move.to_square) != (7 if piece.color else 0):
            return "promotion is only on the last rank."
    if piece.piece_type == chess.PAWN:
        df = abs(chess.square_file(move.to_square) - chess.square_file(move.from_square))
        direction = 1 if piece.color else -1
        distance = (
            chess.square_rank(move.to_square) - chess.square_rank(move.from_square)
        ) * direction
        if distance <= 0:
            return "pawns cannot move sideways or backwards."
        if df == 0:
            if target:
                return "a pawn cannot capture straight ahead."
            if distance == 2:
                if chess.square_rank(move.from_square) != (1 if piece.color else 6):
                    return "double pawn moves require the starting rank."
                middle = move.from_square + 8 * direction
                if board.piece_at(middle):
                    return f"the pawn's path is blocked on {chess.square_name(middle)}."
            elif distance != 1:
                return "a pawn advances one square."
        elif df == 1 and distance == 1:
            if not target and not board.is_en_passant(move):
                return "pawn capture needs an enemy piece or en passant."
        else:
            return "pawns move forward and capture diagonally."
        if chess.square_rank(move.to_square) == (7 if piece.color else 0) and not move.promotion:
            return "choose a promotion: Q, R, B, or N."
    elif not _has_geometry(piece, move.from_square, move.to_square):
        return {
            chess.KNIGHT: "a knight moves in an L-shape.",
            chess.BISHOP: "a bishop moves diagonally.",
            chess.ROOK: "a rook moves in straight lines.",
            chess.QUEEN: "a queen moves straight or diagonally.",
            chess.KING: "a king moves one square.",
        }[piece.piece_type]
    if piece.piece_type in {chess.BISHOP, chess.ROOK, chess.QUEEN}:
        blocked = chess.between(move.from_square, move.to_square) & board.occupied
        if blocked:
            return f"the path is blocked on {chess.square_name(chess.lsb(blocked))}."
    if board.is_pseudo_legal(move):
        if board.is_check():
            return "you must get out of check."
        if piece.piece_type == chess.KING:
            return "that square is under attack."
        return "that move exposes your king to check."
    return "that piece cannot reach the destination."


def illegal_move_reason(board: chess.Board, text: str) -> str:
    if text in {"--", "0000", "Z0", "@@@@"}:
        return "passing a turn is not allowed."
    if CASTLING.fullmatch(text):
        return castling_reason(board, text.upper().replace("0", "O").count("-") == 1)
    coordinate = COORDINATES.fullmatch(text)
    if coordinate:
        promotion = coordinate[3]
        move = chess.Move(
            chess.parse_square(coordinate[1].lower()),
            chess.parse_square(coordinate[2].lower()),
            chess.PIECE_SYMBOLS.index(promotion.lower()) if promotion else None,
        )
        return candidate_reason(board, move)
    match = chess.SAN_REGEX.fullmatch(text)
    if not match:
        return "unrecognized notation; use e4, Nf3, or e2e4."
    piece_type = chess.PIECE_SYMBOLS.index(match[1].lower()) if match[1] else chess.PAWN
    target = chess.parse_square(match[4])
    promotion = chess.PIECE_SYMBOLS.index(match[5].lstrip("=").lower()) if match[5] else None
    sources = [
        square
        for square in board.pieces(piece_type, board.turn)
        if (not match[2] or chess.square_file(square) == chess.FILE_NAMES.index(match[2]))
        and (not match[3] or chess.square_rank(square) == int(match[3]) - 1)
    ]
    if not sources:
        return f"no matching {chess.piece_name(piece_type)} to move."
    candidates = [chess.Move(square, target, promotion) for square in sources]
    for move in candidates:
        if board.is_pseudo_legal(move):
            return candidate_reason(board, move)
    for move in candidates:
        if _has_geometry(chess.Piece(piece_type, board.turn), move.from_square, target):
            return candidate_reason(board, move)
    if len(candidates) == 1:
        return candidate_reason(board, candidates[0])
    return f"no {chess.piece_name(piece_type)} can reach {chess.square_name(target)}."
