const CACHE_NAME = "bookshelf-v2";
const CORE_ASSETS = [
  "./",
  "./index.html",
  "./manifest.json"
];

// 安裝時快取基本外殼
self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(CORE_ASSETS))
  );
  self.skipWaiting();
});

// 啟用時清除舊版快取
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

// 網路優先，離線時改讀快取
self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;

  // 自己網站的檔案每次都確認有沒有新版，避免更新後還看到舊畫面
  const sameOrigin = new URL(event.request.url).origin === self.location.origin;
  event.respondWith(
    fetch(event.request, sameOrigin ? { cache: "no-cache" } : undefined)
      .then((res) => {
        const resClone = res.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(event.request, resClone));
        return res;
      })
      .catch(() => caches.match(event.request))
  );
});
