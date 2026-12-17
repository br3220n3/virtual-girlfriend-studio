// Notifiche dei messaggi spontanei. Caricato dal service worker della PWA (workbox importScripts).
self.addEventListener('push', (event) => {
  let data = {}
  try {
    data = event.data ? event.data.json() : {}
  } catch {
    data = { body: event.data ? event.data.text() : '' }
  }
  const title = data.title || 'Nuovo messaggio'
  event.waitUntil(
    (async () => {
      await self.registration.showNotification(title, {
        body: data.body || '',
        icon: '/icon-192.png',
        badge: '/icon-192.png',
        tag: data.tag || 'vgs',
        renotify: true,
        silent: Boolean(data.silent),
        data: { url: data.url || '/' },
      })
      // Se l'app è aperta, la chat si aggiorna da sola
      const open = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
      open.forEach((c) => c.postMessage({ type: 'vgs-new-message' }))
    })(),
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const url = (event.notification.data && event.notification.data.url) || '/'
  event.waitUntil(
    (async () => {
      const open = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
      for (const c of open) {
        if ('focus' in c) {
          c.postMessage({ type: 'vgs-new-message' })
          return c.focus()
        }
      }
      return self.clients.openWindow(url)
    })(),
  )
})
