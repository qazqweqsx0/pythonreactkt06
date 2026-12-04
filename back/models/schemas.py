"""Pydantic-схемы запросов и ответов из API.md."""

from __future__ import annotations

import re
from typing import Any, Literal, Mapping

from pydantic import BaseModel, field_validator

TaskStatus = Literal["todo", "doing", "done"]

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,24}$")


class User(BaseModel):
    """Пользователь в ответах API."""

    id: int
    username: str


class UserCreate(BaseModel):
    """Тело POST /api/auth/register."""

    username: str
    password: str

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str) -> str:
        """Проверяет формат логина: 3–24 символа из разрешённого набора."""
        if not USERNAME_PATTERN.fullmatch(value):
            raise ValueError("Имя пользователя: от 3 до 24 символов, латиница, цифры, «_», «.», «-»")
        return value

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        """Проверяет минимальную длину пароля."""
        if len(value) < 6:
            raise ValueError("Пароль должен содержать минимум 6 символов")
        return value


class LoginRequest(BaseModel):
    """Тело POST /api/auth/login (без строгой проверки формата)."""

    username: str
    password: str


class TokenResponse(BaseModel):
    """Ответ register/login с токеном и данными пользователя."""

    access_token: str
    token_type: str = "bearer"
    user: User


class Board(BaseModel):
    """Доска в ответах API."""

    id: int
    title: str
    owner_id: int
    owner_username: str
    created_at: str
    task_count: int
    members_count: int


class BoardCreate(BaseModel):
    """Тело POST /api/boards."""

    title: str

    @field_validator("title")
    @classmethod
    def check_title(cls, value: str) -> str:
        """Не разрешает пустое название доски."""
        if not value.strip():
            raise ValueError("Название доски не может быть пустым")
        return value


class MemberCreate(BaseModel):
    """Тело POST /api/boards/{board_id}/members."""

    username: str

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str) -> str:
        """Не разрешает пустой логин при добавлении участника."""
        if not value.strip():
            raise ValueError("Имя пользователя не может быть пустым")
        return value


class Photo(BaseModel):
    """Фото в ответах API."""

    id: int
    board_id: int
    task_id: int | None
    url: str
    thumb_url: str
    uploaded_by: int
    uploaded_by_username: str
    created_at: str


class Task(BaseModel):
    """Задача в ответах API."""

    id: int
    board_id: int
    title: str
    description: str
    status: TaskStatus
    position: float
    assignees: list[User]
    attachments: list[Photo]
    created_at: str


class TaskCreate(BaseModel):
    """Тело POST /api/boards/{board_id}/tasks."""

    title: str
    description: str = ""
    status: TaskStatus = "todo"
    assignee_ids: list[int] | None = None

    @field_validator("title")
    @classmethod
    def check_title(cls, value: str) -> str:
        """Не разрешает пустое название задачи."""
        if not value.strip():
            raise ValueError("Название задачи не может быть пустым")
        return value


class TaskUpdate(BaseModel):
    """Тело PATCH /api/tasks/{task_id}: любое подмножество полей."""

    title: str | None = None
    description: str | None = None
    status: TaskStatus | None = None
    position: float | None = None
    assignee_ids: list[int] | None = None


class Notification(BaseModel):
    """Уведомление в ответах API."""

    id: int
    text: str
    is_read: bool
    created_at: str


def photo_payload(row: Mapping[str, Any]) -> dict[str, Any]:
    """Собирает фото в формате ответа API из строки БД."""
    return {
        "id": row["id"],
        "board_id": row["board_id"],
        "task_id": row["task_id"],
        "url": f"/uploads/originals/{row['filename']}",
        "thumb_url": f"/uploads/thumbnails/{row['thumb']}",
        "uploaded_by": row["uploaded_by"],
        "uploaded_by_username": row["uploaded_by_username"],
        "created_at": row["created_at"],
    }


def notification_payload(row: Mapping[str, Any]) -> dict[str, Any]:
    """Приводит поле is_read из SQLite (0/1) к bool."""
    data = dict(row)
    data["is_read"] = bool(data["is_read"])
    return data
