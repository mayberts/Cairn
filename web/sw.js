// Cairn's service worker: makes the app installable and keeps the page itself
// (not your progress) available when the server can't be reached.
// The UI is always fetched fresh first, so an upgrade shows at once; the cached
// copy is only a fallback. /api and /auth are never cached: progress is always live.
const CACHE = "cairn-shell-v1";
const SHELL = ["/", "/style.css", "/app.js", "/vendor/leaflet/leaflet.css", "/vendor/leaflet/leaflet.js",
  "/icons/cairn.svg", "/icons/logo-mark.svg", "/site.webmanifest"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).catch(() => {}).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return;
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
