import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const proxyTarget = env.VITE_PROXY_TARGET || 'http://127.0.0.1:8003'

  return {
    plugins: [react()],
    build: {
      // Single CSS bundle — avoids /login or error screens when index.js and split CSS hashes drift after deploy.
      cssCodeSplit: false,
    },
    resolve: {
      alias: {
        '@': path.resolve(__dirname, './src'),
      },
    },
    server: {
      host: true,
      port: 5173,
      // Cloudflare / ngrok tunnels use a changing hostname; allow any Host header in dev only
      allowedHosts: true,
      /**
       * When `VITE_API_URL=/api`, Vite proxies `/api` → `VITE_PROXY_TARGET` (local backend).
       * When `VITE_API_URL` is a full URL (e.g. `https://….trycloudflare.com/api`), the browser calls the API
       * directly — the proxy is unused; `allowedHosts: true` keeps tunnel hostnames valid in dev.
       */
      proxy: {
        '/api': {
          // Prefer 127.0.0.1 on Windows so Node does not prefer IPv6 ::1 when Docker only binds IPv4.
          target: proxyTarget,
          changeOrigin: true,
          timeout: 120_000,
          proxyTimeout: 120_000,
        },
      },
    },
  }
})
