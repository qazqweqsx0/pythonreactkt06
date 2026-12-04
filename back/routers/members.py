"""Участники доски: список, добавление и удаление."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response

from access import ensure_board_access, ensure_board_owner
from database import execute, fetch_all, fetch_one, utc_now
from models.schemas import MemberCreate, User
from realtime.manager import manager
from routers.auth import get_current_user
from routers.notifications import notify_user
from routers.tasks import load_task

router = APIRouter(prefix="/api/boards/{board_id}/members", tags=["Участники доски"])


@router.get("", response_model=list[User])
def list_members(
    board_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """Отдаёт владельца первым, затем участников по алфавиту."""
    board = ensure_board_access(board_id, current_user["id"])
    owner = fetch_one(
        "SELECT id, username FROM users WHERE id = ?",
        (board["owner_id"],),
    )
    members = fetch_all(
        "SELECT u.id, u.username FROM board_members m "
        "JOIN users u ON u.id = m.user_id "
        "WHERE m.board_id = ? ORDER BY u.username COLLATE NOCASE",
        (board_id,),
    )
    return ([owner] if owner is not None else []) + members


@router.post("", response_model=User, status_code=201)
async def add_member(
    board_id: int,
    payload: MemberCreate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Добавляет пользователя в доску и уведомляет его."""
    board = ensure_board_owner(board_id, current_user["id"])
    user = fetch_one(
        "SELECT id, username FROM users WHERE username = ?",
        (payload.username,),
    )
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if user["id"] == board["owner_id"] or fetch_one(
        "SELECT id FROM board_members WHERE board_id = ? AND user_id = ?",
        (board_id, user["id"]),
    ) is not None:
        raise HTTPException(status_code=409, detail="Этот пользователь уже в доске")

    try:
        execute(
            "INSERT INTO board_members (board_id, user_id, added_at) VALUES (?, ?, ?)",
            (board_id, user["id"], utc_now()),
        )
    except sqlite3.IntegrityError:
        # На случай одновременного добавления одного и того же пользователя.
        raise HTTPException(status_code=409, detail="Этот пользователь уже в доске")
    text = f"{current_user['username']} добавил вас в доску «{board['title']}»"
    await notify_user(user["id"], text)
    return user


@router.delete("/{user_id}", status_code=204)
async def remove_member(
    board_id: int,
    user_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Удаляет участника, уведомляет его и выводит из комнаты доски."""
    board = ensure_board_owner(board_id, current_user["id"])
    if user_id == board["owner_id"]:
        raise HTTPException(status_code=400, detail="Владельца доски удалить нельзя")
    membership = fetch_one(
        "SELECT id FROM board_members WHERE board_id = ? AND user_id = ?",
        (board_id, user_id),
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="Участник не найден")

    execute(
        "DELETE FROM board_members WHERE board_id = ? AND user_id = ?",
        (board_id, user_id),
    )

    # Исполнитель обязан быть участником доски, поэтому снимаем его с задач.
    # Затронутые задачи пересобираем и рассылаем всем в комнате — интерфейс
    # остальных участников обновится без перезагрузки.
    changed_task_ids = [
        row["id"]
        for row in fetch_all(
            "SELECT t.id FROM tasks t JOIN task_assignees ta ON ta.task_id = t.id "
            "WHERE t.board_id = ? AND ta.user_id = ?",
            (board_id, user_id),
        )
    ]
    execute(
        "DELETE FROM task_assignees WHERE user_id = ? "
        "AND task_id IN (SELECT id FROM tasks WHERE board_id = ?)",
        (user_id, board_id),
    )
    for task_id in changed_task_ids:
        task = load_task(task_id)
        if task is not None:
            await manager.broadcast_to_board(
                board_id, {"type": "task_updated", "task": task}
            )

    text = f"{current_user['username']} удалил вас из доски «{board['title']}»"
    await notify_user(user_id, text)
    await manager.leave_board_for_user(board_id, user_id)
    return Response(status_code=204)
