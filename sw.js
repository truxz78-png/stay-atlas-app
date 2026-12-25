const CACHE_NAME = "stay-atlas-v3";
const urlsToCache = [
  "/stay-atlas-app/",
  "/stay-atlas-app/index.html",
  "/stay-atlas-app/manifest.json"
];

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(urlsToCache))
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((names) =>
      Promise.all(
        names.filter((n) => n !== CACHE_NAME).map((n) => caches.delete(n))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  if (new URL(event.request.url).pathname.indexOf("/video/") !== -1) return;
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        const sameSite = new URL(event.request.url).origin === self.location.origin;
        if (response && response.ok && sameSite) {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
        }
        return response;
      })
      .catch(() => caches.match(event.request))
  );
});
