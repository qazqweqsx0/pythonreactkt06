import axios from 'axios'
import { useAuthStore } from '../store/auth'

const rawApiUrl = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'
export const API_URL = rawApiUrl.replace(/\/+$/, '')

export const WS_URL = API_URL.replace(/^http/, 'ws')

export const api = axios.create({ baseURL: `${API_URL}/api` })

api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      useAuthStore.getState().logout()
    }
    return Promise.reject(error)
  },
)

export function getErrorMessage(error: unknown): string {
  if (!axios.isAxiosError(error)) {
    return 'Неизвестная ошибка'
  }
  if (!error.response) {
    return 'Сервер недоступен. Проверьте, что backend запущен.'
  }

  const detail = (error.response.data as { detail?: unknown } | undefined)?.detail

  if (typeof detail === 'string') {
    return detail
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string }
    if (first?.msg) {
      return first.msg
    }
  }
  return `Ошибка ${error.response.status}`
}

export function fileUrl(path: string): string {
  return `${API_URL}${path}`
}
