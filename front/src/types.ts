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
  members_count: number
}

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
  assignees: User[]
  attachments: Photo[]
  created_at: string
}

export interface Photo {
  id: number
  board_id: number
  task_id: number | null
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

export interface UploadProgress {
  percent: number
  stage: string
}

export type ServerEvent =
  | { type: 'hello'; user: User }
  | { type: 'joined'; board_id: number; viewers: string[] }
  | { type: 'presence'; board_id: number; viewers: string[] }
  | { type: 'task_created'; task: Task }
  | { type: 'task_updated'; task: Task }
  | { type: 'task_deleted'; task_id: number }
  | { type: 'photo_added'; photo: Photo }
  | { type: 'photo_removed'; photo_id: number }
  | { type: 'notification'; notification: Notification }
  | { type: 'error'; message: string }
