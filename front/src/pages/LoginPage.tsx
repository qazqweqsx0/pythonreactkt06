// Страница входа и регистрации.
// Форма с клиентской валидацией: проверяем логин и пароль до запроса на сервер.

import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { login, register } from '../api/auth'
import { getErrorMessage } from '../api/client'
import { useAuthStore } from '../store/auth'
import styles from './LoginPage.module.css'

type Mode = 'login' | 'register'

interface LocationState {
  from?: string
}

interface FieldErrors {
  username?: string
  password?: string
}

export default function LoginPage() {
  const token = useAuthStore((state) => state.token)
  const signIn = useAuthStore((state) => state.login)
  const navigate = useNavigate()
  const location = useLocation()
  const redirectTo = (location.state as LocationState | null)?.from ?? '/boards'

  const [mode, setMode] = useState<Mode>('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  // Уже вошли — сразу уводим с формы входа.
  if (token) {
    return <Navigate to={redirectTo} replace />
  }

  function validate(): boolean {
    const errors: FieldErrors = {}
    const name = username.trim()

    if (name.length < 3) {
      errors.username = 'Минимум 3 символа'
    } else if (name.length > 24) {
      errors.username = 'Максимум 24 символа'
    } else if (!/^[A-Za-z0-9_.-]+$/.test(name)) {
      errors.username = 'Только латиница, цифры и символы _ . -'
    }

    if (password.length < 6) {
      errors.password = 'Минимум 6 символов'
    }

    setFieldErrors(errors)
    return Object.keys(errors).length === 0
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    setFormError(null)

    if (!validate()) {
      return
    }

    setPending(true)
    try {
      const request = mode === 'login' ? login : register
      const response = await request(username.trim(), password)
      signIn(response.access_token, response.user)
      navigate(redirectTo, { replace: true })
    } catch (error) {
      setFormError(getErrorMessage(error))
    } finally {
      setPending(false)
    }
  }

  function switchMode(next: Mode) {
    setMode(next)
    setFormError(null)
    setFieldErrors({})
  }

  return (
    <div className={styles.page}>
      <div className={styles.card}>
        <div className={styles.logo}>
          <span className={styles.logoMark}>L</span>
          <h1 className={styles.title}>LiveBoard</h1>
        </div>
        <p className={styles.subtitle}>Доски задач, которые обновляются в реальном времени</p>

        <div className={styles.tabs}>
          <button
            type="button"
            className={mode === 'login' ? styles.tabActive : styles.tab}
            onClick={() => switchMode('login')}
          >
            Вход
          </button>
          <button
            type="button"
            className={mode === 'register' ? styles.tabActive : styles.tab}
            onClick={() => switchMode('register')}
          >
            Регистрация
          </button>
        </div>

        <form className={styles.form} onSubmit={handleSubmit} noValidate>
          <label className={styles.label}>
            Имя пользователя
            <input
              className={styles.input}
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              placeholder="например, vasya"
              autoComplete="username"
            />
            {fieldErrors.username && <span className={styles.fieldError}>{fieldErrors.username}</span>}
          </label>

          <label className={styles.label}>
            Пароль
            <input
              className={styles.input}
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="минимум 6 символов"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            />
            {fieldErrors.password && <span className={styles.fieldError}>{fieldErrors.password}</span>}
          </label>

          {formError && <p className={styles.formError}>{formError}</p>}

          <button type="submit" className={styles.submit} disabled={pending}>
            {pending ? 'Подождите…' : mode === 'login' ? 'Войти' : 'Зарегистрироваться'}
          </button>
        </form>

        <p className={styles.hint}>
          После входа откройте приложение во второй вкладке (или в другом браузере) под другим
          пользователем — доска будет обновляться у всех сразу.
        </p>
      </div>
    </div>
  )
}
