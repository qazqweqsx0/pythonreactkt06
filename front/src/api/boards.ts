// Запросы по доскам.

import { api } from './client'
import type { Board } from '../types'

export async function getBoards(): Promise<Board[]> {
  const { data } = await api.get<Board[]>('/boards')
  return data
}

export async function getBoard(boardId: number): Promise<Board> {
  const { data } = await api.get<Board>(`/boards/${boardId}`)
  return data
}

export async function createBoard(title: string): Promise<Board> {
  const { data } = await api.post<Board>('/boards', { title })
  return data
}

export async function deleteBoard(boardId: number): Promise<void> {
  await api.delete(`/boards/${boardId}`)
}
