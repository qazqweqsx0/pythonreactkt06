import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Минимальная конфигурация: только React-плагин и порт dev-сервера.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173 },
})
