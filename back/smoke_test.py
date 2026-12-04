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

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

FAILED: list[str] = []

BOARD_TITLE = "Проект LiveBoard"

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
                continue
            elif line.startswith("event:"):
                event_name = line[len("event:"):].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:"):].strip())
    flush()
    return events

def ws_connect_token(token: str):
    """Открывает WebSocket с токеном в query-параметре."""
    url = f"{WS_URL}?token={urllib.parse.quote(token)}"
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

def assignee_names(task: dict[str, Any]) -> list[str]:
    """Достаёт из задачи имена исполнителей в порядке ответа API."""
    return [user["username"] for user in task.get("assignees", [])]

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

def register(username: str, password: str) -> dict[str, Any]:
    """Регистрирует пользователя и возвращает ответ API."""
    status, payload = api(
        "POST",
        "/api/auth/register",
        payload={"username": username, "password": password},
    )
    if status != 201:
        raise RuntimeError(f"Не удалось зарегистрировать {username}: {status} {payload}")
    return payload

def run_checks() -> None:
    """Проходит весь сценарий проверки по шагам."""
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
    origin = "http://localhost:5173"
    request = urllib.request.Request(BASE_URL + "/api/health", headers={"Origin": origin})
    with OPENER.open(request, timeout=10) as response:
        allow_origin = response.headers.get("access-control-allow-origin")
    check("1.3 CORS отдаёт Access-Control-Allow-Origin из .env", allow_origin == origin, str(allow_origin))

    vasya = register("vasya", "secret1")
    vasya_token = vasya["access_token"]
    vasya_id = vasya["user"]["id"]
    check(
        "2.1 register vasya -> 201, token_type=bearer",
        vasya.get("token_type") == "bearer" and vasya.get("user", {}).get("username") == "vasya",
        repr(vasya),
    )
    petya = register("petya", "secret2")
    petya_token = petya["access_token"]
    petya_id = petya["user"]["id"]
    kolya = register("kolya", "secret3")
    kolya_token = kolya["access_token"]
    kolya_id = kolya["user"]["id"]
    masha = register("masha", "secret4")
    masha_token = masha["access_token"]
    masha_id = masha["user"]["id"]
    check("2.2 register petya/kolya/masha -> 201", True)

    status, duplicate = api(
        "POST", "/api/auth/register", payload={"username": "vasya", "password": "secret1"}
    )
    check(
        "2.3 повторная регистрация -> 409 с русским detail",
        status == 409 and duplicate.get("detail") == "Это имя уже занято",
        f"код {status}, {duplicate}",
    )
    status, bad_register = api(
        "POST", "/api/auth/register", payload={"username": "x", "password": "123"}
    )
    check("2.4 короткий логин/пароль -> 422", status == 422, f"код {status}, {bad_register}")

    status, login = api(
        "POST", "/api/auth/login", payload={"username": "vasya", "password": "secret1"}
    )
    check("2.5 login -> 200 и новый токен", status == 200 and bool(login.get("access_token")), f"код {status}")
    vasya_token = login["access_token"]
    status, bad_login = api(
        "POST", "/api/auth/login", payload={"username": "vasya", "password": "wrong-pass"}
    )
    check(
        "2.6 неверный пароль -> 401 «Неверное имя пользователя или пароль»",
        status == 401 and bad_login.get("detail") == "Неверное имя пользователя или пароль",
        f"код {status}, {bad_login}",
    )
    status, me = api("GET", "/api/auth/me", token=vasya_token)
    check(
        "2.7 GET /api/auth/me -> данные vasya",
        status == 200 and me.get("username") == "vasya",
        f"код {status}, {me}",
    )
    status, _ = api("GET", "/api/auth/me")
    check("2.8 /me без токена -> 401", status == 401, f"код {status}")
    status, _ = api("GET", "/api/users", token=vasya_token)
    check("2.9 глобальный GET /api/users удалён -> 404", status == 404, f"код {status}")

    status, board = api("POST", "/api/boards", token=vasya_token, payload={"title": BOARD_TITLE})
    board_id = board["id"] if isinstance(board, dict) else -1
    check("3.1 POST /api/boards -> 201", status == 201, f"код {status}, {board}")
    check(
        "3.2 у доски members_count=1 (только владелец), task_count=0",
        board.get("owner_username") == "vasya"
        and board.get("members_count") == 1
        and board.get("task_count") == 0,
        repr(board),
    )
    status, petya_boards = api("GET", "/api/boards", token=petya_token)
    status_owner, vasya_boards = api("GET", "/api/boards", token=vasya_token)
    check(
        "3.3 владелец видит свою доску, petya чужую — нет",
        status == 200
        and petya_boards == []
        and status_owner == 200
        and any(item["id"] == board_id for item in vasya_boards),
        f"petya: {petya_boards} / vasya: {vasya_boards}",
    )
    status, body = api("GET", f"/api/boards/{board_id}", token=petya_token)
    check(
        "3.4 GET чужой доски petya -> 404 «Доска не найдена»",
        status == 404 and body.get("detail") == "Доска не найдена",
        f"код {status}, {body}",
    )
    status, body = api("GET", f"/api/boards/{board_id}/tasks", token=petya_token)
    check("3.5 GET задач чужой доски petya -> 404", status == 404, f"код {status}, {body}")
    status, body = api("GET", f"/api/boards/{board_id}/photos", token=petya_token)
    check("3.6 GET фото чужой доски petya -> 404", status == 404, f"код {status}, {body}")
    status, body = api("GET", f"/api/boards/{board_id}/members", token=petya_token)
    check("3.7 GET участников чужой доски petya -> 404", status == 404, f"код {status}, {body}")

    status, task_first = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=vasya_token,
        payload={"title": "Первая задача", "description": "Описание"},
    )
    first_task_id = task_first["id"] if isinstance(task_first, dict) else -1
    check(
        "3.8 POST задача -> 201, status=todo, position=1, assignees=[]",
        status == 201
        and task_first.get("status") == "todo"
        and task_first.get("position") == 1.0
        and task_first.get("assignees") == [],
        f"код {status}, {task_first}",
    )
    status, task_second = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=vasya_token,
        payload={"title": "Вторая задача", "status": "doing"},
    )
    check(
        "3.9 вторая задача в колонке doing, position=1",
        status == 201 and task_second.get("status") == "doing" and task_second.get("position") == 1.0,
        f"код {status}, {task_second}",
    )
    status, patched = api(
        "PATCH", f"/api/tasks/{first_task_id}", token=vasya_token, payload={"status": "done"}
    )
    check(
        "3.10 PATCH статуса -> 200, status=done",
        status == 200 and patched.get("status") == "done",
        f"код {status}, {patched}",
    )
    status, task_list = api("GET", f"/api/boards/{board_id}/tasks", token=vasya_token)
    check(
        "3.11 GET задач -> 2 шт., отсортированы по position, есть assignees",
        status == 200
        and len(task_list) == 2
        and task_list == sorted(task_list, key=lambda item: item["position"])
        and all(isinstance(item.get("assignees"), list) for item in task_list),
        f"код {status}, {task_list}",
    )
    status, board_after = api("GET", f"/api/boards/{board_id}", token=vasya_token)
    check(
        "3.12 task_count=2, members_count=1 у владельца",
        status == 200 and board_after.get("task_count") == 2 and board_after.get("members_count") == 1,
        repr(board_after),
    )

    petya_ws = ws_connect_token(petya_token)
    hello_petya = recv_json(petya_ws)
    check(
        "4.1 petya WS: hello",
        hello_petya.get("type") == "hello" and hello_petya.get("user", {}).get("username") == "petya",
        repr(hello_petya),
    )
    petya_ws.send(json.dumps({"type": "join", "board_id": board_id}))
    denied = wait_for(petya_ws, "error")
    denied_extra = drain(petya_ws, duration=0.8)
    check(
        "4.2 WS join без доступа -> error, без joined/presence",
        denied is not None
        and denied.get("message") == "Доска не найдена"
        and all(item.get("type") not in {"joined", "presence"} for item in denied_extra),
        f"{denied} / лишние: {denied_extra}",
    )

    vasya_ws = ws_connect_token(vasya_token)
    hello_vasya = recv_json(vasya_ws)
    check("4.3 vasya WS: hello", hello_vasya.get("type") == "hello", repr(hello_vasya))
    vasya_ws.send(json.dumps({"type": "join", "board_id": board_id}))
    joined_vasya = wait_for(vasya_ws, "joined")
    check(
        "4.4 vasya join -> joined с viewers=[vasya]",
        joined_vasya is not None and joined_vasya.get("viewers") == ["vasya"],
        repr(joined_vasya),
    )
    presence_alone = wait_for(vasya_ws, "presence")
    check("4.5 presence после входа vasya", presence_alone is not None, repr(presence_alone))

    status, added_petya = api(
        "POST",
        f"/api/boards/{board_id}/members",
        token=vasya_token,
        payload={"username": "petya"},
    )
    check(
        "4.6 vasya добавляет petya -> 201 User",
        status == 201 and added_petya.get("id") == petya_id,
        f"код {status}, {added_petya}",
    )
    add_notification = wait_for(petya_ws, "notification")
    check(
        "4.7 petya получает targeted-notification о добавлении",
        add_notification is not None
        and add_notification.get("notification", {}).get("text")
        == "vasya добавил вас в доску «Проект LiveBoard»",
        repr(add_notification),
    )
    status, members_vasya = api("GET", f"/api/boards/{board_id}/members", token=vasya_token)
    status_petya, members_petya = api("GET", f"/api/boards/{board_id}/members", token=petya_token)
    check(
        "4.8 GET members у vasya и petya -> [vasya, petya]",
        status == 200
        and status_petya == 200
        and [user["username"] for user in members_vasya] == ["vasya", "petya"]
        and [user["username"] for user in members_petya] == ["vasya", "petya"],
        f"{members_vasya} / {members_petya}",
    )
    status, board_petya = api("GET", f"/api/boards/{board_id}", token=petya_token)
    check(
        "4.9 petya видит доску, members_count=2",
        status == 200 and board_petya.get("members_count") == 2,
        f"код {status}, {board_petya}",
    )
    status, petya_boards = api("GET", "/api/boards", token=petya_token)
    check(
        "4.10 доска появилась в списке petya",
        status == 200 and any(item["id"] == board_id for item in petya_boards),
        repr(petya_boards),
    )

    petya_ws.send(json.dumps({"type": "join", "board_id": board_id}))
    joined_petya = wait_for(petya_ws, "joined")
    presence_petya = wait_for(petya_ws, "presence")
    presence_vasya = wait_for(vasya_ws, "presence")
    check(
        "4.11 petya join -> joined, presence у обоих с viewers=['petya','vasya']",
        joined_petya is not None
        and presence_petya is not None
        and presence_vasya is not None
        and presence_petya.get("viewers") == ["petya", "vasya"]
        and presence_vasya.get("viewers") == ["petya", "vasya"],
        f"{joined_petya} / {presence_petya} / {presence_vasya}",
    )

    status, ws_task = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=petya_token,
        payload={"title": "Третья задача"},
    )
    third_task_id = ws_task["id"] if isinstance(ws_task, dict) else -1
    created_petya = wait_for(petya_ws, "task_created")
    created_vasya = wait_for(vasya_ws, "task_created")
    check(
        "4.12 petya создаёт задачу -> task_created у petya и vasya",
        status == 201
        and created_petya is not None
        and created_vasya is not None
        and created_petya.get("task", {}).get("id") == third_task_id,
        f"код {status}, {created_petya} / {created_vasya}",
    )

    status, body = api(
        "POST",
        f"/api/boards/{board_id}/members",
        token=vasya_token,
        payload={"username": "petya"},
    )
    check(
        "4.13 повторное добавление -> 409 «Этот пользователь уже в доске»",
        status == 409 and body.get("detail") == "Этот пользователь уже в доске",
        f"код {status}, {body}",
    )
    status, body = api(
        "POST",
        f"/api/boards/{board_id}/members",
        token=vasya_token,
        payload={"username": "ghost"},
    )
    check(
        "4.14 добавление несуществующего -> 404 «Пользователь не найден»",
        status == 404 and body.get("detail") == "Пользователь не найден",
        f"код {status}, {body}",
    )
    status, body = api(
        "POST",
        f"/api/boards/{board_id}/members",
        token=petya_token,
        payload={"username": "kolya"},
    )
    check(
        "4.15 petya не владелец -> 403 «Действие доступно только владельцу доски»",
        status == 403 and body.get("detail") == "Действие доступно только владельцу доски",
        f"код {status}, {body}",
    )
    status, body = api(
        "POST",
        f"/api/boards/{board_id}/members",
        token=masha_token,
        payload={"username": "kolya"},
    )
    check("4.16 masha без доступа не может добавлять -> 404", status == 404, f"код {status}, {body}")
    status, body = api(
        "DELETE",
        f"/api/boards/{board_id}/members/{vasya_id}",
        token=vasya_token,
    )
    check(
        "4.17 удаление владельца -> 400 «Владельца доски удалить нельзя»",
        status == 400 and body.get("detail") == "Владельца доски удалить нельзя",
        f"код {status}, {body}",
    )
    status, body = api(
        "DELETE",
        f"/api/boards/{board_id}/members/{kolya_id}",
        token=vasya_token,
    )
    check(
        "4.18 удаление не-участника -> 404 «Участник не найден»",
        status == 404 and body.get("detail") == "Участник не найден",
        f"код {status}, {body}",
    )
    status, body = api(
        "DELETE",
        f"/api/boards/{board_id}/members/{vasya_id}",
        token=petya_token,
    )
    check("4.19 petya не может удалять участников -> 403", status == 403, f"код {status}, {body}")
    status, body = api(
        "POST",
        f"/api/boards/{board_id}/members",
        token=vasya_token,
        payload={"username": "vasya"},
    )
    check(
        "4.20 добавление владельца в участники -> 409",
        status == 409 and body.get("detail") == "Этот пользователь уже в доске",
        f"код {status}, {body}",
    )

    status, added_kolya = api(
        "POST",
        f"/api/boards/{board_id}/members",
        token=vasya_token,
        payload={"username": "kolya"},
    )
    check(
        "5.1 добавление kolya -> 201",
        status == 201 and added_kolya.get("id") == kolya_id,
        f"код {status}, {added_kolya}",
    )
    status, kolya_notifications = api("GET", "/api/notifications", token=kolya_token)
    check(
        "5.2 kolya получил уведомление о добавлении в доску",
        status == 200
        and len(kolya_notifications) == 1
        and kolya_notifications[0].get("text") == "vasya добавил вас в доску «Проект LiveBoard»",
        f"код {status}, {kolya_notifications}",
    )

    kolya_ws = ws_connect_token(kolya_token)
    hello_kolya = recv_json(kolya_ws)
    kolya_ws.send(json.dumps({"type": "join", "board_id": board_id}))
    joined_kolya = wait_for(kolya_ws, "joined")
    presence_kolya = wait_for(kolya_ws, "presence")
    presence_vasya = wait_for(vasya_ws, "presence")
    presence_petya = wait_for(petya_ws, "presence")
    check(
        "5.3 kolya WS: hello/joined/presence",
        hello_kolya.get("type") == "hello"
        and joined_kolya is not None
        and presence_kolya is not None
        and presence_vasya is not None
        and presence_petya is not None
        and presence_vasya.get("viewers") == ["kolya", "petya", "vasya"],
        f"{hello_kolya} / {joined_kolya} / {presence_vasya}",
    )
    status, members_all = api("GET", f"/api/boards/{board_id}/members", token=petya_token)
    check(
        "5.4 members: владелец первым, дальше по алфавиту",
        status == 200
        and [user["username"] for user in members_all] == ["vasya", "kolya", "petya"],
        f"код {status}, {members_all}",
    )

    status, assigned_both = api(
        "PATCH",
        f"/api/tasks/{third_task_id}",
        token=vasya_token,
        payload={"assignee_ids": [petya_id, kolya_id]},
    )
    updated_petya = wait_for(petya_ws, "task_updated")
    updated_kolya = wait_for(kolya_ws, "task_updated")
    updated_vasya = wait_for(vasya_ws, "task_updated")
    notif_petya = wait_for(petya_ws, "notification")
    notif_kolya = wait_for(kolya_ws, "notification")
    vasya_extra = drain(vasya_ws, duration=0.8)
    check(
        "5.5 PATCH assignee_ids=[petya, kolya] -> оба исполнителя в ответе",
        status == 200
        and assignee_names(assigned_both) == ["kolya", "petya"]
        and updated_vasya is not None,
        f"код {status}, {assigned_both}",
    )
    check(
        "5.6 оба исполнителя получили task_updated и notification",
        updated_petya is not None
        and updated_kolya is not None
        and notif_petya is not None
        and notif_kolya is not None
        and notif_petya.get("notification", {}).get("text")
        == "vasya назначил вам задачу «Третья задача»",
        f"{updated_petya} / {notif_petya} / {notif_kolya}",
    )
    check(
        "5.7 у автора (vasya) нет notification",
        all(item.get("type") != "notification" for item in vasya_extra),
        f"лишние: {vasya_extra}",
    )

    status, petya_notifications = api("GET", "/api/notifications", token=petya_token)
    check(
        "5.8 GET /notifications у petya: назначение и добавление, новые сверху",
        status == 200
        and [item["text"] for item in petya_notifications][:2]
        == [
            "vasya назначил вам задачу «Третья задача»",
            "vasya добавил вас в доску «Проект LiveBoard»",
        ],
        f"код {status}, {petya_notifications}",
    )
    status, _ = api("POST", "/api/notifications/read", token=petya_token)
    status_read, notifications_after = api("GET", "/api/notifications", token=petya_token)
    check(
        "5.9 POST /notifications/read -> 204, всё прочитано",
        status == 204
        and status_read == 200
        and all(item.get("is_read") is True for item in notifications_after),
        f"код {status}, {notifications_after}",
    )

    status, only_kolya = api(
        "PATCH",
        f"/api/tasks/{third_task_id}",
        token=vasya_token,
        payload={"assignee_ids": [kolya_id]},
    )
    wait_for(petya_ws, "task_updated")
    wait_for(kolya_ws, "task_updated")
    wait_for(vasya_ws, "task_updated")
    petya_extra = drain(petya_ws, duration=1.0)
    kolya_extra = drain(kolya_ws, duration=0.5)
    check(
        "5.10 PATCH [kolya] убрал petya из исполнителей без уведомления",
        status == 200
        and assignee_names(only_kolya) == ["kolya"]
        and all(item.get("type") != "notification" for item in petya_extra)
        and all(item.get("type") != "notification" for item in kolya_extra),
        f"код {status}, {only_kolya}, лишние: {petya_extra}",
    )

    status, cleared = api(
        "PATCH",
        f"/api/tasks/{third_task_id}",
        token=vasya_token,
        payload={"assignee_ids": []},
    )
    wait_for(petya_ws, "task_updated")
    wait_for(kolya_ws, "task_updated")
    wait_for(vasya_ws, "task_updated")
    check(
        "5.11 PATCH assignee_ids=[] снимает всех",
        status == 200 and cleared.get("assignees") == [],
        f"код {status}, {cleared}",
    )

    status, unchanged = api(
        "PATCH",
        f"/api/tasks/{third_task_id}",
        token=vasya_token,
        payload={"assignee_ids": None},
    )
    wait_for(petya_ws, "task_updated")
    wait_for(kolya_ws, "task_updated")
    wait_for(vasya_ws, "task_updated")
    check(
        "5.12 assignee_ids=null не меняет исполнителей",
        status == 200 and unchanged.get("assignees") == [],
        f"код {status}, {unchanged}",
    )

    status, with_assignee = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=vasya_token,
        payload={"title": "Задача с исполнителем", "assignee_ids": [petya_id, petya_id]},
    )
    fourth_task_id = with_assignee["id"] if isinstance(with_assignee, dict) else -1
    wait_for(petya_ws, "task_created")
    wait_for(kolya_ws, "task_created")
    wait_for(vasya_ws, "task_created")
    post_notif = wait_for(petya_ws, "notification")
    post_vasya_extra = drain(vasya_ws, duration=0.6)
    check(
        "5.13 POST с assignee_ids: дубликаты схлопнуты, уведомление исполнителю",
        status == 201
        and assignee_names(with_assignee) == ["petya"]
        and post_notif is not None
        and post_notif.get("notification", {}).get("text")
        == "vasya назначил вам задачу «Задача с исполнителем»"
        and all(item.get("type") != "notification" for item in post_vasya_extra),
        f"код {status}, {with_assignee}, {post_notif}",
    )

    status, empty_assignees = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=vasya_token,
        payload={"title": "Задача без исполнителей", "assignee_ids": []},
    )
    wait_for(petya_ws, "task_created")
    wait_for(kolya_ws, "task_created")
    wait_for(vasya_ws, "task_created")
    check(
        "5.14 POST assignee_ids=[] -> assignees=[]",
        status == 201 and empty_assignees.get("assignees") == [],
        f"код {status}, {empty_assignees}",
    )

    status, body = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=vasya_token,
        payload={"title": "Некорректный исполнитель", "assignee_ids": [masha_id]},
    )
    check(
        "5.15 исполнитель не из доски -> 400 «Исполнитель не является участником доски»",
        status == 400 and body.get("detail") == "Исполнитель не является участником доски",
        f"код {status}, {body}",
    )
    status, body = api(
        "PATCH",
        f"/api/tasks/{third_task_id}",
        token=vasya_token,
        payload={"assignee_ids": [masha_id]},
    )
    check(
        "5.16 PATCH с посторонним исполнителем -> 400",
        status == 400 and body.get("detail") == "Исполнитель не является участником доски",
        f"код {status}, {body}",
    )
    status, body = api(
        "PATCH",
        f"/api/tasks/{third_task_id}",
        token=vasya_token,
        payload={"assignee_ids": [999999]},
    )
    check("5.17 PATCH с несуществующим id -> 400", status == 400, f"код {status}, {body}")

    status, board_members_count = api("GET", f"/api/boards/{board_id}", token=vasya_token)
    check(
        "5.18 members_count=3 после добавления kolya",
        status == 200 and board_members_count.get("members_count") == 3,
        repr(board_members_count),
    )

    status, temp_task = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=vasya_token,
        payload={"title": "Временная задача"},
    )
    temp_task_id = temp_task["id"] if isinstance(temp_task, dict) else -1
    wait_for(petya_ws, "task_created")
    wait_for(kolya_ws, "task_created")
    wait_for(vasya_ws, "task_created")
    check("5.19 POST временной задачи -> 201", status == 201, f"код {status}, {temp_task}")
    status, _ = api("DELETE", f"/api/tasks/{temp_task_id}", token=petya_token)
    deleted_petya = wait_for(petya_ws, "task_deleted")
    deleted_kolya = wait_for(kolya_ws, "task_deleted")
    deleted_vasya = wait_for(vasya_ws, "task_deleted")
    check(
        "5.20 участник удаляет задачу -> 204 и task_deleted всем в комнате",
        status == 204
        and deleted_petya is not None
        and deleted_kolya is not None
        and deleted_vasya is not None
        and deleted_petya.get("task_id") == temp_task_id,
        f"код {status}, {deleted_petya} / {deleted_vasya}",
    )
    status, tasks_now = api("GET", f"/api/boards/{board_id}/tasks", token=vasya_token)
    check(
        "5.21 удалённой задачи нет в списке",
        status == 200 and all(item["id"] != temp_task_id for item in tasks_now),
        f"код {status}, {tasks_now}",
    )

    with TemporaryDirectory() as temp_dir:
        png_path = Path(temp_dir) / "photo.png"
        make_test_png(png_path)
        png_bytes = png_path.read_bytes()

    status, job = post_file(
        f"/api/boards/{board_id}/photos",
        petya_token,
        "photo.png",
        png_bytes,
        "image/png",
    )
    job_id = job["job_id"] if isinstance(job, dict) else ""
    check(
        "6.1 petya (участник) POST фото -> 202 и job_id",
        status == 202 and bool(job_id),
        f"код {status}, {job}",
    )
    events = read_sse(f"/api/uploads/{job_id}/events")
    progress = [payload for name, payload in events if name == "progress"]
    completes = [payload for name, payload in events if name == "complete"]
    check(
        "6.2 SSE без токена: progress 20/55/85 с русскими stage",
        [item.get("percent") for item in progress] == [20, 55, 85]
        and [item.get("stage") for item in progress]
        == ["Открываю изображение", "Создаю миниатюру", "Сохраняю миниатюру"],
        repr(events),
    )
    photo = completes[0]["photo"] if completes else {}
    check(
        "6.3 SSE complete содержит photo с url и thumb_url",
        len(completes) == 1
        and photo.get("url", "").startswith("/uploads/originals/")
        and photo.get("thumb_url", "").startswith("/uploads/thumbnails/"),
        repr(completes),
    )
    photo_added_vasya = wait_for(vasya_ws, "photo_added")
    photo_added_kolya = wait_for(kolya_ws, "photo_added")
    check(
        "6.4 photo_added приходит в комнату доски (vasya и kolya)",
        photo_added_vasya is not None
        and photo_added_kolya is not None
        and photo_added_vasya.get("photo", {}).get("id") == photo.get("id"),
        f"{photo_added_vasya} / {photo_added_kolya}",
    )
    status, thumb_content, thumb_headers = raw_request("GET", photo.get("thumb_url", "/missing"))
    check(
        "6.5 миниатюра отдаётся статикой -> 200 и image/*",
        status == 200
        and len(thumb_content) > 0
        and thumb_headers.get("content-type", "").startswith("image/"),
        f"код {status}, {thumb_headers.get('content-type')}",
    )
    with Image.open(io.BytesIO(thumb_content)) as thumb_image:
        thumb_size = thumb_image.size
    check(
        "6.6 миниатюра не больше 400×400",
        thumb_size[0] <= 400 and thumb_size[1] <= 400,
        str(thumb_size),
    )
    status, _, _ = raw_request("GET", photo.get("url", "/missing"))
    check("6.7 оригинал отдаётся статикой -> 200", status == 200, f"код {status}")
    status, photos = api("GET", f"/api/boards/{board_id}/photos", token=petya_token)
    check(
        "6.8 GET фото содержит загруженное фото",
        status == 200 and any(item["id"] == photo.get("id") for item in photos),
        f"код {status}, {photos}",
    )
    status, _ = api("GET", "/api/uploads/unknown-job-id/events")
    check("6.9 SSE c неизвестным job_id -> 404", status == 404, f"код {status}")
    status, _ = api("GET", f"/api/uploads/{job_id}/events")
    check("6.10 job_id удалён из памяти после complete -> 404", status == 404, f"код {status}")

    status, body = post_file(
        f"/api/boards/{board_id}/photos", masha_token, "photo.png", png_bytes, "image/png"
    )
    check("6.11 masha без доступа POST фото -> 404", status == 404, f"код {status}, {body}")
    status, _ = api("GET", f"/api/boards/{board_id}/photos", token=masha_token)
    check("6.12 masha без доступа GET фото -> 404", status == 404, f"код {status}")
    status, _ = api("GET", f"/api/boards/{board_id}/tasks", token=masha_token)
    check("6.13 masha без доступа GET задач -> 404", status == 404, f"код {status}")

    status, body = post_file(
        f"/api/boards/{board_id}/photos", petya_token, "note.txt", b"hello", "text/plain"
    )
    check("6.14 загрузка .txt -> 400", status == 400, f"код {status}, {body}")
    status, body = post_file(
        "/api/boards/999999/photos", vasya_token, "photo.png", png_bytes, "image/png"
    )
    check("6.15 загрузка на неизвестную доску -> 404", status == 404, f"код {status}, {body}")
    status, body = post_file(
        f"/api/boards/{board_id}/photos", petya_token, "broken.png", b"this is not a png", "image/png"
    )
    check("6.16 битый PNG -> 400", status == 400, f"код {status}, {body}")
    status, body = api("GET", f"/api/boards/{board_id}/photos")
    check("6.17 GET фото без токена -> 401", status == 401, f"код {status}, {body}")
    status, body = api("GET", "/api/boards/999999", token=vasya_token)
    check("6.18 GET неизвестной доски -> 404", status == 404, f"код {status}, {body}")
    status, body = api("GET", "/api/boards", token="broken.token.value")
    check("6.19 невалидный JWT -> 401", status == 401, f"код {status}, {body}")
    try:
        ws_connect_token("broken.token.value").close()
        invalid_token_rejected = False
    except (InvalidStatus, OSError):
        invalid_token_rejected = True
    check("6.20 WS с невалидным токеном не подключается", invalid_token_rejected)
    status, body = api("GET", f"/api/boards/{board_id}/members")
    check("6.21 GET участников без токена -> 401", status == 401, f"код {status}, {body}")
    status, body = api(
        "PATCH",
        f"/api/tasks/{third_task_id}",
        token=masha_token,
        payload={"title": "Чужая правка"},
    )
    check(
        "6.22 masha без доступа PATCH задачи -> 404",
        status == 404 and body.get("detail") == "Доска не найдена",
        f"код {status}, {body}",
    )
    status, body = api("DELETE", f"/api/tasks/{third_task_id}", token=masha_token)
    check("6.23 masha без доступа DELETE задачи -> 404", status == 404, f"код {status}, {body}")

    drain(petya_ws, duration=0.3)

    status, attachment_task = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=vasya_token,
        payload={"title": "Задача с вложением"},
    )
    attachment_task_id = attachment_task["id"] if isinstance(attachment_task, dict) else -1
    wait_for(petya_ws, "task_created")
    wait_for(kolya_ws, "task_created")
    wait_for(vasya_ws, "task_created")
    check(
        "6.24 задача для вложений создана -> 201, attachments=[]",
        status == 201 and attachment_task.get("attachments") == [],
        f"код {status}, {attachment_task}",
    )

    status, task_job = post_file(
        f"/api/tasks/{attachment_task_id}/photos",
        petya_token,
        "task_photo.png",
        png_bytes,
        "image/png",
    )
    task_job_id = task_job["job_id"] if isinstance(task_job, dict) else ""
    check(
        "6.25 POST /api/tasks/{id}/photos -> 202 и job_id",
        status == 202 and bool(task_job_id),
        f"код {status}, {task_job}",
    )
    task_events = read_sse(f"/api/uploads/{task_job_id}/events")
    task_progress = [payload for name, payload in task_events if name == "progress"]
    task_completes = [payload for name, payload in task_events if name == "complete"]
    task_photo = task_completes[0]["photo"] if task_completes else {}
    check(
        "6.26 SSE вложения: progress 20/55/85 и complete.photo.task_id == id",
        [item.get("percent") for item in task_progress] == [20, 55, 85]
        and len(task_completes) == 1
        and task_photo.get("task_id") == attachment_task_id
        and task_photo.get("board_id") == board_id,
        repr(task_events),
    )
    updated_vasya_attachment = wait_for(vasya_ws, "task_updated")
    updated_petya_attachment = wait_for(petya_ws, "task_updated")
    updated_kolya_attachment = wait_for(kolya_ws, "task_updated")
    attachment_extras_vasya = drain(vasya_ws, duration=0.5)
    attachment_extras_petya = drain(petya_ws, duration=0.3)
    attachment_extras_kolya = drain(kolya_ws, duration=0.3)
    check(
        "6.27 в комнату пришёл task_updated с вложением, photo_added нет",
        updated_vasya_attachment is not None
        and updated_petya_attachment is not None
        and updated_kolya_attachment is not None
        and any(
            item.get("id") == task_photo.get("id")
            for item in updated_vasya_attachment.get("task", {}).get("attachments", [])
        )
        and all(
            message.get("type") != "photo_added"
            for message in attachment_extras_vasya
            + attachment_extras_petya
            + attachment_extras_kolya
        ),
        f"{updated_vasya_attachment} / лишние: {attachment_extras_vasya}",
    )

    status, board_photos_without_task = api(
        "GET", f"/api/boards/{board_id}/photos", token=petya_token
    )
    check(
        "6.28 GET /api/boards/{id}/photos не содержит вложение задачи",
        status == 200
        and all(item["id"] != task_photo.get("id") for item in board_photos_without_task),
        f"код {status}, {board_photos_without_task}",
    )
    status, tasks_with_attachment = api(
        "GET", f"/api/boards/{board_id}/tasks", token=petya_token
    )
    attached_task: dict[str, Any] = {}
    if isinstance(tasks_with_attachment, list):
        for item in tasks_with_attachment:
            if item.get("id") == attachment_task_id:
                attached_task = item
    check(
        "6.29 GET задач содержит вложение в attachments",
        status == 200
        and any(
            item.get("id") == task_photo.get("id")
            for item in attached_task.get("attachments", [])
        ),
        f"код {status}, {attached_task}",
    )

    status, body = post_file(
        f"/api/tasks/{attachment_task_id}/photos",
        masha_token,
        "photo.png",
        png_bytes,
        "image/png",
    )
    check(
        "6.30 masha без доступа POST вложение задачи -> 404",
        status == 404,
        f"код {status}, {body}",
    )
    status, body = api("DELETE", f"/api/photos/{task_photo.get('id')}", token=masha_token)
    check("6.31 masha без доступа DELETE фото -> 404", status == 404, f"код {status}, {body}")

    status, _ = api("DELETE", f"/api/photos/{task_photo.get('id')}", token=petya_token)
    deleted_task_update_vasya = wait_for(vasya_ws, "task_updated")
    wait_for(petya_ws, "task_updated")
    wait_for(kolya_ws, "task_updated")
    check(
        "6.32 DELETE /api/photos/{id} -> 204 и task_updated без вложения",
        status == 204
        and deleted_task_update_vasya is not None
        and deleted_task_update_vasya.get("task", {}).get("id") == attachment_task_id
        and deleted_task_update_vasya.get("task", {}).get("attachments") == [],
        f"код {status}, {deleted_task_update_vasya}",
    )
    status_original, _, _ = raw_request("GET", task_photo.get("url", "/missing"))
    status_thumb, _, _ = raw_request("GET", task_photo.get("thumb_url", "/missing"))
    check(
        "6.33 файлы удалённого вложения задачи -> 404",
        status_original == 404 and status_thumb == 404,
        f"оригинал {status_original}, миниатюра {status_thumb}",
    )

    status, second_job = post_file(
        f"/api/tasks/{attachment_task_id}/photos",
        vasya_token,
        "second.png",
        png_bytes,
        "image/png",
    )
    second_job_id = second_job["job_id"] if isinstance(second_job, dict) else ""
    second_events = read_sse(f"/api/uploads/{second_job_id}/events")
    second_photo = next(
        (payload["photo"] for name, payload in second_events if name == "complete"),
        {},
    )
    wait_for(vasya_ws, "task_updated")
    wait_for(petya_ws, "task_updated")
    wait_for(kolya_ws, "task_updated")
    check(
        "6.34 второе вложение задачи загружено и разослано",
        status == 202 and second_photo.get("task_id") == attachment_task_id,
        f"код {status}, {second_photo}",
    )

    status, _ = api("DELETE", f"/api/tasks/{attachment_task_id}", token=vasya_token)
    deleted_attachment_task_vasya = wait_for(vasya_ws, "task_deleted")
    wait_for(petya_ws, "task_deleted")
    wait_for(kolya_ws, "task_deleted")
    check(
        "6.35 DELETE задачи с вложением -> 204 и task_deleted",
        status == 204
        and deleted_attachment_task_vasya is not None
        and deleted_attachment_task_vasya.get("task_id") == attachment_task_id,
        f"код {status}, {deleted_attachment_task_vasya}",
    )
    status_original, _, _ = raw_request("GET", second_photo.get("url", "/missing"))
    status_thumb, _, _ = raw_request("GET", second_photo.get("thumb_url", "/missing"))
    status, tasks_after_delete = api(
        "GET", f"/api/boards/{board_id}/tasks", token=vasya_token
    )
    check(
        "6.36 удаление задачи убрало файлы вложения с диска",
        status_original == 404 and status_thumb == 404,
        f"оригинал {status_original}, миниатюра {status_thumb}",
    )
    check(
        "6.37 удалённой задачи с вложением нет в списке",
        status == 200 and all(item["id"] != attachment_task_id for item in tasks_after_delete),
        f"код {status}",
    )

    status, board_job = post_file(
        f"/api/boards/{board_id}/photos",
        petya_token,
        "board_photo.png",
        png_bytes,
        "image/png",
    )
    board_job_id = board_job["job_id"] if isinstance(board_job, dict) else ""
    board_events = read_sse(f"/api/uploads/{board_job_id}/events")
    board_photo = next(
        (payload["photo"] for name, payload in board_events if name == "complete"),
        {},
    )
    wait_for(vasya_ws, "photo_added")
    wait_for(petya_ws, "photo_added")
    wait_for(kolya_ws, "photo_added")
    status, _ = api("DELETE", f"/api/photos/{board_photo.get('id')}", token=petya_token)
    removed_vasya = wait_for(vasya_ws, "photo_removed")
    removed_petya = wait_for(petya_ws, "photo_removed")
    removed_kolya = wait_for(kolya_ws, "photo_removed")
    status_original, _, _ = raw_request("GET", board_photo.get("url", "/missing"))
    check(
        "6.38 DELETE вложения доски -> 204, photo_removed в комнату, файл удалён",
        status == 204
        and removed_vasya is not None
        and removed_petya is not None
        and removed_kolya is not None
        and removed_vasya.get("photo_id") == board_photo.get("id")
        and status_original == 404,
        f"код {status}, {removed_vasya}",
    )

    petya_ws2 = ws_connect_token(petya_token)
    hello_petya2 = recv_json(petya_ws2)
    petya_ws2.send(json.dumps({"type": "join", "board_id": board_id}))
    joined_petya2 = wait_for(petya_ws2, "joined")
    presence_petya2 = wait_for(petya_ws2, "presence")
    presence_vasya_join = wait_for(vasya_ws, "presence")
    presence_kolya_join = wait_for(kolya_ws, "presence")
    presence_petya_join = wait_for(petya_ws, "presence")
    check(
        "7.1 вторая вкладка petya вошла в комнату, presence у всех",
        hello_petya2.get("type") == "hello"
        and joined_petya2 is not None
        and presence_petya2 is not None
        and presence_vasya_join is not None
        and presence_kolya_join is not None
        and presence_petya_join is not None,
        f"{joined_petya2} / {presence_petya2}",
    )

    status, _ = api(
        "DELETE",
        f"/api/boards/{board_id}/members/{petya_id}",
        token=vasya_token,
    )
    remove_notification = wait_for(petya_ws, "notification")
    remove_notification2 = wait_for(petya_ws2, "notification")
    removed_task_update_vasya = wait_for(vasya_ws, "task_updated")
    removed_task_update_kolya = wait_for(kolya_ws, "task_updated")
    removed_presence_vasya = wait_for(vasya_ws, "presence")
    removed_presence_kolya = wait_for(kolya_ws, "presence")
    petya_extra = drain(petya_ws, duration=0.8)
    petya_extra2 = drain(petya_ws2, duration=0.5)
    check(
        "7.2 удаление участника -> 204 и notify в обе вкладки",
        status == 204
        and remove_notification is not None
        and remove_notification2 is not None
        and remove_notification.get("notification", {}).get("text")
        == "vasya удалил вас из доски «Проект LiveBoard»"
        and remove_notification2.get("notification", {}).get("text")
        == "vasya удалил вас из доски «Проект LiveBoard»",
        f"код {status}, {remove_notification} / {remove_notification2}",
    )
    check(
        "7.3 удалённый участник снят с исполнителей: task_updated в комнате",
        removed_task_update_vasya is not None
        and removed_task_update_vasya.get("task", {}).get("id") == fourth_task_id
        and removed_task_update_vasya.get("task", {}).get("assignees") == []
        and removed_task_update_kolya is not None,
        f"{removed_task_update_vasya} / {removed_task_update_kolya}",
    )
    check(
        "7.4 обе вкладки petya вышли из комнаты: presence только остальным",
        all(item.get("type") != "presence" for item in petya_extra)
        and all(item.get("type") != "presence" for item in petya_extra2)
        and removed_presence_vasya is not None
        and removed_presence_kolya is not None
        and removed_presence_vasya.get("viewers") == ["kolya", "vasya"],
        f"лишние: {petya_extra} / {petya_extra2} / {removed_presence_vasya}",
    )
    status, _ = api("GET", f"/api/boards/{board_id}", token=petya_token)
    check("7.5 после удаления GET доски petya -> 404", status == 404, f"код {status}")
    status, _ = api("GET", f"/api/boards/{board_id}/tasks", token=petya_token)
    check("7.6 после удаления GET задач petya -> 404", status == 404, f"код {status}")
    status, petya_boards = api("GET", "/api/boards", token=petya_token)
    check(
        "7.7 доска пропала из списка petya",
        status == 200 and all(item["id"] != board_id for item in petya_boards),
        repr(petya_boards),
    )
    petya_ws.send(json.dumps({"type": "join", "board_id": board_id}))
    petya_ws2.send(json.dumps({"type": "join", "board_id": board_id}))
    join_denied = wait_for(petya_ws, "error")
    join_denied2 = wait_for(petya_ws2, "error")
    join_extra = drain(petya_ws, duration=0.5)
    join_extra2 = drain(petya_ws2, duration=0.5)
    check(
        "7.8 повторный WS join из обеих вкладок petya -> error без joined/presence",
        join_denied is not None
        and join_denied2 is not None
        and all(item.get("type") not in {"joined", "presence"} for item in join_extra)
        and all(item.get("type") not in {"joined", "presence"} for item in join_extra2),
        f"{join_denied} / {join_denied2}",
    )

    status, post_removal_task = api(
        "POST",
        f"/api/boards/{board_id}/tasks",
        token=vasya_token,
        payload={"title": "Задача после удаления пети"},
    )
    created_vasya = wait_for(vasya_ws, "task_created")
    created_kolya = wait_for(kolya_ws, "task_created")
    petya_extra = drain(petya_ws, duration=1.0)
    petya_extra2 = drain(petya_ws2, duration=0.5)
    check(
        "7.9 новая задача приходит только участникам, обе вкладки petya её не получают",
        status == 201
        and created_vasya is not None
        and created_kolya is not None
        and all(item.get("type") != "task_created" for item in petya_extra)
        and all(item.get("type") != "task_created" for item in petya_extra2),
        f"код {status}, лишние: {petya_extra} / {petya_extra2}",
    )

    vasya_ws2 = ws_connect_token(vasya_token)
    recv_json(vasya_ws2)
    vasya_ws2.send(json.dumps({"type": "join", "board_id": board_id}))
    joined_vasya2 = wait_for(vasya_ws2, "joined")
    presence_vasya2 = wait_for(vasya_ws, "presence")
    presence_kolya2 = wait_for(kolya_ws, "presence")
    petya_extra = drain(petya_ws, duration=0.8)
    petya_extra2 = drain(petya_ws2, duration=0.4)
    check(
        "7.10 presence новой вкладки vasya виден в комнате, но не вкладкам petya",
        joined_vasya2 is not None
        and presence_vasya2 is not None
        and presence_kolya2 is not None
        and all(item.get("type") != "presence" for item in petya_extra)
        and all(item.get("type") != "presence" for item in petya_extra2),
        f"{presence_vasya2} / лишние: {petya_extra} / {petya_extra2}",
    )
    vasya_ws2.close()
    wait_for(vasya_ws, "presence")
    wait_for(kolya_ws, "presence")
    petya_extra = drain(petya_ws, duration=0.8)
    petya_extra2 = drain(petya_ws2, duration=0.4)
    check(
        "7.11 выход вкладки vasya не шлёт presence вкладкам petya",
        all(item.get("type") != "presence" for item in petya_extra)
        and all(item.get("type") != "presence" for item in petya_extra2),
        f"лишние: {petya_extra} / {petya_extra2}",
    )

    status, body = api("DELETE", f"/api/boards/{board_id}", token=kolya_token)
    check(
        "8.1 участник без прав владельца удаляет доску -> 403",
        status == 403 and body.get("detail") == "Действие доступно только владельцу доски",
        f"код {status}, {body}",
    )
    status, body = api("DELETE", f"/api/boards/{board_id}", token=masha_token)
    check("8.2 посторонний удаляет доску -> 404", status == 404, f"код {status}, {body}")
    status, body = api("DELETE", f"/api/boards/{board_id}", token=petya_token)
    check("8.3 удалённый участник удаляет доску -> 404", status == 404, f"код {status}, {body}")
    status, _ = api("DELETE", f"/api/boards/{board_id}", token=vasya_token)
    check("8.4 владелец удаляет доску -> 204", status == 204, f"код {status}")
    status, _ = api("GET", f"/api/boards/{board_id}", token=vasya_token)
    check("8.5 после удаления доска -> 404", status == 404, f"код {status}")
    status, _ = api("GET", f"/api/boards/{board_id}/members", token=vasya_token)
    check("8.6 после удаления участники -> 404", status == 404, f"код {status}")
    status, _, _ = raw_request("GET", photo.get("url", "/missing"))
    check("8.7 файл фото удалён с диска -> 404", status == 404, f"код {status}")
    status, boards_vasya = api("GET", "/api/boards", token=vasya_token)
    check(
        "8.8 доска пропала из списка vasya",
        status == 200 and all(item["id"] != board_id for item in boards_vasya),
        repr(boards_vasya),
    )

    vasya_ws.close()
    kolya_ws.close()
    petya_ws.close()
    petya_ws2.close()

def main() -> int:
    """Поднимает сервер, прогоняет проверки и убирает за собой."""
    print("=" * 68)
    print("LiveBoard backend smoke test: приватные доски + несколько исполнителей")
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
