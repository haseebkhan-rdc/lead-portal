/* QI review: opens without internet, and picks up a new index.html by itself. */
const C = 'qi-review-v1', PAGE = self.registration.scope, FILES = ['manifest.json', 'icon-192.png', 'icon-512.png'];
self.addEventListener('install', e => { self.skipWaiting(); e.waitUntil(caches.open(C).then(c => Promise.all([PAGE, ...FILES].map(u => c.add(u).catch(() => {}))))); });
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n.startsWith('qi-review-') && n !== C).map(n => caches.delete(n)))).then(() => self.clients.claim())));
const mark = r => r.headers.get('etag') || r.headers.get('last-modified') || '';
async function refresh(old) {
  const r = await fetch(PAGE, { cache: 'no-cache' }); if (!r.ok) return r;
  const c = await caches.open(C), changed = old && mark(old) !== mark(r); if (!old || changed) await c.put(PAGE, r.clone());
  if (changed) for (const w of await self.clients.matchAll({ type: 'window' })) w.postMessage('new-version');
  return r;
}
self.addEventListener('fetch', e => {
  const q = e.request, u = new URL(q.url); if (q.method !== 'GET') return;
  if (q.mode === 'navigate') {
    const p = caches.open(C).then(c => c.match(PAGE));
    e.respondWith(p.then(o => o || refresh(null)));
    e.waitUntil(p.then(o => o && new Promise(k => setTimeout(k, 3000)).then(() => refresh(o))).catch(() => {}));
  } else if (/^fonts\.(googleapis|gstatic)\.com$/.test(u.hostname) || (u.href.startsWith(PAGE) && FILES.includes(u.href.slice(PAGE.length)))) {
    e.respondWith(caches.open(C).then(async c => { const o = await c.match(q); if (o) return o; const r = await fetch(q); if (r.ok) c.put(q, r.clone()); return r; }));
  }
});
