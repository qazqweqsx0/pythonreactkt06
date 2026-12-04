"""Загрузка фото, миниатюры через Pillow и прогресс по SSE."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from PIL import Image, UnidentifiedImageError
from sse_starlette.sse import EventSourceResponse

from config import settings
from database import execute, fetch_all, fetch_one, utc_now
from models.schemas import Photo, photo_payload
from realtime.manager import manager
from routers.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Фото"])

MAX_FILE_SIZE = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg"}

# Незавершённые загрузки: job_id -> данные файла, который ждёт обработки.
jobs: dict[str, dict[str, Any]] = {}

PHOTO_SELECT = """
SELECT p.id,
       p.board_id,
       p.filename,
       p.thumb,
       p.uploaded_by,
       p.created_at,
       u.username AS uploaded_by_username
FROM photos p
JOIN users u ON u.id = p.uploaded_by
"""


def ensure_board_exists(board_id: int) -> None:
    """Бросает 404, если доски с таким id нет."""
    if fetch_one("SELECT id FROM boards WHERE id = ?", (board_id,)) is None:
        raise HTTPException(status_code=404, detail="Доска не найдена")


def load_photo(photo_id: int) -> dict[str, Any] | None:
    """Возвращает фото в формате ответа API или None."""
    row = fetch_one(PHOTO_SELECT + " WHERE p.id = ?", (photo_id,))
    return photo_payload(row) if row is not None else None


def open_image(path: Path) -> Image.Image:
    """Полностью читает изображение с диска в память."""
    with Image.open(path) as image:
        return image.copy()


def make_thumbnail(image: Image.Image) -> Image.Image:
    """Уменьшает картинку до 400×400, сохраняя пропорции."""
    thumbnail = image.copy()
    thumbnail.thumbnail((400, 400))
    return thumbnail


def save_thumbnail(thumbnail: Image.Image, path: Path, ext: str) -> None:
    """Сохраняет миниатюру в JPEG или PNG в зависимости от оригинала."""
    image_format = "PNG" if ext == ".png" else "JPEG"
    if image_format == "JPEG" and thumbnail.mode not in ("RGB", "L"):
        thumbnail = thumbnail.convert("RGB")
    thumbnail.save(path, format=image_format)


def validate_image(content: bytes) -> None:
    """Проверяет, что байты действительно открываются Pillow."""
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.verify()
    except (UnidentifiedImageError, OSError):
        raise HTTPException(status_code=400, detail="Файл не является корректным изображением")


@router.get("/api/boards/{board_id}/photos", response_model=list[Photo])
def list_photos(
    board_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """Отдаёт фото доски, новые сверху."""
    ensure_board_exists(board_id)
    rows = fetch_all(PHOTO_SELECT + " WHERE p.board_id = ? ORDER BY p.id DESC", (board_id,))
    return [photo_payload(row) for row in rows]


@router.post("/api/boards/{board_id}/photos", status_code=202)
async def upload_photo(
    board_id: int,
    file: UploadFile = File(...),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Принимает картинку, кладёт оригинал на диск и возвращает job_id."""
    ensure_board_exists(board_id)
    extension = Path(file.filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Поддерживаются только изображения PNG и JPEG")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Файл пустой")
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="Файл больше 5 МБ")
    validate_image(content)

    stored_name = f"{uuid.uuid4().hex}{extension}"
    original_path = settings.upload_path / "originals" / stored_name
    await asyncio.to_thread(original_path.write_bytes, content)

    job_id = uuid.uuid4().hex
    # job_id знает только загрузивший, поэтому SSE-поток можно не защищать токеном.
    jobs[job_id] = {
        "board_id": board_id,
        "path": original_path,
        "ext": extension,
        "user_id": current_user["id"],
    }
    logger.info("Фото принято: доска %s, job %s", board_id, job_id)
    return {"job_id": job_id}


@router.get("/api/uploads/{job_id}/events")
async def upload_events(job_id: str, request: Request) -> EventSourceResponse:
    """Открывает SSE-поток с прогрессом обработки загруженного файла."""
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Задача загрузки не найдена")
    return EventSourceResponse(process_upload(job_id, job, request))


def progress_event(percent: int, stage: str) -> dict[str, str]:
    """Собирает SSE-событие progress с русским описанием шага."""
    return {
        "event": "progress",
        "data": json.dumps({"percent": percent, "stage": stage}, ensure_ascii=False),
    }


async def process_upload(
    job_id: str,
    job: dict[str, Any],
    request: Request,
) -> AsyncIterator[dict[str, str]]:
    """Делает миниатюру между шагами прогресса и завершает загрузку."""
    try:
        yield progress_event(20, "Открываю изображение")
        image = await asyncio.to_thread(open_image, job["path"])
        if await request.is_disconnected():
            return

        yield progress_event(55, "Создаю миниатюру")
        thumbnail = await asyncio.to_thread(make_thumbnail, image)
        if await request.is_disconnected():
            return

        yield progress_event(85, "Сохраняю миниатюру")
        thumb_name = f"{Path(job['path']).stem}_thumb{job['ext']}"
        thumb_path = settings.upload_path / "thumbnails" / thumb_name
        await asyncio.to_thread(save_thumbnail, thumbnail, thumb_path, job["ext"])
        if await request.is_disconnected():
            return

        photo_id = execute(
            "INSERT INTO photos (board_id, filename, thumb, uploaded_by, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (job["board_id"], Path(job["path"]).name, thumb_name, job["user_id"], utc_now()),
        )
        photo = load_photo(photo_id)
        if photo is None:
            raise HTTPException(status_code=500, detail="Не удалось сохранить фото")
        await manager.broadcast_to_board(
            job["board_id"], {"type": "photo_added", "photo": photo}
        )
        yield {"event": "complete", "data": json.dumps({"photo": photo}, ensure_ascii=False)}
    except Exception:
        logger.exception("Ошибка обработки загрузки %s", job_id)
        yield {
            "event": "error",
            "data": json.dumps({"message": "Не удалось обработать изображение"}, ensure_ascii=False),
        }
    finally:
        # Задача одноразовая: после завершения (или обрыва) убираем её из памяти.
        jobs.pop(job_id, None)
