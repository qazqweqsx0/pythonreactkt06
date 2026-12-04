// Уведомления и список пользователей.

import { api } from './client'
import type { Notification, User } from '../types'

export async function getNotifications(): Promise<Notification[]> {
  const { data } = await api.get<Notification[]>('/notifications')
  return data
}

export async function markAllNotificationsRead(): Promise<void> {
  await api.post('/notifications/read')
}

/** Все пользователи — нужны для выбора исполнителя задачи. */
export async function getUsers(): Promise<User[]> {
  const { data } = await api.get<User[]>('/users')
  return data
}
