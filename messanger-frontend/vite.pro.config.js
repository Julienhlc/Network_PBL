import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// Second, unlisted web client (airmes2): same backend, API code and store as
// the main client in src/, with its own interface in pro/.
// Build with `npm run build:pro`; the output goes to dist-pro/.
const projectDirectory = import.meta.dirname

export default defineConfig(({ command, mode }) => {
  if (command === 'build') {
    const env = loadEnv(mode, projectDirectory, 'VITE_')
    const missing = ['VITE_API_URL', 'VITE_WS_URL'].filter((name) => !env[name])
    if (missing.length > 0) {
      throw new Error(
        `Missing ${missing.join(', ')}: copy .env.production.example to .env.production first.`,
      )
    }
  }

  return {
    root: `${projectDirectory}/pro`,
    envDir: projectDirectory,
    publicDir: `${projectDirectory}/pro/public`,
    plugins: [react()],
    build: { outDir: `${projectDirectory}/dist-pro`, emptyOutDir: true },
    // Same port as the main client: it matches the backend's development
    // CORS origins. Run one dev server at a time.
    server: { host: '127.0.0.1', port: 8080, strictPort: true },
  }
})
