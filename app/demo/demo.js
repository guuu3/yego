/*
 * 見本（Artifact で見るため）だけの仕掛け。アプリ本体（app/*.js）は変えない。
 * - 見本の画面は確認ダイアログ・保存（ダウンロード）・Service Worker が使えないので、
 *   confirm は「はい」として進め、alert と保存は画面の中に出す。PDF は pdf.js（cdnjs）で画面の中に描く
 * - 初めて開いたときだけ、架空の点検者台帳と、試用で仕上げた架空の物件（試用ビル）を入れる
 */
(function () {
  "use strict";
  const PDFJS = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/";
  const el = (t, a, ...c) => { const e = document.createElement(t); Object.assign(e, a || {}); e.append(...c.filter((x) => x != null)); return e; };

  function sheet(title, body) {
    const box = el("div", { className: "demo-over" });
    const close = el("button", { className: "btn", textContent: "閉じる", onclick: () => box.remove() });
    box.append(el("div", { className: "demo-bar" }, el("strong", { textContent: title }), close), body);
    document.body.append(box);
    close.focus();
    return box;
  }
  window.alert = (msg) => { sheet("お知らせ", el("p", { className: "demo-msg", textContent: String(msg) })); };
  window.confirm = () => true;
  // 見本の配信は .gz を扱わないため、展開済みのフォントを読む（pdf.js の loadFont は gzip でなければそのまま使う）
  const lf = window.YegoPdf.loadFont;
  window.YegoPdf.loadFont = (u) => lf(u || "vendor/ipag.ttf");

  let lib = null;
  const load = (src) => new Promise((ok, ng) => document.head.append(el("script", { src, onload: ok, onerror: () => ng(new Error("読み込めません：" + src)) })));
  async function pdfjs() {
    if (lib) return lib;
    await load(PDFJS + "pdf.min.js");
    await load(PDFJS + "pdf.worker.min.js");   // 作業用スレッドは使わず、画面の側で動かす
    lib = window.pdfjsLib;
    lib.GlobalWorkerOptions.workerSrc = PDFJS + "pdf.worker.min.js";
    return lib;
  }
  async function showPdf(name, bytes) {
    const pages = el("div", { className: "demo-pages" }, el("p", { className: "demo-msg", textContent: "PDF を描いています…" }));
    sheet(name, pages);
    try {
      const L = await pdfjs();
      const doc = await L.getDocument({ data: bytes }).promise;
      pages.replaceChildren(el("p", { className: "demo-msg", textContent: `${doc.numPages} ページ。見本では保存せず、ここに表示します（実機では端末に保存されます）。` }));
      const w = Math.min(pages.clientWidth || 800, 900);
      for (let i = 1; i <= doc.numPages; i++) {
        const pg = await doc.getPage(i);
        const vp1 = pg.getViewport({ scale: 1 });
        const scale = (w / vp1.width) * (window.devicePixelRatio || 1);
        const vp = pg.getViewport({ scale });
        const cv = el("canvas", { width: vp.width, height: vp.height });
        cv.style.width = "100%";
        pages.append(el("div", { className: "demo-page" }, cv, el("div", { className: "demo-pno", textContent: `${i} / ${doc.numPages}` })));
        // 欄の値は AcroForm の外観（package.py と同じもの）を絵として描く
        await pg.render({ canvasContext: cv.getContext("2d"), viewport: vp, annotationMode: L.AnnotationMode.ENABLE }).promise;
      }
    } catch (e) {
      pages.replaceChildren(el("p", { className: "demo-msg", textContent: "PDF を表示できませんでした：" + (e && e.message ? e.message : e) }));
    }
  }
  const click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    if (!this.download) return click.call(this);
    const name = this.download, href = this.href;
    fetch(href).then((r) => r.arrayBuffer()).then((buf) => {
      if (/\.pdf$/i.test(name)) return showPdf(name, new Uint8Array(buf));
      sheet(name, el("p", { className: "demo-msg", textContent: `書き出したファイル（${Math.round(buf.byteLength / 1024)} KB）。見本では保存できません。実機では端末に保存され、社内の端末の「整理・製本」で取り込めます。` }));
    });
  };

  async function seed(force) {
    await YegoStore.open();
    if (force) for (const p of await YegoStore.all()) await YegoStore.remove(p.id);
    if (force || !(await YegoStore.getSetting("ledger.inspectors"))) {
      await YegoStore.putSetting("ledger.inspectors", await (await fetch("demo/demo-ledger.json")).json());
    }
  }
  async function seedProperty(force) {
    for (let i = 0; i < 100 && !(window.YegoApp && window.YegoApp.importProperty); i++) await new Promise((r) => setTimeout(r, 50));
    if (!force && (await YegoStore.all()).length) return;
    // 様式の読み込み（アプリの起動）を待ってから取り込む
    for (let i = 0; i < 100; i++) {
      const r = (() => { try { return YegoApp.importProperty(SPEC); } catch (e) { return null; } })();
      if (r && r.p) { await YegoStore.put(r.p); window.dispatchEvent(new HashChangeEvent("hashchange")); return; }
      await new Promise((ok) => setTimeout(ok, 100));
    }
  }
  let SPEC = null;
  async function start() {
    const bar = el("div", { className: "demo-top" },
      el("span", { textContent: "見本（架空のデータ）。入力はこの画面の中だけに残ります。" }),
      el("button", { className: "btn small", textContent: "見本を最初に戻す", onclick: async () => { await seed(true); await seedProperty(true); location.hash = "#/"; location.reload(); } }));
    document.body.prepend(bar);
    SPEC = await (await fetch("demo/demo-property.json")).json();
    await seed(false);
    document.body.append(el("script", { src: "app.js" }));
    seedProperty(false);
  }
  start();
})();
