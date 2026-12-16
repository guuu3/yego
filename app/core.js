/*
 * yEgo アプリの判定ロジック（値を入れられるか・判定の集計・連動ルール）。
 *
 * 正本は tools/formkit/formkit.py（check_value / plan_field / evaluate_rules）。ここはその写しで、
 * 一致は app/test/conformance.test.mjs が formkit の結果（app/test/vectors.json）と突き合わせて保証する。
 * 規則を変えるときは formkit 側を直し、export_app.py で書き出し直してから、ここを合わせること。
 * UI はこの結果と理由の文言を表示するだけで、別の計算を持たない（円卓 議題1 Q2 の合意）。
 */
(function (root) {
  "use strict";

  const DATE_LABELS = { 年: "year", 月: "month", 日: "day" };

  function inRanges(cp, ranges) {
    let lo = 0, hi = ranges.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      const [a, b] = ranges[mid];
      if (cp < a) hi = mid - 1;
      else if (cp > b) lo = mid + 1;
      else return true;
    }
    return false;
  }

  /** 字幅と字の有無（formkit の EmbeddedFont と同じ表。export_app.py が書き出す） */
  function makeFont(table) {
    return {
      table,
      has(ch) { return inRanges(ch.codePointAt(0), table.covered); },
      adv(ch) {
        const cp = ch.codePointAt(0);
        if (!inRanges(cp, table.covered)) return 1000;
        return inRanges(cp, table.half) ? 500 : 1000;
      },
      width(s, size) {
        let w = 0;
        for (const ch of s) w += this.adv(ch);
        return (w * size) / 1000;
      },
    };
  }

  const chars = (s) => Array.from(s);
  const fsize = (f) => f.font_size || 9;
  const fpad = (f) => (f.padding === null || f.padding === undefined ? 1.5 : f.padding);
  const fcap = (f) => {
    const out = {};
    for (const [k, v] of Object.entries(f.capacity || {})) if (v !== null && v !== undefined) out[k] = v;
    return out;
  };
  const flead = (f) => f.lead || f.line_height || fsize(f) * 1.25;
  /** formkit.is_multiline と同じ。max_lines があればそれ、無ければ値を書く範囲の高さで決める */
  function isMultiline(f, rect) {
    const ml = fcap(f).max_lines;
    if (ml) return ml > 1;
    const r = rect || f.rect;
    return !!r && r[3] - r[1] >= fsize(f) + flead(f);
  }

  function circledNumber(v) {
    if (typeof v !== "string" || chars(v).length !== 1) return null;
    const o = v.codePointAt(0);
    for (const [start, first, last] of [[0x2460, 1, 20], [0x3251, 21, 35], [0x32b1, 36, 50]]) {
      if (o >= start && o <= start + last - first) return first + o - start;
    }
    return null;
  }

  /** 記号欄に記入された個数（不良個数など）。個数でなければ null */
  function countValue(field, value) {
    const ac = field.allowed_count;
    if (!ac || value === null || value === undefined || value === "") return null;
    let n;
    if (ac.form === "circled") n = circledNumber(String(value));
    else n = /^[0-9]+$/.test(String(value)) ? parseInt(value, 10) : null;
    const min = ac.min === undefined ? 1 : ac.min, max = ac.max === undefined ? 9999 : ac.max;
    if (n === null || !(min <= n && n <= max)) return null;
    return n;
  }
  const isCount = (f, v) => countValue(f, v) !== null;

  const issue = (kind, msg) => ({ kind, msg });

  /** formkit.check_value と同じ。値が欄に収まらない・許されない理由（黙って縮小しない） */
  function checkValue(font, field, value, rect, pad, sizeCheck = true) {
    const out = [];
    if (value === null || value === undefined || value === "") return out;
    const t = field.input_type;
    const allowed = field.allowed;
    if ((field.allowed_pending || []).includes(value)) {
      return [issue("判定保留", `判定保留: 表示値が暫定のため選べない（原本の書き方を確認）: ${value}`)];
    }
    if (field.allowed_from && !(allowed && allowed.length)) {
      return [issue("判定保留", "点検者台帳が無いため確かめられません（台帳を取り込むと選べます）")];
    }
    if ((t === "記号" || t === "選択式") && allowed && allowed.length && !allowed.includes(value) && !isCount(field, value)) {
      out.push(issue("許容値外", `選べる値ではありません（${allowed.join("・")}${field.allowed_count ? "、または個数" : ""}）`));
    }
    const cap = fcap(field);
    const lines = String(value).split("\n");
    if (cap.max_lines && lines.length > cap.max_lines) out.push(issue("行数超過", `行数が多すぎます（${lines.length} 行 ＞ ${cap.max_lines} 行）`));
    if (lines.length > 1 && !isMultiline(field, rect)) out.push(issue("1行の欄に改行", "1行の欄です。改行を入れられません"));
    if (cap.max_chars_per_line) {
      const over = lines.map((l) => chars(l).length).filter((n) => n > cap.max_chars_per_line);
      if (over.length) out.push(issue("1行の文字数超過", `1行の文字数が多すぎます（${Math.max(...over)} 字 ＞ ${cap.max_chars_per_line} 字）`));
    }
    const missing = [...new Set(chars(value).filter((c) => c !== "\n" && c !== "\r" && !font.has(c)))];
    if (missing.length) out.push(issue("フォントに無い字", `使えない字があります：${missing.join(" ")}`));
    const r = rect || field.rect;
    if (r && t !== "記号" && sizeCheck) {
      const size = fsize(field);
      const avail = r[2] - r[0] - 2 * (pad === null || pad === undefined ? fpad(field) : pad);
      const widest = Math.max(...lines.map((l) => font.width(l, size)));
      const needH = flead(field) * (lines.length - 1) + size;
      if (needH > r[3] - r[1] + 0.01) out.push(issue("欄の高さ超過", `欄の高さに入りません（${needH.toFixed(1)}pt ＞ ${(r[3] - r[1]).toFixed(1)}pt）`));
      if (widest > avail + 0.01) out.push(issue("欄幅超過", `欄の幅に入りません（${widest.toFixed(1)}pt ＞ ${avail.toFixed(1)}pt）`));
    }
    return out;
  }

  function pyStrip(s, set) {
    const a = chars(s);
    let i = 0, j = a.length;
    while (i < j && set.includes(a[i])) i++;
    while (j > i && set.includes(a[j - 1])) j--;
    return a.slice(i, j).join("");
  }

  /** formkit.split_parts と同じ。日付を部分に分ける */
  function splitParts(value, parts) {
    const bits = String(value).trim().split(/[年月日/／.．\-－\s]+/).filter((b) => b);
    return bits.length === parts.length ? bits : null;
  }

  /** formkit._match_options と同じ。値（・区切りで複数可）を印字の語に対応付ける */
  function matchOptions(tokens, value) {
    const hit = [];
    const vs = value.replace(/、/g, "・").split("・").filter((s) => s.trim());
    for (let v of vs) {
      v = pyStrip(v.trim(), ["（", "）", "(", ")"]);
      const exact = tokens.filter((t) => t.text === v);
      const pref = tokens.filter((t) => t.text.startsWith(v));
      if (exact.length === 1) hit.push(exact[0]);
      else if (!exact.length && pref.length === 1) hit.push(pref[0]);
      else return null;
    }
    return hit.length ? hit : null;
  }

  /**
   * formkit.plan_field と同じ。欄1つの値を描く単位と、入れられない理由にする。
   * 戻り値: { issues: [{kind,msg,part?}], draws: [{part, rect, text, align, pad, baseline}], ellipses: [[cx,cy,rx,ry]] }
   */
  function planField(font, field, value) {
    const lay = field.layout || { kind: "plain" };
    const issues = [], draws = [];
    let ellipses = [];
    if (lay.kind === "options") {
      if (value) {
        issues.push(...checkValue(font, field, value, null, null, false));   // 印字に○を付けるので字の幅は確かめない
        const hit = matchOptions(lay.tokens, value);
        if (!hit && !issues.length) {
          issues.push(issue("印字された選択肢に無い値", `印字された選択肢に無い値です（${lay.tokens.map((t) => t.text).join("・")}）`));
        }
        if (hit) ellipses = hit.flatMap((t) => t.ellipses);
      }
    } else if (lay.kind === "slots" && lay.slots[0].part) {
      const parts = lay.slots.map((s) => s.part);
      let pv = parts.map(() => "");
      if (value) {
        const sp = splitParts(value, parts);
        if (!sp) issues.push(issue("日付を", `日付を ${parts.map((p) => ({ year: "年", month: "月", day: "日" })[p]).join("・")} に分けられません`));
        else pv = sp;
      }
      lay.slots.forEach((s, i) => {
        for (const x of checkValue(font, field, pv[i], s.rect, s.pad)) issues.push({ ...x, part: s.part });
        draws.push({ part: s.part, rect: s.rect, text: pv[i], align: s.align, pad: s.pad, baseline: s.baseline });
      });
    } else if (lay.kind === "slots" || lay.kind === "below") {
      const s = lay.kind === "slots" ? lay.slots[0] : null;
      const r = s ? s.rect : lay.rect;
      issues.push(...checkValue(font, field, value, r, s ? s.pad : null));
      draws.push({ part: null, rect: r, text: value, align: s ? s.align : null, pad: s ? s.pad : null, baseline: s ? s.baseline : null });
    } else {
      issues.push(...checkValue(font, field, value));
      const shapes = lay.marks && Object.prototype.hasOwnProperty.call(lay.marks, value) ? lay.marks[value] : null;   // 記号を図形で描く型（symbol_marks、3(c)）：文字は描かない
      if (shapes) ellipses = shapes;
      draws.push({ part: null, rect: field.rect, text: shapes ? "" : value, align: null, pad: null, baseline: null });
    }
    if (issues.length) for (const d of draws) d.text = "";
    return { issues, draws, ellipses: issues.length ? [] : ellipses };
  }

  const JUDGE_CLASS = { "○": "合格", "×": "不良", "／": "該当なし", "△": "要確認" };

  /** formkit.computed_values と同じ。自動集計の欄（sum_of）の値と、集計できない理由 */
  function computedValues(form, values) {
    const get = (k) => (values[k] === undefined || values[k] === null ? "" : String(values[k]));
    const out = {}, issues = [];
    for (const r of form.rules || []) {
      if (r.kind !== "sum_of") continue;
      const nums = [], bad = [];
      for (const x of r.of) {
        const v = get(x);
        if (v === "") continue;
        if (/^[0-9]+$/.test(v)) nums.push(parseInt(v, 10)); else bad.push(x);
      }
      const given = get(r.field);
      if (bad.length) {
        out[r.field] = "";
        for (const x of bad) issues.push({ rule: r.id, field: x, reason: `${r.reason}：数でない値があるため合計できない（${get(x)}）` });
        continue;
      }
      const total = nums.length ? String(nums.reduce((a, b) => a + b, 0)) : "";
      out[r.field] = total;
      if (given && given !== total) issues.push({ rule: r.id, field: r.field, reason: `${r.reason}：渡された合計 ${given} が各行の合計 ${total || "空欄"} と違う` });
    }
    return { values: out, issues };
  }
  /** 自動集計の欄か（画面では入力させず、計算した値を見せる） */
  const computedField = (form, id) => (form.rules || []).find((r) => r.kind === "sum_of" && r.field === id) || null;

  /** formkit.evaluate_rules と同じ。連動ルールの評価と判定の集計（未確認・未入力・要確認は合格に数えない） */
  function evaluateRules(form, values) {
    const get = (k) => (values[k] === undefined || values[k] === null ? "" : String(values[k]));
    const fields = Object.fromEntries(form.fields.map((f) => [f.id, f]));
    const issues = [...computedValues(form, values).issues];
    const unconfirmed = new Set();
    for (const r of form.rules || []) {
      const k = r.kind;
      if (k === "sum_of") continue;   // computedValues で評価済み
      if (k === "required_if") {
        const v = get(r.if.field);
        const hit = (r.if.in || []).includes(v) || (r.if.count && isCount(fields[r.if.field], v));
        if (hit && !get(r.then)) issues.push({ rule: r.id, field: r.then, reason: r.reason });
      } else if (k === "unconfirmed_if") {
        if (get(r.marker_field).includes(r.contains)) {
          unconfirmed.add(r.field);
          if (get(r.field)) issues.push({ rule: r.id, field: r.field, reason: r.conflict_reason || "未確認なのに判定が入っている" });
        }
      } else if (k === "sum_equals") {
        const jv = get(r.field);
        let total = 0;
        for (const x of r.of) total += countValue(fields[x], get(x)) || 0;
        const jn = countValue(fields[r.field], jv);
        if ((jn !== null && jn !== total) || (jn === null && total > 0)) {
          issues.push({ rule: r.id, field: r.field, reason: `${r.reason}（判定 ${jv || "空欄"}、種別の合計 ${total}）` });
        }
      } else {
        issues.push({ rule: r.id, field: null, reason: `未知のルール種別 ${k}（評価できないため停止）` });
      }
    }
    const counts = { 合格: 0, 不良: 0, 該当なし: 0, 要確認: 0, 未確認: 0, 未入力: 0 };
    for (const f of form.fields) {
      if (!f.judgment) continue;
      const v = get(f.id);
      if (unconfirmed.has(f.id) && !v) counts["未確認"] += 1;
      else if (!v) counts["未入力"] += 1;
      else if (isCount(f, v)) counts["不良"] += 1;
      else counts[JUDGE_CLASS[v] || "要確認"] += 1;
    }
    return { rule_issues: issues, judgments: counts };
  }

  // ---------------------------------------------------------------- 点検者台帳（formkit.validate_ledger / apply_ledgers と同じ）
  const LEDGER_QUALS = {};
  for (const q of ["g_tokurui", "g_o6", "g_o7"]) LEDGER_QUALS[q] = ["issue_date", "issue_no", "governor", "course_ym"];
  for (let i = 1; i <= 5; i++) LEDGER_QUALS[`g_k${i}`] = ["class", "issue_date", "issue_no", "governor", "course_ym"];
  for (const q of ["k_tokushu", "k_d1", "k_d2"]) LEDGER_QUALS[q] = ["issue_date", "issue_no", "expiry"];
  const LEDGER_PERSON_KEYS = ["id", "name", "address", "company", "tel", "note", "active", "qualifications"];
  const PLACEHOLDER = /\{([a-z_]+(?:\.[a-z0-9_]+)*)\}/g;

  /** 台帳の形を確かめる。知らない項目・重複した氏名があれば理由を返す（使わない） */
  function validateLedger(ledger) {
    const errs = [];
    if (!ledger || ledger.ledger !== "inspectors") errs.push("ledger が inspectors でない");
    const names = new Set(), ids = new Set();
    ((ledger && ledger.inspectors) || []).forEach((p, i) => {
      const who = p.id || `${i + 1}人目`;
      for (const k of Object.keys(p)) if (!LEDGER_PERSON_KEYS.includes(k) && !k.startsWith("$")) errs.push(`${who}: 知らない項目 ${k}`);
      if (!p.id || !p.name) errs.push(`${who}: id と name は必須`);
      if (ids.has(p.id)) errs.push(`id の重複: ${p.id}`);
      if (names.has(p.name)) errs.push(`氏名の重複: ${p.name}（氏名で選ぶため、同姓同名は区別の書き方を決める必要がある）`);
      ids.add(p.id); names.add(p.name);
      for (const [q, attrs] of Object.entries(p.qualifications || {})) {
        if (!LEDGER_QUALS[q]) { errs.push(`${who}: 知らない資格 ${q}`); continue; }
        for (const a of Object.keys(attrs || {})) if (!LEDGER_QUALS[q].includes(a)) errs.push(`${who}: ${q} の知らない項目 ${a}`);
      }
    });
    for (const k of Object.keys((ledger && ledger.company) || {})) if (!["name", "tel", "address"].includes(k)) errs.push(`company: 知らない項目 ${k}`);
    return errs;
  }

  function ledgerPath(obj, path) {
    for (const k of path.split(".")) {
      if (!obj || typeof obj !== "object" || !(k in obj)) return null;
      obj = obj[k];
    }
    return obj;
  }
  /** {company.name} などを台帳の値で埋める。1つでも空なら全体を空にする */
  function ledgerTemplate(tpl, ctx) {
    let out = tpl;
    for (const m of tpl.matchAll(PLACEHOLDER)) {
      const v = ledgerPath(ctx, m[1]);
      if (v === null || v === undefined || v === "") return "";
      out = out.replace(m[0], String(v));
    }
    return out;
  }

  /** 台帳を様式と値に当てる。戻り値 { form, data, info: { ledger, filled, differs } }（formkit.apply_ledgers と同じ） */
  function applyLedgers(form, data, ledgers) {
    const led = (ledgers || {}).inspectors || null;
    const people = ((led && led.inspectors) || []).filter((p) => p.active !== false);
    const byName = new Map(people.map((p) => [p.name, p]));
    const f2 = { ...form, fields: form.fields.map((f) => (f.allowed_from === "inspectors.name" ? { ...f, allowed: people.map((p) => p.name) } : f)) };
    const d2 = { ...data };
    const info = { ledger: !!led, filled: [], differs: [] };
    if (!led) return { form: f2, data: d2, info };
    for (const f of f2.fields) {
      if (!f.from_ledger) continue;
      const ctx = { company: led.company || {} };
      if (f.ledger_key) {
        const k = data[f.ledger_key];
        const rec = byName.get(k === undefined || k === null ? "" : String(k));
        if (!rec) continue;
        ctx.inspector = rec;
      }
      const v = ledgerTemplate(f.from_ledger, ctx);
      const cur = data[f.id] === undefined || data[f.id] === null ? "" : data[f.id];
      if (v && cur === "") { d2[f.id] = v; info.filled.push(f.id); }
      else if (v && String(cur) !== v) info.differs.push(f.id);
    }
    return { form: f2, data: d2, info };
  }

  // ---------------------------------------------------------------- 仮の決定（試用。docs/decisions-pending.md、2026-12-16）
  // 決定前の案を試すためのもの。帳票定義と PDF の作り方は変えず、値（引き継ぎ）と完了の止め方だけに効く。決まったら定義・formkit へ移す

  /** 和暦・西暦の日付を比べられる数（年*10000+月*100+日）にする。読めなければ null。「R10年3月31日」「H31年3月18日」「2026年12月16日」「8年12月16日」(令和) */
  const ERA = { M: 1867, T: 1911, S: 1925, H: 1988, R: 2018, 明: 1867, 大: 1911, 昭: 1925, 平: 1988, 令: 2018 };
  function parseJpDate(s, defaultEra) {
    if (!s) return null;
    const m = String(s).replace(/\s/g, "").match(/^(?:(令和|平成|昭和|[MTSHR明大昭平令])元?)?(\d{1,4}|元)年(\d{1,2})月(?:(\d{1,2})日)?$/);
    if (!m) return null;
    let y = m[2] === "元" ? 1 : parseInt(m[2], 10);
    const era = m[1] ? ERA[m[1][0]] : (y < 100 ? ERA[defaultEra || "R"] : 0);
    y += era;
    return y * 10000 + parseInt(m[3], 10) * 100 + (m[4] ? parseInt(m[4], 10) : 31);   // 年月だけなら月末
  }

  /**
   * 仮 A-2：消火器管理票の行から、その２ の器種別集計表の値を作る。
   * 器種＝管理票の「種別」ごと（出てきた順）、設置数＝種別の入った行数、点検数＝判定の入った行数、合格数＝判定が ○ の行数。
   * 未確認・不良・空欄は合格数に入れない。要修理数・廃棄数は作らない（手入力）。6 器種を超えたら作らずに理由を返す
   */
  function kanriSummary(kanriValuesList, rowsPerSheet) {
    const order = [], acc = {};
    for (const vals of kanriValuesList) {
      for (let i = 1; i <= rowsPerSheet; i++) {
        const kind = String(vals[`r${i}_kind`] || "").trim();
        if (!kind) continue;
        if (!acc[kind]) { acc[kind] = { installed: 0, inspected: 0, passed: 0 }; order.push(kind); }
        const j = String(vals[`r${i}_judge`] || "").trim();
        acc[kind].installed++;
        if (j) acc[kind].inspected++;
        if (j === "○") acc[kind].passed++;
      }
    }
    if (order.length > 6) return { values: {}, error: `器種が ${order.length} 種類あり、集計表の 6 行に入らない（${order.join("・")}）` };
    const values = {};
    order.forEach((k, n) => {
      values[`sum${n + 1}_name`] = k;
      values[`sum${n + 1}_installed`] = String(acc[k].installed);
      values[`sum${n + 1}_inspected`] = String(acc[k].inspected);
      values[`sum${n + 1}_passed`] = String(acc[k].passed);
    });
    return { values, error: null };
  }

  /**
   * 仮 B-2：点検資格者（k_*）の有効期限が点検日より前なら止める理由を返す。消防設備士の講習期限は数え方が複雑なので照らさない。
   * 期限・点検日が読めなければ「確かめられない」として止める（推測で通さない）
   */
  function expiryIssues(person, inspectDate) {
    const out = [];
    const d = parseJpDate(inspectDate);
    for (const [q, a] of Object.entries((person && person.qualifications) || {})) {
      if (!q.startsWith("k_") || !a || !a.expiry) continue;
      const e = parseJpDate(a.expiry);
      if (d === null || e === null) out.push(`${person.name}：${q} の有効期限（${a.expiry}）と点検日（${inspectDate || "空欄"}）を比べられない`);
      else if (e < d) out.push(`${person.name}：点検資格者（${q}）の有効期限 ${a.expiry} が点検日 ${inspectDate} より前`);
    }
    return out;
  }

  /** 円数字に直す（テンキーで打った本数 → ③）。50 を超えると null */
  function toCircled(n) {
    if (n >= 1 && n <= 20) return String.fromCodePoint(0x2460 + n - 1);
    if (n >= 21 && n <= 35) return String.fromCodePoint(0x3251 + n - 21);
    if (n >= 36 && n <= 50) return String.fromCodePoint(0x32b1 + n - 36);
    return null;
  }

  const api = { parseJpDate, kanriSummary, expiryIssues, makeFont, checkValue, planField, splitParts, matchOptions, evaluateRules, computedValues, computedField, validateLedger, applyLedgers, ledgerTemplate, countValue, isCount,
    circledNumber, toCircled, fsize, fpad, fcap, flead, isMultiline, DATE_LABELS, JUDGE_CLASS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.YegoCore = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
