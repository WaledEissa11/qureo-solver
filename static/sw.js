// sw.js — Service Worker: network-first للأصول الاستاتيكية
const CACHE = 'bahthlab-v2';

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (url.origin !== self.location.origin) return;
  if (!url.pathname.startsWith('/static/')) return;
  e.respondWith(
    fetch(e.request).then(resp => {
      try {
        const copy = resp.clone();
        caches.open(CACHE).then(c => c.put(e.request, copy));
      } catch (_) {}
      return resp;
    }).catch(() => caches.match(e.request).then(c => c || new Response('', { status: 504 })))
  );
});
