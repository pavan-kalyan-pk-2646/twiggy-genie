/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const api = loadEnv(mode, process.cwd(), 'VITE_').VITE_DEV_API ?? 'http://127.0.0.1:8000' // not localhost: Windows tries IPv6 first and loses 200 ms on every request
  const proxy = { '/api': api, '/health': api, '/mcp': api }
  return {
    plugins: [react(), tailwindcss()],
    server: { port: 5173, proxy },
    preview: { port: 4173, proxy },
    build: { chunkSizeWarningLimit: 1100 },
    test: { environment: 'jsdom', globals: true, setupFiles: './src/test/setup.ts', css: false, testTimeout: 25_000 },
  }
})
