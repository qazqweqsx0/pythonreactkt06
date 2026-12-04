// Вложения доски: загрузка картинки в два шага и живой прогресс.
//
// Шаг 1 — POST /api/boards/{id}/photos: файл улетает на сервер,
//           процент отправки считает браузер (onUploadProgress).
// Шаг 2 — EventSource на /api/uploads/{job_id}/events: сервер присылает
//           именованные события progress, пока Pillow делает миниатюру,
//           и завершает поток событием complete с готовым фото.

import { useState } from 'react'
import type { ChangeEvent } from 'react'
import { fileUrl, getErrorMessage } from '../api/client'
import { photoProgressUrl, uploadPhoto } from '../api/photos'
import { formatTime } from '../lib/format'
import type { Photo, UploadProgress } from '../types'
import styles from './PhotoStrip.module.css'

interface PhotoStripProps {
  boardId: number
  photos: Photo[]
  /** Вызывается, когда сервер закончил обработку картинки. */
  onUploaded: (photo: Photo) => void
}

export default function PhotoStrip({ boardId, photos, onUploaded }: PhotoStripProps) {
  const [uploading, setUploading] = useState(false)
  const [uploadPercent, setUploadPercent] = useState(0)
  const [progress, setProgress] = useState<UploadProgress | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = '' // позволяет выбрать тот же файл ещё раз
    if (!file) {
      return
    }

    setError(null)
    setUploading(true)
    setUploadPercent(0)
    setProgress(null)

    try {
      const { job_id } = await uploadPhoto(boardId, file, setUploadPercent)
      const photo = await waitForProcessing(job_id, setProgress)
      onUploaded(photo)
    } catch (uploadError) {
      setError(getErrorMessage(uploadError))
    } finally {
      setUploading(false)
      setProgress(null)
      setUploadPercent(0)
    }
  }

  // Один общий прогресс на два шага: отправка файла — 0…50 %,
  // обработка на сервере — 50…100 %. Так полоска растёт монотонно.
  const percent = progress ? 50 + Math.round(progress.percent / 2) : Math.round(uploadPercent / 2)
  const stage = progress
    ? progress.stage
    : uploading
      ? 'Отправляем файл на сервер'
      : ''

  return (
    <section className={styles.strip}>
      <div className={styles.header}>
        <h3 className={styles.heading}>Вложения</h3>
        <label className={styles.uploadLabel}>
          {uploading ? 'Загрузка…' : '+ Загрузить картинку'}
          <input
            type="file"
            accept="image/png,image/jpeg"
            className={styles.fileInput}
            onChange={handleFileChange}
            disabled={uploading}
          />
        </label>
      </div>

      {uploading && (
        <div className={styles.progressBlock}>
          <div className={styles.bar}>
            <div className={styles.barFill} style={{ width: `${percent}%` }} />
          </div>
          <span className={styles.progressText}>
            {percent}% — {stage}
          </span>
        </div>
      )}

      {error && <p className={styles.error}>{error}</p>}

      {photos.length === 0 ? (
        <p className={styles.empty}>Пока нет вложений. Загрузите PNG или JPEG до 5 МБ.</p>
      ) : (
        <ul className={styles.list}>
          {photos.map((photo) => (
            <li key={photo.id} className={styles.item}>
              <a href={fileUrl(photo.url)} target="_blank" rel="noreferrer">
                <img className={styles.thumb} src={fileUrl(photo.thumb_url)} alt="Вложение доски" />
              </a>
              <span className={styles.meta}>
                {photo.uploaded_by_username} · {formatTime(photo.created_at)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/**
 * Ждёт, пока сервер обработает картинку, и возвращает готовое фото.
 * Поток закрываем сами при событии complete.
 */
function waitForProcessing(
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
