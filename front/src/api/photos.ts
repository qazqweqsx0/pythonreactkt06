import { api, API_URL } from './client'
import type { Photo } from '../types'

export async function getPhotos(boardId: number): Promise<Photo[]> {
  const { data } = await api.get<Photo[]>(`/boards/${boardId}/photos`)
  return data
}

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

export function photoProgressUrl(jobId: string): string {
  return `${API_URL}/api/uploads/${jobId}/events`
}
