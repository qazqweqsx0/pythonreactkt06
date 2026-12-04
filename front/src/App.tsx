// Все маршруты приложения.
//
//  /login              — вход и регистрация (без авторизации)
//  /boards             — список досок (защищён)
//  /boards/:boardId    — доска, динамический маршрут с типизированным useParams (защищён)
//  /profile            — профиль и уведомления (защищён)
//  *                   — страница 404

import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import PrivateRoute from './components/PrivateRoute'
import BoardPage from './pages/BoardPage'
import BoardsPage from './pages/BoardsPage'
import LoginPage from './pages/LoginPage'
import NotFoundPage from './pages/NotFoundPage'
import ProfilePage from './pages/ProfilePage'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      {/* Всё внутри PrivateRoute доступно только с токеном */}
      <Route element={<PrivateRoute />}>
        <Route element={<Layout />}>
          <Route path="/" element={<Navigate to="/boards" replace />} />
          <Route path="/boards" element={<BoardsPage />} />
          <Route path="/boards/:boardId" element={<BoardPage />} />
          <Route path="/profile" element={<ProfilePage />} />
        </Route>
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}
