// Общая «рамка» приложения: шапка с навигацией, колокольчик уведомлений и выход.
// Здесь же открывается WebSocket-соединение для уведомлений.

import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { markAllNotificationsRead } from '../api/notifications'
import { useNotificationsSocket } from '../hooks/useNotificationsSocket'
import { useAuthStore } from '../store/auth'
import { selectUnreadCount, useNotificationsStore } from '../store/notifications'
import { formatTime } from '../lib/format'
import styles from './Layout.module.css'

export default function Layout() {
  // Подписываемся на уведомления, пока пользователь авторизован.
  useNotificationsSocket()

  const user = useAuthStore((state) => state.user)
  const logout = useAuthStore((state) => state.logout)
  const notifications = useNotificationsStore((state) => state.items)
  const unread = useNotificationsStore(selectUnreadCount)
  const markAllRead = useNotificationsStore((state) => state.markAllRead)
  const resetNotifications = useNotificationsStore((state) => state.reset)
  const navigate = useNavigate()
  const [bellOpen, setBellOpen] = useState(false)

  function handleLogout() {
    logout()
    resetNotifications()
    navigate('/login', { replace: true })
  }

  async function handleMarkAllRead() {
    try {
      await markAllNotificationsRead()
    } catch {
      // даже если запрос не прошёл, локально отмечаем прочитанными
    }
    markAllRead()
  }

  const navClass = ({ isActive }: { isActive: boolean }) =>
    isActive ? `${styles.navLink} ${styles.navLinkActive}` : styles.navLink

  return (
    <div className={styles.shell}>
      <header className={styles.header}>
        <div className={styles.headerInner}>
          <NavLink to="/boards" className={styles.brand}>
            <span className={styles.brandMark}>L</span>
            LiveBoard
          </NavLink>

          <nav className={styles.nav}>
            <NavLink to="/boards" className={navClass}>
              Доски
            </NavLink>
            <NavLink to="/profile" className={navClass}>
              Профиль
            </NavLink>
          </nav>

          <div className={styles.actions}>
            <div className={styles.bellWrapper}>
              <button
                type="button"
                className={styles.bellButton}
                onClick={() => setBellOpen((open) => !open)}
                title="Уведомления"
              >
                🔔
                {unread > 0 && <span className={styles.badge}>{unread}</span>}
              </button>

              {bellOpen && (
                <div className={styles.dropdown}>
                  <div className={styles.dropdownHeader}>
                    <strong>Уведомления</strong>
                    {unread > 0 && (
                      <button type="button" className={styles.linkButton} onClick={handleMarkAllRead}>
                        прочитать все
                      </button>
                    )}
                  </div>

                  {notifications.length === 0 ? (
                    <p className={styles.empty}>Пока ничего нет</p>
                  ) : (
                    <ul className={styles.notificationList}>
                      {notifications.slice(0, 10).map((item) => (
                        <li
                          key={item.id}
                          className={item.is_read ? styles.notification : styles.notificationNew}
                        >
                          <span>{item.text}</span>
                          <span className={styles.notificationTime}>{formatTime(item.created_at)}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>

            <span className={styles.userName}>{user?.username}</span>

            <button type="button" className={styles.logoutButton} onClick={handleLogout}>
              Выйти
            </button>
          </div>
        </div>
      </header>

      <main className={styles.main}>
        <Outlet />
      </main>
    </div>
  )
}
