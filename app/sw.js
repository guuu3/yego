/* オフライン用のキャッシュ。アプリ本体と様式データを端末に置き、圏外でも開けるようにする。
 * 版を上げるとき（様式データ・画面の更新）は VERSION を変える。古いキャッシュは消す。 */
const VERSION = "yego-app-v10";
const FILES = ["./", "index.html", "style.css", "core.js", "pdf.js", "render.js", "store.js", "app.js", "data/forms.json",
  "manifest.webmanifest", "icon.svg", "vendor/ipag.ttf.gz", "vendor/IPA_Font_License_v1.0.txt"];   // フォントは端末内で PDF を作るため
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(FILES)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
// 先にキャッシュ、無ければ取りに行く（圏外でも同じ画面が出る）
self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET") return;
  e.respondWith(caches.match(e.request, { ignoreSearch: true }).then((hit) => hit || fetch(e.request)));
});
