// Service worker : garde l'interface en cache pour qu'elle s'ouvre vite,
// mais va toujours chercher les réponses de l'API sur le serveur.
const CACHE = 'kaz-octroi-v10';
const COQUILLE = ['/', '/favicon.svg', '/manifest.webmanifest', '/icons/icon-192.png', '/icons/icon-512.png'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(COQUILLE)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((cles) => Promise.all(cles.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;

  // pages et fichiers de l'interface : réseau d'abord, cache si hors ligne
  if (e.request.mode === 'navigate' || COQUILLE.includes(url.pathname)) {
    e.respondWith(
      fetch(e.request)
        .then((r) => {
          const copie = r.clone();
          caches.open(CACHE).then((c) => c.put(url.pathname === '/' || e.request.mode === 'navigate' ? '/' : e.request, copie));
          return r;
        })
        .catch(() => caches.match(e.request.mode === 'navigate' ? '/' : e.request))
    );
  }
  // le reste (API) : pas de cache, les données doivent être à jour
});
