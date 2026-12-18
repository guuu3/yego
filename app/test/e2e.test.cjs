// 画面の通し試験（Playwright）。アプリを手元で配信し、スマホとタブレットの大きさで S1〜S5 をたどる。
// 実行: node app/test/e2e.test.cjs   （スクリーンショットは SHOTS=<フォルダ> を渡したときだけ保存）
const { chromium, devices } = require("playwright");
const http = require("http");
const fs = require("fs");
const path = require("path");

const ROOT = path.join(__dirname, "..");
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
  ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json" };
const server = http.createServer((req, res) => {
  let p = decodeURIComponent(req.url.split("?")[0]);
  if (p.endsWith("/")) p += "index.html";
  const f = path.join(ROOT, p);
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || f.includes(`${path.sep}test${path.sep}`)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "content-type": TYPES[path.extname(f)] || "application/octet-stream" });
  fs.createReadStream(f).pipe(res);
});

const results = [];
function check(name, ok, obs) { results.push({ name, ok: !!ok }); console.log(`[${ok ? "PASS" : "FAIL"}] ${name}${obs ? "：" + obs : ""}`); }
const SHOTS = process.env.SHOTS;
async function openField(page, base, pid, sheet, field, inner) {
  // 直前の操作（確定後に次の欄へ進む）が終わってから開く。同じ URL への移動は画面を描き直さないため、帳票一覧を挟む
  await page.waitForTimeout(150);
  await page.goto(`${base}#/p/${pid}`);
  await page.waitForSelector(".sheet");
  await page.goto(`${base}#/p/${pid}/s/${sheet}?f=${field}`);
  try {
    await page.waitForSelector(`.editor[data-field="${field}"]${inner || ""}`, { timeout: 8000 });
  } catch (e) {
    const st = await page.evaluate(() => [location.hash, [...document.querySelectorAll(".editor")].map((x) => x.dataset.field), document.querySelector(".panel") && document.querySelector(".panel").textContent.slice(0, 80)]);
    throw new Error(`欄 ${field} を開けない: ${JSON.stringify(st)}`);
  }
}
async function shot(page, name) { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + ".png") }); }

async function run() {
  await new Promise((r) => server.listen(0, r));
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch();
  const errors = [];

  // ---------------------------------------------------------------- スマホ
  const ctx = await browser.newContext({ ...devices["iPhone 13"] });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("dialog", (d) => d.accept());
  await page.goto(base);
  await page.getByRole("button", { name: "＋ 新しい物件" }).click();
  await page.getByLabel("物件名").fill("試験ビル（ダミー）");
  await page.getByLabel("所在地").fill("架空県架空市1-2-3");
  await page.locator("dialog label.check", { hasText: "消火器具" }).locator("input").check();
  await shot(page, "s1-new");
  await page.getByRole("button", { name: "作る" }).click();
  await page.waitForSelector(".sheet");
  const titles = await page.locator(".sheet .card-title").allTextContents();
  check("S1→S2 物件を作ると共通様式＋消火器具の帳票が並ぶ", titles.length === 6 && titles.some((t) => t.includes("点検結果報告書（様式第1）")) && titles.some((t) => t.includes("消火器管理票（1/1）")), titles.join(" / "));
  await shot(page, "s2");
  const pid = (await page.evaluate(() => location.hash)).split("/")[2];

  // S3：消火器具点検票（その１）の本体容器 種別A に不良 3 本（丸数字）、判定に 3
  await openField(page, base, pid, "kokuji-01-1", "body_kind_A", "");
  await page.getByLabel("本数").fill("3");
  await page.getByRole("button", { name: "入れる" }).click();
  await openField(page, base, pid, "kokuji-01-1", "body_judge", "");
  let rule = await page.locator(".editor .rule").count();
  check("S3 種別に ③ を入れ判定が空だと、判定欄に連動ルールの理由が出る", rule === 1, await page.locator(".editor .rule").allTextContents().then((x) => x.join()));
  await page.getByRole("button", { name: "○" }).click();
  await openField(page, base, pid, "kokuji-01-1", "body_judge", "");
  const r2 = await page.locator(".editor .rule").allTextContents();
  check("S3 種別 ③ のまま判定 ○ は止まる（合格に数えない）", r2.some((t) => t.includes("種別の合計 3")), r2.join());
  await page.getByLabel("本数").fill("3");
  await page.getByRole("button", { name: "入れる" }).click();
  await openField(page, base, pid, "kokuji-01-1", "body_judge", "");
  check("S3 判定 3（種別の合計と一致）で理由が消える", (await page.locator(".editor .rule").count()) === 0);
  await shot(page, "s3-phone");

  // 日付（年・月・日の印字の間）
  await openField(page, base, pid, "kokuji-01-1", "inspect_from", " .date");
  await page.getByLabel("年", { exact: true }).fill("2026");
  await page.getByLabel("月", { exact: true }).fill("11");
  await page.getByLabel("日", { exact: true }).fill("13");
  await page.getByRole("button", { name: "確定" }).click();
  const stored = await page.evaluate(async (pid) => (await YegoStore.get(pid)).values["kokuji-01-1"], pid);
  check("S3 日付は部分ごとに入れ、値は「2026年11月13日」で保存", stored.inspect_from && stored.inspect_from.v === "2026年11月13日" && stored.inspect_from.state === "入力済み",
    JSON.stringify(stored.inspect_from));
  const svgText = await page.locator(".stage svg .value text").allTextContents();
  check("S3 日付は年・月・日の3か所に描かれる", ["2026", "11", "13"].every((x) => svgText.includes(x)), svgText.join(","));

  // 入りきらない値は入れない（黙って縮小しない）
  await openField(page, base, pid, "kokuji-01-1", "company_tel", " input.inp");
  await page.locator(".editor input.inp").fill("0".repeat(40));
  const over = await page.locator(".editor .issues li").allTextContents();
  await page.getByRole("button", { name: "確定" }).click();
  const st2 = await page.evaluate(async (pid) => (await YegoStore.get(pid)).values["kokuji-01-1"].company_tel || null, pid);
  check("S3 入りきらない値はその場で知らせ、保存しない", over.some((t) => t.includes("欄の幅に入りません")) && st2 === null, over.join());

  // 元に戻す
  const before = await page.evaluate(async (pid) => (await YegoStore.get(pid)).history.length, pid);
  await page.getByRole("button", { name: "元に戻す" }).click();
  await page.waitForTimeout(200);
  const after = await page.evaluate(async (pid) => { const p = await YegoStore.get(pid); return [p.history.length, p.values["kokuji-01-1"].inspect_from || null]; }, pid);
  check("S3 元に戻すで直前の入力（日付）が戻る", after[0] === before - 1 && after[1] === null, JSON.stringify(after));

  // S2 の引き継ぎ（様式第1 の設備リスト）
  await openField(page, base, pid, "bekki-1", "equipment_rows", "");
  const stBadge = await page.locator(".editor .state").textContent();
  check("S3 設備リストは物件の設備から「引き継ぎ」で入る", stBadge === "引き継ぎ", stBadge);
  await shot(page, "s3-bekki1-phone");

  // S5：引き継ぎ未確認が残ると完了にできない → 確認すると進める
  await page.goto(`${base}#/p/${pid}/share`);
  await page.waitForSelector(".tbl");
  const blocked = await page.getByRole("button", { name: "完了にして PDF を作る" }).isDisabled();
  const why = await page.locator(".block li").allTextContents();
  check("S5 引き継ぎのまま未確認が残ると完了にできない", blocked && why.some((t) => t.includes("引き継ぎのまま未確認")), why.join(" / "));
  await shot(page, "s5");
  check("S5 判定に不良個数があり不良内容が空だと、連動ルールで止まる", why.some((t) => t.includes("不良内容が必須")), "");
  await openField(page, base, pid, "kokuji-01-1", "body_defect", " input.inp");
  await page.locator(".editor input.inp").fill("変形（ダミー）");
  await page.getByRole("button", { name: "確定" }).click();
  for (const id of ["equipment_rows", "site_name", "site_address"]) {
    await openField(page, base, pid, "bekki-1", id, "");
    await page.getByRole("button", { name: "このままでよい（確認）" }).click();
  }
  await page.goto(`${base}#/p/${pid}/share`);
  await page.waitForSelector(".tbl");
  check("S5 確認すると完了にできる（未入力の判定は合格に数えない確認つき）", !(await page.getByRole("button", { name: "完了にして PDF を作る" }).isDisabled())
    && (await page.locator("#ack").count()) === 1);
  const spec = await page.evaluate(async (pid) => YegoApp.exportSpec(await YegoStore.get(pid)), pid);
  const k1 = spec.sheets.find((s) => s.key === "kokuji-01-1");
  check("S5 書き出しに様式第1 の設備リストの行ごとのリンクが入る", JSON.stringify(spec.links) === JSON.stringify([{ from: "bekki-1", field: "equipment_rows", by_row: true }]), JSON.stringify(spec.links));
  check("S5 書き出しは package.py の形（定義のパス・値・状態）", k1 && k1.definition.endsWith("KOKUJI-01-1.v0.4.json") && k1.data.body_kind_A === "③" && k1.data.body_judge === "3"
    && spec.sheets.find((s) => s.key === "bekki-1").field_states.equipment_rows === "確認済み", JSON.stringify(k1 && k1.data));
  fs.writeFileSync(path.join(require("os").tmpdir(), "yego-e2e-spec.json"), JSON.stringify(spec));

  // S5：端末の中で PDF を作る（完了版）
  await page.locator("#ack").check();
  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "完了にして PDF を作る" }).click()]);
  const pdfPath = path.join(require("os").tmpdir(), "yego-e2e.pdf");
  await dl.saveAs(pdfPath);
  const head = fs.readFileSync(pdfPath).subarray(0, 5).toString("latin1");
  const info = await page.locator("[data-pdf=report]").textContent();
  const st5 = await page.evaluate(async (pid) => (await YegoStore.get(pid)).status, pid);
  check("S5 端末の中で PDF を作り、完了になる", head === "%PDF-" && /6 ページ/.test(info) && st5 === "完了" && /^yego-.+\.pdf・/.test(info),
    `${dl.suggestedFilename()}・${info}・${st5}`);
  const linksInfo = await page.locator("[data-pdf=links]").textContent();
  check("S5 様式第1 の設備行から消火器具の帳票へリンクが付く", /設備行のリンク 1 件/.test(linksInfo) && !/付けられなかった/.test(linksInfo), linksInfo);
  await shot(page, "s5-pdf");

  // S6 整理・製本：完了した物件を物件ファイルで社内の端末（別の保存領域）へ渡し、最終確認して製本する
  const doneSpec = await page.evaluate(async (pid) => YegoApp.exportSpec(await YegoStore.get(pid)), pid);
  const tmpd = require("os").tmpdir();
  const goodF = path.join(tmpd, "yego-e2e-property.json"), badF = path.join(tmpd, "yego-e2e-property-oldver.json");
  fs.writeFileSync(goodF, JSON.stringify(doneSpec));
  const old = JSON.parse(JSON.stringify(doneSpec));
  old.property.id = "pold";
  old.sheets.find((s) => s.form_id === "KOKUJI-01-1").form_version = "0.3";
  fs.writeFileSync(badF, JSON.stringify(old));
  const octx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const op = await octx.newPage();
  op.on("pageerror", (e) => errors.push(String(e)));
  op.on("dialog", (d) => d.accept());
  await op.goto(`${base}#/office`);
  await op.waitForSelector("main");
  await op.getByLabel("物件ファイル").setInputFiles(badF);
  await op.waitForSelector(".block");
  const badImp = await op.locator(".block").textContent();
  check("S6 帳票の版が違う物件ファイルは取り込まない（別版は安全停止）", badImp.includes("版が違います") && (await op.evaluate(async () => (await YegoStore.all()).length)) === 0, badImp.slice(0, 90));
  await op.getByLabel("物件ファイル").setInputFiles(goodF);
  await op.waitForSelector(".card");
  const oCard = await op.locator(".card").first().textContent();
  check("S6 物件ファイルを取り込むと、完了した物件が製本待ちに出る", oCard.includes("試験ビル（ダミー）") && oCard.includes("完了（製本待ち）"), oCard.slice(0, 80));
  await op.getByLabel("設備").selectOption("消火器具");
  const nEq = await op.locator(".card").count();
  await op.getByLabel("点検日（から）").fill("2099-01-01");
  await op.getByLabel("点検日（から）").dispatchEvent("change");
  check("S6 設備・点検日で絞り込める", nEq === 1 && (await op.locator(".card").count()) === 0, `設備で ${nEq} 件`);
  await op.goto(`${base}#/office/${pid}`);
  await op.waitForSelector("[data-s6=judgments]");
  const bindBtn = op.getByRole("button", { name: "製本する（完了版 PDF を作る）" });
  const noDl = await Promise.race([op.waitForEvent("download", { timeout: 1500 }).then(() => true).catch(() => false), bindBtn.click().then(() => new Promise((r) => setTimeout(() => r(false), 1600)))]);
  check("S6 最終確認の項目を確かめないと製本しない", !noDl && (await op.evaluate(async (pid) => (await YegoStore.get(pid)).status, pid)) === "完了");
  for (const c of await op.locator("main label.check input").all()) await c.check();
  const [bdl] = await Promise.all([op.waitForEvent("download"), bindBtn.click()]);
  const bhead = fs.readFileSync(await bdl.path()).subarray(0, 5).toString("latin1");
  await op.waitForSelector("text=製本の記録");
  const bp = await op.evaluate(async (pid) => YegoStore.get(pid), pid);
  check("S6 製本すると完了版 PDF を作り、製本済みと記録が残る", bhead === "%PDF-" && bp.status === "製本済み" && bp.bound.length === 1 && bp.bound[0].pages === 6, JSON.stringify(bp.bound));
  await op.evaluate(async (pid) => { const p = await YegoStore.get(pid); YegoApp.setValue(p, "bekki-1", "site_name", "試験ビル（直し）"); await YegoStore.put(p); }, pid);
  await op.reload();   // 同じ URL への goto は画面を作り直さない
  await op.waitForSelector("[data-s6=judgments]");
  const reTxt = await op.locator(".block:not(.prov)").first().textContent();
  check("S6 製本後に値を直すと入力中に戻り、製本できない（記録は残る）", reTxt.includes("まだ完了していません") && (await op.getByRole("button", { name: "もう一度製本する" }).count()) === 0
    && (await op.locator("text=製本の記録").count()) === 1, reTxt.slice(0, 60));
  await octx.close();

  // S4 プレビュー
  await page.goto(`${base}#/p/${pid}/s/kokuji-01-1/preview`);
  await page.waitForSelector(".preview svg");
  const ell = await page.locator(".preview svg ellipse").count();
  check("S4 プレビューが描ける", (await page.locator(".preview svg .fixed text").count()) > 100, `固定文字 ${await page.locator(".preview svg .fixed text").count()}・○ ${ell}`);
  await shot(page, "s4");

  // オフライン：Service Worker が様式とアプリを持ち、圏外で開き直せる
  await page.goto(base);
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  await page.waitForSelector(".card");
  await ctx.setOffline(true);
  await page.reload();
  await page.waitForSelector(".card", { timeout: 5000 }).catch(() => {});
  const offlineCards = await page.locator(".card").count();
  check("オフラインで開き直しても物件と様式が出る", offlineCards === 1, `物件 ${offlineCards}`);
  await page.goto(`${base}#/p/${pid}/s/kokuji-01-1?f=body_judge`);
  await page.waitForSelector(".stage svg", { timeout: 5000 }).catch(() => {});
  check("オフラインで点検入力の画面が開く", (await page.locator(".stage svg .fixed text").count()) > 100);
  await page.goto(`${base}#/p/${pid}/share`);
  await page.waitForSelector(".tbl");
  const [dl2] = await Promise.all([page.waitForEvent("download", { timeout: 20000 }), page.getByRole("button", { name: "確認用の PDF を作る（途中・送らない）" }).click()]);
  const off = fs.readFileSync(await dl2.path());
  // 保存名は画面の表示で見る（試験用の Chromium は日本語の保存名を "download" に置き換えるため）
  const info2 = await page.locator("[data-pdf=report]").textContent();
  check("オフラインでも PDF を作れる（確認用）", off.subarray(0, 5).toString("latin1") === "%PDF-" && info2.includes("-確認用.pdf"), `${info2}・${off.length} bytes`);
  await ctx.setOffline(false);
  await ctx.close();

  // ---------------------------------------------------------------- タブレット（横・2ペイン）
  const tctx = await browser.newContext({ ...devices["iPad (gen 7) landscape"] });
  const tp = await tctx.newPage();
  tp.on("pageerror", (e) => errors.push(String(e)));
  await tp.goto(base);
  await tp.evaluate(async () => {
    await YegoStore.open();
    await YegoStore.put({ id: "ptab", name: "タブレット試験（ダミー）", address: "", created: "", status: "入力中",
      sheets: [{ key: "bekki-2", form_id: "BEKKI-2", version: "0.2", series: null }], values: {}, history: [] });
  });
  await tp.goto(`${base}#/p/ptab/s/bekki-2?f=row1_judge`);
  await tp.waitForSelector(".editor");
  await tp.getByRole("button", { name: "不良", exact: true }).click();
  await tp.waitForTimeout(200);
  const ellT = await tp.locator(".stage svg .value ellipse").count();
  const box = await tp.locator(".panel").boundingBox();
  const left = await tp.locator(".left").boundingBox();
  check("タブレット：帳票と入力が横に並ぶ（2ペイン）", box && left && box.x > left.x + left.width - 2, JSON.stringify([left, box]));
  check("タブレット：印字の「良・不良」に○が付く", ellT === 1, `○ ${ellT}`);
  await shot(tp, "s3-tablet");

  // 合計行の自動集計（自動火災報知設備 別紙、sum_of）
  await tp.evaluate(async () => {
    const z = (n, v) => ({ [`zone${n}_diff_spot`]: { v, state: "入力済み" } });
    await YegoStore.put({ id: "pbs", name: "合計試験（ダミー）", address: "", created: "", status: "入力中",
      sheets: [{ key: "besshi", form_id: "JIHOKAI-BESSHI", version: "0.3", series: null }],
      values: { besshi: { ...z(1, "10"), ...z(2, "12"), ...z(3, "8") } }, history: [] });
  });
  await tp.goto(`${base}#/p/pbs/s/besshi?f=total_diff_spot`);
  await tp.waitForSelector(".editor[data-field=total_diff_spot]");
  const autoTxt = await tp.locator(".editor").textContent();
  const svgVals = await tp.locator(".stage svg .value text").allTextContents();
  check("合計行は入力させず、各行の和（30）を見せて帳票にも描く", autoTxt.includes("いまの合計：30") && (await tp.locator(".editor input").count()) === 0 && svgVals.includes("30"),
    `${svgVals.join(",")}`);
  await shot(tp, "s3-total");

  // 印字の選択肢に○（自動火災報知設備 その2 の「内容」）：ボタンで複数選ぶ
  await tp.evaluate(async () => {
    await YegoStore.put({ id: "pop", name: "選択肢試験（ダミー）", address: "", created: "", status: "入力中",
      sheets: [{ key: "k112", form_id: "KOKUJI-11-2", version: "0.2", series: null }], values: {}, history: [] });
  });
  await tp.goto(`${base}#/p/pop/s/k112?f=det_heat_spot_content`);
  await tp.waitForSelector(".editor[data-field=det_heat_spot_content]");
  await tp.getByRole("button", { name: "差動", exact: true }).click();
  await tp.getByRole("button", { name: "定温", exact: true }).click();
  await tp.getByRole("button", { name: "確定" }).click();
  await tp.waitForTimeout(200);
  const opV = await tp.evaluate(async () => (await YegoStore.get("pop")).values.k112.det_heat_spot_content.v);
  const opE = await tp.locator(".stage svg .value ellipse").count();
  check("印字の選択肢はボタンで複数選び、値は「差動・定温」、帳票では○が2つ", opV === "差動・定温" && opE === 2, `${opV}・○ ${opE}`);

  // 点検者台帳（バトン 3(b)）：台帳が無いと氏名欄は保留、取り込むと在籍者から選べ、資格などが「引き継ぎ」で入る
  await tp.evaluate(async () => {
    await YegoStore.put({ id: "pld", name: "台帳試験（ダミー）", address: "", created: "", status: "入力中",
      sheets: [{ key: "bekki-3", form_id: "BEKKI-3", version: "0.3", series: null }], values: {}, history: [] });
  });
  await tp.goto(`${base}#/p/pld/s/bekki-3?f=b1_inspector_name`);
  await tp.waitForSelector(".editor[data-field=b1_inspector_name]");
  check("台帳が無いと氏名欄は入力させず、台帳画面へ案内する", (await tp.locator(".editor input").count()) === 0 &&
    (await tp.locator('.editor a[href="#/ledger"]').count()) === 1);
  await tp.goto(`${base}#/ledger`);
  const bad = path.join(require("os").tmpdir(), "yego-bad-ledger.json");
  fs.writeFileSync(bad, JSON.stringify({ ledger: "inspectors", inspectors: [{ id: "X1", name: "重複" }, { id: "X2", name: "重複" }] }));
  await tp.setInputFiles('input[type=file]', bad);
  await tp.waitForSelector(".block");
  const badTxt = await tp.locator(".block").textContent();
  const keptNone = await tp.evaluate(async () => !(await YegoStore.getSetting("ledger.inspectors")));
  check("形の違う台帳（氏名の重複）は取り込まず、理由を見せる", badTxt.includes("氏名の重複") && keptNone, badTxt.slice(0, 80));
  await tp.setInputFiles('input[type=file]', path.join(ROOT, "..", "forms/data/test/INSPECTORS.dummy.json"));
  await tp.waitForSelector("table.tbl");
  const ledTxt = await tp.locator("main").textContent();
  check("ダミー台帳を取り込むと在籍・退職が見える", ledTxt.includes("試験 太郎") && ledTxt.includes("退職（選べない）"));
  await tp.goto(`${base}#/p/pld/s/bekki-3?f=b1_inspector_name`);
  await tp.waitForSelector(".editor[data-field=b1_inspector_name] .seg-btn");
  const names = await tp.locator(".editor .seg-btn").allTextContents();
  check("氏名は台帳の在籍者だけから選べる（退職者は出ない）", names.join(",") === "試験 太郎,試験 花子", names.join(","));
  await tp.getByRole("button", { name: "試験 太郎", exact: true }).click();
  await tp.waitForTimeout(300);
  const pv = await tp.evaluate(async () => (await YegoStore.get("pld")).values["bekki-3"]);
  check("氏名を選ぶと、その人の資格の値が「引き継ぎ（未確認）」で入る",
    pv.b1_inspector_name.state === "入力済み" && pv.b1_g_k1_issue_no && pv.b1_g_k1_issue_no.v === "00211" && pv.b1_g_k1_issue_no.state === "引き継ぎ" &&
    pv.b1_g_k1_class.v === "甲", JSON.stringify(pv.b1_g_k1_issue_no));
  await tp.goto(`${base}#/p/pld/s/bekki-3?f=b1_inspector_name`);
  await tp.waitForSelector(".editor[data-field=b1_inspector_name] .seg-btn");
  await tp.getByRole("button", { name: "試験 花子", exact: true }).click();
  await tp.waitForTimeout(300);
  const pv2 = await tp.evaluate(async () => (await YegoStore.get("pld")).values["bekki-3"]);
  check("氏名を選び直すと、前の人の未確認の値は消え、次の人の値に置き換わる",
    !pv2.b1_g_k1_issue_no && pv2.b1_g_k4_issue_no && pv2.b1_g_k4_issue_no.v === "00999", Object.keys(pv2).join(","));
  await tp.getByRole("button", { name: "元に戻す" }).click();
  await tp.waitForTimeout(300);
  const pv3 = await tp.evaluate(async () => (await YegoStore.get("pld")).values["bekki-3"]);
  check("氏名の入力を「元に戻す」と、台帳の値も前の人に戻る（次の人の未確認の値を残さない）",
    pv3.b1_inspector_name.v === "試験 太郎" && !pv3.b1_g_k4_issue_no && pv3.b1_g_k1_issue_no && pv3.b1_g_k1_issue_no.v === "00211", Object.keys(pv3).join(","));
  // 台帳を入れる前に作った物件：まだ開いていない帳票の会社の欄も、帳票一覧を開いた時点で「引き継ぎ」になる（確認せずに PDF に入らない）
  await tp.evaluate(async () => {
    await YegoStore.put({ id: "pold", name: "台帳前の物件（ダミー）", address: "", created: "", status: "入力中",
      sheets: [{ key: "kokuji-01-1", form_id: "KOKUJI-01-1", version: "0.4", series: null }], values: {}, history: [] });
  });
  await tp.goto(`${base}#/p/pold`);
  await tp.waitForSelector(".sheets");
  const po = await tp.evaluate(async () => (await YegoStore.get("pold")).values["kokuji-01-1"] || {});
  check("台帳の取り込み前に作った物件も、帳票一覧で会社の欄が「引き継ぎ（未確認）」になる",
    po.company_name && po.company_name.v === "架空防災株式会社" && po.company_name.state === "引き継ぎ", JSON.stringify(po).slice(0, 120));
  await tctx.close();

  // ---------------------------------------------------------------- 全設備への拡大（2026-12-18）：新しい設備の帳票が並び、入力と連動ルールが効く
  const actx = await browser.newContext({ ...devices["iPhone 13"] });
  const ap = await actx.newPage();
  ap.on("pageerror", (e) => errors.push(String(e)));
  ap.on("dialog", (d) => d.accept());
  await ap.goto(base);
  await ap.getByRole("button", { name: "＋ 新しい物件" }).click();
  await ap.getByLabel("物件名").fill("全設備の試験（ダミー）");
  const NEW_EQ = ["非常警報器具及び設備", "避難器具", "誘導灯及び誘導標識", "消防用水", "連結送水管", "配線"];
  for (const eq of NEW_EQ) await ap.locator("dialog label.check", { hasText: eq }).locator("input").check();
  await ap.getByRole("button", { name: "作る" }).click();
  await ap.waitForSelector(".sheet");
  const at = await ap.locator(".sheet .card-title").allTextContents();
  const want = ["非常警報器具及び設備点検票（その１）", "非常警報器具及び設備点検票（その３）", "避難器具点検票（その２）",
    "避難器具設備記録表", "誘導灯及び誘導標識点検票（その２）", "消防用水点検票", "連結送水管点検票（その３）", "配線点検票"];
  check("全設備：新しい5設備＋配線を選ぶと、共通様式3＋13型の帳票が並ぶ", at.length === 16 && want.every((w) => at.some((t) => t.includes(w))), `${at.length} 枚`);
  const apid = (await ap.evaluate(() => location.hash)).split("/")[2];
  const aeq = await ap.evaluate(async (id) => ((await YegoStore.get(id)).values["bekki-1"] || {}).equipment_rows, apid);
  check("全設備：配線点検票は様式第1 の設備リストに入らない（5設備だけ）", aeq && aeq.v.split("\n").length === 5 && !aeq.v.includes("配線"), JSON.stringify(aeq));
  await openField(ap, base, apid, "kokuji-26", "equipment_name", " input.inp");
  await ap.locator(".editor input.inp").fill("自動火災報知設備");
  await ap.getByRole("button", { name: "確定" }).click();
  await ap.waitForTimeout(200);
  const aen = await ap.evaluate(async (id) => ((await YegoStore.get(id)).values["kokuji-26"] || {}).equipment_name, apid);
  check("全設備：配線点検票の表題の設備名に値が入る", aen && aen.v === "自動火災報知設備", JSON.stringify(aen));
  await openField(ap, base, apid, "kokuji-20-1", "r02_judge", "");
  await ap.getByRole("button", { name: "×" }).click();
  await openField(ap, base, apid, "kokuji-20-1", "r02_defect", "");
  const ar = await ap.locator(".editor .rule").allTextContents();
  check("全設備：連結送水管 その1 で判定 × にすると、不良内容が必須になる", ar.some((t) => t.includes("不良内容が必須")), ar.join());
  await openField(ap, base, apid, "kokuji-20-2", "r19_content_mpa", " input.inp");
  await ap.locator(".editor input.inp").fill("0.70");
  await ap.getByRole("button", { name: "確定" }).click();
  await ap.waitForTimeout(200);
  const av = await ap.evaluate(async (id) => ((await YegoStore.get(id)).values["kokuji-20-2"] || {}).r19_content_mpa, apid);
  check("全設備：単位の手前の欄（ポンプ性能 ＭＰａ）に値が入る", av && av.v === "0.70", JSON.stringify(av));
  await shot(ap, "all-equipment");
  await actx.close();

  check("画面のエラーなし", errors.length === 0, errors.slice(0, 3).join(" | "));
  await browser.close();
  server.close();
  const fail = results.filter((r) => !r.ok).length;
  console.log(`\n${results.length - fail}/${results.length} PASS`);
  process.exit(fail ? 1 : 0);
}
run().catch((e) => { console.error(e); server.close(); process.exit(1); });
