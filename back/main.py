"""Точка входа FastAPI-приложения LiveBoard."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import settings
from database import fetch_one, init_db
from routers import auth, boards, members, notifications, photos, tasks, ws

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def ensure_upload_dirs() -> None:
    """Создаёт папки originals/ и thumbnails/, если их ещё нет."""
    (settings.upload_path / "originals").mkdir(parents=True, exist_ok=True)
    (settings.upload_path / "thumbnails").mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Готовит базу и папки при старте сервера."""
    init_db()
    ensure_upload_dirs()
    logger.info("LiveBoard API запущен: CORS %s", settings.cors_origins_list)
    yield


app = FastAPI(title="LiveBoard API", version="1.0.0", lifespan=lifespan)

# CORS строго из .env, без захардкоженных адресов.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# StaticFiles проверяет папку при создании, поэтому готовим её заранее.
ensure_upload_dirs()
app.mount("/uploads", StaticFiles(directory=settings.upload_path), name="uploads")

app.include_router(auth.router)
app.include_router(boards.router)
app.include_router(tasks.router)
app.include_router(photos.router)
app.include_router(notifications.router)
app.include_router(members.router)
app.include_router(ws.router)


@app.get("/api/health", tags=["Служебное"])
def health() -> dict[str, Any]:
    """Возвращает статус сервера и количество пользователей и досок."""
    user_count = fetch_one("SELECT COUNT(*) AS count FROM users")
    board_count = fetch_one("SELECT COUNT(*) AS count FROM boards")
    return {
        "status": "ok",
        "users": user_count["count"] if user_count else 0,
        "boards": board_count["count"] if board_count else 0,
    }
