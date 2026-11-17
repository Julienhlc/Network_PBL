import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// https://vite.dev/config/
export default defineConfig(({ command, mode }) => {
  if (command === 'build') {
    const env = loadEnv(mode, import.meta.dirname, 'VITE_')
    const missing = ['VITE_API_URL', 'VITE_WS_URL'].filter((name) => !env[name])
    if (missing.length > 0) {
      throw new Error(
        `Missing ${missing.join(', ')}: copy .env.production.example to .env.production first.`,
      )
    }
  }

  return {
    plugins: [react()],
    // Port 8080 matches the backend's default development CORS origins.
    server: { host: '127.0.0.1', port: 8080, strictPort: true },
  }
})
