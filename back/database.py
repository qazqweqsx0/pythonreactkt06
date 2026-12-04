"""Работа с SQLite: подключение, создание схемы и короткие запросы."""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone
from typing import Any, Sequence

from config import settings

logger = logging.getLogger(__name__)

# Схема создаётся один раз при старте приложения.
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS boards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    owner_id INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS board_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    board_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    added_at TEXT NOT NULL,
    UNIQUE(board_id, user_id)
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    board_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'todo',
    position REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS task_assignees (
    task_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (task_id, user_id)
);

CREATE TABLE IF NOT EXISTS photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    board_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    thumb TEXT NOT NULL,
    uploaded_by INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    text TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_board ON tasks(board_id);
CREATE INDEX IF NOT EXISTS idx_tasks_board_status ON tasks(board_id, status);
CREATE INDEX IF NOT EXISTS idx_photos_board ON photos(board_id);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id);
CREATE INDEX IF NOT EXISTS idx_members_board ON board_members(board_id);
CREATE INDEX IF NOT EXISTS idx_assignees_task ON task_assignees(task_id);
"""


def utc_now() -> str:
    """Возвращает текущее время в формате ISO-8601 UTC с буквой Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_connection() -> sqlite3.Connection:
    """Открывает новое соединение с базой и настраивает строки как словари."""
    connection = sqlite3.connect(settings.database_file, check_same_thread=False, timeout=5.0)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    """Создаёт папку для базы, таблицы и индексы, если их ещё нет."""
    settings.database_file.parent.mkdir(parents=True, exist_ok=True)
    connection = get_connection()
    try:
        # WAL позволяет читать базу, пока идёт запись.
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript(SCHEMA)
        connection.commit()
    finally:
        connection.close()
    logger.info("База данных готова: %s", settings.database_file)


def fetch_one(query: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
    """Выполняет SELECT и возвращает первую строку как словарь."""
    connection = get_connection()
    try:
        row = connection.execute(query, tuple(params)).fetchone()
        return dict(row) if row is not None else None
    finally:
        connection.close()


def fetch_all(query: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
    """Выполняет SELECT и возвращает все строки как список словарей."""
    connection = get_connection()
    try:
        rows = connection.execute(query, tuple(params)).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def execute(query: str, params: Sequence[Any] = ()) -> int:
    """Выполняет INSERT/UPDATE/DELETE, сохраняет изменения и возвращает lastrowid."""
    connection = get_connection()
    try:
        cursor = connection.execute(query, tuple(params))
        connection.commit()
        return int(cursor.lastrowid or 0)
    finally:
        connection.close()
