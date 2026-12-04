// Защищённый маршрут: без токена отправляем на страницу входа.
// Проверяется при любом заходе по адресу (в том числе прямом), а не только
// через скрытие ссылок в меню.

import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuthStore } from '../store/auth'

export default function PrivateRoute() {
  const token = useAuthStore((state) => state.token)
  const location = useLocation()

  if (!token) {
    // state.from — чтобы после входа вернуть пользователя на исходный адрес
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }

  return <Outlet />
}
