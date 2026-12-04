import { useState } from 'react'
import type { ChangeEvent } from 'react'
import { fileUrl, getErrorMessage } from '../api/client'
import { deletePhoto, uploadTaskPhoto } from '../api/photos'
import { useImageUpload } from '../hooks/useImageUpload'
import type { Photo } from '../types'
import styles from './TaskAttachments.module.css'

interface TaskAttachmentsProps {
  taskId: number
  attachments: Photo[]
  onAdded: (photo: Photo) => void
  onRemoved: (photoId: number) => void
}

export default function TaskAttachments({
  taskId,
  attachments,
  onAdded,
  onRemoved,
}: TaskAttachmentsProps) {
  const upload = useImageUpload(
    (file, onProgress) => uploadTaskPhoto(taskId, file, onProgress),
    onAdded,
  )
  const [removeError, setRemoveError] = useState<string | null>(null)

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (file) {
      upload.start(file)
    }
  }

  async function handleRemove(photo: Photo) {
    setRemoveError(null)
    try {
      await deletePhoto(photo.id)
      onRemoved(photo.id)
    } catch (error) {
      setRemoveError(getErrorMessage(error))
    }
  }

  return (
    <div className={styles.block}>
      <div className={styles.header}>
        <span className={styles.title}>Вложения</span>
        <label className={styles.addLabel}>
          {upload.uploading ? 'Загрузка…' : 'Прикрепить картинку'}
          <input
            type="file"
            accept="image/png,image/jpeg"
            className={styles.fileInput}
            onChange={handleFileChange}
            disabled={upload.uploading}
          />
        </label>
      </div>

      {upload.uploading && (
        <div className={styles.progressBlock}>
          <div className={styles.bar}>
            <div className={styles.barFill} style={{ width: `${upload.percent}%` }} />
          </div>
          <span className={styles.progressText}>
            {upload.percent}% — {upload.stage}
          </span>
        </div>
      )}

      {upload.error && <p className={styles.error}>{upload.error}</p>}
      {removeError && <p className={styles.error}>{removeError}</p>}

      {attachments.length === 0 ? (
        <p className={styles.empty}>Пока нет вложений</p>
      ) : (
        <ul className={styles.list}>
          {attachments.map((photo) => (
            <li key={photo.id} className={styles.item}>
              <a href={fileUrl(photo.url)} target="_blank" rel="noreferrer">
                <img className={styles.thumb} src={fileUrl(photo.thumb_url)} alt="Вложение задачи" />
              </a>
              <button
                type="button"
                className={styles.remove}
                onClick={() => handleRemove(photo)}
                title="Удалить вложение"
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
