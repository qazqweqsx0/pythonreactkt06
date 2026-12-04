"""Задачи доски: список, создание, изменение, удаление и real-time события."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response

from access import board_member_ids, ensure_board_access
from config import settings
from database import execute, fetch_all, fetch_one, utc_now
from models.schemas import Task, TaskCreate, TaskUpdate, photo_payload
from realtime.manager import manager
from routers.auth import get_current_user
from routers.notifications import notify_user

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Задачи"])

TASK_SELECT = """
SELECT t.id,
       t.board_id,
       t.title,
       t.description,
       t.status,
       t.position,
       t.created_at
FROM tasks t
"""

def attach_assignees(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Добавляет задачам исполнителей одним запросом, без N+1."""
    if not tasks:
        return tasks
    task_ids = [task["id"] for task in tasks]
    placeholders = ", ".join("?" for _ in task_ids)
    rows = fetch_all(
        "SELECT ta.task_id, u.id, u.username FROM task_assignees ta "
        "JOIN users u ON u.id = ta.user_id "
        f"WHERE ta.task_id IN ({placeholders}) "
        "ORDER BY u.username COLLATE NOCASE",
        tuple(task_ids),
    )
    assignees_by_task: dict[int, list[dict[str, Any]]] = {task_id: [] for task_id in task_ids}
    for row in rows:
        assignees_by_task[row["task_id"]].append({"id": row["id"], "username": row["username"]})
    for task in tasks:
        task["assignees"] = assignees_by_task[task["id"]]
    return tasks

def attach_attachments(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Добавляет задачам вложения одним запросом, без N+1."""
    if not tasks:
        return tasks
    task_ids = [task["id"] for task in tasks]
    placeholders = ", ".join("?" for _ in task_ids)
    rows = fetch_all(
        "SELECT p.*, u.username AS uploaded_by_username FROM photos p "
        "JOIN users u ON u.id = p.uploaded_by "
        f"WHERE p.task_id IN ({placeholders}) ORDER BY p.id DESC",
        tuple(task_ids),
    )
    attachments_by_task: dict[int, list[dict[str, Any]]] = {task_id: [] for task_id in task_ids}
    for row in rows:
        attachments_by_task[row["task_id"]].append(photo_payload(row))
    for task in tasks:
        task["attachments"] = attachments_by_task[task["id"]]
    return tasks

def load_task(task_id: int) -> dict[str, Any] | None:
    """Возвращает задачу с исполнителями и вложениями или None."""
    task = fetch_one(TASK_SELECT + " WHERE t.id = ?", (task_id,))
    if task is None:
        return None
    return attach_attachments(attach_assignees([task]))[0]

def ensure_task_exists(task_id: int) -> dict[str, Any]:
    """Возвращает задачу или бросает 404 «Задача не найдена»."""
    task = load_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return task

def remove_photo_files(photo: dict[str, Any]) -> None:
    """Удаляет оригинал и миниатюру фото с диска."""
    for folder, name in (("originals", photo["filename"]), ("thumbnails", photo["thumb"])):
        try:
            (settings.upload_path / folder / name).unlink(missing_ok=True)
        except OSError as error:
            logger.warning("Не удалось удалить файл %s: %s", name, error)

def validate_assignees(board_id: int, assignee_ids: list[int]) -> list[int]:
    """Проверяет, что исполнители — участники доски, и убирает дубликаты."""
    unique_ids = list(dict.fromkeys(assignee_ids))
    member_ids = board_member_ids(board_id)
    for user_id in unique_ids:
        if user_id not in member_ids:
            raise HTTPException(
                status_code=400,
                detail="Исполнитель не является участником доски",
            )
    return unique_ids

def replace_assignees(task_id: int, assignee_ids: list[int]) -> None:
    """Полностью заменяет набор исполнителей задачи."""
    execute("DELETE FROM task_assignees WHERE task_id = ?", (task_id,))
    for user_id in assignee_ids:
        execute(
            "INSERT INTO task_assignees (task_id, user_id) VALUES (?, ?)",
            (task_id, user_id),
        )

async def notify_added_assignees(
    task: dict[str, Any],
    added_ids: list[int],
    actor: dict[str, Any],
) -> None:
    """Уведомляет новых исполнителей задачи, кроме самого автора изменения."""
    for user_id in added_ids:
        if user_id == actor["id"]:
            continue
        text = f"{actor['username']} назначил вам задачу «{task['title']}»"
        await notify_user(user_id, text)

@router.get("/api/boards/{board_id}/tasks", response_model=list[Task])
def list_tasks(
    board_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """Отдаёт задачи доски, отсортированные по position."""
    ensure_board_access(board_id, current_user["id"])
    tasks = fetch_all(
        TASK_SELECT + " WHERE t.board_id = ? ORDER BY t.position, t.id",
        (board_id,),
    )
    return attach_attachments(attach_assignees(tasks))

@router.post("/api/boards/{board_id}/tasks", response_model=Task, status_code=201)
async def create_task(
    board_id: int,
    payload: TaskCreate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Создаёт задачу в конце колонки и рассылает task_created."""
    ensure_board_access(board_id, current_user["id"])
    assignee_ids = validate_assignees(board_id, payload.assignee_ids or [])

    row = fetch_one(
        "SELECT COALESCE(MAX(position), 0) + 1 AS next_position "
        "FROM tasks WHERE board_id = ? AND status = ?",
        (board_id, payload.status),
    )
    next_position = float(row["next_position"]) if row else 1.0
    task_id = execute(
        "INSERT INTO tasks (board_id, title, description, status, position, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (board_id, payload.title, payload.description, payload.status, next_position, utc_now()),
    )
    replace_assignees(task_id, assignee_ids)

    task = ensure_task_exists(task_id)
    await manager.broadcast_to_board(board_id, {"type": "task_created", "task": task})
    await notify_added_assignees(task, assignee_ids, current_user)
    return task

@router.patch("/api/tasks/{task_id}", response_model=Task)
async def update_task(
    task_id: int,
    payload: TaskUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Меняет переданные поля задачи и уведомляет добавленных исполнителей."""
    task = ensure_task_exists(task_id)
    ensure_board_access(task["board_id"], current_user["id"])
    changes = payload.model_dump(exclude_unset=True)

    fields: list[str] = []
    values: list[Any] = []
    for field in ("title", "description", "status", "position"):
        if changes.get(field) is not None:
            fields.append(f"{field} = ?")
            values.append(changes[field])

    old_ids = [assignee["id"] for assignee in task["assignees"]]
    new_ids = old_ids
    assignees_changed = False
    if changes.get("assignee_ids") is not None:
        new_ids = validate_assignees(task["board_id"], changes["assignee_ids"])
        assignees_changed = set(new_ids) != set(old_ids)

    if fields:
        values.append(task_id)
        execute(f"UPDATE tasks SET {', '.join(fields)} WHERE id = ?", tuple(values))
    if assignees_changed:
        replace_assignees(task_id, new_ids)

    updated = ensure_task_exists(task_id)
    await manager.broadcast_to_board(
        updated["board_id"], {"type": "task_updated", "task": updated}
    )

    if assignees_changed:
        added_ids = [user_id for user_id in new_ids if user_id not in old_ids]
        await notify_added_assignees(updated, added_ids, current_user)
    return updated

@router.delete("/api/tasks/{task_id}", status_code=204)
async def delete_task(
    task_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Удаляет задачу с вложениями и рассылает task_deleted."""
    task = ensure_task_exists(task_id)
    ensure_board_access(task["board_id"], current_user["id"])
    photos = fetch_all("SELECT filename, thumb FROM photos WHERE task_id = ?", (task_id,))
    execute("DELETE FROM photos WHERE task_id = ?", (task_id,))
    execute("DELETE FROM task_assignees WHERE task_id = ?", (task_id,))
    execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    for photo in photos:
        remove_photo_files(photo)
    await manager.broadcast_to_board(
        task["board_id"], {"type": "task_deleted", "task_id": task_id}
    )
    return Response(status_code=204)
