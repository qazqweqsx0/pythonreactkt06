"""Регистрация, вход и проверка текущего пользователя."""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from database import execute, fetch_one, utc_now
from models.schemas import LoginRequest, TokenResponse, User, UserCreate
from security import create_token, decode_token, hash_password, verify_password

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["Аутентификация"])

# auto_error=False нужен, чтобы самим вернуть 401 вместо стандартного 403.
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    """Достаёт пользователя из заголовка Authorization: Bearer <JWT>."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Требуется авторизация",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_token(credentials.credentials)
    if payload is None:
        raise HTTPException(
            status_code=401,
            detail="Недействительный или истёкший токен",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Недействительный или истёкший токен",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = fetch_one("SELECT id, username FROM users WHERE id = ?", (user_id,))
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Пользователь не найден",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


@router.post("/register", response_model=TokenResponse, status_code=201)
def register(payload: UserCreate) -> dict[str, Any]:
    """Создаёт пользователя и сразу выдаёт ему токен."""
    if fetch_one("SELECT id FROM users WHERE username = ?", (payload.username,)) is not None:
        raise HTTPException(status_code=409, detail="Это имя уже занято")
    created_at = utc_now()
    try:
        user_id = execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (payload.username, hash_password(payload.password), created_at),
        )
    except sqlite3.IntegrityError:
        # На случай одновременной регистрации одного и того же логина.
        raise HTTPException(status_code=409, detail="Это имя уже занято")
    logger.info("Зарегистрирован пользователь %s (id=%s)", payload.username, user_id)
    return {
        "access_token": create_token(user_id, payload.username),
        "token_type": "bearer",
        "user": {"id": user_id, "username": payload.username},
    }


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest) -> dict[str, Any]:
    """Проверяет логин и пароль и возвращает новый токен."""
    user = fetch_one(
        "SELECT id, username, password_hash FROM users WHERE username = ?",
        (payload.username,),
    )
    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Неверное имя пользователя или пароль")
    return {
        "access_token": create_token(user["id"], user["username"]),
        "token_type": "bearer",
        "user": {"id": user["id"], "username": user["username"]},
    }


@router.get("/me", response_model=User)
def read_me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Возвращает данные пользователя, которому принадлежит токен."""
    return current_user
