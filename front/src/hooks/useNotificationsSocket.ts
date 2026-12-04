// Отдельное WebSocket-соединение для уведомлений.
// Сервер отправляет событие 'notification' только этому пользователю
// (targeted), поэтому в комнату входить не нужно.

import { useEffect } from 'react'
import { WS_URL } from '../api/client'
import { getNotifications } from '../api/notifications'
import { useAuthStore } from '../store/auth'
import { useNotificationsStore } from '../store/notifications'
import type { ServerEvent } from '../types'

export function useNotificationsSocket(): void {
  const setAll = useNotificationsStore((state) => state.setAll)
  const add = useNotificationsStore((state) => state.add)

  useEffect(() => {
    const token = useAuthStore.getState().token
    if (!token) {
      return
    }

    // 1. Загружаем то, что накопилось раньше.
    getNotifications()
      .then(setAll)
      .catch(() => {
        // молча игнорируем: уведомления — не критичная часть интерфейса
      })

    // 2. Подписываемся на новые.
    const socket = new WebSocket(`${WS_URL}/ws?token=${encodeURIComponent(token)}`)
    socket.onmessage = (message: MessageEvent<string>) => {
      try {
        const event = JSON.parse(message.data) as ServerEvent
        if (event.type === 'notification') {
          add(event.notification)
        }
      } catch {
        // игнорируем некорректные сообщения
      }
    }

    return () => {
      socket.onclose = null
      socket.close()
    }
  }, [setAll, add])
}
