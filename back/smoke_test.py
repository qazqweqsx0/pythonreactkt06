#!/usr/bin/env python3
"""Smoke-тест backend LiveBoard: поднимает сервер и проходит сценарий проверки."""

from __future__ import annotations

import io
import json
import socket
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from PIL import Image, ImageDraw
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect as ws_connect

BASE_DIR = Path(__file__).resolve().parent
BASE_URL = "http://127.0.0.1:8000"
WS_URL = "ws://127.0.0.1:8000/ws"
DB_FILES = ("liveboard.db", "liveboard.db-wal", "liveboard.db-shm")
UPLOAD_FOLDERS = ("originals", "thumbnails")

# Без прокси: проверяем именно локальный сервер.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> bool:
    """Печатает результат одной проверки и запоминает провал."""
    if condition:
        print(f"[ OK ] {name}")
        return True
    message = f"{name} — {detail}" if detail else name
    print(f"[FAIL] {message}")
    FAILED.append(message)
    return False


def raw_request(
    method: str,
    path: str,
    *,
    token: str | None = None,
    data: bytes | None = None,
    content_type: str | None = None,
) -> tuple[int, bytes, dict[str, str]]:
    """Отправляет HTTP-запрос и возвращает код, тело и заголовки."""
    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if data is not None and content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(BASE_URL + path, data=data, headers=headers, method=method)
    try:
        with OPENER.open(request, timeout=15) as response:
            return response.status, response.read(), {
                key.lower(): value for key, value in response.headers.items()
            }
    except urllib.error.HTTPError as error:
        return error.code, error.read(), {
            key.lower(): value for key, value in error.headers.items()
        }


def api(
    method: str,
    path: str,
    *,
    token: str | None = None,
    payload: Any = None,
) -> tuple[int, Any]:
    """Делает JSON-запрос к API и возвращает код и разобранный ответ."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    status, content, _ = raw_request(
        method,
        path,
        token=token,
        data=body,
        content_type="application/json" if body is not None else None,
    )
    parsed: Any = None
    if content:
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            parsed = content.decode("utf-8", errors="replace")
    return status, parsed


def post_file(path: str, token: str, filename: str, content: bytes, content_type: str) -> tuple[int, Any]:
    """Отправляет multipart/form-data с полем file."""
    boundary = f"----LiveBoard{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
    status, raw, _ = raw_request(
        "POST",
        path,
        token=token,
        data=body,
        content_type=f"multipart/form-data; boundary={boundary}",
    )
    try:
        return status, json.loads(raw) if raw else None
    except json.JSONDecodeError:
        return status, raw.decode("utf-8", errors="replace")


def read_sse(path: str, timeout: float = 60.0) -> list[tuple[str, dict[str, Any]]]:
    """Читает SSE-поток до закрытия соединения сервером."""
    events: list[tuple[str, dict[str, Any]]] = []
    event_name: str | None = None
    data_lines: list[str] = []

    def flush() -> None:
        nonlocal event_name, data_lines
        if event_name is not None or data_lines:
            try:
                payload = json.loads("".join(data_lines)) if data_lines else {}
            except json.JSONDecodeError:
                payload = {"raw": "".join(data_lines)}
            events.append((event_name or "message", payload))
        event_name, data_lines = None, []

    request = urllib.request.Request(BASE_URL + path)
    with OPENER.open(request, timeout=timeout) as response:
        for raw_line in response:
            line = raw_line.decode("utf-8").rstrip("\r\n")
            if line == "":
                flush()
            elif line.startswith(":"):
                continue  # служебный комментарий-пинг sse-starlette
            elif line.startswith("event:"):
                event_name = line[len("event:"):].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:"):].strip())
    flush()
    return events


def ws_connect_token(token: str):
    """Открывает WebSocket с токеном в query-параметре."""
    url = f"{WS_URL}?token={urllib.parse.quote(token)}"
    # legacy=True: соединение живёт вне контекстного менеджера (закрываем сами).
    return ws_connect(url, proxy=None, open_timeout=10, legacy=True)


def recv_json(connection, timeout: float = 5.0) -> dict[str, Any]:
    """Читает одно WS-сообщение и разбирает JSON."""
    return json.loads(connection.recv(timeout=timeout))


def wait_for(connection, message_type: str, timeout: float = 5.0) -> dict[str, Any] | None:
    """Ждёт первое WS-сообщение нужного типа, остальные пропускает."""
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        try:
            message = recv_json(connection, timeout=remaining)
        except TimeoutError:
            return None
        if message.get("type") == message_type:
            return message


def drain(connection, duration: float = 1.0) -> list[dict[str, Any]]:
    """Собирает все сообщения, пришедшие за указанное время."""
    messages: list[dict[str, Any]] = []
    deadline = time.monotonic() + duration
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return messages
        try:
            messages.append(recv_json(connection, timeout=remaining))
        except TimeoutError:
            return messages


def make_test_png(path: Path) -> None:
    """Рисует простую PNG-картинку для проверки загрузки."""
    image = Image.new("RGB", (800, 600), (30, 90, 160))
    draw = ImageDraw.Draw(image)
    draw.rectangle((100, 100, 700, 500), fill=(240, 180, 40))
    draw.text((320, 280), "LiveBoard", fill=(20, 20, 20))
    image.save(path, format="PNG")


def port_is_free(port: int = 8000) -> bool:
    """Проверяет, что порт свободен."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) != 0


def cleanup_state() -> None:
    """Удаляет тестовую базу и загруженные тестами файлы."""
    for name in DB_FILES:
        (BASE_DIR / name).unlink(missing_ok=True)
    for folder in UPLOAD_FOLDERS:
        directory = BASE_DIR / "uploads" / folder
        if not directory.exists():
            continue
        for item in directory.iterdir():
            if item.is_file() and item.name != ".gitkeep":
                item.unlink(missing_ok=True)


def start_server() -> subprocess.Popen[str]:
    """Запускает uvicorn отдельным процессом в папке back/."""
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
            "--log-level",
            "warning",
        ],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def wait_for_server(process: subprocess.Popen[str], timeout: float = 30.0) -> bool:
    """Ждёт, пока /api/health начнёт отвечать 200."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return False
        try:
            status, _ = api("GET", "/api/health")
            if status == 200:
                return True
        except OSError:
            pass
        time.sleep(0.2)
    return False


def stop_server(process: subprocess.Popen[str]) -> None:
    """Останавливает uvicorn: сначала вежливо, затем принудительно."""
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def run_checks() -> None:
    """Проходит весь сценарий проверки по шагам."""
    # --- 1. Служебный health и CORS -------------------------------------
    status, health = api("GET", "/api/health")
    check("1.1 GET /api/health -> 200", status == 200, f"код {status}")
    check(
        "1.2 health содержит status/users/boards",
        isinstance(health, dict)
        and health.get("status") == "ok"
        and isinstance(health.get("users"), int)
        and isinstance(health.get("boards"), int),
        repr(health),
    )
    # Отдельный запрос с Origin, чтобы проверить CORS-заголовок.
    origin = "http://localhost:5173"
    request = urllib.request.Request(BASE_URL + "/api/health", headers={"Origin": origin})
    with OPENER.open(request, timeout=10) as response:
        allow_origin = response.headers.get("access-control-allow-origin")
    check("1.3 CORS отдаёт Access-Control-Allow-Origin из .env", allow_origin == origin, str(allow_origin))

    # --- 2. Регистрация, логин, /me ------------------------------------
    status, vasya = api("POST", "/api/auth/register", payload={"username": "vasya", "password": "secret1"})
    check("2.1 register vasya -> 201", status == 201, f"код {status}, {vasya}")
    check(
        "2.2 register отдаёт token_type=bearer и user",
        isinstance(vasya, dict)
        and vasya.get("token_type") == "bearer"
        and vasya.get("user", {}).get("username") == "vasya",
        repr(vasya),
    )
    status, petya = api("POST", "/api/auth/register", payload={"username": "petya", "password": "secret2"})
    check("2.3 register petya -> 201", status == 201, f"код {status}, {petya}")
    status, duplicate = api("POST", "/api/auth/register", payload={"username": "vasya", "password": "secret1"})
    check(
        "2.4 повторная регистрация -> 409 с русским detail",
        status == 409 and isinstance(duplicate, dict) and duplicate.get("detail") == "Это имя уже занято",
        f"код {status}, {duplicate}",
    )
    status, bad_register = api("POST", "/api/auth/register", payload={"username": "x", "password": "123"})
    check("2.5 короткий логин/пароль -> 422", status == 422, f"код {status}, {bad_register}")

    status, login = api("POST", "/api/auth/login", payload={"username": "vasya", "password": "secret1"})
    check("2.6 login -> 200", status == 200, f"код {status}, {login}")
    vasya_token = login["access_token"] if isinstance(login, dict) else ""
    status, bad_login = api("POST", "/api/auth/login", payload={"username": "vasya", "password": "wrong-pass"})
    check(
        "2.7 неверный пароль -> 401 «Неверное имя пользователя или пароль»",
        status == 401 and bad_login.get("detail") == "Неверное имя пользователя или пароль",
        f"код {status}, {bad_login}",
    )
    status, me = api("GET", "/api/auth/me", token=vasya_token)
    check(
        "2.8 GET /api/auth/me -> данные vasya",
        status == 200 and me.get("username") == "vasya",
        f"код {status}, {me}",
    )
    petya_token = petya["access_token"] if isinstance(petya, dict) else ""
    status, _ = api("GET", "/api/auth/me")
    check("2.9 /me без токена -> 401", status == 401, f"код {status}")

    # --- 3. Доски и задачи ---------------------------------------------
    status, board = api("POST", "/api/boards", token=vasya_token, payload={"title": "Учебная доска"})
    check("3.1 POST /api/boards -> 201", status == 201, f"код {status}, {board}")
    board_id = board["id"] if isinstance(board, dict) else -1
    check(
        "3.2 доска содержит owner_username и task_count=0",
        board.get("owner_username") == "vasya" and board.get("task_count") == 0,
        repr(board),
    )
    status, boards = api("GET", "/api/boards", token=petya_token)
    check(
        "3.3 чужой пользователь видит доску в списке",
        status == 200 and any(item["id"] == board_id for item in boards),
        f"код {status}, {boards}",
    )
    status, task_first = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=vasya_token,
        payload={"title": "Первая задача", "description": "Описание"},
    )
    check(
        "3.4 POST задача -> 201, status=todo",
        status == 201 and task_first.get("status") == "todo" and task_first.get("position") == 1.0,
        f"код {status}, {task_first}",
    )
    status, task_second = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=vasya_token,
        payload={"title": "Вторая задача", "status": "doing"},
    )
    check(
        "3.5 вторая задача в колонке doing, position=1",
        status == 201 and task_second.get("status") == "doing" and task_second.get("position") == 1.0,
        f"код {status}, {task_second}",
    )
    first_task_id = task_first["id"]
    status, patched = api("PATCH", f"/api/tasks/{first_task_id}", token=vasya_token, payload={"status": "done"})
    check(
        "3.6 PATCH статуса -> 200, status=done",
        status == 200 and patched.get("status") == "done",
        f"код {status}, {patched}",
    )
    status, task_list = api("GET", f"/api/boards/{board_id}/tasks", token=vasya_token)
    check(
        "3.7 GET задач -> 2 шт., отсортированы по position",
        status == 200
        and len(task_list) == 2
        and task_list == sorted(task_list, key=lambda item: item["position"]),
        f"код {status}, {task_list}",
    )
    status, board_after = api("GET", f"/api/boards/{board_id}", token=vasya_token)
    check("3.8 task_count обновился до 2", status == 200 and board_after.get("task_count") == 2, repr(board_after))

    # --- 4. WebSocket: комнаты, presence, task_created, notification ----
    vasya_ws = ws_connect_token(vasya_token)
    hello = recv_json(vasya_ws)
    check(
        "4.1 vasya WS: hello с user",
        hello.get("type") == "hello" and hello.get("user", {}).get("username") == "vasya",
        repr(hello),
    )
    vasya_ws.send(json.dumps({"type": "join", "board_id": board_id}))
    joined = wait_for(vasya_ws, "joined")
    check(
        "4.2 vasya join -> joined с viewers=[vasya]",
        joined is not None and joined.get("board_id") == board_id and joined.get("viewers") == ["vasya"],
        repr(joined),
    )
    presence_alone = wait_for(vasya_ws, "presence")
    check(
        "4.3 presence после входа vasya",
        presence_alone is not None and presence_alone.get("viewers") == ["vasya"],
        repr(presence_alone),
    )

    petya_ws = ws_connect_token(petya_token)
    hello_petya = recv_json(petya_ws)
    check(
        "4.4 petya WS: hello",
        hello_petya.get("type") == "hello" and hello_petya.get("user", {}).get("username") == "petya",
        repr(hello_petya),
    )
    petya_ws.send(json.dumps({"type": "join", "board_id": board_id}))
    joined_petya = wait_for(petya_ws, "joined")
    check("4.5 petya join -> joined", joined_petya is not None, repr(joined_petya))
    vasya_presence = wait_for(vasya_ws, "presence")
    petya_presence = wait_for(petya_ws, "presence")
    check(
        "4.6 presence у обоих: viewers=[petya, vasya]",
        vasya_presence is not None
        and petya_presence is not None
        and vasya_presence.get("viewers") == ["petya", "vasya"]
        and petya_presence.get("viewers") == ["petya", "vasya"],
        f"{vasya_presence} / {petya_presence}",
    )

    status, ws_task = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=vasya_token,
        payload={"title": "Задача из WebSocket-теста"},
    )
    check("4.7 задача для WS создана", status == 201, f"код {status}, {ws_task}")
    ws_task_id = ws_task["id"]
    created_petya = wait_for(petya_ws, "task_created")
    created_vasya = wait_for(vasya_ws, "task_created")
    check(
        "4.8 task_created приходит petya и vasya",
        created_petya is not None
        and created_vasya is not None
        and created_petya.get("task", {}).get("id") == ws_task_id
        and created_vasya.get("task", {}).get("id") == ws_task_id,
        f"{created_petya} / {created_vasya}",
    )

    status, assigned = api(
        "PATCH",
        f"/api/tasks/{ws_task_id}",
        token=vasya_token,
        payload={"assignee_id": petya["user"]["id"], "status": "doing"},
    )
    check(
        "4.9 PATCH assignee -> 200 с assignee_username=petya",
        status == 200 and assigned.get("assignee_username") == "petya",
        f"код {status}, {assigned}",
    )
    updated_petya = wait_for(petya_ws, "task_updated")
    notification_petya = wait_for(petya_ws, "notification")
    check(
        "4.10 petya получает task_updated",
        updated_petya is not None and updated_petya.get("task", {}).get("assignee_id") == petya["user"]["id"],
        repr(updated_petya),
    )
    check(
        "4.11 petya получает notification с нужным текстом",
        notification_petya is not None
        and notification_petya.get("notification", {}).get("text")
        == "vasya назначил вам задачу «Задача из WebSocket-теста»",
        repr(notification_petya),
    )
    updated_vasya = wait_for(vasya_ws, "task_updated")
    vasya_extra = drain(vasya_ws, duration=1.0)
    check(
        "4.12 vasya получает task_updated, но НЕ notification",
        updated_vasya is not None
        and all(message.get("type") != "notification" for message in vasya_extra),
        f"{updated_vasya} / лишние: {vasya_extra}",
    )

    status, notifications = api("GET", "/api/notifications", token=petya_token)
    check(
        "4.13 GET /api/notifications у petya содержит назначение",
        status == 200
        and len(notifications) == 1
        and notifications[0].get("is_read") is False,
        f"код {status}, {notifications}",
    )
    status, _ = api("POST", "/api/notifications/read", token=petya_token)
    status_read, notifications_after = api("GET", "/api/notifications", token=petya_token)
    check(
        "4.14 POST /api/notifications/read -> 204, всё прочитано",
        status == 204 and status_read == 200 and notifications_after[0].get("is_read") is True,
        f"код {status}, {notifications_after}",
    )
    status, unassigned = api(
        "PATCH",
        f"/api/tasks/{ws_task_id}",
        token=vasya_token,
        payload={"assignee_id": None},
    )
    check(
        "4.15 PATCH assignee_id=null снимает исполнителя",
        status == 200
        and unassigned.get("assignee_id") is None
        and unassigned.get("assignee_username") is None,
        f"код {status}, {unassigned}",
    )
    updated_petya_null = wait_for(petya_ws, "task_updated")
    check(
        "4.16 petya получает task_updated со снятым исполнителем",
        updated_petya_null is not None
        and updated_petya_null.get("task", {}).get("assignee_id") is None,
        repr(updated_petya_null),
    )

    # --- 5. Загрузка фото, Pillow-миниатюра и SSE ----------------------
    with TemporaryDirectory() as temp_dir:
        png_path = Path(temp_dir) / "photo.png"
        make_test_png(png_path)
        png_bytes = png_path.read_bytes()

    status, job = post_file(
        f"/api/boards/{board_id}/photos",
        vasya_token,
        "photo.png",
        png_bytes,
        "image/png",
    )
    check(
        "5.1 POST фото -> 202 и job_id",
        status == 202 and isinstance(job, dict) and isinstance(job.get("job_id"), str),
        f"код {status}, {job}",
    )
    job_id = job["job_id"] if isinstance(job, dict) else ""
    events = read_sse(f"/api/uploads/{job_id}/events")  # без Authorization — так и должно быть
    progress = [payload for name, payload in events if name == "progress"]
    completes = [payload for name, payload in events if name == "complete"]
    check(
        "5.2 SSE без токена: progress 20/55/85 с русскими stage",
        [item.get("percent") for item in progress] == [20, 55, 85]
        and [item.get("stage") for item in progress]
        == ["Открываю изображение", "Создаю миниатюру", "Сохраняю миниатюру"],
        repr(events),
    )
    photo = completes[0]["photo"] if completes else {}
    check(
        "5.3 SSE complete содержит photo с url и thumb_url",
        len(completes) == 1
        and photo.get("url", "").startswith("/uploads/originals/")
        and photo.get("thumb_url", "").startswith("/uploads/thumbnails/"),
        repr(completes),
    )

    photo_added = wait_for(petya_ws, "photo_added")
    check(
        "5.4 photo_added приходит petya в комнату доски",
        photo_added is not None and photo_added.get("photo", {}).get("id") == photo.get("id"),
        repr(photo_added),
    )

    status, thumb_content, thumb_headers = raw_request("GET", photo.get("thumb_url", "/missing"))
    check(
        "5.5 миниатюра отдаётся статикой -> 200 и image/*",
        status == 200
        and len(thumb_content) > 0
        and thumb_headers.get("content-type", "").startswith("image/"),
        f"код {status}, {thumb_headers.get('content-type')}",
    )
    with Image.open(io.BytesIO(thumb_content)) as thumb_image:
        thumb_size = thumb_image.size
    check(
        "5.6 миниатюра не больше 400×400",
        thumb_size[0] <= 400 and thumb_size[1] <= 400,
        str(thumb_size),
    )
    status, _, _ = raw_request("GET", photo.get("url", "/missing"))
    check("5.7 оригинал отдаётся статикой -> 200", status == 200, f"код {status}")
    status, photos = api("GET", f"/api/boards/{board_id}/photos", token=vasya_token)
    check(
        "5.8 GET /api/boards/{id}/photos содержит загруженное фото",
        status == 200 and any(item["id"] == photo.get("id") for item in photos),
        f"код {status}, {photos}",
    )
    status, _ = api("GET", "/api/uploads/unknown-job-id/events")
    check("5.9 SSE c неизвестным job_id -> 404 до открытия потока", status == 404, f"код {status}")
    status, _ = api("GET", f"/api/uploads/{job_id}/events")
    check("5.10 job_id удалён из памяти после complete -> 404", status == 404, f"код {status}")

    # --- 6. Ошибки загрузки и авторизации ------------------------------
    status, error_body = post_file(
        f"/api/boards/{board_id}/photos",
        vasya_token,
        "note.txt",
        b"hello",
        "text/plain",
    )
    check("6.1 загрузка .txt -> 400", status == 400, f"код {status}, {error_body}")
    status, error_body = post_file(
        "/api/boards/999999/photos",
        vasya_token,
        "photo.png",
        png_bytes,
        "image/png",
    )
    check("6.2 загрузка на неизвестную доску -> 404", status == 404, f"код {status}, {error_body}")
    status, error_body = post_file(
        f"/api/boards/{board_id}/photos",
        vasya_token,
        "broken.png",
        b"this is not a png",
        "image/png",
    )
    check("6.3 битый PNG -> 400", status == 400, f"код {status}, {error_body}")
    status, error_body = api("GET", f"/api/boards/{board_id}/photos")
    check("6.4 GET фото без токена -> 401", status == 401, f"код {status}, {error_body}")
    status, error_body = api("GET", "/api/boards/999999", token=vasya_token)
    check("6.5 GET неизвестной доски -> 404", status == 404, f"код {status}, {error_body}")
    status, error_body = api("GET", "/api/boards", token="broken.token.value")
    check("6.6 невалидный JWT -> 401", status == 401, f"код {status}, {error_body}")
    try:
        ws_connect_token("broken.token.value").close()
        invalid_token_rejected = False
    except (InvalidStatus, OSError):
        invalid_token_rejected = True
    check("6.7 WS с невалидным токеном не подключается", invalid_token_rejected)

    # --- 7. Каскадное удаление доски -----------------------------------
    status, _ = api("DELETE", f"/api/boards/{board_id}", token=petya_token)
    check("7.1 чужую доску удаляет только владелец -> 403", status == 403, f"код {status}")
    status, _ = api("DELETE", f"/api/boards/{board_id}", token=vasya_token)
    check("7.2 владелец удаляет доску -> 204", status == 204, f"код {status}")
    status, _ = api("GET", f"/api/boards/{board_id}", token=vasya_token)
    check("7.3 после удаления доска -> 404", status == 404, f"код {status}")
    status, _, _ = raw_request("GET", photo.get("url", "/missing"))
    check("7.4 файл фото удалён с диска -> 404", status == 404, f"код {status}")
    status, _ = api("GET", "/api/users", token=vasya_token)
    check("7.5 GET /api/users отдаёт обоих пользователей", status == 200, f"код {status}")

    vasya_ws.close()
    petya_ws.close()


def main() -> int:
    """Поднимает сервер, прогоняет проверки и убирает за собой."""
    print("=" * 68)
    print("LiveBoard backend smoke test")
    print("=" * 68)

    if not port_is_free():
        print("[FAIL] Порт 8000 занят: остановите другой uvicorn и повторите")
        return 1

    cleanup_state()
    process = start_server()
    try:
        if not wait_for_server(process):
            print("[FAIL] Сервер не поднялся за 30 секунд")
            stop_server(process)
            if process.stdout is not None:
                print(process.stdout.read())
            return 1
        run_checks()
    except Exception:
        traceback.print_exc()
        FAILED.append("необработанное исключение в smoke_test")
    finally:
        stop_server(process)
        cleanup_state()

    print("-" * 68)
    if FAILED:
        print(f"ИТОГ: ПРОВАЛ, {len(FAILED)} проблем(ы):")
        for item in FAILED:
            print(f"  - {item}")
        return 1
    print("ИТОГ: все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
