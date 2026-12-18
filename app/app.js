/*
 * yEgo 現場アプリ（S1〜S5）。操作設計は design/ui-design-v1.md・v2.md（もち）に従う。
 * 設計に無い・食い違う点は勝手に決めず、docs/app/README.md の「design への確認事項」と円卓に残している。
 *
 *   S1 物件一覧 → S2 帳票一覧 → S3 点検入力 → S4 確認プレビュー → S5 共有・保存
 *   ルーティングは URL の # 以降：#/ ・ #/p/<物件> ・ #/p/<物件>/s/<シート> ・ …/preview ・ #/p/<物件>/share
 */
(function () {
  "use strict";
  const C = YegoCore, R = YegoRender, S = YegoStore;
  const $app = document.getElementById("app");
  let FORMS = null, FONT = null, FONT_BYTES = null;
  // 点検者台帳（バトン 3(b)）。個人情報なので端末の中（IndexedDB の settings）だけに置き、リポジトリにも送り先にも出さない
  let LEDGERS = {};
  const formCache = new Map();
  /** 様式。台帳があれば、点検者の氏名欄の選べる値を台帳の在籍者にしたもの（formkit.apply_ledgers と同じ） */
  const formById = (id) => {
    if (!formCache.has(id)) {
      const f = FORMS.forms.find((x) => x.form_id === id);
      formCache.set(id, f ? C.applyLedgers(f, {}, LEDGERS).form : f);
    }
    return formCache.get(id);
  };
  const hasLedger = () => !!LEDGERS.inspectors;
  async function setLedger(led) {
    if (led) { await S.putSetting("ledger.inspectors", led); LEDGERS = { inspectors: led }; }
    else { await S.delSetting("ledger.inspectors"); LEDGERS = {}; }
    formCache.clear();
  }
  /**
   * 台帳の値を「引き継ぎ（未確認）」として空欄に置く。会社の欄は常に、点検者の欄は氏名が選ばれたときだけ。
   * 氏名を選び直したら、前の人の値で未確認のまま残っている欄は消してから置き直す（確認・入力した値は消さない）。
   */
  function fillFromLedger(p, key, form) {
    if (!hasLedger()) return 0;
    const sv = sheetVals(p, key);
    let n = 0;
    for (const f of form.fields) {
      if (!f.from_ledger || !sv[f.id] || sv[f.id].state !== "引き継ぎ") continue;
      const fresh = C.applyLedgers(form, { ...plainValues(p, key), [f.id]: "" }, LEDGERS).data[f.id] || "";
      if (fresh !== sv[f.id].v) { delete sv[f.id]; n++; }
    }
    const r = C.applyLedgers(form, plainValues(p, key), LEDGERS);
    for (const id of r.info.filled) { sv[id] = { v: r.data[id], state: "引き継ぎ" }; n++; }
    return n;
  }

  // ------------------------------------------------------------ 表示名（design v2 §4：用途名＋様式名で呼ぶ。番号だけで呼ばない）
  function shortName(form) {
    let t = form.title.replace("消防用設備等（特殊消防用設備等）", "");
    const m = form.form_id.match(/^BEKKI-(\d+)$/);
    if (m) t += `（様式第${m[1]}）`;
    return t;
  }
  const EQUIP_FORMS = () => {
    const groups = { 共通様式: [] };
    for (const f of FORMS.forms) {
      const k = f.equipment || "共通様式";
      (groups[k] = groups[k] || []).push(f);
    }
    return groups;
  };
  const isLedger = (form) => !!(form.sheet_counter || form.repeat);

  // ------------------------------------------------------------ 小道具
  function h(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (k === "class") e.className = v;
      else if (k === "html") e.innerHTML = v;
      else e.setAttribute(k, v === true ? "" : v);
    }
    for (const k of kids.flat()) if (k !== null && k !== undefined && k !== false) e.append(k.nodeType ? k : String(k));
    return e;
  }
  const badge = (label, cls) => h("span", { class: "badge " + cls }, label);
  const STATE_CLS = { 未入力: "st-none", 引き継ぎ: "st-carried", 確認済み: "st-confirmed", 入力済み: "st-entered", 変更済み: "st-changed" };
  const go = (hash) => { location.hash = hash; };
  function toast(msg) {
    const t = h("div", { class: "toast", role: "status" }, msg);
    document.body.append(t);
    setTimeout(() => t.remove(), 2600);
  }
  function syncBadge() {
    return S.persistent() ? badge("端末内に保存（同期先なし）", "sync-local") : badge("保存されません（この端末では保存できない設定）", "sync-warn");
  }
  function header(title, back, extra) {
    return h("header", { class: "bar" },
      back ? h("a", { class: "back", href: back, "aria-label": "戻る" }, "‹ 戻る") : h("span", { class: "brand" }, "yEgo"),
      h("h1", {}, title), h("div", { class: "bar-right" }, extra || "", syncBadge()));
  }

  // ------------------------------------------------------------ 値・状態・集計
  const sheetVals = (p, key) => (p.values[key] = p.values[key] || {});
  const plainValues = (p, key) => Object.fromEntries(Object.entries(sheetVals(p, key)).map(([k, x]) => [k, x.v]));
  /** 画面に描く値：入力した値に、自動集計の欄（合計行など）の計算値を加えたもの（PDF と同じ） */
  const shownValues = (p, key, form) => { const v = plainValues(p, key); return { ...v, ...C.computedValues(form, v).values }; };
  const stateOf = (p, key, id) => (sheetVals(p, key)[id] ? sheetVals(p, key)[id].state : "未入力");

  /** シートの集計。残り＝判定欄の未入力＋連動ルールで必須の未入力＋引き継ぎのまま未確認（design v2 §5「未入力＋未確認」） */
  function sheetSummary(p, sh) {
    const form = formById(sh.form_id);
    const vals = plainValues(p, sh.key);
    const ev = C.evaluateRules(form, vals);
    const required = new Set(ev.rule_issues.map((i) => i.field).filter(Boolean));
    let carried = 0, todo = new Set();
    // 行のある帳票（管理票の r1_…、別紙の zone1_…）は、何か書いた行の判定だけを残りに数える（使わない行を埋めさせない。試用で判明）
    const rowOf = (id) => { const m = id.match(/^((?:r|zone)\d+)_/); return m ? m[1] : null; };
    const usedRows = new Set(Object.keys(vals).filter((k) => vals[k] && rowOf(k)).map(rowOf));
    for (const f of form.fields) {
      const st = stateOf(p, sh.key, f.id);
      if (st === "引き継ぎ") { carried++; todo.add(f.id); }
      if (f.judgment && !vals[f.id] && (!rowOf(f.id) || usedRows.has(rowOf(f.id)))) todo.add(f.id);
    }
    for (const id of required) todo.add(id);
    const unconfirmedCoord = form.fields.filter((f) => f.coord_status !== "確定" || !f.rect).length;
    const warnings = form.fields.filter((f) => f.layout && f.layout.warning).length;
    let usable = "利用可", reason = "";
    if (sh.version !== form.version) { usable = "判定保留"; reason = `定義の版が違う（物件 v${sh.version}／アプリ v${form.version}）`; }
    else if (unconfirmedCoord) { usable = "判定保留"; reason = `座標未確定の欄 ${unconfirmedCoord}（その欄は入力できない）`; }
    else if (warnings) { usable = "判定保留"; reason = `配置を決められない欄 ${warnings}`; }
    return { form, ev, todo, carried, usable, reason, filled: Object.keys(vals).length };
  }

  function setValue(p, key, id, v, state) {
    const sv = sheetVals(p, key);
    const prev = sv[id] || null;
    let next = null;
    if (v !== "" && v !== null && v !== undefined) {
      let st = state;
      if (!st) st = prev && (prev.state === "引き継ぎ" || prev.state === "確認済み" || prev.state === "変更済み") && prev.v !== v ? "変更済み" : (prev && prev.v === v ? prev.state : "入力済み");
      next = { v, state: st };
    }
    if (JSON.stringify(prev) === JSON.stringify(next)) return false;
    if (next) sv[id] = next; else delete sv[id];
    p.history.push({ t: new Date().toISOString(), sheet: key, field: id, from: prev, to: next });
    p.status = "入力中";
    return true;
  }
  function undo(p) {
    const last = p.history.pop();
    if (!last) return null;
    const sv = sheetVals(p, last.sheet);
    if (last.from) sv[last.field] = last.from; else delete sv[last.field];
    return last;
  }

  // ------------------------------------------------------------ S1 物件一覧
  async function s1() {
    const all = (await S.all()).sort((a, b) => (b.updated || "").localeCompare(a.updated || ""));
    const q = h("input", { type: "search", class: "search", placeholder: "物件名・住所で探す", "aria-label": "物件を探す" });
    const list = h("div", { class: "cards" });
    const draw = () => {
      list.replaceChildren();
      const term = q.value.trim();
      const hits = all.filter((p) => !term || (p.name + " " + (p.address || "")).includes(term));
      if (!hits.length) list.append(h("p", { class: "empty" }, all.length ? "見つかりません" : "物件がまだありません。「新しい物件」から始めます"));
      for (const p of hits) {
        const st = statusBadge(p);
        list.append(h("a", { class: "card", href: `#/p/${p.id}` }, h("div", { class: "card-top" }, st),
          h("div", { class: "card-title" }, p.name), h("div", { class: "card-sub" }, p.address || ""),
          h("div", { class: "card-sub" }, `帳票 ${p.sheets.length} 枚・更新 ${(p.updated || "").slice(0, 16).replace("T", " ")}`)));
      }
    };
    q.addEventListener("input", draw);
    draw();
    $app.replaceChildren(header("物件一覧"), h("main", { class: "wrap" }, provBadge(),
      h("div", { class: "row" }, q, h("button", { class: "btn primary", onclick: newProperty }, "＋ 新しい物件")), list,
      h("div", { class: "row" }, h("a", { class: "btn", href: "#/office" }, "整理・製本（社内）"), h("a", { class: "btn", href: "#/ledger" }, hasLedger() ? `点検者台帳（${(LEDGERS.inspectors.inspectors || []).filter((x) => x.active !== false).length} 人）` : "点検者台帳（未登録）"))));
  }

  function newProperty() {
    const groups = EQUIP_FORMS();
    const name = h("input", { class: "inp", placeholder: "物件名", required: true, "aria-label": "物件名" });
    const addr = h("input", { class: "inp", placeholder: "所在地", "aria-label": "所在地" });
    const checks = Object.keys(groups).map((g) => h("label", { class: "check" },
      h("input", { type: "checkbox", value: g, checked: g === "共通様式" ? true : null, disabled: g === "共通様式" ? true : null }),
      ` ${g}（${groups[g].map(shortName).join("・")}）`));
    const dlg = h("dialog", { class: "dlg" }, h("form", { method: "dialog" },
      h("h2", {}, "新しい物件"), name, addr, h("p", { class: "hint" }, "点検する設備を選びます（共通様式は必ず入ります）"), ...checks,
      h("div", { class: "row end" }, h("button", { class: "btn", value: "cancel" }, "やめる"),
        h("button", { class: "btn primary", value: "ok" }, "作る"))));
    document.body.append(dlg);
    dlg.addEventListener("close", async () => {
      dlg.remove();
      if (dlg.returnValue !== "ok" || !name.value.trim()) return;
      const chosen = checks.map((c) => c.querySelector("input")).filter((i) => i.checked).map((i) => i.value);
      const p = { id: S.newId(), name: name.value.trim(), address: addr.value.trim(), created: new Date().toISOString(),
        status: "入力中", sheets: [], values: {}, history: [] };
      for (const g of chosen) for (const f of groups[g]) addSheet(p, f);
      // 様式第1 の設備リストは物件の設備構成から作る（固定・自動。台帳の値として「引き継ぎ」で置き、点検者が確認する）
      // 「配線」（別記様式第26 配線点検票）は設備ではなく、設備ごとの配線の点検票。様式第1 の設備リストには入れない
      const eq = chosen.filter((g) => g !== "共通様式" && g !== "配線");
      const cover = p.sheets.find((s) => s.form_id === "BEKKI-1");
      if (cover && eq.length) sheetVals(p, cover.key).equipment_rows = { v: eq.join("\n"), state: "引き継ぎ" };
      if (cover && p.name) sheetVals(p, cover.key).site_name = { v: p.name, state: "引き継ぎ" };
      if (cover && p.address) sheetVals(p, cover.key).site_address = { v: p.address, state: "引き継ぎ" };
      for (const sh of p.sheets) fillFromLedger(p, sh.key, formById(sh.form_id));
      await S.put(p);
      go(`#/p/${p.id}`);
    });
    dlg.showModal();
  }

  function addSheet(p, form) {
    const same = p.sheets.filter((s) => s.form_id === form.form_id).length;
    const key = form.form_id.toLowerCase() + (same ? "-" + (same + 1) : "");
    p.sheets.push({ key, form_id: form.form_id, version: form.version, series: isLedger(form) ? form.form_id : null });
    return key;
  }

  // ------------------------------------------------------------ S2 帳票一覧
  async function s2(pid) {
    const p = await S.get(pid);
    if (!p) return go("#/");
    await syncLedger(p);
    const list = h("div", { class: "sheets" });
    let lastEq = null;
    const seriesN = {};
    for (const sh of p.sheets) if (sh.series) seriesN[sh.series] = (seriesN[sh.series] || 0) + 1;
    const seriesI = {};
    for (const sh of p.sheets) {
      const sm = sheetSummary(p, sh);
      const eq = sm.form.equipment || "共通様式";
      if (eq !== lastEq) { list.append(h("h2", { class: "group" }, eq)); lastEq = eq; }
      let counter = "";
      if (sh.series) { seriesI[sh.series] = (seriesI[sh.series] || 0) + 1; counter = `（${seriesI[sh.series]}/${seriesN[sh.series]}）`; }
      const usableCls = sm.usable === "利用可" ? "ok" : sm.usable === "判定保留" ? "hold" : "stop";
      const j = sm.ev.judgments;
      list.append(h("div", { class: "sheet" },
        h("div", { class: "card-top" }, badge(sm.usable, "use-" + usableCls), badge(sm.form.kind, "kind"),
          sm.todo.size ? badge(`残り ${sm.todo.size}`, "todo") : badge("残りなし", "done")),
        h("div", { class: "card-title" }, shortName(sm.form) + counter),
        sm.reason ? h("div", { class: "reason" }, sm.reason) : null,
        h("div", { class: "card-sub" }, `判定 合格 ${j["合格"]}・不良 ${j["不良"]}・該当なし ${j["該当なし"]}・要確認 ${j["要確認"]}・未確認 ${j["未確認"]}・未入力 ${j["未入力"]}`),
        sm.ev.rule_issues.length ? h("div", { class: "reason" }, `連動ルール ${sm.ev.rule_issues.length} 件：${sm.ev.rule_issues[0].reason}`) : null,
        h("details", { class: "meta" }, h("summary", {}, "定義"), `${sm.form.form_id} v${sm.form.version}・${sm.form.legal_basis || ""}・系統：${sm.form.lineage.slice(0, 60)}…`),
        h("div", { class: "row" },
          h("a", { class: "btn primary" + (sm.usable === "利用可" ? "" : " disabled"), href: sm.usable === "利用可" ? `#/p/${p.id}/s/${sh.key}` : null,
            "aria-disabled": sm.usable === "利用可" ? null : "true" }, "入力"),
          h("a", { class: "btn", href: `#/p/${p.id}/s/${sh.key}/preview` }, "プレビュー"),
          sh.series ? h("button", { class: "btn", onclick: async () => { addSheet(p, sm.form); await S.put(p); s2(pid); } }, "＋ シートを足す") : null)));
    }
    const imp = h("input", { type: "file", accept: "application/json,.json", class: "hidden", onchange: (e) => importLedger(p, e.target.files[0]) });
    $app.replaceChildren(header(p.name, "#/"), h("main", { class: "wrap" },
      h("div", { class: "row" },
        h("button", { class: "btn", onclick: () => imp.click() }, "台帳・前回の値を取り込む"), imp,
        h("a", { class: "btn primary", href: `#/p/${p.id}/share` }, "共有・保存へ"),
        h("button", { class: "btn danger", onclick: async () => { if (confirm(`「${p.name}」を端末から消します。元に戻せません。`)) { await S.remove(p.id); go("#/"); } } }, "物件を消す")),
      list));
  }

  /** 台帳・前回の値の取り込み。値は「引き継ぎ（未確認）」で入る。入れられない値は黙って捨てず一覧で示す */
  async function importLedger(p, file) {
    if (!file) return;
    let data;
    try { data = JSON.parse(await file.text()); } catch (e) { return alert("JSON として読めません：" + e.message); }
    const sheets = data.sheets || [];
    const rejected = [];
    let n = 0;
    for (const s of sheets) {
      const form = formById(s.form_id);
      if (!form) { rejected.push(`${s.form_id}：アプリに無い様式（取り込まない）`); continue; }
      let sh = p.sheets.find((x) => x.key === s.key && x.form_id === s.form_id) || p.sheets.find((x) => x.form_id === s.form_id && !Object.keys(sheetVals(p, x.key)).length);
      if (!sh) { addSheet(p, form); sh = p.sheets[p.sheets.length - 1]; }
      for (const [id, raw] of Object.entries(s.data || s.values || {})) {
        const f = form.fields.find((x) => x.id === id);
        const v = raw === null || raw === undefined ? "" : String(raw);
        if (!f) { rejected.push(`${shortName(form)} ${id}：定義に無い欄`); continue; }
        if (!v) continue;
        const iss = C.planField(FONT, f, v).issues;
        if (iss.length) { rejected.push(`${shortName(form)} ${f.label}「${v}」：${iss[0].msg}`); continue; }
        sheetVals(p, sh.key)[id] = { v, state: "引き継ぎ" };
        n++;
      }
    }
    await S.put(p);
    alert(`${n} 件を「引き継ぎ（未確認）」として取り込みました。` + (rejected.length ? `\n\n取り込めなかったもの ${rejected.length} 件：\n` + rejected.slice(0, 20).join("\n") : ""));
    s2(p.id);
  }

  // ------------------------------------------------------------ S3 点検入力
  let zoom = 1;
  async function s3(pid, key, focusId) {
    const p = await S.get(pid);
    const sh = p && p.sheets.find((s) => s.key === key);
    if (!sh) return go(`#/p/${pid}`);
    const form = formById(sh.form_id);
    if (fillFromLedger(p, key, form) + fillKanriSummary(p)) await S.put(p);
    const order = form.fields.filter((f) => f.rect && f.coord_status === "確定")
      .sort((a, b) => (b.rect[3] - a.rect[3]) || (a.rect[0] - b.rect[0]));
    let cur = focusId && order.find((f) => f.id === focusId) ? focusId : null;

    const stage = h("div", { class: "stage" });
    const panel = h("section", { class: "panel", "aria-live": "polite" });
    const bottom = h("nav", { class: "bottom" });
    let boxes = {};

    function states() {
      const out = {};
      for (const f of order) out[f.id] = STATE_CLS[stateOf(p, key, f.id)].slice(3);
      return out;
    }
    function drawPage() {
      const svg = R.pageSvg(form);
      const vals = shownValues(p, key, form);
      for (const f of order) if (vals[f.id]) R.drawValue(svg, form, FONT, f, vals[f.id]);
      boxes = R.fieldBoxes(svg, form, states(), (id) => pick(id));
      const sm = sheetSummary(p, sh);
      for (const id of sm.todo) if (boxes[id]) boxes[id].classList.add("todo");
      if (cur && boxes[cur]) boxes[cur].classList.add("sel");
      svg.style.width = (zoom * 100) + "%";
      stage.replaceChildren(svg);
      return sm;
    }
    function drawBottom(sm) {
      const idx = cur ? order.findIndex((f) => f.id === cur) : -1;
      bottom.replaceChildren(
        h("button", { class: "btn", onclick: () => move(-1), disabled: idx <= 0 ? true : null }, "‹ 前へ"),
        h("div", { class: "pos" }, idx >= 0 ? `${idx + 1}/${order.length}` : `${order.length} 欄`, h("br"), h("span", { class: "small" }, `残り ${sm.todo.size}`)),
        h("button", { class: "btn", onclick: doUndo, disabled: p.history.length ? null : true }, "元に戻す"),
        h("button", { class: "btn", onclick: nextTodo, disabled: sm.todo.size ? null : true }, "次の残り"),
        h("button", { class: "btn primary", onclick: () => move(1), disabled: idx >= order.length - 1 ? true : null }, "次へ ›"));
    }
    function refresh() {
      const sm = drawPage();
      drawBottom(sm);
      drawPanel(sm);
    }
    // 保存のたびに台帳の値を合わせ直す（氏名を「元に戻す」「消す」で変えたときも、前の人の未確認の値を残さない）
    async function save() { fillFromLedger(p, key, form); await S.put(p); }
    function pick(id) {
      cur = id;
      history.replaceState(null, "", `#/p/${pid}/s/${key}?f=${encodeURIComponent(id)}`);
      refresh();
      const b = boxes[id];
      if (b && b.scrollIntoView) b.scrollIntoView({ block: "center", inline: "center", behavior: "smooth" });
    }
    function move(d) {
      const idx = cur ? order.findIndex((f) => f.id === cur) : -1;
      const n = Math.min(order.length - 1, Math.max(0, idx + d));
      pick(order[n].id);
    }
    function nextTodo() {
      const sm = sheetSummary(p, sh);
      const idx = cur ? order.findIndex((f) => f.id === cur) : -1;
      const rest = order.slice(idx + 1).concat(order.slice(0, idx + 1)).find((f) => sm.todo.has(f.id));
      if (rest) pick(rest.id);
    }
    async function doUndo() {
      const last = undo(p);
      if (!last) return;
      await save();
      toast(`元に戻しました：${(form.fields.find((f) => f.id === last.field) || {}).label || last.field}`);
      if (last.sheet === key) pick(last.field); else refresh();
    }
    async function commit(f, v) {
      const iss = C.planField(FONT, f, v).issues;
      if (iss.length) return iss;
      if (setValue(p, key, f.id, v)) {
        // 点検者の氏名を選んだら、その人の台帳の値（住所・資格など）を引き継ぎとして置く
        if (f.allowed_from && fillFromLedger(p, key, form)) toast("点検者台帳の値を「引き継ぎ」として置きました。1 欄ずつ確認してください");
        await save();
      }
      refresh();
      return [];
    }

    function drawPanel(sm) {
      if (!cur) {
        panel.replaceChildren(h("div", { class: "panel-empty" },
          h("p", {}, "帳票の欄を押すと、ここで入力できます。"),
          h("p", { class: "hint" }, "色の意味："), legend(),
          h("button", { class: "btn primary", onclick: nextTodo, disabled: sm.todo.size ? null : true }, "残りの欄から始める")));
        return;
      }
      const f = form.fields.find((x) => x.id === cur);
      panel.replaceChildren(editor(f, sm));
    }

    function editor(f, sm) {
      const entry = sheetVals(p, key)[f.id];
      const st = entry ? entry.state : "未入力";
      const v0 = entry ? entry.v : "";
      const msgs = h("ul", { class: "issues" });
      const reasons = sm.ev.rule_issues.filter((i) => i.field === f.id);
      const showIssues = (iss) => msgs.replaceChildren(...iss.map((i) => h("li", {}, (i.part ? { year: "年：", month: "月：", day: "日：" }[i.part] : "") + i.msg)));
      const auto = C.computedField(form, f.id);
      const head = h("div", { class: "ed-head" },
        h("div", { class: "ed-title" }, f.label || f.id),
        h("div", { class: "row tight" }, auto ? badge("自動計算", "state st-confirmed") : badge(st, "state " + STATE_CLS[st]), badge(f.input_type, "kind"),
          badge(f.layer === "L2" ? "台帳の値" : "今回の点検", "kind"), f.unit ? badge(f.unit, "kind") : null),
        reasons.length ? h("div", { class: "rule" }, ...reasons.map((r) => h("div", {}, "⚠ " + r.reason))) : null);
      const body = h("div", { class: "ed-body" });
      const actions = h("div", { class: "row" });
      const tryCommit = async (v) => {
        const iss = await commit(f, v);
        if (iss.length) { showIssues(iss); return false; }
        return true;
      };
      const lay = f.layout || { kind: "plain" };

      if (auto) {
        // 自動集計の欄（合計行）：入力させず、計算した値を見せる（PDF も同じ値を描く）
        const cv = shownValues(p, key, form)[f.id];
        body.append(h("p", {}, "この欄は自動で計算します（", auto.reason, "）。"),
          h("p", { class: "big" }, "いまの合計：", h("b", {}, cv || "空欄（数の入った行が無い）")));
        actions.append(h("button", { class: "btn primary", onclick: () => move(1) }, "次へ"));
      } else if (f.allowed_from && !(f.allowed || []).length) {
        // 点検者の氏名は台帳から選ぶ（自由入力にしない）。台帳が無いうちは入れられない（判定保留）
        body.append(h("p", {}, "点検者は点検者台帳から選びます。この端末にはまだ台帳がありません。"),
          h("p", { class: "small" }, "台帳を取り込むまで、この欄は保留です（PDF には入りません）。"));
        actions.append(h("a", { class: "btn primary", href: "#/ledger" }, "点検者台帳へ"));
      } else if ((f.input_type === "記号" || f.input_type === "選択式") && (f.allowed || []).length) {
        const opts = h("div", { class: "seg" + ((f.allowed || []).length > 6 ? " seg-list" : "") });
        for (const a of f.allowed) {
          opts.append(h("button", { class: "seg-btn" + (v0 === a ? " on" : ""), "aria-pressed": v0 === a ? "true" : "false",
            onclick: async () => { if (await tryCommit(a) && f.judgment) move(1); } }, a));
        }
        body.append(opts);
        if (f.allowed_count) {
          const circ = f.allowed_count.form === "circled";
          const num = h("input", { class: "inp num", inputmode: "numeric", pattern: "[0-9]*", "aria-label": "本数",
            value: C.countValue(f, v0) || "", placeholder: `${f.allowed_count.min || 1}〜${f.allowed_count.max}` });
          body.append(h("div", { class: "count" },
            h("label", {}, circ ? "不良の本数（丸数字で記入されます）" : "不良の個数", num),
            h("button", { class: "btn primary", onclick: async () => {
              const n = parseInt(num.value, 10);
              if (!(n >= (f.allowed_count.min || 1) && n <= f.allowed_count.max)) return showIssues([{ msg: `${f.allowed_count.min || 1}〜${f.allowed_count.max} の数を入れてください` }]);
              const v = circ ? C.toCircled(n) : String(n);
              if (!v) return showIssues([{ msg: "丸数字は 50 までです（51 以上の書き方は未決）" }]);
              if (await tryCommit(v)) move(1);
            } }, "入れる")));
        }
      } else if (lay.kind === "options") {
        // 印字された選択肢に○を付ける欄（その2 の「内容」など）。複数を選べる。値は「差動・定温」の形（印字の順）
        const toks = lay.tokens.map((t) => t.text);
        const sel = new Set((v0 && C.matchOptions(lay.tokens, v0) || []).map((t) => t.text));
        const opts = h("div", { class: "seg" });
        for (const t of toks) {
          const b = h("button", { class: "seg-btn" + (sel.has(t) ? " on" : ""), "aria-pressed": sel.has(t) ? "true" : "false", onclick: () => {
            if (sel.has(t)) sel.delete(t); else sel.add(t);
            b.classList.toggle("on", sel.has(t));
            b.setAttribute("aria-pressed", sel.has(t) ? "true" : "false");
          } }, t);
          opts.append(b);
        }
        body.append(h("p", { class: "small" }, "該当するものを選ぶ（複数可）。帳票では印字に○が付きます。"), opts);
        actions.append(h("button", { class: "btn primary", onclick: async () => {
          if (await tryCommit(toks.filter((t) => sel.has(t)).join("・"))) move(1);
        } }, "確定"));
      } else if (f.input_type === "日付" && lay.kind === "slots" && lay.slots[0].part) {
        const parts = lay.slots.map((s) => s.part);
        const cur3 = (v0 && C.splitParts(v0, parts)) || parts.map(() => "");
        const labels = { year: "年", month: "月", day: "日" };
        const ins = parts.map((pt, i) => h("input", { class: "inp part", value: cur3[i], inputmode: pt === "year" ? "text" : "numeric", "aria-label": labels[pt] }));
        body.append(h("div", { class: "date" }, ...parts.map((pt, i) => h("label", {}, ins[i], labels[pt]))));
        const today = new Date();
        actions.append(h("button", { class: "btn", onclick: () => {
          const t = { year: String(today.getFullYear()), month: String(today.getMonth() + 1), day: String(today.getDate()) };
          parts.forEach((pt, i) => { ins[i].value = t[pt]; });
        } }, "今日"));
        actions.append(h("button", { class: "btn primary", onclick: async () => {
          const vals = ins.map((i) => i.value.trim());
          const v = vals.every((x) => !x) ? "" : parts.map((pt, i) => vals[i] + labels[pt]).join("");
          if (await tryCommit(v)) move(1);
        } }, "確定"));
      } else {
        const multi = f.multiline;
        const input = multi ? h("textarea", { class: "inp", rows: Math.min(6, (C.fcap(f).max_lines || 4)), "aria-label": f.label }) :
          h("input", { class: "inp", inputmode: f.input_type === "数値" ? "decimal" : "text", "aria-label": f.label });
        input.value = v0;
        const gauge = h("div", { class: "gauge" }, h("div", { class: "gauge-bar" }), h("span", { class: "gauge-txt" }));
        const upd = () => {
          const iss = C.planField(FONT, f, input.value).issues;
          showIssues(iss);
          // 容量ゲージ（design v2 §5）：欄の幅のうち、いちばん長い行が使う割合と行数
          const r = (lay.kind === "below" ? lay.rect : lay.kind === "slots" ? lay.slots[0].rect : f.rect);
          const pad = lay.kind === "slots" ? lay.slots[0].pad : C.fpad(f);
          const avail = r[2] - r[0] - 2 * pad;
          const lines = input.value.split("\n");
          const widest = Math.max(...lines.map((l) => FONT.width(l, C.fsize(f))));
          const pct = Math.round((widest / avail) * 100);
          const ml = C.fcap(f).max_lines || (multi ? Math.floor((r[3] - r[1] - C.fsize(f)) / C.flead(f)) + 1 : 1);
          gauge.firstChild.style.width = Math.min(100, pct) + "%";
          gauge.classList.toggle("over", pct > 100 || lines.length > ml);
          gauge.lastChild.textContent = `幅 ${pct}%・${lines.length}/${ml} 行`;
        };
        input.addEventListener("input", upd);
        body.append(input, gauge);
        upd();
        actions.append(h("button", { class: "btn primary", onclick: async () => { if (await tryCommit(input.value)) move(1); } }, "確定"));
        setTimeout(() => { if (window.matchMedia("(min-width: 900px)").matches) input.focus(); }, 0);
      }
      if (st === "引き継ぎ") {
        actions.prepend(h("button", { class: "btn ok", onclick: async () => {
          if (setValue(p, key, f.id, v0, "確認済み")) await save();
          move(1);
        } }, "このままでよい（確認）"));
      }
      if (entry) actions.append(h("button", { class: "btn", onclick: async () => { if (setValue(p, key, f.id, "")) await save(); refresh(); } }, "消す"));
      return h("div", { class: "editor", "data-field": f.id }, head, body, msgs, actions,
        v0 ? h("div", { class: "small" }, "いまの値：", h("b", {}, v0.replace(/\n/g, " ／ "))) : null);
    }

    function legend() {
      return h("div", { class: "legend" }, ...["未入力", "引き継ぎ", "確認済み", "入力済み", "変更済み"].map((s) =>
        h("span", { class: "lg " + STATE_CLS[s] }, s)), h("span", { class: "lg todo" }, "残り（点線）"));
    }

    const zoomBar = h("div", { class: "zoom" },
      h("button", { class: "btn small", onclick: () => { zoom = Math.max(1, zoom - 0.5); refresh(); }, "aria-label": "縮小" }, "−"),
      h("button", { class: "btn small", onclick: () => { zoom = 1; refresh(); } }, "全体"),
      h("button", { class: "btn small", onclick: () => { zoom = Math.min(4, zoom + 0.5); refresh(); }, "aria-label": "拡大" }, "＋"));
    $app.replaceChildren(
      header(shortName(form), `#/p/${pid}`, h("a", { class: "btn small", href: `#/p/${pid}/s/${key}/preview` }, "プレビュー")),
      h("main", { class: "s3" }, h("div", { class: "left" }, zoomBar, stage), panel), bottom);
    refresh();
    if (cur) pick(cur);
  }

  // ------------------------------------------------------------ S4 確認プレビュー
  async function s4(pid, key) {
    const p = await S.get(pid);
    const sh = p && p.sheets.find((s) => s.key === key);
    if (!sh) return go(`#/p/${pid}`);
    const form = formById(sh.form_id);
    const vals = shownValues(p, key, form);
    let mode = "filled";
    const stage = h("div", { class: "stage preview" });
    const draw = () => {
      const svg = R.pageSvg(form);
      if (mode !== "blank") {
        for (const f of form.fields) if (vals[f.id] && f.rect) R.drawValue(svg, form, FONT, f, vals[f.id], mode === "changes" && ["入力済み", "変更済み"].includes(stateOf(p, key, f.id)) ? "changed" : "");
        if (mode === "changes") {
          const H = form.page_size[1];
          const g = R.el("g", { class: "hl" }, svg);
          for (const f of form.fields) {
            const st = stateOf(p, key, f.id);
            if (!["入力済み", "変更済み"].includes(st) || !f.rect) continue;
            const [x0, y0, x1, y1] = f.rect;
            R.el("rect", { x: x0, y: H - y1, width: x1 - x0, height: y1 - y0, class: "hl-" + (st === "変更済み" ? "changed" : "entered") }, g);
          }
        }
      }
      stage.replaceChildren(svg);
    };
    const sm = sheetSummary(p, sh);
    const j = sm.ev.judgments;
    const modes = [["filled", "記入後"], ["changes", "今回の変更を強調"], ["blank", "様式だけ（見比べ）"]];
    const seg = h("div", { class: "seg small" }, ...modes.map(([m, l]) => h("button", { class: "seg-btn" + (m === mode ? " on" : ""), onclick: (e) => {
      mode = m; seg.querySelectorAll(".seg-btn").forEach((b) => b.classList.remove("on")); e.target.classList.add("on"); draw();
    } }, l)));
    $app.replaceChildren(header("確認プレビュー：" + shortName(form), `#/p/${pid}/s/${key}`), h("main", { class: "wrap" },
      h("p", { class: "hint" }, "帳票定義の罫線・文字・欄の位置で描いた確認用の表示です。成果物の PDF は、この定義から formkit が作ります（共有・保存の画面）。端末のフォントで描くため、字の形は PDF と少し違うことがあります。"),
      seg,
      h("div", { class: "summary" },
        h("div", {}, `判定：合格 ${j["合格"]}・不良 ${j["不良"]}・該当なし ${j["該当なし"]}・要確認 ${j["要確認"]}・未確認 ${j["未確認"]}・未入力 ${j["未入力"]}`),
        h("div", { class: "small" }, "未確認・未入力・要確認は合格に数えません。"),
        sm.ev.rule_issues.length ? h("ul", { class: "issues" }, ...sm.ev.rule_issues.map((i) => h("li", {}, i.reason))) : h("div", { class: "ok-line" }, "連動ルールの問題なし"),
        sm.carried ? h("div", { class: "reason" }, `引き継ぎのまま未確認の欄 ${sm.carried}`) : null),
      stage));
    draw();
  }

  // ------------------------------------------------------------ S5 共有・保存
  /** 台帳の値を、まだ開いていない帳票にも「引き継ぎ」で置く（確認せずに PDF に入ることを防ぐ） */
  async function syncLedger(p) {
    let n = 0;
    for (const sh of p.sheets) { const f = formById(sh.form_id); if (f) n += fillFromLedger(p, sh.key, f); }
    n += fillKanriSummary(p);
    if (n) await S.put(p);
  }

  // ------------------------------------------------------------ 仮の決定（試用。docs/decisions-pending.md）
  // 決定前の案で試すもの。画面に「仮」と出す。決まったら定義・formkit へ移し、ここから外す
  const PROVISIONAL = [
    { id: "A-2", text: "器種別集計表（消火器具その２）を消火器管理票から数えて「引き継ぎ」で置く" },
    { id: "B-2", text: "点検資格者の有効期限が点検日より前なら完了できない" },
  ];
  const provBadge = () => h("div", { class: "block prov" }, h("b", {}, "仮の決定で試用中："),
    ...PROVISIONAL.map((x) => h("div", { class: "small" }, `${x.id} ${x.text}`)));

  /** 仮 A-2：管理票の行から器種別集計表の値を作り、空欄か未確認の欄に「引き継ぎ」で置く。確認・入力済みで違う値は S5 で止める */
  function kanriSummaryOf(p) {
    const kanri = p.sheets.filter((x) => x.form_id === "SHOKAKI-KANRI");
    if (!kanri.length) return null;
    const kf = formById("SHOKAKI-KANRI");
    const rowsN = kf.fields.filter((f) => /^r\d+_kind$/.test(f.id)).length;
    return C.kanriSummary(kanri.map((x) => plainValues(p, x.key)), rowsN);
  }
  function fillKanriSummary(p) {
    const sum = kanriSummaryOf(p);
    if (!sum || sum.error) return 0;
    let n = 0;
    for (const sh of p.sheets.filter((x) => x.form_id === "KOKUJI-01-2")) {
      const sv = sheetVals(p, sh.key);
      const form = formById(sh.form_id);
      for (const f of form.fields.filter((x) => /^sum\d+_(name|installed|inspected|passed)$/.test(x.id))) {
        const want = sum.values[f.id] || "";
        const cur = sv[f.id];
        if (cur && cur.state !== "引き継ぎ") continue;   // 確認・入力した値は変えない（違えば S5 で止める）
        if (!want && cur) { delete sv[f.id]; n++; }
        else if (want && (!cur || cur.v !== want)) { sv[f.id] = { v: want, state: "引き継ぎ" }; n++; }
      }
    }
    return n;
  }
  function provisionalBlockers(p) {
    const out = [];
    const sum = kanriSummaryOf(p);
    if (sum && sum.error) out.push(`仮 A-2：${sum.error}`);
    if (sum && !sum.error) {
      for (const sh of p.sheets.filter((x) => x.form_id === "KOKUJI-01-2")) {
        const sv = sheetVals(p, sh.key);
        const form = formById(sh.form_id);
        for (const f of form.fields.filter((x) => /^sum\d+_(name|installed|inspected|passed)$/.test(x.id))) {
          const want = sum.values[f.id] || "", cur = sv[f.id];
          if (cur && cur.state !== "引き継ぎ" && cur.v !== want) out.push(`仮 A-2：${f.label} が管理票からの集計（${want || "空欄"}）と違う（${cur.v}）`);
        }
      }
    }
    // 仮 B-2：点検日は点検票（その１）の点検年月日（至、無ければ自）
    if (hasLedger()) {
      let date = "";
      for (const sh of p.sheets) {
        const v = plainValues(p, sh.key);
        if (!date && (v.inspect_to || v.inspect_from)) date = v.inspect_to || v.inspect_from;
      }
      const byName = new Map((LEDGERS.inspectors.inspectors || []).map((x) => [x.name, x]));
      const seen = new Set();
      for (const sh of p.sheets) {
        const form = formById(sh.form_id);
        const v = plainValues(p, sh.key);
        for (const f of form.fields.filter((x) => x.allowed_from && v[x.id])) {
          if (seen.has(v[f.id])) continue;
          seen.add(v[f.id]);
          for (const m of C.expiryIssues(byName.get(v[f.id]), date)) out.push(`仮 B-2：${m}`);
        }
      }
    }
    return out;
  }

  /** 完了（S5）・製本（S6）の前の確かめ。止める理由と、合格に数えない判定の数 */
  function checkProperty(p) {
    const rows = p.sheets.map((sh) => ({ sh, sm: sheetSummary(p, sh) }));
    const blockers = [];
    for (const { sh, sm } of rows) {
      const name = shortName(sm.form) + (p.sheets.filter((x) => x.form_id === sh.form_id).length > 1 ? `（${sh.key}）` : "");
      if (sm.usable !== "利用可") blockers.push(`${name}：${sm.usable}（${sm.reason}）`);
      if (sm.ev.rule_issues.length) blockers.push(`${name}：連動ルール ${sm.ev.rule_issues.length} 件（${sm.ev.rule_issues[0].reason}）`);
      if (sm.carried) blockers.push(`${name}：引き継ぎのまま未確認 ${sm.carried} 欄`);
    }
    blockers.push(...provisionalBlockers(p));
    const notCounted = rows.reduce((a, { sm }) => a + sm.ev.judgments["未入力"] + sm.ev.judgments["未確認"] + sm.ev.judgments["要確認"], 0);
    return { rows, blockers, notCounted };
  }
  const STATUS_BADGE = { "完了": ["完了（共有待ち）", "doc-done"], "製本済み": ["製本済み", "doc-done"] };
  const statusBadge = (p, office) => office && p.status === "完了" ? badge("完了（製本待ち）", "doc-done") : badge(...(STATUS_BADGE[p.status] || ["入力中", "doc-work"]));

  async function s5(pid) {
    const p = await S.get(pid);
    if (!p) return go("#/");
    await syncLedger(p);
    const { rows, blockers, notCounted } = checkProperty(p);
    const ack = h("input", { type: "checkbox", id: "ack" });
    const out = h("div", { class: "pdf-out" });
    const stBadge = statusBadge(p);
    const doneBtn = h("button", { class: "btn primary", disabled: blockers.length ? true : null, onclick: async () => {
      if (notCounted && !ack.checked) return alert("未入力・未確認・要確認の判定が合格に数えられないことを確認してください。");
      const r = await makePdf(p, out, false);
      if (!r) return;
      p.status = "完了";
      await S.put(p);
      stBadge.replaceWith(badge("完了（共有待ち）", "doc-done"));
      toast("完了にしました。PDF を保存しました。");
    } }, "完了にして PDF を作る");
    const draftBtn = h("button", { class: "btn", onclick: () => makePdf(p, out, true) }, "確認用の PDF を作る（途中・送らない）");
    $app.replaceChildren(header("共有・保存：" + p.name, `#/p/${pid}`), h("main", { class: "wrap" },
      h("div", { class: "card-top" }, stBadge),
      provBadge(),
      h("h2", {}, "送るもの"),
      h("p", {}, "送るのは「編集版」の PDF です。帳票の定義から端末の中で新しく作ります（原本は使わず、書き換えません）。電波が無くても作れます。"),
      h("table", { class: "tbl" }, h("tr", {}, h("th", {}, "帳票"), h("th", {}, "状態"), h("th", {}, "判定")),
        ...rows.map(({ sh, sm }) => h("tr", {}, h("td", {}, shortName(sm.form), h("div", { class: "small" }, `${sm.form.form_id} v${sm.form.version}`)),
          h("td", {}, sm.usable, sm.todo.size ? `・残り ${sm.todo.size}` : ""),
          h("td", { class: "small" }, Object.entries(sm.ev.judgments).filter(([, n]) => n).map(([k, n]) => `${k} ${n}`).join("・"))))),
      blockers.length ? h("div", { class: "block" }, h("h3", {}, "完了にできない理由"), h("ul", {}, ...blockers.map((b) => h("li", {}, b)))) : null,
      notCounted ? h("label", { class: "check" }, ack, ` 未入力・未確認・要確認の判定 ${notCounted} 件は合格に数えないことを確認した`) : null,
      h("div", { class: "row" }, doneBtn, draftBtn),
      out,
      h("h2", {}, "そのほか"),
      h("div", { class: "row" }, h("button", { class: "btn", onclick: () => download(p) }, "入力データを書き出す（バックアップ・PC の formkit 用）")),
      h("p", { class: "small" }, "書き出したファイル（パッケージ仕様）は、PC で python3 tools/formkit/package.py <ファイル>.json -o <物件>.pdf を実行しても同じ PDF になります。")));
  }

  /** 端末の中で PDF を作る（app/pdf.js。formkit の package.py と同じ欄・外観。一致は tools/formkit/app_pdf_check.py で確認） */
  async function makePdf(p, out, draft) {
    out.replaceChildren(h("p", {}, "PDF を作っています…"));
    try {
      if (!FONT_BYTES) FONT_BYTES = await window.YegoPdf.loadFont();
      const spec = { package_id: p.id, links: equipmentLinks(p), ledgers: LEDGERS, sheets: p.sheets.map((sh) => {
        const form = formById(sh.form_id);
        return { key: sh.key, form, data: plainValues(p, sh.key), equipment: form.equipment || null, series: sh.series || null };
      }) };
      const { pdf, report } = await window.YegoPdf.assemble(spec, FONT_BYTES);
      const fname = `yego-${p.name.replace(/[\\/:*?"<>|\s]+/g, "_")}-${new Date().toISOString().slice(0, 10)}${draft ? "-確認用" : ""}.pdf`;
      const blob = new Blob([pdf], { type: "application/pdf" });
      const save = () => {
        const a = h("a", { href: URL.createObjectURL(blob), download: fname });
        document.body.append(a);
        a.click();
        setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
      };
      const lost = [];
      for (const sr of report.sheets) {
        const form = formById(p.sheets.find((x) => x.key === sr.key).form_id);
        const label = (id) => (form.fields.find((f) => f.id === id) || {}).label || id;
        for (const v of sr.value_issues) lost.push(`${shortName(form)}：${label(v.id)}（${v.issues[0]}）`);
        for (const v of sr.holds) lost.push(`${shortName(form)}：${label(v.id)}（保留）`);
      }
      if (!draft && lost.length) {
        // 入れられない値が残る PDF は完了版にしない（黙って空欄の完了版を作らない）
        out.replaceChildren(h("div", { class: "block" }, h("h3", {}, "完了にできません：入れられない値があります"), h("ul", {}, ...lost.map((x) => h("li", {}, x)))));
        return null;
      }
      save();
      let share = null;
      try {
        const file = new File([blob], fname, { type: "application/pdf" });
        if (!draft && navigator.canShare && navigator.canShare({ files: [file] })) {
          share = h("button", { class: "btn", onclick: () => navigator.share({ files: [file], title: p.name }).catch(() => {}) }, "共有…");
        }
      } catch (e) { /* 共有に対応しない端末 */ }
      out.replaceChildren(h("div", { class: draft ? "block" : "card" },
        h("h3", {}, draft ? "確認用の PDF を保存しました（途中。送らないでください）" : "PDF を保存しました"),
        h("p", { class: "small", "data-pdf": "report" }, `${fname}・${report.pages} ページ・欄 ${report.fields_total}・${Math.round(pdf.length / 1024)} KB`),
        lost.length ? h("div", {}, h("p", {}, `入れなかった値 ${lost.length} 件（欄に入らない・許されない値は入れずに空欄にしています）`), h("ul", {}, ...lost.map((x) => h("li", {}, x)))) : null,
        report.missing_glyphs.length ? h("p", {}, `フォントに無い字：${report.missing_glyphs.join(" ")}`) : null,
        (() => {
          // 様式第1 の設備行のリンク（行ごとに、その設備の帳票の先頭ページへ）。付けられなかった行を知らせる
          const made = report.links.filter((l) => l.status === "作成").length;
          const miss = report.links.filter((l) => l.status !== "作成");
          return report.links.length ? h("p", { class: "small", "data-pdf": "links" }, `設備行のリンク ${made} 件`,
            miss.length ? `・付けられなかった行：${miss.map((l) => `${l.to_equipment}（${l.status.replace(/^未解決（|）$/g, "")}）`).join("、")}` : "") : null;
        })(),
        h("div", { class: "row" }, h("button", { class: "btn", onclick: save }, "もう一度保存"), share)));
      return report;
    } catch (e) {
      out.replaceChildren(h("div", { class: "block" }, h("h3", {}, "PDF を作れませんでした"), h("p", {}, String(e && e.message ? e.message : e))));
      return null;
    }
  }

  /** 様式第1 の設備リストから、行ごとにその設備の帳票の先頭ページへのリンク（package.py の by_row と同じ） */
  const equipmentLinks = (p) => p.sheets.filter((sh) => sh.form_id === "BEKKI-1").map((sh) => ({ from: sh.key, field: "equipment_rows", by_row: true }));

  /** formkit の package.py が読めるパッケージ仕様として書き出す（値は確定済みのものだけ） */
  function exportSpec(p) {
    const seriesN = {};
    return {
      $comment: "yEgo アプリから書き出したパッケージ仕様。リポジトリの直下に置いて tools/formkit/package.py で PDF を作る",
      package_id: p.id,
      property: { id: p.id, name: p.name, address: p.address, created: p.created, updated: p.updated, status: p.status, bound: p.bound || [], exported: new Date().toISOString() },
      sheets: p.sheets.map((sh) => {
        const form = formById(sh.form_id);
        if (sh.series) seriesN[sh.series] = (seriesN[sh.series] || 0) + 1;
        return { key: sh.key, form_id: sh.form_id, definition: form.definition_path, data: plainValues(p, sh.key), equipment: form.equipment || null,
          series: sh.series, form_version: sh.version,
          field_states: Object.fromEntries(Object.entries(sheetVals(p, sh.key)).map(([k, x]) => [k, x.state])) };
      }),
      links: equipmentLinks(p),
      // 点検者台帳そのものは書き出さない（個人情報。PC 側でも各自の台帳を ledgers に指定する）
      // 台帳から置いた値は data に入っている。氏名欄を PC で確かめるには ledgers に各自の台帳ファイルを足す
      $ledgers: hasLedger() ? "端末の点検者台帳を使った（台帳は書き出さない）。PC では \"ledgers\": {\"inspectors\": \"<台帳のパス>\"} を足す" : "台帳なし",
      history: p.history,
    };
  }
  function download(p) {
    const blob = new Blob([JSON.stringify(exportSpec(p), null, 1)], { type: "application/json" });
    const a = h("a", { href: URL.createObjectURL(blob), download: `yego-${p.name.replace(/[\\/:*?"<>|\s]+/g, "_")}-${new Date().toISOString().slice(0, 10)}.json` });
    document.body.append(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }

  // ------------------------------------------------------------ S6 整理・製本（社内側。design v1 §S6 の最小限。端末・人数・承認者は未決 A-1）
  /**
   * 物件ファイル（S5 の「入力データを書き出す」と同じパッケージ仕様）から物件を作り直す。端末から社内の端末へ渡すため（同期は未設計）。
   * 帳票の版が端末の定義と違う・定義に無い欄がある・状態が読めないものは取り込まない（別版は安全停止）
   */
  function importProperty(spec) {
    const errs = [];
    const pr = spec && spec.property;
    if (!pr || !pr.id || !pr.name || !Array.isArray(spec.sheets)) return { errs: ["yEgo の物件ファイルではありません（property・sheets がありません）"] };
    const STATES = new Set(["引き継ぎ", "確認済み", "入力済み", "変更済み"]);
    const p = { id: pr.id, name: pr.name, address: pr.address || "", created: pr.created || pr.exported, status: ["完了", "製本済み"].includes(pr.status) ? pr.status : "入力中",
      bound: Array.isArray(pr.bound) ? pr.bound : [], sheets: [], values: {}, history: Array.isArray(spec.history) ? spec.history : [] };
    for (const s of spec.sheets) {
      const fid = s.form_id || ((s.definition || "").split("/").pop() || "").replace(/\.v[\d.]+\.json$/, "");
      const form = FORMS.forms.find((f) => f.form_id === fid);
      if (!form) { errs.push(`${s.key}：様式 ${fid || "（不明）"} がこの端末にありません`); continue; }
      if (s.form_version && s.form_version !== form.version) { errs.push(`${s.key}：様式 ${fid} の版が違います（ファイル v${s.form_version}、端末 v${form.version}）。別版として扱うため取り込みません`); continue; }
      const ids = new Set(form.fields.map((f) => f.id));
      const vals = {};
      for (const [k, v] of Object.entries(s.data || {})) {
        const st = (s.field_states || {})[k] || "入力済み";
        if (!ids.has(k)) { errs.push(`${s.key}：定義に無い欄 ${k}`); continue; }
        if (!STATES.has(st)) { errs.push(`${s.key}：${k} の状態「${st}」が読めません`); continue; }
        vals[k] = { v: String(v), state: st };
      }
      p.sheets.push({ key: s.key, form_id: fid, version: form.version, series: s.series || null });
      p.values[s.key] = vals;
    }
    return errs.length ? { errs } : { p };
  }

  /** 点検日（点検票その１などの点検年月日の至、無ければ自）。絞り込みと表示に使う */
  function inspectDateOf(p) {
    for (const sh of p.sheets) {
      const v = plainValues(p, sh.key);
      if (v.inspect_to || v.inspect_from) return v.inspect_to || v.inspect_from;
    }
    return "";
  }
  const equipmentOf = (p) => [...new Set(p.sheets.map((sh) => formById(sh.form_id).equipment).filter(Boolean))];

  async function s6() {
    const all = (await S.all()).sort((a, b) => (b.updated || "").localeCompare(a.updated || ""));
    const q = h("input", { type: "search", class: "search", placeholder: "物件名・住所で探す", "aria-label": "物件を探す" });
    const from = h("input", { type: "date", class: "inp", "aria-label": "点検日（から）" });
    const to = h("input", { type: "date", class: "inp", "aria-label": "点検日（まで）" });
    const eqs = [...new Set(all.flatMap(equipmentOf))];
    const eqSel = h("select", { class: "inp", "aria-label": "設備" }, h("option", { value: "" }, "すべての設備"), ...eqs.map((e) => h("option", { value: e }, e)));
    const stSel = h("select", { class: "inp", "aria-label": "状態" }, ...[["完了", "完了（製本待ち）"], ["製本済み", "製本済み"], ["", "すべて"]].map(([v, t]) => h("option", { value: v }, t)));
    const list = h("div", { class: "cards" });
    const num = (d) => { const n = C.parseJpDate(d); return n === null ? null : n; };
    const ymd = (x) => x ? parseInt(x.replace(/-/g, ""), 10) : null;
    const draw = () => {
      list.replaceChildren();
      const term = q.value.trim(), a = ymd(from.value), b = ymd(to.value);
      const hits = all.filter((p) => (!stSel.value || p.status === stSel.value) && (!term || (p.name + " " + (p.address || "")).includes(term))
        && (!eqSel.value || equipmentOf(p).includes(eqSel.value))
        && (!(a || b) || ((d) => d !== null && (!a || d >= a) && (!b || d <= b))(num(inspectDateOf(p)))));
      if (!hits.length) list.append(h("p", { class: "empty" }, "当てはまる物件がありません（点検日で絞ると、点検日の読めない物件は出ません）"));
      for (const p of hits) {
        list.append(h("a", { class: "card", href: `#/office/${p.id}` }, h("div", { class: "card-top" }, statusBadge(p, true)),
          h("div", { class: "card-title" }, p.name), h("div", { class: "card-sub" }, p.address || ""),
          h("div", { class: "card-sub" }, `点検日 ${inspectDateOf(p) || "（未入力）"}・${equipmentOf(p).join("・") || "設備なし"}`)));
      }
    };
    for (const el of [q, from, to, eqSel, stSel]) el.addEventListener(el === q ? "input" : "change", draw);
    draw();
    const out = h("div", {});
    const file = h("input", { type: "file", accept: ".json,application/json", "aria-label": "物件ファイル" });
    file.addEventListener("change", async () => {
      const fl = file.files[0];
      if (!fl) return;
      let spec;
      try { spec = JSON.parse(await fl.text()); } catch (e) { out.replaceChildren(h("div", { class: "block" }, h("h3", {}, "JSON として読めません"), h("p", {}, e.message))); return; }
      const r = importProperty(spec);
      if (r.errs) { out.replaceChildren(h("div", { class: "block" }, h("h3", {}, "取り込みませんでした"), h("ul", {}, ...r.errs.slice(0, 30).map((x) => h("li", {}, x))))); return; }
      const cur = await S.get(r.p.id);
      if (cur && !confirm(`「${cur.name}」はこの端末にもあります（更新 ${(cur.updated || "").slice(0, 16).replace("T", " ")}）。ファイルの内容（書き出し ${(spec.property.exported || "").slice(0, 16).replace("T", " ")}）で置き換えますか。`)) return;
      await S.put(r.p);
      toast(`「${r.p.name}」を取り込みました`);
      s6();
    });
    $app.replaceChildren(header("整理・製本", "#/"), h("main", { class: "wrap" },
      h("p", {}, "完了した物件を最終確認し、製本（完了版 PDF を作って保管済みにする）します。"),
      h("div", { class: "row" }, q, stSel, eqSel),
      h("div", { class: "row" }, h("span", { class: "small" }, "点検日"), from, h("span", {}, "〜"), to),
      list,
      h("h2", {}, "物件ファイルを取り込む"),
      h("p", { class: "small" }, "現場の端末の「入力データを書き出す」で作ったファイルを、この端末に取り込みます（同期の仕組みはまだありません）。点検者台帳は含まれません。"),
      h("label", { class: "check" }, file), out));
  }

  const FINAL_CHECKS = [
    "物件名・所在地・点検日が正しい",
    "不良・要確認の判定と、その備考を読んだ",
    "点検者と資格の欄を、台帳ではなく本人の資格証で確かめた（または確かめなくてよい運用である）",
  ];
  async function s6check(pid) {
    const p = await S.get(pid);
    if (!p) return go("#/office");
    await syncLedger(p);
    const { rows, blockers, notCounted } = checkProperty(p);
    if (p.status === "入力中") blockers.unshift("まだ完了していません（現場の「共有・保存」で完了にしてから製本します）");
    const checks = FINAL_CHECKS.map((t) => h("label", { class: "check" }, h("input", { type: "checkbox" }), " " + t));
    const out = h("div", { class: "pdf-out" });
    const bindBtn = h("button", { class: "btn primary", disabled: blockers.length ? true : null, onclick: async () => {
      if (checks.some((c) => !c.querySelector("input").checked)) return alert("最終確認の項目をすべて確かめてください。");
      const r = await makePdf(p, out, false);
      if (!r) return;
      p.status = "製本済み";
      (p.bound = p.bound || []).push({ at: new Date().toISOString(), pages: r.pages, fields: r.fields_total, forms: p.sheets.map((s) => `${s.form_id} v${s.version}`) });
      await S.put(p);
      toast("製本しました。PDF を保存しました。");
      s6check(pid);
    } }, p.status === "製本済み" ? "もう一度製本する" : "製本する（完了版 PDF を作る）");
    const judg = {};
    for (const { sm } of rows) for (const [k, n] of Object.entries(sm.ev.judgments)) judg[k] = (judg[k] || 0) + n;
    $app.replaceChildren(header("最終確認：" + p.name, "#/office"), h("main", { class: "wrap" },
      h("div", { class: "card-top" }, statusBadge(p, true)), provBadge(),
      h("p", {}, `${p.address || "（所在地なし）"}・点検日 ${inspectDateOf(p) || "（未入力）"}・帳票 ${p.sheets.length} 枚`),
      h("p", { class: "small", "data-s6": "judgments" }, "判定：", Object.entries(judg).filter(([, n]) => n).map(([k, n]) => `${k} ${n}`).join("・") || "なし",
        notCounted ? `（未入力・未確認・要確認 ${notCounted} 件は合格に数えていません）` : ""),
      (p.bound || []).length ? h("div", { class: "card" }, h("h3", {}, "製本の記録"), h("ul", {}, ...p.bound.map((b) => h("li", {}, `${b.at.slice(0, 16).replace("T", " ")}・${b.pages} ページ・欄 ${b.fields}`)))) : null,
      blockers.length ? h("div", { class: "block" }, h("h3", {}, "製本できない理由"), h("ul", {}, ...blockers.map((b) => h("li", {}, b)))) : null,
      h("h2", {}, "最終確認"), ...checks,
      h("div", { class: "row" }, bindBtn, h("a", { class: "btn", href: `#/p/${p.id}` }, "帳票を開く")),
      h("p", { class: "small" }, "製本した後に値を直すと「入力中」に戻り、完了と製本をやり直します（作った PDF は書き換えません）。誰が確かめたかの記録は、利用者の識別（未決 A-3）が決まってから足します。"),
      out));
  }

  // ------------------------------------------------------------ 点検者台帳（バトン 3(b)。design に画面が無いため最小限。円卓で確認中）
  function ledgerScreen() {
    const out = h("div", {});
    const file = h("input", { type: "file", accept: ".json,application/json", "aria-label": "台帳ファイル" });
    file.addEventListener("change", async () => {
      const fl = file.files[0];
      if (!fl) return;
      let led;
      try { led = JSON.parse(await fl.text()); } catch (e) { out.replaceChildren(h("div", { class: "block" }, h("h3", {}, "JSON として読めません"), h("p", {}, e.message))); return; }
      const errs = C.validateLedger(led);
      if (errs.length) {
        // 形の違う台帳は使わない（黙って一部だけ使わない）
        out.replaceChildren(h("div", { class: "block" }, h("h3", {}, "取り込みませんでした：台帳の形が違います"), h("ul", {}, ...errs.slice(0, 30).map((x) => h("li", {}, x)))));
        return;
      }
      await setLedger(led);
      toast("点検者台帳を取り込みました");
      ledgerScreen();
    });
    const led = LEDGERS.inspectors;
    const people = led ? led.inspectors || [] : [];
    const qn = (p) => Object.keys(p.qualifications || {}).length;
    $app.replaceChildren(header("点検者台帳", "#/"), h("main", { class: "wrap" },
      h("p", {}, "点検者の氏名・住所・資格は台帳から帳票に入ります。氏名欄は台帳の在籍者から選びます。"),
      h("p", { class: "small" }, "台帳は個人情報です。この端末の中だけに置き、書き出すデータやリポジトリには含めません。形式は docs/forms/inspector-ledger.md。"),
      led ? h("div", { class: "card" },
        h("h3", {}, "登録済みの台帳"),
        led.company ? h("p", {}, "会社：", led.company.name || "（名前なし）") : null,
        h("table", { class: "tbl" }, h("tr", {}, h("th", {}, "氏名"), h("th", {}, "在籍"), h("th", {}, "資格")),
          ...people.map((p) => h("tr", {}, h("td", {}, p.name), h("td", {}, p.active === false ? "退職（選べない）" : "在籍"), h("td", {}, `${qn(p)} 件`)))),
        h("div", { class: "row" }, h("button", { class: "btn danger", onclick: async () => {
          if (!confirm("この端末から点検者台帳を消します。氏名欄は保留に戻ります（入れた値は消えません）。")) return;
          await setLedger(null);
          ledgerScreen();
        } }, "台帳を消す"))) : h("p", { class: "empty" }, "台帳はまだありません。"),
      h("h2", {}, led ? "台帳を入れ替える" : "台帳を取り込む"),
      h("label", { class: "check" }, file),
      out));
  }

  // ------------------------------------------------------------ ルーター
  async function route() {
    const [path, query] = location.hash.replace(/^#/, "").split("?");
    const parts = path.split("/").filter(Boolean);
    const qs = new URLSearchParams(query || "");
    window.scrollTo(0, 0);
    if (parts[0] === "p" && parts[2] === "s" && parts[4] === "preview") return s4(parts[1], parts[3]);
    if (parts[0] === "p" && parts[2] === "s") return s3(parts[1], parts[3], qs.get("f"));
    if (parts[0] === "p" && parts[2] === "share") return s5(parts[1]);
    if (parts[0] === "ledger") return ledgerScreen();
    if (parts[0] === "office" && parts[1]) return s6check(parts[1]);
    if (parts[0] === "office") return s6();
    if (parts[0] === "p") return s2(parts[1]);
    return s1();
  }

  async function boot() {
    await S.open();
    try {
      FORMS = await (await fetch("data/forms.json")).json();
    } catch (e) {
      $app.replaceChildren(h("main", { class: "wrap" }, h("h1", {}, "様式を読み込めません"), h("p", {}, String(e))));
      return;
    }
    FONT = C.makeFont(FORMS.font);
    try {
      const led = await S.getSetting("ledger.inspectors");
      if (led && !C.validateLedger(led).length) LEDGERS = { inspectors: led };
    } catch (e) { /* 設定が読めなければ台帳なし（氏名欄は保留になる） */ }
    window.addEventListener("hashchange", route);
    route();
    if ("serviceWorker" in navigator && location.protocol !== "file:") {
      navigator.serviceWorker.register("sw.js").catch(() => {});
    }
  }
  window.YegoApp = { exportSpec, importProperty, setValue, undo, sheetSummary, makePdf };
  boot();
})();
