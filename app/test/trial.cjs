// 試用（2026-12-16）：仮の決定（docs/decisions-pending.md の A-2・B-2）を入れた状態で、点検者がスマホで1物件を最後まで仕上げる流れを
// 自動でたどり、操作の回数・時間・止まった所を記録する。データはすべて架空。
// 実行: node app/test/trial.cjs [出力フォルダ]   （既定 results/trial）
const { chromium, devices } = require("playwright");
const http = require("http");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { execFileSync } = require("child_process");

const ROOT = path.join(__dirname, "..");
const REPO = path.join(ROOT, "..");
const OUT = path.resolve(process.argv[2] || path.join(REPO, "results", "trial"));
fs.mkdirSync(OUT, { recursive: true });
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml" };
const server = http.createServer((req, res) => {
  let p = decodeURIComponent(req.url.split("?")[0]);
  if (p.endsWith("/")) p += "index.html";
  const f = path.join(ROOT, p);
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || f.includes(`${path.sep}test${path.sep}`)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "content-type": TYPES[path.extname(f)] || "application/octet-stream" });
  fs.createReadStream(f).pipe(res);
});

// ---------------------------------------------------------------- 記録
const log = { steps: [], sheets: [], findings: [], blockers: [] };
let taps = 0, typed = 0;
const note = (kind, text) => { log.findings.push({ kind, text }); console.log(`[${kind}] ${text}`); };
async function tap(loc) { taps++; await loc.click(); }
async function type(loc, s) { typed++; await loc.fill(s); }
const settle = (page) => page.waitForTimeout(70);

// ---------------------------------------------------------------- 架空の名簿 → 台帳（ledger_import.py）
function makeLedger() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "yego-trial-"));
  const roster = [
    "社員番号,氏名,住所,所属,電話,在籍,甲1 別,甲1 交付日,甲1 番号,甲1 知事,甲1 講習,乙6 交付日,乙6 番号,乙6 知事,乙6 講習,点検1種 交付日,点検1種 番号,点検1種 期限",
    "T01,試験 太郎,試験県試験市1-1,架空防災株式会社,00-0000-0001,在籍,甲,H31年3月18日,00211,試験県,R7年12月,,,,,R5年1月30日,100001,R10年3月31日",
    "T02,試験 花子,試験県試験市2-2,架空防災株式会社,00-0000-0002,在籍,,,,,,R3年5月10日,01234,架空県,R6年4月,R2年1月30日,100002,R7年3月31日",
    "T03,退職 次郎,,架空防災株式会社,,退職,,,,,,,,,,,,",
  ].join("\n");
  fs.writeFileSync(path.join(dir, "roster.csv"), Buffer.from(roster, "utf-8"));
  const map = { company: { name: "架空防災株式会社", tel: "000-0000-0000", address: "架空県架空市試験町4-5-6" },
    columns: { 社員番号: "id", 氏名: "name", 住所: "address", 所属: "company", 電話: "tel", 在籍: "active",
      "甲1 別": "qualifications.g_k1.class", "甲1 交付日": "qualifications.g_k1.issue_date", "甲1 番号": "qualifications.g_k1.issue_no",
      "甲1 知事": "qualifications.g_k1.governor", "甲1 講習": "qualifications.g_k1.course_ym",
      "乙6 交付日": "qualifications.g_o6.issue_date", "乙6 番号": "qualifications.g_o6.issue_no", "乙6 知事": "qualifications.g_o6.governor",
      "乙6 講習": "qualifications.g_o6.course_ym",
      "点検1種 交付日": "qualifications.k_d1.issue_date", "点検1種 番号": "qualifications.k_d1.issue_no", "点検1種 期限": "qualifications.k_d1.expiry" } };
  fs.writeFileSync(path.join(dir, "map.json"), JSON.stringify(map));
  const out = path.join(dir, "inspectors.json");
  const msg = execFileSync("python3", [path.join(REPO, "tools", "formkit", "ledger_import.py"), path.join(dir, "roster.csv"), "--map", path.join(dir, "map.json"), "-o", out]).toString();
  log.steps.push({ step: "名簿 → 台帳（ledger_import.py）", result: msg.split("\n").pop() || msg.trim().split("\n").slice(-1)[0] });
  return out;
}

// ---------------------------------------------------------------- 画面の操作
async function openSheet(page, base, pid, key) {
  await page.goto(`${base}#/p/${pid}`);
  await page.waitForSelector(".sheet");
  await page.goto(`${base}#/p/${pid}/s/${key}`);
  await page.waitForSelector(".panel");
}
async function openField(page, base, pid, key, id) {
  taps++;   // 帳票の上で欄を押す 1 回
  await page.goto(`${base}#/p/${pid}`);
  await page.waitForSelector(".sheet");
  await page.goto(`${base}#/p/${pid}/s/${key}?f=${id}`);
  await page.waitForSelector(`.editor[data-field="${id}"]`);
}
async function remaining(page) {
  const t = await page.locator(".bottom .pos .small").textContent().catch(() => "");
  const m = t.match(/残り (\d+)/);
  return m ? parseInt(m[1], 10) : 0;
}
async function chooseButton(page, label) { await tap(page.getByRole("button", { name: label, exact: true })); await settle(page); }
async function enterText(page, v) { await type(page.locator(".editor .inp").first(), v); await tap(page.getByRole("button", { name: "確定" })); await settle(page); }
async function enterToday(page) { await tap(page.getByRole("button", { name: "今日" })); await tap(page.getByRole("button", { name: "確定" })); await settle(page); }

/** 「次の残り」をたどって、残り（判定・必須・未確認の引き継ぎ）を全部片づける。答え方は人が普通にする形 */
async function clearRemaining(page, policy) {
  let guard = 0;
  while (guard++ < 600) {
    const n = await remaining(page);
    if (!n) return guard - 1;
    const empty = await page.locator(".panel-empty").count();
    if (empty) await tap(page.getByRole("button", { name: "残りの欄から始める" }));
    else await tap(page.getByRole("button", { name: "次の残り" }));
    await settle(page);
    const ed = page.locator(".editor");
    const id = await ed.getAttribute("data-field");
    if (await page.getByRole("button", { name: "このままでよい（確認）" }).count()) {
      await tap(page.getByRole("button", { name: "このままでよい（確認）" }));
    } else if (await ed.locator(".seg-btn").count()) {
      const opts = await ed.locator(".seg-btn").allTextContents();
      const want = (policy && policy(id, opts)) || (opts.includes("○") ? "○" : opts[0]);
      await tap(ed.locator(".seg-btn", { hasText: want }).first());
    } else if (await ed.getByRole("button", { name: "今日" }).count()) {
      await enterToday(page);
    } else if (await ed.locator(".inp").count()) {
      // 文字の欄（ルールで必須になった備考など）。入らなければ画面の理由を記録し、短い言い方で入れ直す（人も同じことをする）
      const label = await ed.locator(".ed-title").textContent();
      await enterText(page, (policy && policy(id, null)) || "不良内容の記入（試用）");
      if (await page.locator(`.editor[data-field="${id}"] .issues li`).count()) {
        const why = await page.locator(`.editor[data-field="${id}"] .issues li`).first().textContent();
        note("入らない", `${label}：「不良内容の記入（試用）」が入らない（${why}）→「変形」で入れ直した`);
        await enterText(page, "変形");
      }
    } else {
      note("詰まり", `残りの欄 ${id} の答え方が分からない`);
      return guard;
    }
    await settle(page);
  }
  note("詰まり", "残りが減らない（600 回で打ち切り）");
  return guard;
}

async function run() {
  const ledgerPath = makeLedger();
  await new Promise((r) => server.listen(0, r));
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ ...devices["iPhone 13"], acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("dialog", (d) => d.accept());
  const t0 = Date.now();
  const shot = (name) => page.screenshot({ path: path.join(OUT, name + ".png") });

  // 1. 台帳を取り込む
  await page.goto(base);
  await page.waitForSelector("main");
  await tap(page.getByRole("link", { name: /点検者台帳/ }));
  await page.setInputFiles("input[type=file]", ledgerPath); taps++;
  await page.waitForSelector("table.tbl");
  await shot("01-ledger");

  // 2. 物件を作る（消火器具・自動火災報知設備）
  await page.goto(base);
  await tap(page.getByRole("button", { name: "＋ 新しい物件" }));
  await type(page.getByLabel("物件名"), "試用ビル（架空）");
  await type(page.getByLabel("所在地"), "架空県架空市試用町1-2-3");
  for (const eq of ["消火器具", "自動火災報知設備"]) { taps++; await page.locator("dialog label.check", { hasText: eq }).locator("input").check(); }
  await tap(page.getByRole("button", { name: "作る" }));
  await page.waitForSelector(".sheet");
  const pid = (await page.evaluate(() => location.hash)).split("/")[2];
  const sheets = await page.evaluate(async (pid) => (await YegoStore.get(pid)).sheets.map((s) => ({ key: s.key, form: s.form_id })), pid);
  await shot("02-sheets");
  log.steps.push({ step: "物件の作成", result: `帳票 ${sheets.length} 枚：${sheets.map((s) => s.form).join("・")}` });

  const sheetRun = async (key, fn) => {
    const a = taps, b = typed, t = Date.now();
    await fn();
    const f = sheets.find((s) => s.key === key);
    const rec = { sheet: key, form: f && f.form, taps: taps - a, typed: typed - b, sec: Math.round((Date.now() - t) / 100) / 10 };
    log.sheets.push(rec);
    console.log(`  ${key}：押した ${rec.taps} 回・文字入力 ${rec.typed} 回`);
  };
  const key = (form) => sheets.find((s) => s.form === form).key;

  // 3. 点検票（消火器具その１）：点検日・点検者（まず期限切れの 花子 を選ぶ ＝ 仮 B-2 の確認）・判定
  await sheetRun(key("KOKUJI-01-1"), async () => {
    for (const id of ["inspect_from", "inspect_to"]) { await openField(page, base, pid, key("KOKUJI-01-1"), id); await enterToday(page); }
    await openField(page, base, pid, key("KOKUJI-01-1"), "inspector_name");
    await chooseButton(page, "試験 花子");
    await openSheet(page, base, pid, key("KOKUJI-01-1"));
    await clearRemaining(page);
  });
  // 4. 消火器管理票：12 本（粉末 9・強化液 3。5 本目は不良）
  await sheetRun(key("SHOKAKI-KANRI"), async () => {
    for (let i = 1; i <= 12; i++) {
      const k = key("SHOKAKI-KANRI");
      for (const [id, v] of [[`r${i}_no`, String(i)], [`r${i}_place`, `${Math.ceil(i / 4)}階 廊下${i}`], [`r${i}_kind`, i <= 9 ? "粉末" : "強化液"]]) {
        await openField(page, base, pid, k, id); await enterText(page, v);
      }
      await openField(page, base, pid, k, `r${i}_judge`);
      await chooseButton(page, i === 5 ? "×" : "○");
    }
  });
  // 5. その２：器種別集計表は仮 A-2 で管理票から入る（引き継ぎ）→ 判定と一緒に確認
  await sheetRun(key("KOKUJI-01-2"), async () => {
    await openSheet(page, base, pid, key("KOKUJI-01-2"));
    const sv = await page.evaluate(async (a) => (await YegoStore.get(a[0])).values[a[1]] || {}, [pid, key("KOKUJI-01-2")]);
    const got = ["sum1_name", "sum1_installed", "sum1_inspected", "sum1_passed", "sum2_name", "sum2_installed", "sum2_passed"].map((k) => sv[k] ? sv[k].v : "");
    log.steps.push({ step: "仮 A-2 器種別集計（管理票 12 本から）", result: got.join(" / ") });
    if (got.join(",") !== "粉末,9,9,8,強化液,3,3") note("仮 A-2", `集計が期待と違う：${got.join(",")}`);
    await shot("03-kokuji-01-2");
    await clearRemaining(page);
  });
  // 6. 自動火災報知設備：その１（点検日・点検者・判定）、その２・その３（判定）、別紙（3 区域）
  await sheetRun(key("KOKUJI-11-1"), async () => {
    for (const id of ["inspect_from", "inspect_to"]) { await openField(page, base, pid, key("KOKUJI-11-1"), id); await enterToday(page); }
    await openField(page, base, pid, key("KOKUJI-11-1"), "inspector_name");
    await chooseButton(page, "試験 太郎");
    await openSheet(page, base, pid, key("KOKUJI-11-1"));
    await clearRemaining(page);
  });
  for (const f of ["KOKUJI-11-2", "KOKUJI-11-3"]) await sheetRun(key(f), async () => { await openSheet(page, base, pid, key(f)); await clearRemaining(page); });
  await sheetRun(key("JIHOKAI-BESSHI"), async () => {
    const k = key("JIHOKAI-BESSHI");
    for (let z = 1; z <= 3; z++) {
      for (const [id, v] of [[`zone${z}_no`, String(z)], [`zone${z}_name`, `${z}階`], [`zone${z}_diff_spot`, String(4 + z)], [`zone${z}_photo_nonstor`, "2"]]) {
        await openField(page, base, pid, k, id); await enterText(page, v);
      }
    }
    await openSheet(page, base, pid, k);
    await clearRemaining(page);
    await shot("04-besshi");
  });
  // 7. 共通様式：様式第1（引き継ぎの確認・報告日）、第2（判定）、第3（点検者 1 行目）
  await sheetRun(key("BEKKI-1"), async () => {
    await openField(page, base, pid, key("BEKKI-1"), "report_date"); await enterToday(page);
    await openSheet(page, base, pid, key("BEKKI-1")); await clearRemaining(page);
  });
  await sheetRun(key("BEKKI-2"), async () => { await openSheet(page, base, pid, key("BEKKI-2")); await clearRemaining(page); });
  await sheetRun(key("BEKKI-3"), async () => {
    await openField(page, base, pid, key("BEKKI-3"), "b1_inspector_name");
    await chooseButton(page, "試験 花子");
    await openSheet(page, base, pid, key("BEKKI-3"));
    await shot("05-bekki-3");
    await clearRemaining(page);
  });
  // 残りが残っている帳票（引き継ぎ・ルールで必須になった欄）を片づける
  for (const s of sheets) { await openSheet(page, base, pid, s.key); const n = await remaining(page); if (n) { note("残り", `${s.form} に残り ${n}（片づける）`); await clearRemaining(page); } }

  // 8. S5：仮 B-2 で止まるはず（花子の点検資格者の期限 R7年3月31日 ＜ 点検日）
  await page.goto(`${base}#/p/${pid}/share`);
  await page.waitForSelector(".tbl");
  const blk1 = await page.locator(".block:not(.prov) li").allTextContents();
  log.blockers.push({ when: "1 回目（花子を選んだまま）", items: blk1 });
  await shot("06-s5-blocked");
  if (!blk1.some((b) => b.includes("仮 B-2") && b.includes("試験 花子"))) note("仮 B-2", "期限切れの点検者で止まらなかった");

  // 9. 点検者を 太郎 に替えて、引き継ぎを確認し直す
  await sheetRun(key("KOKUJI-01-1") + "（点検者の替え）", async () => {
    await openField(page, base, pid, key("KOKUJI-01-1"), "inspector_name"); await chooseButton(page, "試験 太郎");
  });
  await sheetRun(key("BEKKI-3") + "（点検者の替え）", async () => {
    await openField(page, base, pid, key("BEKKI-3"), "b1_inspector_name"); await chooseButton(page, "試験 太郎");
    await openSheet(page, base, pid, key("BEKKI-3")); await clearRemaining(page);
  });
  await page.goto(`${base}#/p/${pid}/share`);
  await page.waitForSelector(".tbl");
  const blk2 = await page.locator(".block:not(.prov) li").allTextContents();
  log.blockers.push({ when: "2 回目（太郎に替えた後）", items: blk2 });

  // 10. 完了して PDF
  let pdfInfo = null;
  if (!blk2.length) {
    const ack = page.locator("#ack");
    if (await ack.count()) { taps++; await ack.check(); }
    const [dl] = await Promise.all([page.waitForEvent("download"), tap(page.getByRole("button", { name: "完了にして PDF を作る" }))]);
    const pdf = path.join(OUT, "trial.pdf");
    await dl.saveAs(pdf);
    pdfInfo = await page.locator("[data-pdf=report]").textContent();
    const links = await page.locator("[data-pdf=links]").textContent().catch(() => "");
    log.steps.push({ step: "完了・PDF", result: `${pdfInfo}・${links}` });
    await shot("07-s5-done");
    try {
      execFileSync("pdftoppm", ["-png", "-r", "60", pdf, path.join(OUT, "page")]);
    } catch (e) { note("PDF", "ページ画像を作れなかった：" + e.message); }
    fs.unlinkSync(pdf);   // PDF 本体は残さない（画像で確認。架空データでも重いため）
  } else note("完了できない", blk2.join(" / "));

  log.total = { taps, typed, sec: Math.round((Date.now() - t0) / 1000), errors };
  const spec = await page.evaluate(async (pid) => YegoApp.exportSpec(await YegoStore.get(pid)), pid);
  log.fields_with_value = spec.sheets.reduce((a, s) => a + Object.keys(s.data).length, 0);
  log.states = spec.sheets.reduce((a, s) => { for (const v of Object.values(s.field_states)) a[v] = (a[v] || 0) + 1; return a; }, {});
  fs.writeFileSync(path.join(OUT, "trial-log.json"), JSON.stringify(log, null, 1));
  // 見本（app/demo）用：仕上がった物件と架空の台帳を書き出す（EXPORT_DEMO=<フォルダ> のときだけ）
  if (process.env.EXPORT_DEMO) {
    fs.writeFileSync(path.join(process.env.EXPORT_DEMO, "demo-property.json"), JSON.stringify(spec));
    fs.copyFileSync(ledgerPath, path.join(process.env.EXPORT_DEMO, "demo-ledger.json"));
  }
  console.log(JSON.stringify(log.total), "値の入った欄", log.fields_with_value, JSON.stringify(log.states));
  await browser.close();
  server.close();
}
run().catch((e) => { console.error(e); server.close(); process.exit(1); });
