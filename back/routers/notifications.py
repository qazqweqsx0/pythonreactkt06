"""Уведомления текущего пользователя."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response

from database import execute, fetch_all, fetch_one, utc_now
from models.schemas import Notification, notification_payload
from realtime.manager import manager
from routers.auth import get_current_user

router = APIRouter(prefix="/api/notifications", tags=["Уведомления"])


@router.get("", response_model=list[Notification])
def list_notifications(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """Отдаёт до 50 последних уведомлений пользователя, новые сверху."""
    rows = fetch_all(
        "SELECT id, text, is_read, created_at FROM notifications "
        "WHERE user_id = ? ORDER BY id DESC LIMIT 50",
        (current_user["id"],),
    )
    return [notification_payload(row) for row in rows]


@router.post("/read", status_code=204)
def mark_all_read(current_user: dict[str, Any] = Depends(get_current_user)) -> Response:
    """Отмечает все уведомления пользователя прочитанными."""
    execute(
        "UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0",
        (current_user["id"],),
    )
    return Response(status_code=204)


async def notify_user(user_id: int, text: str) -> None:
    """Создаёт уведомление и отправляет его во все вкладки пользователя."""
    notification_id = execute(
        "INSERT INTO notifications (user_id, text, is_read, created_at) VALUES (?, ?, 0, ?)",
        (user_id, text, utc_now()),
    )
    notification = fetch_one(
        "SELECT id, text, is_read, created_at FROM notifications WHERE id = ?",
        (notification_id,),
    )
    if notification is not None:
        await manager.send_to_user(
            user_id,
            {"type": "notification", "notification": notification_payload(notification)},
        )
