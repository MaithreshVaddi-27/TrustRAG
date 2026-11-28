import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'
import fs from 'node:fs'

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const apiUrl = env.VITE_API_URL || env.VITE_API_BASE_URL || ''
  let apiOrigin = ''
  if (apiUrl) {
    try {
      apiOrigin = new URL(apiUrl).origin
    } catch {
      // An invalid URL is a deploy error, not a reason to weaken the CSP.
    }
  }

  return {
    plugins: [
      react(),
      {
        // `_headers` is static, but the API origin is a build-time variable
        // (Cloudflare Pages + VITE_API_URL). Bake the real origin into
        // connect-src so cross-origin production calls are not blocked and
        // localhost is never shipped to production.
        name: 'trustrag-csp-api-origin',
        apply: 'build',
        closeBundle() {
          const file = path.resolve(__dirname, 'dist/_headers')
          if (!fs.existsSync(file)) return
          const connectSrc = apiOrigin
            ? `connect-src 'self' ${apiOrigin}`
            : "connect-src 'self'"
          const next = fs
            .readFileSync(file, 'utf8')
            .replace(/connect-src [^;\r\n]*/, connectSrc)
          fs.writeFileSync(file, next)
        },
      },
    ],

    resolve: {
      alias: {
        '@': path.resolve(__dirname, './src'),
      },
    },

    server: {
      port: 5173,
      // Proxy API calls (incl. SSE streams, same /api prefix) to FastAPI.
      // Configurable via VITE_BACKEND_PORT (default: 8000)
      proxy: {
        '/api': {
          target: `http://localhost:${process.env.VITE_BACKEND_PORT || process.env.BACKEND_PORT || '8000'}`,
          changeOrigin: true,
          secure: false,
        },
      },
    },

    build: {
      outDir: 'dist',
      // Hidden sourcemaps: stack traces stay debuggable via uploaded maps,
      // but dist/ no longer ships source content to every visitor.
      sourcemap: 'hidden',
      rollupOptions: {
        output: {
          // Split vendor chunks for better caching
          manualChunks: {
            'react-vendor': ['react', 'react-dom', 'react-router-dom'],
            'query-vendor': ['@tanstack/react-query'],
            'ui-vendor': ['lucide-react', 'clsx', 'date-fns'],
            'http-vendor': ['axios'],
          },
        },
      },
    },
  }
})
