import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// In Docker l'API si chiama "api"; fuori da Docker è su localhost.
const apiTarget = process.env.VGS_API_PROXY ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg'],
      manifest: {
        name: 'Virtual Girlfriend Studio',
        short_name: 'VGS',
        description: 'Personaggio AI personale',
        lang: 'it',
        start_url: '/',
        display: 'standalone',
        background_color: '#101116',
        theme_color: '#101116',
        icons: [
          { src: 'icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: 'icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: 'icon-512-maskable.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        // Le API non vanno mai in cache: dati privati e sempre aggiornati.
        navigateFallbackDenylist: [/^\/api\//],
        runtimeCaching: [],
      },
      // In sviluppo il service worker resta spento: altrimenti il browser può mostrare
      // una versione vecchia dopo un aggiornamento. VGS_PWA_DEV=true nel .env lo riaccende per i test.
      devOptions: { enabled: process.env.VITE_PWA_DEV === 'true' },
    }),
  ],
  server: {
    host: true,
    port: 5173,
    // Permette il tunnel HTTPS temporaneo per provare l'installazione su Android.
    allowedHosts: ['.trycloudflare.com'],
    proxy: { '/api': { target: apiTarget, changeOrigin: false } },
    // Su Windows, con i file montati in Docker, gli eventi di modifica non arrivano: serve il polling.
    watch: process.env.VGS_POLLING === 'true' ? { usePolling: true, interval: 300 } : undefined,
  },
})
