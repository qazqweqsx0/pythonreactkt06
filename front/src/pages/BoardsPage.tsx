// Список досок: загрузка через useRequest и создание новой доски.

import { useState } from 'react'
import { Link } from 'react-router-dom'
import { createBoard, deleteBoard, getBoards } from '../api/boards'
import { getErrorMessage } from '../api/client'
import { ErrorBox, Loader } from '../components/Status'
import { useRequest } from '../hooks/useRequest'
import { formatDateTime } from '../lib/format'
import { useAuthStore } from '../store/auth'
import type { Board } from '../types'
import styles from './BoardsPage.module.css'

export default function BoardsPage() {
  const { state, reload } = useRequest(getBoards, [])
  const user = useAuthStore((store) => store.user)

  const [title, setTitle] = useState('')
  const [pending, setPending] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  async function handleCreate(event: React.FormEvent) {
    event.preventDefault()

    if (title.trim().length === 0) {
      setActionError('Введите название доски')
      return
    }

    setPending(true)
    setActionError(null)
    try {
      await createBoard(title.trim())
      setTitle('')
      reload()
    } catch (error) {
      setActionError(getErrorMessage(error))
    } finally {
      setPending(false)
    }
  }

  async function handleDelete(board: Board) {
    const confirmed = window.confirm(
      `Удалить доску «${board.title}» вместе со всеми задачами и вложениями?`,
    )
    if (!confirmed) {
      return
    }

    setActionError(null)
    try {
      await deleteBoard(board.id)
      reload()
    } catch (error) {
      setActionError(getErrorMessage(error))
    }
  }

  return (
    <div>
      <div className={styles.header}>
        <div>
          <h1 className={styles.title}>Доски</h1>
          <p className={styles.subtitle}>
            Привет, {user?.username}! Создайте доску и откройте её в двух вкладках — изменения будут
            видны сразу в обеих.
          </p>
        </div>

        <form className={styles.createForm} onSubmit={handleCreate}>
          <input
            className={styles.input}
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Название новой доски"
            maxLength={80}
          />
          <button className={styles.createButton} type="submit" disabled={pending}>
            {pending ? 'Создаём…' : 'Создать'}
          </button>
        </form>
      </div>

      {actionError && <p className={styles.actionError}>{actionError}</p>}

      {state.status === 'loading' && <Loader text="Загружаем доски…" />}

      {state.status === 'error' && <ErrorBox message={state.error} onRetry={reload} />}

      {state.status === 'success' &&
        (state.data.length === 0 ? (
          <p className={styles.empty}>Досок пока нет — создайте первую.</p>
        ) : (
          <div className={styles.grid}>
            {state.data.map((board) => (
              <article className={styles.card} key={board.id}>
                <Link to={`/boards/${board.id}`} className={styles.cardLink}>
                  <h3 className={styles.cardTitle}>{board.title}</h3>
                  <p className={styles.cardMeta}>
                    {board.task_count} задач · участников: {board.members_count}
                  </p>
                  <p className={styles.cardOwner}>
                    владелец: {board.owner_username} · {formatDateTime(board.created_at)}
                  </p>
                </Link>

                {board.owner_id === user?.id && (
                  <button
                    type="button"
                    className={styles.deleteButton}
                    onClick={() => handleDelete(board)}
                  >
                    Удалить
                  </button>
                )}
              </article>
            ))}
          </div>
        ))}
    </div>
  )
}
