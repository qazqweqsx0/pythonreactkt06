"""Доски: список доступных, создание, просмотр и удаление."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response

from access import ensure_board_access, ensure_board_owner
from config import settings
from database import execute, fetch_all, fetch_one, utc_now
from models.schemas import Board, BoardCreate
from routers.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/boards", tags=["Доски"])

# Один запрос сразу считает задачи, участников и подтягивает имя владельца.
BOARD_SELECT = """
SELECT b.id,
       b.title,
       b.owner_id,
       b.created_at,
       u.username AS owner_username,
       (SELECT COUNT(*) FROM tasks t WHERE t.board_id = b.id) AS task_count,
       1 + (SELECT COUNT(*) FROM board_members m WHERE m.board_id = b.id) AS members_count
FROM boards b
JOIN users u ON u.id = b.owner_id
"""


def load_board(board_id: int) -> dict[str, Any] | None:
    """Возвращает доску в формате ответа API или None."""
    return fetch_one(BOARD_SELECT + " WHERE b.id = ?", (board_id,))


def get_board_or_404(board_id: int) -> dict[str, Any]:
    """Возвращает доску в формате ответа API или бросает 404."""
    board = load_board(board_id)
    if board is None:
        raise HTTPException(status_code=404, detail="Доска не найдена")
    return board


@router.get("", response_model=list[Board])
def list_boards(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    """Отдаёт только доски, где пользователь владелец или участник."""
    return fetch_all(
        BOARD_SELECT
        + " WHERE b.owner_id = ? OR EXISTS ("
        "  SELECT 1 FROM board_members m WHERE m.board_id = b.id AND m.user_id = ?"
        ") ORDER BY b.id DESC",
        (current_user["id"], current_user["id"]),
    )


@router.post("", response_model=Board, status_code=201)
def create_board(
    payload: BoardCreate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Создаёт доску, владельцем становится автор запроса."""
    board_id = execute(
        "INSERT INTO boards (title, owner_id, created_at) VALUES (?, ?, ?)",
        (payload.title, current_user["id"], utc_now()),
    )
    return get_board_or_404(board_id)


@router.get("/{board_id}", response_model=Board)
def get_board(
    board_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Возвращает доску, если у пользователя есть доступ."""
    ensure_board_access(board_id, current_user["id"])
    return get_board_or_404(board_id)


@router.delete("/{board_id}", status_code=204)
def delete_board(
    board_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Удаляет доску вместе с задачами, участниками, фото и файлами на диске."""
    ensure_board_owner(board_id, current_user["id"])

    # Список файлов берём до удаления строк, чтобы потом почистить диск.
    photos = fetch_all("SELECT filename, thumb FROM photos WHERE board_id = ?", (board_id,))
    execute(
        "DELETE FROM task_assignees WHERE task_id IN "
        "(SELECT id FROM tasks WHERE board_id = ?)",
        (board_id,),
    )
    execute("DELETE FROM tasks WHERE board_id = ?", (board_id,))
    execute("DELETE FROM photos WHERE board_id = ?", (board_id,))
    execute("DELETE FROM board_members WHERE board_id = ?", (board_id,))
    execute("DELETE FROM boards WHERE id = ?", (board_id,))

    for photo in photos:
        for folder, name in (("originals", photo["filename"]), ("thumbnails", photo["thumb"])):
            try:
                (settings.upload_path / folder / name).unlink(missing_ok=True)
            except OSError as error:
                logger.warning("Не удалось удалить файл %s: %s", name, error)
    logger.info("Доска %s удалена пользователем %s", board_id, current_user["username"])
    return Response(status_code=204)
