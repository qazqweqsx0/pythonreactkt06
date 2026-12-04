"""WebSocket /ws: подключение по токену, комнаты досок и presence."""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from access import has_access
from database import fetch_one
from realtime.manager import Client, manager
from security import decode_token

logger = logging.getLogger(__name__)

router = APIRouter(tags=["WebSocket"])


def load_user_by_token(token: str | None) -> dict[str, Any] | None:
    """Проверяет JWT и возвращает пользователя из базы."""
    if not token:
        return None
    payload = decode_token(token)
    if payload is None:
        return None
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        return None
    return fetch_one("SELECT id, username FROM users WHERE id = ?", (user_id,))


async def handle_message(client: Client, raw: str) -> None:
    """Разбирает одно сообщение клиента: join или leave."""
    try:
        message = json.loads(raw)
    except json.JSONDecodeError:
        await client.websocket.send_json({"type": "error", "message": "Некорректный JSON"})
        return
    if not isinstance(message, dict):
        await client.websocket.send_json({"type": "error", "message": "Ожидался JSON-объект"})
        return

    message_type = message.get("type")

    if message_type == "join":
        board_id = message.get("board_id")
        if not isinstance(board_id, int) or isinstance(board_id, bool):
            await client.websocket.send_json(
                {"type": "error", "message": "Некорректный board_id"}
            )
            return
        if not has_access(board_id, client.user_id):
            await client.websocket.send_json({"type": "error", "message": "Доска не найдена"})
            return

        previous_board = client.board_id
        manager.join_board(client, board_id, client.username)
        await client.websocket.send_json(
            {
                "type": "joined",
                "board_id": board_id,
                "viewers": manager.viewers(board_id),
            }
        )
        if previous_board is not None and previous_board != board_id:
            await manager.broadcast_to_board(
                previous_board,
                {
                    "type": "presence",
                    "board_id": previous_board,
                    "viewers": manager.viewers(previous_board),
                },
            )
        await manager.broadcast_to_board(
            board_id,
            {
                "type": "presence",
                "board_id": board_id,
                "viewers": manager.viewers(board_id),
            },
        )
    elif message_type == "leave":
        board_id = client.board_id
        manager.leave_board(client)
        if board_id is not None:
            await manager.broadcast_to_board(
                board_id,
                {
                    "type": "presence",
                    "board_id": board_id,
                    "viewers": manager.viewers(board_id),
                },
            )
    else:
        await client.websocket.send_json(
            {"type": "error", "message": "Неизвестный тип сообщения"}
        )


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str | None = None) -> None:
    """Держит соединение: сначала hello, затем join/leave и события досок."""
    user = load_user_by_token(token)
    if user is None:
        # Токен проверяем до accept(), как требует контракт.
        await websocket.close(code=4401)
        return

    await websocket.accept()
    client = Client(
        websocket=websocket,
        user_id=user["id"],
        username=user["username"],
    )
    manager.connect(client)
    await websocket.send_json(
        {"type": "hello", "user": {"id": user["id"], "username": user["username"]}}
    )
    logger.info("WebSocket подключён: %s", client.username)

    try:
        while True:
            raw = await websocket.receive_text()
            await handle_message(client, raw)
    except WebSocketDisconnect:
        logger.info("WebSocket отключён: %s", client.username)
    except Exception:
        # Любая ошибка не должна ронять сервер — только рвать это соединение.
        logger.exception("Ошибка в WebSocket-цикле пользователя %s", client.username)
    finally:
        board_id = client.board_id
        manager.disconnect(client)
        if board_id is not None:
            await manager.broadcast_to_board(
                board_id,
                {
                    "type": "presence",
                    "board_id": board_id,
                    "viewers": manager.viewers(board_id),
                },
            )
