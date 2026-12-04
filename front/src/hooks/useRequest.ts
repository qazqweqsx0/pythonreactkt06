// Универсальный хук для запросов к API.
// Реализует паттерн loading / error / data в виде дискриминированного union:
// пока грузим — status 'loading', при ошибке — 'error', после успеха — 'success'.

import { useCallback, useEffect, useState } from 'react'
import { getErrorMessage } from '../api/client'

export type RequestState<T> =
  | { status: 'loading'; data: null; error: null }
  | { status: 'error'; data: null; error: string }
  | { status: 'success'; data: T; error: null }

export interface UseRequestResult<T> {
  state: RequestState<T>
  reload: () => void
}

/**
 * @param fetcher функция запроса (например, () => getBoards())
 * @param deps зависимости: при их изменении запрос выполняется заново
 */
export function useRequest<T>(fetcher: () => Promise<T>, deps: unknown[]): UseRequestResult<T> {
  const [state, setState] = useState<RequestState<T>>({ status: 'loading', data: null, error: null })
  const [reloadCount, setReloadCount] = useState(0)

  const reload = useCallback(() => setReloadCount((count) => count + 1), [])

  useEffect(() => {
    let cancelled = false
    setState({ status: 'loading', data: null, error: null })

    fetcher()
      .then((data) => {
        if (!cancelled) {
          setState({ status: 'success', data, error: null })
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setState({ status: 'error', data: null, error: getErrorMessage(error) })
        }
      })

    return () => {
      cancelled = true
    }
    // fetcher намеренно не в зависимостях: важны только deps и повторная загрузка
  }, [...deps, reloadCount])

  return { state, reload }
}
