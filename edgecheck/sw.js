// Секогаш прво најновата верзија од интернет (без кеш на прелистувачот),
// а без интернет последната зачувана.
const CACHE = 'edgecheck-v1';
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('edgecheck-') && k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())
));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== self.location.origin) return;
  e.respondWith(
    fetch(e.request, { cache: 'no-store' })
      .then(async r => {
        const hit = () => caches.match(e.request, { ignoreSearch: true });
        if (!r.ok) return (await hit()) || r; // грешка додека GitHub објавува: зачуваната верзија
        if (r.status === 200) {
          const n = (await r.clone().arrayBuffer()).byteLength;
          if (n === 0) return (await hit()) || r; // празна страница: не ја прифаќај и не ја зачувувај
          if (!u.search) { const c = r.clone(); caches.open(CACHE).then(x => x.put(e.request, c)); }
        }
        return r;
      })
      .catch(() => caches.match(e.request, { ignoreSearch: true }).then(r => r || caches.match('./index.html')))
  );
});
