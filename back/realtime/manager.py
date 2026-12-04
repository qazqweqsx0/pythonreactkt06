"""Менеджер WebSocket-соединений: комнаты досок и адресные сообщения."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


@dataclass
class Client:
    """Одно открытое WebSocket-соединение (вкладка браузера)."""

    websocket: WebSocket
    user_id: int
    username: str
    board_id: int | None = None


class ConnectionManager:
    """Хранит все соединения и рассылает им события."""

    def __init__(self) -> None:
        # Список, а не словарь: у одного пользователя может быть несколько вкладок.
        self.clients: list[Client] = []

    def connect(self, client: Client) -> None:
        """Запоминает новое соединение."""
        self.clients.append(client)

    def disconnect(self, client: Client) -> None:
        """Убирает соединение из списка."""
        if client in self.clients:
            self.clients.remove(client)

    def join_board(self, client: Client, board_id: int, username: str) -> None:
        """Ставит соединение в комнату доски."""
        client.board_id = board_id
        client.username = username

    def leave_board(self, client: Client) -> None:
        """Убирает соединение из комнаты, но оставляет его открытым."""
        client.board_id = None

    def viewers(self, board_id: int) -> list[str]:
        """Возвращает уникальные имена участников комнаты по алфавиту."""
        return sorted({client.username for client in self.clients if client.board_id == board_id})

    async def leave_board_for_user(self, board_id: int, user_id: int) -> None:
        """Выводит все вкладки пользователя из комнаты доски и обновляет presence."""
        removed = False
        for client in self.clients:
            if client.board_id == board_id and client.user_id == user_id:
                client.board_id = None
                removed = True
        if removed:
            await self.broadcast_to_board(
                board_id,
                {
                    "type": "presence",
                    "board_id": board_id,
                    "viewers": self.viewers(board_id),
                },
            )

    async def send_to_user(self, user_id: int, message: dict[str, Any]) -> None:
        """Отправляет сообщение во все вкладки одного пользователя."""
        clients = [client for client in self.clients if client.user_id == user_id]
        await self._send_many(clients, message)

    async def broadcast_to_board(self, board_id: int, message: dict[str, Any]) -> None:
        """Отправляет сообщение всем соединениям в комнате доски."""
        clients = [client for client in self.clients if client.board_id == board_id]
        await self._send_many(clients, message)

    async def _send_many(self, clients: list[Client], message: dict[str, Any]) -> None:
        """Рассылает сообщение и убирает соединения, которые уже не отвечают."""
        if not clients:
            return
        results = await asyncio.gather(
            *(client.websocket.send_json(message) for client in clients),
            return_exceptions=True,
        )
        for client, result in zip(clients, results):
            if isinstance(result, BaseException):
                logger.warning("Соединение пользователя %s потеряно: %s", client.username, result)
                self.disconnect(client)


# Единственный общий экземпляр менеджера на всё приложение.
manager = ConnectionManager()
