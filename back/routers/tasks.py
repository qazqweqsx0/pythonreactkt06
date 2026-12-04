"""Задачи доски: список, создание, изменение, удаление и real-time события."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response

from database import execute, fetch_all, fetch_one, utc_now
from models.schemas import Task, TaskCreate, TaskUpdate, notification_payload
from realtime.manager import manager
from routers.auth import get_current_user


router = APIRouter(tags=["Задачи"])

# Джойн нужен, чтобы в Task сразу было имя исполнителя.
TASK_SELECT = """
SELECT t.id,
       t.board_id,
       t.title,
       t.description,
       t.status,
       t.position,
       t.assignee_id,
       t.created_at,
       u.username AS assignee_username
FROM tasks t
LEFT JOIN users u ON u.id = t.assignee_id
"""


def load_task(task_id: int) -> dict[str, Any] | None:
    """Возвращает задачу в формате ответа API или None."""
    return fetch_one(TASK_SELECT + " WHERE t.id = ?", (task_id,))


def ensure_board_exists(board_id: int) -> None:
    """Бросает 404, если доски с таким id нет."""
    if fetch_one("SELECT id FROM boards WHERE id = ?", (board_id,)) is None:
        raise HTTPException(status_code=404, detail="Доска не найдена")


def ensure_task_exists(task_id: int) -> dict[str, Any]:
    """Возвращает задачу или бросает 404."""
    task = load_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return task


@router.get("/api/boards/{board_id}/tasks", response_model=list[Task])
def list_tasks(
    board_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """Отдаёт задачи доски, отсортированные по position."""
    ensure_board_exists(board_id)
    return fetch_all(
        TASK_SELECT + " WHERE t.board_id = ? ORDER BY t.position, t.id",
        (board_id,),
    )


@router.post("/api/boards/{board_id}/tasks", response_model=Task, status_code=201)
async def create_task(
    board_id: int,
    payload: TaskCreate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Создаёт задачу в конце колонки и рассылает task_created."""
    ensure_board_exists(board_id)
    # Новая задача встаёт последней в своей колонке.
    row = fetch_one(
        "SELECT COALESCE(MAX(position), 0) + 1 AS next_position "
        "FROM tasks WHERE board_id = ? AND status = ?",
        (board_id, payload.status),
    )
    next_position = float(row["next_position"]) if row else 1.0
    task_id = execute(
        "INSERT INTO tasks (board_id, title, description, status, position, assignee_id, created_at) "
        "VALUES (?, ?, ?, ?, ?, NULL, ?)",
        (board_id, payload.title, payload.description, payload.status, next_position, utc_now()),
    )
    task = ensure_task_exists(task_id)
    await manager.broadcast_to_board(board_id, {"type": "task_created", "task": task})
    return task


@router.patch("/api/tasks/{task_id}", response_model=Task)
async def update_task(
    task_id: int,
    payload: TaskUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Меняет переданные поля задачи и при необходимости шлёт уведомление."""
    task = ensure_task_exists(task_id)
    changes = payload.model_dump(exclude_unset=True)

    fields: list[str] = []
    values: list[Any] = []
    for field in ("title", "description", "status", "position"):
        if changes.get(field) is not None:
            fields.append(f"{field} = ?")
            values.append(changes[field])

    new_assignee_id = task["assignee_id"]
    assignee_changed = False
    if "assignee_id" in changes:
        new_assignee_id = changes["assignee_id"]
        if new_assignee_id is not None and fetch_one(
            "SELECT id FROM users WHERE id = ?", (new_assignee_id,)
        ) is None:
            raise HTTPException(status_code=400, detail="Пользователь не найден")
        if new_assignee_id != task["assignee_id"]:
            assignee_changed = True
            fields.append("assignee_id = ?")
            values.append(new_assignee_id)

    if fields:
        values.append(task_id)
        execute(f"UPDATE tasks SET {', '.join(fields)} WHERE id = ?", tuple(values))

    updated = ensure_task_exists(task_id)
    await manager.broadcast_to_board(
        updated["board_id"], {"type": "task_updated", "task": updated}
    )

    # Уведомляем только нового исполнителя и только если назначил не он сам.
    if assignee_changed and new_assignee_id is not None and new_assignee_id != current_user["id"]:
        text = f"{current_user['username']} назначил вам задачу «{updated['title']}»"
        notification_id = execute(
            "INSERT INTO notifications (user_id, text, is_read, created_at) VALUES (?, ?, 0, ?)",
            (new_assignee_id, text, utc_now()),
        )
        notification = fetch_one(
            "SELECT id, text, is_read, created_at FROM notifications WHERE id = ?",
            (notification_id,),
        )
        if notification is not None:
            await manager.send_to_user(
                new_assignee_id,
                {"type": "notification", "notification": notification_payload(notification)},
            )
    return updated


@router.delete("/api/tasks/{task_id}", status_code=204)
async def delete_task(
    task_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Удаляет задачу и рассылает task_deleted."""
    task = ensure_task_exists(task_id)
    execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    await manager.broadcast_to_board(
        task["board_id"], {"type": "task_deleted", "task_id": task_id}
    )
    return Response(status_code=204)
