import { useEffect, useRef, useState } from 'react'
import { WS_URL } from '../api/client'
import { useAuthStore } from '../store/auth'
import type { ServerEvent } from '../types'

export type SocketStatus = 'connecting' | 'open' | 'closed'

export interface BoardSocket {
  status: SocketStatus
  viewers: string[]
}

export function useBoardSocket(
  boardId: number | null,
  onEvent: (event: ServerEvent) => void,
): BoardSocket {
  const [status, setStatus] = useState<SocketStatus>('connecting')
  const [viewers, setViewers] = useState<string[]>([])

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
      socket.send(JSON.stringify({ type: 'join', board_id: boardId }))
    }

    socket.onmessage = (message: MessageEvent<string>) => {
      let event: ServerEvent
      try {
        event = JSON.parse(message.data) as ServerEvent
      } catch {
        return
      }

      if (event.type === 'joined' || event.type === 'presence') {
        setViewers(event.viewers)
      }
      handlerRef.current(event)
    }

    socket.onerror = () => setStatus('closed')
    socket.onclose = () => setStatus('closed')

    return () => {
      socket.onclose = null
      socket.close()
    }
  }, [boardId])

  return { status, viewers }
}
