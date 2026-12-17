import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { registerSW } from 'virtual:pwa-register'
import App from './App'
import './styles.css'

const AGGIORNA_OGNI_MS = 30 * 60 * 1000

if (import.meta.env.DEV && import.meta.env.VITE_PWA_DEV !== 'true') {
  // Sviluppo: niente service worker. Toglie anche quelli rimasti dalle versioni
  // precedenti, così dopo un aggiornamento basta la pagina che si ricarica da sola.
  void navigator.serviceWorker?.getRegistrations().then(async (regs) => {
    if (regs.length === 0) return
    await Promise.all(regs.map((r) => r.unregister()))
    if ('caches' in window) {
      const keys = await caches.keys()
      await Promise.all(keys.map((k) => caches.delete(k)))
    }
    window.location.reload()
  })
} else {
  // autoUpdate: quando esce una versione nuova, la PWA la installa e ricarica la pagina.
  // Il controllo periodico serve per l'app installata che resta aperta a lungo.
  registerSW({
    immediate: true,
    onRegisteredSW(_url, reg) {
      if (!reg) return
      setInterval(() => void reg.update(), AGGIORNA_OGNI_MS)
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') void reg.update()
      })
    },
  })
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
