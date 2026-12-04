"""Список пользователей для выбора исполнителя."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from database import fetch_all
from models.schemas import User
from routers.auth import get_current_user

router = APIRouter(prefix="/api/users", tags=["Пользователи"])


@router.get("", response_model=list[User])
def list_users(current_user: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    """Отдаёт всех пользователей, отсортированных по имени."""
    return fetch_all("SELECT id, username FROM users ORDER BY username COLLATE NOCASE")
