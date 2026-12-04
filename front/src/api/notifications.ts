// Уведомления пользователя.

import { api } from './client'
import type { Notification } from '../types'

export async function getNotifications(): Promise<Notification[]> {
  const { data } = await api.get<Notification[]>('/notifications')
  return data
}

export async function markAllNotificationsRead(): Promise<void> {
  await api.post('/notifications/read')
}
