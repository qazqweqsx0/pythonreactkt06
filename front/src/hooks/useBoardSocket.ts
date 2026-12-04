// WebSocket-подключение к конкретной доске.
// Хук сам подключается, входит в «комнату» доски, отдаёт события наружу
// и сообщает статус соединения и список участников.

import { useEffect, useRef, useState } from 'react'
import { WS_URL } from '../api/client'
import { useAuthStore } from '../store/auth'
import type { ServerEvent } from '../types'

export type SocketStatus = 'connecting' | 'open' | 'closed'

export interface BoardSocket {
  status: SocketStatus
  viewers: string[]
}

/** @param boardId id доски или null, если адрес некорректный (тогда не подключаемся) */
export function useBoardSocket(
  boardId: number | null,
  onEvent: (event: ServerEvent) => void,
): BoardSocket {
  const [status, setStatus] = useState<SocketStatus>('connecting')
  const [viewers, setViewers] = useState<string[]>([])

  // Колбэк храним в ref: пересоздавать соединение из-за него не нужно.
  const handlerRef = useRef(onEvent)
  useEffect(() => {
    handlerRef.current = onEvent
  })

  useEffect(() => {
    const token = useAuthStore.getState().token
    if (!token || boardId === null) {
      return
    }

    setStatus('connecting')
    const socket = new WebSocket(`${WS_URL}/ws?token=${encodeURIComponent(token)}`)

    socket.onopen = () => {
      setStatus('open')
      // Входим в комнату доски: дальше сервер шлёт события только её участникам.
      socket.send(JSON.stringify({ type: 'join', board_id: boardId }))
    }

    socket.onmessage = (message: MessageEvent<string>) => {
      let event: ServerEvent
      try {
        event = JSON.parse(message.data) as ServerEvent
      } catch {
        return // битое сообщение не должно ронять интерфейс
      }

      if (event.type === 'joined' || event.type === 'presence') {
        setViewers(event.viewers)
      }
      handlerRef.current(event)
    }

    socket.onerror = () => setStatus('closed')
    socket.onclose = () => setStatus('closed')

    return () => {
      socket.onclose = null // чтобы «закрытие при размонтировании» не считалось ошибкой
      socket.close()
    }
  }, [boardId])

  return { status, viewers }
}
