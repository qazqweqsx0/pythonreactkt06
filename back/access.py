"""Общие проверки доступа к доскам: владелец или участник."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from database import fetch_all, fetch_one


def get_board(board_id: int) -> dict[str, Any] | None:
    """Возвращает основные поля доски из БД или None."""
    return fetch_one(
        "SELECT id, title, owner_id, created_at FROM boards WHERE id = ?",
        (board_id,),
    )


def has_access(board_id: int, user_id: int) -> bool:
    """Проверяет, что пользователь владелец доски или её участник."""
    row = fetch_one(
        "SELECT 1 AS ok FROM boards b "
        "WHERE b.id = ? AND (b.owner_id = ? OR EXISTS ("
        "  SELECT 1 FROM board_members m WHERE m.board_id = b.id AND m.user_id = ?"
        "))",
        (board_id, user_id, user_id),
    )
    return row is not None


def ensure_board_access(board_id: int, user_id: int) -> dict[str, Any]:
    """Возвращает доску, если доступ есть, иначе 404 «Доска не найдена»."""
    board = get_board(board_id)
    if board is None or not has_access(board_id, user_id):
        raise HTTPException(status_code=404, detail="Доска не найдена")
    return board


def ensure_board_owner(board_id: int, user_id: int) -> dict[str, Any]:
    """404 без доступа, 403 если пользователь не владелец доски."""
    board = ensure_board_access(board_id, user_id)
    if board["owner_id"] != user_id:
        raise HTTPException(status_code=403, detail="Действие доступно только владельцу доски")
    return board


def board_member_ids(board_id: int) -> set[int]:
    """Возвращает id владельца и всех участников доски."""
    rows = fetch_all(
        "SELECT owner_id AS user_id FROM boards WHERE id = ? "
        "UNION SELECT user_id FROM board_members WHERE board_id = ?",
        (board_id, board_id),
    )
    return {row["user_id"] for row in rows}
