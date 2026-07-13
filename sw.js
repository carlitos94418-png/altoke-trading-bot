// Service Worker — Bot MT5
const CACHE = "bot-mt5-v3";
const STATIC = ["/manifest.json", "/icon-bot.png"]; // NO cachear el HTML

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(STATIC)));
  self.skipWaiting();
});

self.addEventListener("activate", e => {
  // Limpiar caches viejos (incluye v1 y v2 que cacheaban el HTML)
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", e => {
  const url = e.request.url;
  // API calls y HTML: siempre red (nunca cache)
  if (url.includes("/api/") || url.endsWith(".html") || url.endsWith("/") || url.includes("pages.dev")) {
    e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
    return;
  }
  // Solo iconos/manifest: cache first
  e.respondWith(
    caches.match(e.request).then(r => r || fetch(e.request))
  );
});
