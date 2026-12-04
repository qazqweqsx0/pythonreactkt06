import { api, API_URL } from './client'
import type { Photo, UploadProgress } from '../types'

export async function getPhotos(boardId: number): Promise<Photo[]> {
  const { data } = await api.get<Photo[]>(`/boards/${boardId}/photos`)
  return data
}

export async function uploadBoardPhoto(
  boardId: number,
  file: File,
  onProgress: (percent: number) => void,
): Promise<{ job_id: string }> {
  return upload(`/boards/${boardId}/photos`, file, onProgress)
}

export async function uploadTaskPhoto(
  taskId: number,
  file: File,
  onProgress: (percent: number) => void,
): Promise<{ job_id: string }> {
  return upload(`/tasks/${taskId}/photos`, file, onProgress)
}

export async function deletePhoto(photoId: number): Promise<void> {
  await api.delete(`/photos/${photoId}`)
}

async function upload(
  url: string,
  file: File,
  onProgress: (percent: number) => void,
): Promise<{ job_id: string }> {
  const form = new FormData()
  form.append('file', file)

  const { data } = await api.post<{ job_id: string }>(url, form, {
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

export function waitForPhotoProcessing(
  jobId: string,
  onProgress: (progress: UploadProgress) => void,
): Promise<Photo> {
  return new Promise((resolve, reject) => {
    const source = new EventSource(photoProgressUrl(jobId))

    source.addEventListener('progress', (event) => {
      onProgress(JSON.parse((event as MessageEvent<string>).data) as UploadProgress)
    })

    source.addEventListener('complete', (event) => {
      const data = JSON.parse((event as MessageEvent<string>).data) as { photo: Photo }
      source.close()
      resolve(data.photo)
    })

    source.onerror = () => {
      source.close()
      reject(new Error('Соединение с сервером прервано во время обработки картинки'))
    }
  })
}
