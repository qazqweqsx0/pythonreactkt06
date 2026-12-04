import type { ChangeEvent } from 'react'
import { fileUrl } from '../api/client'
import { uploadBoardPhoto } from '../api/photos'
import { useImageUpload } from '../hooks/useImageUpload'
import { formatTime } from '../lib/format'
import type { Photo } from '../types'
import styles from './PhotoStrip.module.css'

interface PhotoStripProps {
  boardId: number
  photos: Photo[]
  onUploaded: (photo: Photo) => void
}

export default function PhotoStrip({ boardId, photos, onUploaded }: PhotoStripProps) {
  const upload = useImageUpload(
    (file, onProgress) => uploadBoardPhoto(boardId, file, onProgress),
    onUploaded,
  )
  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (file) {
      upload.start(file)
    }
  }

  return (
    <section className={styles.strip}>
      <div className={styles.header}>
        <h3 className={styles.heading}>Вложения доски</h3>

        <label className={styles.uploadLabel}>
          {upload.uploading ? 'Загрузка…' : '+ Загрузить картинку'}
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
