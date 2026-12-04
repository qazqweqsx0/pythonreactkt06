# LiveBoard — доски задач в реальном времени

Финальный проект: **FastAPI + WebSocket + SSE + React 19 + TypeScript**.

Пользователь регистрируется, создаёт доски и задачи, перетаскивает карточки между колонками.
Всё, что делает один участник, **сразу видно всем остальным** в открытых вкладках — без
перезагрузки страницы и без поллинга.

| Вход | Список досок |
| --- | --- |
| ![Вход](docs/screenshots/login.png) | ![Доски](docs/screenshots/boards.png) |

| Доска (live-обновления) | Персональное уведомление о назначении |
| --- | --- |
| ![Доска](docs/screenshots/board.png) | ![Уведомление](docs/screenshots/notifications.png) |

---

## Что умеет

- **Регистрация и вход по JWT** — пароль хранится как PBKDF2-хеш, токен живёт в `localStorage`,
  axios сам подставляет `Authorization: Bearer`, а при `401` разлогинивает.
- **Доски и задачи** — три колонки («Надо сделать», «В работе», «Готово»), создание,
  редактирование, удаление, назначение исполнителя.
- **WebSocket** — комнаты по доске: создание/изменение/удаление задачи и появление фото
  приходят всем, кто открыл эту доску. Показывается список тех, кто сейчас смотрит доску.
- **Персональные уведомления** (targeted) — если вас назначили исполнителем, событие
  приходит только вам (во все ваши вкладки), плюс сохраняется в базе и видно в колокольчике.
- **Загрузка картинок** — `UploadFile` + Pillow: сервер сохраняет оригинал, делает миниатюру
  400×400, а прогресс обработки отдаёт по **SSE** (события `progress` → `complete`).
- **Пять маршрутов** React Router, включая динамический `/boards/:boardId`, страницу 404 и
  профиль со статистикой ([скриншот](docs/screenshots/profile.png)).
- **Паттерн loading / error / data** — дискриминированный union в `useRequest` и в `BoardPage`.

## Стек

| Часть | Технологии |
| --- | --- |
| back | FastAPI, Uvicorn, sqlite3 (stdlib), PyJWT, Pillow, sse-starlette, pydantic-settings |
| front | React 19, TypeScript, Vite, react-router-dom 7, axios, zustand, CSS Modules |

## Запуск

Нужны Python 3.11+ и Node.js 20+.

### 1. Бэкенд

```bash
cd back
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn main:app --reload --port 8000
```

Проверка: <http://127.0.0.1:8000/api/health> должен вернуть `{"status": "ok", ...}`.
Документация API: <http://127.0.0.1:8000/docs>.

### 2. Фронтенд (второй терминал)

```bash
cd front
npm install
npm run dev
```

Откройте <http://127.0.0.1:5173>, нажмите «Регистрация» и создайте пользователя.

> Адрес бэкенда фронтенд берёт из `front/.env` (`VITE_API_URL`). Файл уже есть в проекте.

### Сборка фронтенда

```bash
cd front && npm run build   # проверка типов + сборка в dist/
```

### Автопроверка бэкенда (пригодится на защите)

```bash
cd back && .venv/bin/python smoke_test.py
```

Скрипт сам поднимает сервер, прогоняет 58 проверок (авторизация, права, WS-рассылка,
адресные уведомления, SSE-прогресс, Pillow-миниатюры, коды ошибок) и гасит сервер.
Ожидаемый финал: `ИТОГ: все проверки пройдены`.

## Как проверить real-time (сценарий для защиты, 3–5 минут)

1. Откройте приложение в **двух вкладках** и войдите под двумя разными пользователями
   (`vasya` и `petya`).
2. Создайте доску под `vasya` и откройте её в обеих вкладках.
3. `vasya` создаёт задачу → у `petya` она появляется сразу, без обновления страницы.
   В шапке доски видно «👀 vasya, petya» — список тех, кто смотрит доску.
4. `vasya` перетаскивает карточку в другую колонку → у `petya` карточка переезжает.
5. `vasya` назначает `petya` исполнителем → у `petya` появляется счётчик на колокольчике
   и уведомление (у `vasya` его нет — событие адресное).
6. `petya` загружает картинку → виден прогресс отправки и прогресс обработки по SSE,
   после чего фото появляется у обоих.
7. Откройте `/profile` без токена (выйдите и введите адрес) → перебросит на `/login`.

## Структура

```
LiveBoard/
├── API.md                     # контракт API: эндпоинты, поля, WS-протокол, SSE
├── back/
│   ├── main.py                # создание app, CORS из .env, статика /uploads
│   ├── config.py              # настройки из .env (pydantic-settings)
│   ├── database.py            # sqlite3: схема и короткие запросы
│   ├── security.py            # PBKDF2-хеши паролей и JWT
│   ├── models/schemas.py      # Pydantic-схемы запросов и ответов
│   ├── routers/               # auth, boards, tasks, photos, notifications, users, ws
│   ├── realtime/manager.py    # ConnectionManager: комнаты досок и адресные сообщения
│   └── uploads/               # originals/ и thumbnails/ (создаются при старте)
└── front/
    ├── src/api/               # axios-клиент и запросы по разделам
    ├── src/store/             # zustand: авторизация и уведомления
    ├── src/hooks/             # useRequest, useBoardSocket, useNotificationsSocket
    ├── src/components/        # Layout, PrivateRoute, TaskCard, TaskModal, PhotoStrip, Status
    ├── src/pages/             # Login, Boards, Board, Profile, NotFound
    └── src/types.ts           # все интерфейсы данных и сообщений WebSocket
```

## Как это устроено

### WebSocket (раздел 5 курса)

- Подключение: `ws://127.0.0.1:8000/ws?token=<JWT>`; токен проверяется **до** `accept()`.
- Клиент отправляет `{"type": "join", "board_id": 1}` и попадает в «комнату» доски.
- Сервер (`realtime/manager.py`) хранит **список** соединений, поэтому две вкладки одного
  пользователя работают независимо. Рассылка идёт по `board_id`, адресная — по `user_id`.
- События: `task_created`, `task_updated`, `task_deleted`, `photo_added`, `presence`,
  `notification`.

### SSE (раздел 4 курса)

- `POST /api/boards/{id}/photos` сохраняет оригинал и возвращает `job_id`.
- `GET /api/uploads/{job_id}/events` — это асинхронный **генератор**: он отдаёт
  `progress` 20 → 55 → 85 %, реально делая работу между шагами (Pillow), и завершает поток
  событием `complete` с данными фото.
- Фронтенд читает поток через `EventSource` и закрывает его сам после `complete`.

### Авторизация

- `security.py`: PBKDF2-HMAC-SHA256 + соль, `hmac.compare_digest`; JWT (HS256) с `exp`.
- `get_current_user` — FastAPI-зависимость, читает `Authorization: Bearer`.
- На фронтенде токен лежит в zustand-хранилище с `persist`, поэтому защищённый маршрут
  проверяется и при прямом переходе по адресу, а не только при клике в меню.

## Соответствие критериям

### Итоговый проект по дисциплине «Разработка на языке Python для React» (40 баллов)

| Критерий | Где смотреть |
| --- | --- |
| 1. Структура backend, CORS через `.env` (10) | `back/main.py`, `config.py`, `models/`, `routers/`, `back/.env` |
| 2. Real-time технология (10) | `realtime/manager.py` + `routers/ws.py` (WS, ConnectionManager); `routers/photos.py` (SSE-генератор) |
| 3. Frontend: ≥3 экрана (10) | `pages/`: Login, Boards, Board, Profile (+ NotFound) |
| 4. Live-обновления без перезагрузки (6) | `hooks/useBoardSocket.ts`, сценарий в двух вкладках |
| 5. Защита (4) | этот README + демонстрация ниже |
| Дополнительно: Pillow + UploadFile | `routers/photos.py`, `components/PhotoStrip.tsx` |
| Дополнительно: targeted-уведомления (тема 5.3) | `tasks.py` (`send_to_user`) + `store/notifications.ts` |

### Финальный проект по дисциплине «Разработка веб-приложений (React)» (50 баллов)

| Критерий | Где смотреть |
| --- | --- |
| Структура, запуск без ошибок, минимум `any` (7) | `tsconfig.json` (`strict`), `src/types.ts` |
| ≥4 маршрута, динамический `:boardId`, 404 (10) | `src/App.tsx`, `pages/BoardPage.tsx` (`useParams`) |
| Типизированный axios + loading/error/data (10) | `src/api/client.ts`, `hooks/useRequest.ts` |
| Zustand-хранилище (7) | `store/auth.ts`, `store/notifications.ts` |
| Авторизация: форма, JWT, interceptors, PrivateRoute, выход (9) | `pages/LoginPage.tsx`, `api/client.ts`, `components/PrivateRoute.tsx`, `Layout.tsx` |
| Единая стилизация — CSS Modules (4) | `*.module.css` рядом с каждым компонентом |
| Качество типизации (3) | интерфейсы для всех данных, props и WS-событий |

## Осознанные упрощения учебного проекта

- База — **sqlite3 из стандартной библиотеки**, без ORM: проще показать, что происходит.
- Незавершённые загрузки (`jobs`) хранятся **в памяти процесса**: перезапуск сервера их
  очищает. Для продакшена это была бы очередь (Celery/RQ/Redis).
- WebSocket не переподключается автоматически: при обрыве в шапке доски пишется
  «нет связи — обновите страницу». Автоматический реконнект — следующее улучшение.
- Доски видят все авторизованные пользователи, удалять может только владелец.
  Полноценные «участники доски с ролями» в объём задания не входили.
- `.env` с dev-секретом лежит в репозитории намеренно, чтобы проект запускался сразу
  после клонирования.
