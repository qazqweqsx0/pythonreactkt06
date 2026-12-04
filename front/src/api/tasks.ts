// Запросы по задачам доски.

import { api } from './client'
import type { Task, TaskStatus } from '../types'

export interface TaskInput {
  title: string
  description?: string
  status?: TaskStatus
  /** id участников доски, которых сразу назначаем исполнителями. */
  assignee_ids?: number[]
}

/** Поля, которые можно изменить через PATCH. */
export interface TaskPatch {
  title?: string
  description?: string
  status?: TaskStatus
  position?: number
  /** [] — снять всех исполнителей, поле не передаём — не менять. */
  assignee_ids?: number[]
}

export async function getTasks(boardId: number): Promise<Task[]> {
  const { data } = await api.get<Task[]>(`/boards/${boardId}/tasks`)
  return data
}

export async function createTask(boardId: number, input: TaskInput): Promise<Task> {
  const { data } = await api.post<Task>(`/boards/${boardId}/tasks`, input)
  return data
}

export async function updateTask(taskId: number, patch: TaskPatch): Promise<Task> {
  const { data } = await api.patch<Task>(`/tasks/${taskId}`, patch)
  return data
}

export async function deleteTask(taskId: number): Promise<void> {
  await api.delete(`/tasks/${taskId}`)
}
