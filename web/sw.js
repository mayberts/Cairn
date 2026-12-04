// Cairn's service worker: makes the app installable and keeps the page itself
// (not your progress) available when the server can't be reached.
// The UI is always fetched fresh first, so an upgrade shows at once; the cached
// copy is only a fallback. /api and /auth are never cached: progress is always live.
const CACHE = "cairn-shell-v1";
// Map tiles and images from a game's assets/ (local map styles, image maps): cache first,
// as a map view loads hundreds of them. Progress (/api/…/modes/…) is never cached.
const TILES = "cairn-tiles-v1";
const ASSET = /^\/api\/games\/[^/]+\/assets\//;
const SHELL = ["/", "/style.css", "/icons.js", "/app.js", "/vendor/leaflet/leaflet.css", "/vendor/leaflet/leaflet.js",
  "/icons/cairn.svg", "/icons/logo-mark.svg", "/site.webmanifest"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).catch(() => {}).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE && k !== TILES).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return;
  if (ASSET.test(url.pathname)) {
    event.respondWith(caches.open(TILES).then((c) => c.match(req).then((hit) => hit || fetch(req).then((res) => {
      if (res.ok) c.put(req, res.clone());
      return res;
    }))));
    return;
  }
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/auth/")) return;
  // Network first; keep a copy of what loaded (keyed without ?v=) for when it can't.
  const key = url.pathname;
  event.respondWith(fetch(req).then((res) => {
    if (res.ok && SHELL.includes(key)) {
      const copy = res.clone();
      caches.open(CACHE).then((c) => c.put(key, copy));
    }
    return res;
  }).catch(() => caches.match(req.mode === "navigate" ? "/" : key).then((hit) => hit || Response.error())));
});
