// Авторизация: токен, текущий пользователь и действия входа/выхода.
// zustand + persist: токен переживает перезагрузку страницы,
// поэтому PrivateRoute проверяется и при прямом переходе по адресу.

import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { User } from '../types'

interface AuthState {
  token: string | null
  user: User | null
  login: (token: string, user: User) => void
  setUser: (user: User) => void
  logout: () => void
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      user: null,
      login: (token, user) => set({ token, user }),
      setUser: (user) => set({ user }),
      logout: () => set({ token: null, user: null }),
    }),
    { name: 'liveboard-auth' }, // ключ в localStorage
  ),
)
