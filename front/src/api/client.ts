// Единственный axios-клиент приложения: базовый адрес, токен, обработка 401.

import axios from 'axios'
import { useAuthStore } from '../store/auth'

/** Адрес бэкенда (берётся из front/.env, иначе значение по умолчанию). */
const rawApiUrl = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'
export const API_URL = rawApiUrl.replace(/\/+$/, '')

/** Тот же адрес, но для WebSocket (http -> ws, https -> wss). */
export const WS_URL = API_URL.replace(/^http/, 'ws')

export const api = axios.create({ baseURL: `${API_URL}/api` })

// Request-interceptor: перед каждым запросом подставляем JWT из zustand-хранилища.
api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Response-interceptor: если токен просрочен или неверен, разлогиниваем.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      useAuthStore.getState().logout()
    }
    return Promise.reject(error)
  },
)

/** Человекочитаемый текст ошибки из ответа FastAPI. */
export function getErrorMessage(error: unknown): string {
  if (!axios.isAxiosError(error)) {
    return 'Неизвестная ошибка'
  }
  if (!error.response) {
    return 'Сервер недоступен. Проверьте, что backend запущен.'
  }

  const detail = (error.response.data as { detail?: unknown } | undefined)?.detail

  // Обычная ошибка: {"detail": "текст"}
  if (typeof detail === 'string') {
    return detail
  }
  // Ошибка валидации FastAPI: {"detail": [{"msg": "...", ...}]}
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string }
    if (first?.msg) {
      return first.msg
    }
  }
  return `Ошибка ${error.response.status}`
}

/** Превращает относительный путь файла с бэкенда в полный URL. */
export function fileUrl(path: string): string {
  return `${API_URL}${path}`
}
