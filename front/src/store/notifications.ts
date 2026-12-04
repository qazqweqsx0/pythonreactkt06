// Уведомления пользователя.
// Данные приходят двумя путями: обычным GET при загрузке страницы
// и live-событиями по WebSocket (их складывает сюда useNotificationsSocket).

import { create } from 'zustand'
import type { Notification } from '../types'

interface NotificationsState {
  items: Notification[]
  setAll: (items: Notification[]) => void
  add: (notification: Notification) => void
  markAllRead: () => void
  reset: () => void
}

export const useNotificationsStore = create<NotificationsState>((set) => ({
  items: [],

  setAll: (items) => set({ items }),

  // Новое уведомление кладём в начало и убираем возможный дубль по id.
  add: (notification) =>
    set((state) => ({
      items: [notification, ...state.items.filter((item) => item.id !== notification.id)],
    })),

  markAllRead: () =>
    set((state) => ({
      items: state.items.map((item) => ({ ...item, is_read: true })),
    })),

  reset: () => set({ items: [] }),
}))

/** Сколько непрочитанных уведомлений (для счётчика в шапке). */
export function selectUnreadCount(state: NotificationsState): number {
  return state.items.filter((item) => !item.is_read).length
}
