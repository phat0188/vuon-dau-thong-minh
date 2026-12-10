// Lưu trang và thư viện trên máy để mở lại được khi không có Internet (ví dụ trong phòng thi).
// Có mạng: luôn lấy bản mới nhất. Mất mạng: dùng bản đã lưu.
const CACHE = "vuon-dau-v8-6";
const LUU_SAN = [
  "./",
  "./index.html",
  "https://unpkg.com/mqtt@4.3.7/dist/mqtt.min.js",
  "https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.js",
  "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/dist/umd/supabase.js"
];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => Promise.allSettled(LUU_SAN.map(u => c.add(u)))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  const laTrang = req.mode === "navigate" || (url.origin === location.origin && /\/(index\.html)?$/.test(url.pathname));
  const laThuVien = /(unpkg\.com|cdn\.jsdelivr\.net|fonts\.googleapis\.com|fonts\.gstatic\.com)$/.test(url.hostname);
  if (!laTrang && !laThuVien) return;   // MQTT, Supabase, ảnh... đi thẳng mạng như bình thường
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    try {
      const res = await fetch(req);
      if (res && (res.ok || res.type === "opaque")) cache.put(laTrang ? "./index.html" : req, res.clone());
      return res;
    } catch (err) {
      const luu = await cache.match(laTrang ? "./index.html" : req) || await cache.match(req);
      if (luu) return luu;
      throw err;
    }
  })());
});
