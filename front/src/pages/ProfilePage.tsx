// Профиль: данные аккаунта, список своих досок и уведомления.
// Два независимых запроса — у каждого своё состояние loading / error / data.

import { useState } from 'react'
import { Link } from 'react-router-dom'
import { getMe } from '../api/auth'
import { getBoards } from '../api/boards'
import { getErrorMessage } from '../api/client'
import { markAllNotificationsRead } from '../api/notifications'
import { ErrorBox, Loader } from '../components/Status'
import { useRequest } from '../hooks/useRequest'
import { formatDateTime } from '../lib/format'
import { useAuthStore } from '../store/auth'
import { selectUnreadCount, useNotificationsStore } from '../store/notifications'
import styles from './ProfilePage.module.css'

export default function ProfilePage() {
  const profile = useRequest(getMe, [])
  const boards = useRequest(getBoards, [])

  const storeUser = useAuthStore((state) => state.user)
  const notifications = useNotificationsStore((state) => state.items)
  const unread = useNotificationsStore(selectUnreadCount)
  const markAllRead = useNotificationsStore((state) => state.markAllRead)

  const [markError, setMarkError] = useState<string | null>(null)

  // Пока /auth/me не ответил, показываем данные из хранилища.
  const username = profile.state.status === 'success' ? profile.state.data.username : storeUser?.username
  const userId = profile.state.status === 'success' ? profile.state.data.id : storeUser?.id

  const myBoards =
    boards.state.status === 'success'
      ? boards.state.data.filter((board) => board.owner_id === userId)
      : []

  async function handleMarkAllRead() {
    setMarkError(null)
    try {
      await markAllNotificationsRead()
      markAllRead()
    } catch (error) {
      setMarkError(getErrorMessage(error))
    }
  }

  return (
    <div className={styles.page}>
      <section className={styles.card}>
        <h1 className={styles.title}>Аккаунт</h1>

        {profile.state.status === 'loading' && <Loader text="Загружаем профиль…" />}
        {profile.state.status === 'error' && (
          <ErrorBox message={profile.state.error} onRetry={profile.reload} />
        )}
        {profile.state.status === 'success' && (
          <dl className={styles.facts}>
            <div className={styles.fact}>
              <dt>Имя пользователя</dt>
              <dd>{username}</dd>
            </div>
            <div className={styles.fact}>
              <dt>ID</dt>
              <dd>#{userId}</dd>
            </div>
            <div className={styles.fact}>
              <dt>Мои доски</dt>
              <dd>{myBoards.length}</dd>
            </div>
          </dl>
        )}
      </section>

      <section className={styles.card}>
        <div className={styles.cardHeader}>
          <h2 className={styles.subtitle}>Мои доски</h2>
          <Link to="/boards" className={styles.link}>
            все доски
          </Link>
        </div>

        {boards.state.status === 'loading' && <Loader text="Загружаем доски…" />}
        {boards.state.status === 'error' && (
          <ErrorBox message={boards.state.error} onRetry={boards.reload} />
        )}
        {boards.state.status === 'success' &&
          (myBoards.length === 0 ? (
            <p className={styles.empty}>Вы пока не создали ни одной доски.</p>
          ) : (
            <ul className={styles.boardList}>
              {myBoards.map((board) => (
                <li key={board.id} className={styles.boardItem}>
                  <Link to={`/boards/${board.id}`}>{board.title}</Link>
                  <span className={styles.boardMeta}>
                    {board.task_count} задач · {formatDateTime(board.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          ))}
      </section>

      <section className={styles.card}>
        <div className={styles.cardHeader}>
          <h2 className={styles.subtitle}>Уведомления</h2>
          <button
            type="button"
            className={styles.smallButton}
            onClick={handleMarkAllRead}
            disabled={unread === 0}
          >
            {unread > 0 ? `прочитать все (${unread})` : 'всё прочитано'}
          </button>
        </div>

        {markError && <p className={styles.error}>{markError}</p>}

        {notifications.length === 0 ? (
          <p className={styles.empty}>
            Пока нет уведомлений. Они появятся, когда вам назначат задачу.
          </p>
        ) : (
          <ul className={styles.notificationList}>
            {notifications.map((item) => (
              <li
                key={item.id}
                className={item.is_read ? styles.notification : styles.notificationNew}
              >
                <span>{item.text}</span>
                <span className={styles.notificationTime}>{formatDateTime(item.created_at)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
