import { useState } from 'react'
import { getErrorMessage } from '../api/client'
import { waitForPhotoProcessing } from '../api/photos'
import type { Photo } from '../types'

type StartUpload = (file: File, onProgress: (percent: number) => void) => Promise<{ job_id: string }>

export interface ImageUpload {
  uploading: boolean
  percent: number
  stage: string
  error: string | null
  start: (file: File) => Promise<void>
}

export function useImageUpload(
  sendFile: StartUpload,
  onDone: (photo: Photo) => void,
): ImageUpload {
  const [uploading, setUploading] = useState(false)
  const [percent, setPercent] = useState(0)
  const [stage, setStage] = useState('')
  const [error, setError] = useState<string | null>(null)

  async function start(file: File) {
    setError(null)
    setUploading(true)
    setPercent(0)
    setStage('Отправляем файл на сервер')

    try {
      const { job_id } = await sendFile(file, (value) => setPercent(Math.round(value / 2)))
      const photo = await waitForPhotoProcessing(job_id, (progress) => {
        setStage(progress.stage)
        setPercent(50 + Math.round(progress.percent / 2))
      })
      onDone(photo)
    } catch (uploadError) {
      setError(getErrorMessage(uploadError))
    } finally {
      setUploading(false)
      setPercent(0)
      setStage('')
    }
  }

  return { uploading, percent, stage, error, start }
}
