// Загрузка фотографий: обычный POST + SSE-прогресс обработки на сервере.

import { api, API_URL } from './client'
import type { Photo } from '../types'

export async function getPhotos(boardId: number): Promise<Photo[]> {
  const { data } = await api.get<Photo[]>(`/boards/${boardId}/photos`)
  return data
}

/**
 * Отправляет файл на сервер и возвращает id задачи (job_id).
 * @param onProgress процент отправки файла (0..100), считает браузер.
 */
export async function uploadPhoto(
  boardId: number,
  file: File,
  onProgress: (percent: number) => void,
): Promise<{ job_id: string }> {
  const form = new FormData()
  form.append('file', file)

  const { data } = await api.post<{ job_id: string }>(`/boards/${boardId}/photos`, form, {
    onUploadProgress: (event) => {
      if (event.total) {
        onProgress(Math.round((event.loaded / event.total) * 100))
      }
    },
  })
  return data
}

/**
 * Адрес SSE-потока с прогрессом обработки картинки.
 * EventSource не умеет отправлять заголовки, поэтому этот эндпоинт публичный.
 */
export function photoProgressUrl(jobId: string): string {
  return `${API_URL}/api/uploads/${jobId}/events`
}
