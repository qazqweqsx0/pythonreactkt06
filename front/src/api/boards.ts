// Запросы по доскам и их участникам.

import { api } from './client'
import type { Board, User } from '../types'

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

// --- Участники доски --------------------------------------------------------
// Доска приватна: список доступен только её участникам, а добавлять и удалять
// участников может только владелец (проверяется на сервере).

export async function getBoardMembers(boardId: number): Promise<User[]> {
  const { data } = await api.get<User[]>(`/boards/${boardId}/members`)
  return data
}

export async function addBoardMember(boardId: number, username: string): Promise<User> {
  const { data } = await api.post<User>(`/boards/${boardId}/members`, { username })
  return data
}

export async function removeBoardMember(boardId: number, userId: number): Promise<void> {
  await api.delete(`/boards/${boardId}/members/${userId}`)
}
