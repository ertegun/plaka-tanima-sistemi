// Arayüz kabuğunu (index.html, js/css, simgeler) önbellekte tutar: servis henüz açılmamışken de
// arayüz yüklenir ve main.tsx "Program açılıyor" ekranını gösterir. API/WebSocket'e dokunmaz.
const CACHE = "plaka-arayuz";
const SHELL = ["/", "/manifest.json", "/favicon.svg", "/icon-192.png", "/icon-512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil((async () => {
    const c = await caches.open(CACHE);
    await c.addAll(SHELL);
    const html = await (await c.match("/")).text();
    await c.addAll(html.match(/\/assets\/[^"'\s>]+/g) || []);   // index.html'in yüklediği js/css
    await self.skipWaiting();
  })());
});
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin) return;

  if (req.mode === "navigate") {
    // Önce ağ (güncel sürüm), servis kapalıysa önbellekteki index.html
    e.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok) caches.open(CACHE).then((c) => saveIndex(c, res.clone()));
          return res;
        })
        .catch(() => caches.match("/")),
    );
  } else if (url.pathname.startsWith("/assets/") || SHELL.includes(url.pathname)) {
    // Vite dosya adları içerik özetli (değişmez): önce önbellek
    e.respondWith(
      caches.match(req).then((hit) => hit || fetch(req).then((res) => {
        if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); }
        return res;
      })),
    );
  }
});

// Yeni index.html'i sakla, artık kullanılmayan eski sürüm js/css'lerini sil
// shortcut: tüm /assets dosyalarının index.html'de geçtiğini varsayar (şu an tek js paketi); lazy import eklenirse silme kuralını değiştir
async function saveIndex(cache, res) {
  const html = await res.clone().text();
  await cache.put("/", res);
  for (const k of await cache.keys()) {
    const p = new URL(k.url).pathname;
    if (p.startsWith("/assets/") && !html.includes(p)) await cache.delete(k);
  }
}
