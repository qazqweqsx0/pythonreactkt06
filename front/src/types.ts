// Все типы данных приложения в одном месте.
// Они повторяют Pydantic-схемы бэкенда (см. API.md) — если меняется backend,
// меняем и эти интерфейсы.

export interface User {
  id: number
  username: string
}

export interface Board {
  id: number
  title: string
  owner_id: number
  owner_username: string
  created_at: string
  task_count: number
  /** Владелец + участники. */
  members_count: number
}

/** Три фиксированные колонки доски. */
export type TaskStatus = 'todo' | 'doing' | 'done'

export const TASK_STATUSES: TaskStatus[] = ['todo', 'doing', 'done']

export const STATUS_TITLES: Record<TaskStatus, string> = {
  todo: 'Надо сделать',
  doing: 'В работе',
  done: 'Готово',
}

export interface Task {
  id: number
  board_id: number
  title: string
  description: string
  status: TaskStatus
  position: number
  /** Исполнителей может быть несколько (или ни одного). */
  assignees: User[]
  created_at: string
}

export interface Photo {
  id: number
  board_id: number
  url: string
  thumb_url: string
  uploaded_by: number
  uploaded_by_username: string
  created_at: string
}

export interface Notification {
  id: number
  text: string
  is_read: boolean
  created_at: string
}

/** Кадр SSE-прогресса обработки картинки. */
export interface UploadProgress {
  percent: number
  stage: string
}

// ---------------------------------------------------------------------------
// Сообщения WebSocket-соединения (сервер -> клиент), см. раздел «WebSocket».
// Дискриминированный union: TypeScript сам подскажет допустимые поля.
// ---------------------------------------------------------------------------

export type ServerEvent =
  | { type: 'hello'; user: User }
  | { type: 'joined'; board_id: number; viewers: string[] }
  | { type: 'presence'; board_id: number; viewers: string[] }
  | { type: 'task_created'; task: Task }
  | { type: 'task_updated'; task: Task }
  | { type: 'task_deleted'; task_id: number }
  | { type: 'photo_added'; photo: Photo }
  | { type: 'notification'; notification: Notification }
  | { type: 'error'; message: string }
