import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5180,
    proxy: {
      // боевой API — 8765; в e2e (tests/e2e) прокси уходит на мок
      '/api': process.env.E2E_API_PORT
        ? `http://127.0.0.1:${process.env.E2E_API_PORT}`
        : 'http://127.0.0.1:8765',
    },
  },
})
