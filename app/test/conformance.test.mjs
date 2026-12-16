// app/core.js の判定が formkit（Python）と一致するかの試験。
// 前提: python3 tools/formkit/export_app.py で app/data/forms.json と app/test/vectors.json を書き出してあること
//   実行: node app/test/conformance.test.mjs   （まとめて: sh app/test/run.sh）
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const core = require(join(here, "..", "core.js"));
const data = JSON.parse(readFileSync(join(here, "..", "data", "forms.json"), "utf8"));
const vec = JSON.parse(readFileSync(join(here, "vectors.json"), "utf8"));
const font = core.makeFont(data.font);
const forms = Object.fromEntries(data.forms.map((f) => [f.form_id, f]));

let fail = 0;
const show = [];
for (const c of vec.value_cases) {
  const f = forms[c.form].fields.find((x) => x.id === c.field);
  const got = [...new Set(core.planField(font, f, c.value).issues.map((i) => i.kind))].sort();
  if (JSON.stringify(got) !== JSON.stringify(c.kinds)) {
    fail++;
    if (show.length < 15) show.push(`値 ${c.form}.${c.field} ${JSON.stringify(c.value)}: formkit ${JSON.stringify(c.kinds)} app ${JSON.stringify(got)}`);
  }
}
const vOk = vec.value_cases.length - fail;
let rfail = 0;
for (const c of vec.rule_cases) {
  const ev = core.evaluateRules(forms[c.form], c.values);
  const fields = ev.rule_issues.map((i) => i.field || "").sort();
  const comp = core.computedValues(forms[c.form], c.values).values;
  const ok = JSON.stringify(ev.judgments) === JSON.stringify(c.judgments) && JSON.stringify(fields) === JSON.stringify(c.rule_fields)
    && JSON.stringify(comp) === JSON.stringify(c.computed);
  if (!ok) {
    rfail++;
    if (show.length < 30) show.push(`ルール ${c.form} ${c.case}: formkit ${JSON.stringify([c.judgments, c.rule_fields])} app ${JSON.stringify([ev.judgments, fields])}`);
  }
}
// 点検者台帳
let lfail = 0, ln = 0;
for (const c of vec.ledger_valid || []) {
  ln++;
  const n = core.validateLedger(c.ledger).length;
  if (n !== c.n_errors) { lfail++; show.push(`台帳の確かめ ${c.case}: formkit ${c.n_errors} app ${n}`); }
}
for (const c of vec.ledger_cases || []) {
  ln++;
  const r = core.applyLedgers(forms[c.form], c.values, c.ledger ? { inspectors: vec.ledger } : null);
  const allowed = Object.fromEntries(Object.keys(c.allowed).map((n) => [n, r.form.fields.find((f) => f.id === n).allowed]));
  const kinds = Object.fromEntries(Object.keys(c.name_kinds).map((n) => {
    const f = r.form.fields.find((x) => x.id === n);
    return [n, [...new Set(core.planField(font, f, String(r.data[n] === undefined ? "" : r.data[n])).issues.map((i) => i.kind))].sort()];
  }));
  const got = JSON.stringify([allowed, r.data, r.info, kinds]);
  const exp = JSON.stringify([c.allowed, c.data, c.info, c.name_kinds]);
  if (got !== exp) { lfail++; if (show.length < 40) show.push(`台帳 ${c.form} ${c.case} ${c.ledger}: formkit ${exp.slice(0, 300)} app ${got.slice(0, 300)}`); }
}
// 補助関数の単体
const unit = [
  ["丸数字 ③→3", core.circledNumber("③") === 3],
  ["丸数字 ㊿→50", core.circledNumber("㊿") === 50],
  ["toCircled 21→㉑", core.toCircled(21) === "㉑"],
  ["toCircled 51→null", core.toCircled(51) === null],
];
// 記号を図形で描く型（symbol_marks、3(c)）：○ は図形だけ・文字は描かない、個数は文字のまま（PDF の一致は app_pdf_check の MARKS）
{
  const circ = [["E", 50, 50, 7, 7, 0.5]];
  const fm = { id: "j", input_type: "記号", allowed: ["○", "／"], rect: [40, 40, 60, 60], allowed_count: { min: 1, max: 9 },
    layout: { kind: "plain", marks: { "○": circ } } };
  const a1 = core.planField(font, fm, "○"), a2 = core.planField(font, fm, "3");
  unit.push(["記号 ○ は図形", JSON.stringify(a1.ellipses) === JSON.stringify(circ) && a1.draws[0].text === ""]);
  unit.push(["記号の個数は文字", a2.ellipses.length === 0 && a2.draws[0].text === "3"]);
}
// 仮 A-2・B-2（試用中の仮の決定。docs/decisions-pending.md）
{
  const P = core.parseJpDate;
  unit.push(["和暦 R7年3月31日", P("R7年3月31日") === 20250331]);
  unit.push(["和暦 令和元年5月1日", P("令和元年5月1日") === 20190501]);
  unit.push(["西暦 2026年12月16日", P("2026年12月16日") === 20261216]);
  unit.push(["年月だけは月末扱い", P("H31年3月") === 20190331]);
  unit.push(["読めない日付は null", P("来年") === null && P("") === null]);
  const k = core.kanriSummary([{ r1_kind: "粉末", r1_judge: "○", r2_kind: "粉末", r2_judge: "×", r3_kind: "強化液", r3_judge: "○", r4_kind: "粉末" }], 34);
  unit.push(["A-2 器種別集計（未点検・不良は合格に入れない）", JSON.stringify(k.values) === JSON.stringify({
    sum1_name: "粉末", sum1_installed: "3", sum1_inspected: "2", sum1_passed: "1",
    sum2_name: "強化液", sum2_installed: "1", sum2_inspected: "1", sum2_passed: "1" }) && k.error === null]);
  const many = {}; ["A", "B", "C", "D", "E", "F", "G"].forEach((x, i) => { many[`r${i + 1}_kind`] = x; });
  const k7 = core.kanriSummary([many], 34);
  unit.push(["A-2 7 器種は作らず理由", k7.error && Object.keys(k7.values).length === 0]);
  const hanako = { name: "花子", qualifications: { k_d1: { expiry: "R7年3月31日" }, s_4: { expiry: "R1年1月1日" } } };
  unit.push(["B-2 期限切れで止める（k_ のみ）", core.expiryIssues(hanako, "2026年12月16日").length === 1]);
  unit.push(["B-2 期限内は通す", core.expiryIssues(hanako, "R7年3月31日").length === 0]);
  unit.push(["B-2 点検日が読めなければ止める", core.expiryIssues(hanako, "").length === 1]);
}
const ufail = unit.filter(([, ok]) => !ok);
console.log(show.join("\n"));
console.log(`値の確かめ ${vOk}/${vec.value_cases.length} 一致、判定・ルール ${vec.rule_cases.length - rfail}/${vec.rule_cases.length} 一致、台帳 ${ln - lfail}/${ln} 一致、単体 ${unit.length - ufail.length}/${unit.length}`);
for (const [n] of ufail) console.log("FAIL", n);
process.exit(fail || rfail || lfail || ufail.length ? 1 : 0);
