# LiveBoard — контракт API

Единый документ для `back/` и `front/`. Менять только вместе с кодом обеих частей.

## Общие правила

* Префикс всех HTTP-эндпоинтов: `/api`.
* Формат данных: JSON (кроме загрузки файла — `multipart/form-data`).
* Авторизация: заголовок `Authorization: Bearer <JWT>`.
* Ошибки: `{"detail": "текст на русском"}` + корректный HTTP-код.
* Даты: ISO-8601 строка в UTC, например `2026-12-04T10:15:30Z`.
* Файлы (фото) отдаются по **относительному** пути `/uploads/...`; фронтенд сам приклеивает адрес бэкенда.

Базовый адрес бэкенда: `http://127.0.0.1:8000` (фронтенд берёт из `VITE_API_URL`).

## Модели данных

```
User          { id: number, username: string }
Board         { id: number, title: string, owner_id: number,
                owner_username: string, created_at: string,
                task_count: number, members_count: number }
Task          { id: number, board_id: number, title: string, description: string,
                status: "todo" | "doing" | "done", position: number,
                assignees: User[],          // 0..N исполнителей
                attachments: Photo[],       // 0..N вложений задачи
                created_at: string }
Photo         { id: number, board_id: number, task_id: number | nil, url: string,
                thumb_url: string, uploaded_by: number, uploaded_by_username: string,
                created_at: string }
Notification  { id: number, text: string, is_read: boolean, created_at: string }
```

Колонки доски фиксированы: `todo` («Надо сделать»), `doing` («В работе»), `done` («Готово»).

## Права доступа к доске

Доска **приватна**. Доступ есть только у:

* владельца (`boards.owner_id`, он создал доску);
* пользователей из таблицы `board_members` — их добавляет владелец.

Правила:

* `GET /api/boards` возвращает только доски, где пользователь владелец или участник.
* Если доски нет **или** нет доступа — всегда `404 {"detail": "Доска не найдена"}`,
  существование чужой доски не раскрываем.
* Изменять доску, добавлять/удалять участников может только владелец (`403`).
* Задачи и фото доски доступны всем участникам (читать и менять).
* `members_count` = владелец + участники.

## Аутентификация

| Метод | Путь | Тело | Ответ |
|---|---|---|---|
| POST | `/api/auth/register` | `{username, password}` | `201 {access_token, token_type:"bearer", user:User}` |
| POST | `/api/auth/login` | `{username, password}` | `200 {access_token, token_type:"bearer", user:User}` |
| GET | `/api/auth/me` | — | `200 User` |

Правила:

* `username`: 3–24 символа, `[A-Za-z0-9_.-]`, уникальный. Иначе `422`.
* `password`: минимум 6 символов. Иначе `422`.
* Занятый логин: `409 {"detail": "Это имя уже занято"}`.
* Неверный логин/пароль: `401 {"detail": "Неверное имя пользователя или пароль"}`.
* JWT: HS256, `sub` = id пользователя, `username`, `exp` (из `.env`).
* Пароль хранится как `pbkdf2_sha256` (stdlib `hashlib.pbkdf2_hmac` + соль), не открытым текстом.

## Доски

| Метод | Путь | Тело | Ответ |
|---|---|---|---|
| GET | `/api/boards` | — | `200 [Board]` — только доступные мне |
| POST | `/api/boards` | `{title}` | `201 Board` (я — владелец) |
| GET | `/api/boards/{board_id}` | — | `200 Board`, иначе `404` |
| DELETE | `/api/boards/{board_id}` | — | `204`; только владелец, иначе `403` |

## Участники доски

| Метод | Путь | Тело | Ответ |
|---|---|---|---|
| GET | `/api/boards/{board_id}/members` | — | `200 [User]` — владелец + участники (владелец первым) |
| POST | `/api/boards/{board_id}/members` | `{username}` | `201 User` |
| DELETE | `/api/boards/{board_id}/members/{user_id}` | — | `204` |

Правила:

* Читать список участников может любой участник доски.
* Добавлять и удалять — только владелец, иначе `403 {"detail": "Действие доступно только владельцу доски"}`.
* Добавление: пользователь не найден → `404 {"detail": "Пользователь не найден"}`;
  уже участник (или владелец) → `409 {"detail": "Этот пользователь уже в доске"}`.
* Удаление: владельца удалить нельзя → `400 {"detail": "Владельца доски удалить нельзя"}`;
  нет такого участника → `404 {"detail": "Участник не найден"}`.
* При добавлении участнику создаётся уведомление и уходит targeted-WS-событие:
  `«{actor} добавил вас в доску «{title}»»`.
* При удалении участнику уходит уведомление `«{actor} удалил вас из доски «{title}»»`,
  а его WebSocket-соединения выходят из комнаты этой доски.
* Удалённый участник **снимается с исполнителей** задач этой доски (исполнитель обязан
  быть участником); затронутые задачи рассылаются в комнату как `task_updated`.

## Задачи

| Метод | Путь | Тело | Ответ |
|---|---|---|---|
| GET | `/api/boards/{board_id}/tasks` | — | `200 [Task]`, сортировка по `position` |
| POST | `/api/boards/{board_id}/tasks` | `{title, description?, status?, assignee_ids?}` | `201 Task` |
| PATCH | `/api/tasks/{task_id}` | любое подмножество `{title, description, status, position, assignee_ids}` | `200 Task` |
| DELETE | `/api/tasks/{task_id}` | — | `204` |

Правила:

* Новая задача: `status` по умолчанию `todo`, `position` = максимум в этой колонке + 1,
  `assignees` = `[]`, если `assignee_ids` не передан.
* `assignee_ids: []` — снять всех исполнителей; поле не передано — исполнители не меняются.
* Каждый исполнитель обязан быть участником доски (владелец тоже считается участником),
  иначе `400 {"detail": "Исполнитель не является участником доски"}`.
* Каждому **новому** исполнителю (которого не было раньше и который не автор изменения)
  создаётся уведомление: `«{actor} назначил вам задачу «{title}»»` + targeted-WS-событие.
* Любое изменение задачи рассылается в комнату доски по WebSocket (см. ниже).
* Нет доступа к доске задачи → `404`.
* `attachments` — вложения задачи (`photos.task_id`), новые сверху. Удаление задачи удаляет
  её вложения вместе с файлами на диске.

## Фото и вложения (загрузка + Pillow + SSE)

Фото бывает двух видов, различаются полем `task_id`:

* `task_id = nil` — вложение доски (лента под колонками);
* `task_id = N` — вложение конкретной задачи (видно в карточке и в форме задачи).

| Метод | Путь | Тело | Ответ |
|---|---|---|---|
| GET | `/api/boards/{board_id}/photos` | — | `200 [Photo]` — только вложения доски (`task_id = nil`) |
| POST | `/api/boards/{board_id}/photos` | `multipart`, поле `file` | `202 {job_id}` |
| POST | `/api/tasks/{task_id}/photos` | `multipart`, поле `file` | `202 {job_id}` |
| DELETE | `/api/photos/{photo_id}` | — | `204` |
| GET | `/api/uploads/{job_id}/events` | — | `text/event-stream` (SSE, **без токена**) |

Шаг 1 — загрузка (`POST`):

* Проверяется доступ к доске (`404`), затем `PNG`/`JPEG`, размер ≤ 5 МБ, картинка должна
  реально открываться в Pillow.
* Сохранить оригинал в `uploads/originals/<uuid>.<ext>`.
* Создать `job_id` (uuid) и запомнить в памяти: `{board_id, task_id, path, ext, user_id}`.
* Ошибки: `400` (не картинка / битый файл / больше 5 МБ), `404` (доска или задача не найдена).

Шаг 2 — прогресс по SSE (`GET /api/uploads/{job_id}/events`):

```
event: progress
data: {"percent": 20, "stage": "Открываю изображение"}

event: progress
data: {"percent": 55, "stage": "Создаю миниатюру"}

event: progress
data: {"percent": 85, "stage": "Сохраняю миниатюру"}

event: complete
data: {"photo": Photo}
```

* Генератор реально делает работу между шагами: открывает файл, строит миниатюру 400×400
  через Pillow, сохраняет её в `uploads/thumbnails/`.
* На шаге `complete` запись добавляется в БД и **рассылается в комнату доски**:
  * вложение доски — `{"type": "photo_added", "photo": Photo}`;
  * вложение задачи — `{"type": "task_updated", "task": Task}` (с обновлённым `attachments`).
* После `complete` поток закрывается сам (`EventSource` у клиента тоже закрываем).
* Неизвестный `job_id` → `404` **до** открытия потока.
* `Photo.url` = `/uploads/originals/<file>`, `Photo.thumb_url` = `/uploads/thumbnails/<file>`.
* Статика: `app.mount("/uploads", StaticFiles(directory=...))`.

Удаление вложения (`DELETE`):

* Доступ проверяется через доску; нет доступа/нет фото → `404`.
* Удаляются запись в БД и оба файла (оригинал и миниатюра).
* Вложение доски → `{"type": "photo_removed", "photo_id": N}` в комнату;
  вложение задачи → `{"type": "task_updated", "task": Task}`.

## Уведомления

| Метод | Путь | Ответ |
|---|---|---|
| GET | `/api/notifications` | `200 [Notification]` — только свои, новые сверху, максимум 50 |
| POST | `/api/notifications/read` | `204` — отметить все свои прочитанными |

## WebSocket

Адрес: `ws://127.0.0.1:8000/ws?token=<JWT>`.

* Токен невалиден → закрыть соединение с кодом `4401` **до** `accept()`.
* После подключения сервер сразу шлёт: `{"type": "hello", "user": User}`.
* На одно соединение — одна доска (комната). Поддержать несколько вкладок одного пользователя: соединения не должны перезаписывать друг друга.

Сообщения клиент → сервер:

```json
{"type": "join", "board_id": 1}
{"type": "leave"}
```

Сообщения сервер → клиент:

```json
{"type": "hello", "user": {"id": 1, "username": "vasya"}}
{"type": "joined", "board_id": 1, "viewers": ["vasya", "petya"]}
{"type": "presence", "board_id": 1, "viewers": ["vasya", "petya"]}
{"type": "task_created", "task": Task}
{"type": "task_updated", "task": Task}
{"type": "task_deleted", "task_id": 5}
{"type": "photo_added", "photo": Photo}
{"type": "photo_removed", "photo_id": 5}
{"type": "notification", "notification": Notification}
{"type": "error", "message": "текст"}
```

Правила:

* `join` на доску без доступа → ответ `{"type": "error", "message": "Доска не найдена"}`,
  в комнату не входим.
* `task_created` / `task_updated` / `task_deleted` / `photo_added` / `photo_removed` —
  всем в комнате доски.
* `notification` — только конкретному пользователю (targeted), во все его вкладки.
* `presence` — всем в комнате при входе/выходе участника; `viewers` — уникальные имена, отсортированы.

## Служебное

| Метод | Путь | Ответ |
|---|---|---|
| GET | `/api/health` | `200 {"status": "ok", "users": 3, "boards": 2}` |

## Переменные окружения (`back/.env`)

```env
SECRET_KEY=любая-длинная-строка
ACCESS_TOKEN_EXPIRE_MINUTES=720
DATABASE_PATH=liveboard.db
UPLOAD_DIR=uploads
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

`CORS_ORIGINS` — строка через запятую, разбирается в список в `config.py`.
