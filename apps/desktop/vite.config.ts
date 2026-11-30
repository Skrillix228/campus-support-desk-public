import { resolve } from 'node:path'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const envDir = resolve(import.meta.dirname, '../..')
  const env = loadEnv(mode, envDir, 'UNIDESK_')
  const target = `http://127.0.0.1:${env.UNIDESK_API_PORT || '8000'}`

  return {
    plugins: [react()],
    envDir,
    server: {
      host: '127.0.0.1',
      port: Number(env.UNIDESK_UI_PORT || 5173),
      strictPort: true,
      proxy: { '/health': target, '/api': target },
    },
  }
})
