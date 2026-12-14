// Секогаш прво најновата верзија од интернет (без кеш на прелистувачот),
// а без интернет последната зачувана.
const CACHE = 'smeni-v3'; // v3.1
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())
));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== self.location.origin) return;
  e.respondWith(
    fetch(e.request, { cache: 'no-store' })
      .then(r => {
        if (r.ok) { if (!u.search) { const c = r.clone(); caches.open(CACHE).then(x => x.put(e.request, c)); } return r; }
        // GitHub понекогаш враќа грешка додека објавува: тогаш дај ја зачуваната верзија
        return caches.match(e.request, { ignoreSearch: true }).then(c => c || r);
      })
      .catch(() => caches.match(e.request, { ignoreSearch: true }).then(r => r || caches.match('./index.html')))
  );
});
