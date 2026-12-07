import { defineConfig, loadEnv } from 'vite'

// Use the same backend proxy for Vite development and preview.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const proxy = {
    '/api': {
      target: env.BOOKING_API_TARGET || 'http://127.0.0.1:8000',
      // Strip the frontend prefix to match FastAPI's route paths.
      rewrite: (path: string) => path.replace(/^\/api/, ''),
    },
  }

  return { server: { proxy }, preview: { proxy } }
})
