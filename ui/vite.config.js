import process from 'node:process'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import pkg from './package.json' with { type: 'json' }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  define: {
    __APP_VERSION__: JSON.stringify(pkg.version),
  },
  server: {
    proxy: {
      // Google sign-in; the agent serves these paths as they are
      '/auth': {
        target: process.env.DORIS_DEV_AGENT_URL || 'http://localhost:8080',
        changeOrigin: true,
      },
      '/api': {
        target: process.env.DORIS_DEV_AGENT_URL || 'http://localhost:8080',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
