import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { markAllNotificationsRead } from '../api/notifications'
import { useNotificationsSocket } from '../hooks/useNotificationsSocket'
import { useAuthStore } from '../store/auth'
import { selectUnreadCount, useNotificationsStore } from '../store/notifications'
import { useThemeStore } from '../store/theme'
import { formatTime } from '../lib/format'
import styles from './Layout.module.css'

export default function Layout() {
  useNotificationsSocket()

  const user = useAuthStore((state) => state.user)
  const logout = useAuthStore((state) => state.logout)
  const notifications = useNotificationsStore((state) => state.items)
  const unread = useNotificationsStore(selectUnreadCount)
  const markAllRead = useNotificationsStore((state) => state.markAllRead)
  const resetNotifications = useNotificationsStore((state) => state.reset)
  const theme = useThemeStore((state) => state.theme)
  const toggleTheme = useThemeStore((state) => state.toggle)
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
            <button
              type="button"
              className={styles.themeButton}
              onClick={toggleTheme}
              title={theme === 'dark' ? 'Светлая тема' : 'Тёмная тема'}
            >
              {theme === 'dark' ? (
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M19 5l-1.5 1.5M6.5 17.5L5 19" />
                </svg>
              ) : (
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="M21 12.8A8.5 8.5 0 1 1 11.2 3a6.5 6.5 0 0 0 9.8 9.8Z" />
                </svg>
              )}
            </button>

            <div className={styles.bellWrapper}>
              <button
                type="button"
                className={styles.bellButton}
                onClick={() => setBellOpen((open) => !open)}
                title="Уведомления"
              >
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="M18 8a6 6 0 1 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
                  <path d="M10.5 21a2 2 0 0 0 3 0" />
                </svg>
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
