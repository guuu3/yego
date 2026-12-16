#!/usr/bin/env python3
"""アプリ（app/）向けの書き出し。

1. app/data/forms.json … 各型の最新版の定義に、formkit が決めた欄の配置（欄内の印字の扱い）と
   フォントの字幅・字の有無の表を添えたもの。アプリはこれだけで帳票ページを描き、値を確かめる
2. app/test/vectors.json … 値の確かめ（入れられるか・理由の種類）と判定の集計・連動ルールの、
   formkit（Python）での結果。アプリの判定（app/core.js）がこれと一致することを試験で確かめる
   （判定の計算を UI 側で別に持たない：円卓 議題1 Q2・議題2 の合意。JS は同じ規則の写しで、一致は試験で保証する）

使い方: python3 tools/formkit/export_app.py
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
import formkit as fk  # noqa: E402
from pypdf import PdfWriter  # noqa: E402
from selftest import latest_definitions  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
APP = os.path.join(REPO, "app")

FIELD_KEYS = ("id", "label", "input_type", "layer", "rect", "coord_status", "allowed", "allowed_pending", "allowed_count",
              "capacity", "font_size", "padding", "line_height", "valign", "align", "judgment", "parts", "source",
              "format", "unit", "lock", "allowed_from", "from_ledger", "ledger_key")
FORM_KIND = {"設備様式": "法定様式", "共通様式": "法定様式"}


def _ranges(cps):
    out, st, pv = [], None, None
    for cp in sorted(cps):
        if st is None:
            st = pv = cp
        elif cp == pv + 1:
            pv = cp
        else:
            out.append([st, pv]); st = pv = cp
    if st is not None:
        out.append([st, pv])
    return out


def font_table(ttf=fk.DEFAULT_TTF):
    from fontTools.ttLib import TTFont
    f = TTFont(ttf)
    cm, h, upm = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    widths = {}
    for cp, g in cm.items():
        widths.setdefault(round(h[g][0] * 1000 / upm), []).append(cp)
    assert set(widths) <= {500, 1000}, f"字幅が半角・全角の2種でない: {sorted(widths)}"
    return {"name": os.path.basename(ttf), "half": _ranges(widths.get(500, [])), "covered": _ranges(cm.keys()),
            "ascent": f["hhea"].ascent / upm, "descent": f["hhea"].descent / upm}


def export_layout(defn, f):
    lay = fk.field_layout(defn, f)
    out = {"kind": lay["kind"]}
    if lay.get("warning"):
        out["warning"] = lay["warning"]
    if lay.get("marks"):
        out["marks"] = lay["marks"]   # 記号を図形で描く（symbol_marks、3(c)）
    if lay["kind"] == "options":
        out["tokens"] = [{"text": t["text"], "ellipses": [[round(v, 3) for v in e] for e in fk.option_ellipses([t])]}
                         for t in lay["tokens"]]
    elif lay["kind"] == "slots":
        out["slots"] = lay["slots"]
    elif lay["kind"] == "below":
        out["rect"] = lay["rect"]
    return out


def form_name(defn):
    return defn.get("title", defn["form_id"])


def app_form(d, path=None):
    """定義1つを、アプリが使う形（欄の配置つき）にする。app_pdf_check.py でも使う"""
    fields = []
    for f in d["fields"]:
        x = {k: f[k] for k in FIELD_KEYS if k in f}
        x["layout"] = export_layout(d, f)
        lay = x["layout"]
        vr = lay["rect"] if lay["kind"] == "below" else lay["slots"][0]["rect"] if lay["kind"] == "slots" else f.get("rect")
        x["multiline"] = fk.is_multiline(f, vr)   # 画面の入力部品（1行／複数行）。判定は core.js が値の範囲ごとに計算する
        x["lead"] = fk.flead(f)
        fields.append(x)
    return {
        "form_id": d["form_id"], "version": d["version"], "title": form_name(d),
        "legal_basis": d.get("legal_basis", ""), "family": d.get("family", ""),
        "kind": "社内様式" if "法定様式ではない" in d.get("legal_basis", "") else "法定様式",
        "equipment": d.get("equipment"), "lineage": d.get("lineage", ""),
        "page_size": d["page_size"], "lines": d["lines"], "chars": d.get("chars", []),
        "line_style": d.get("line_style", "stroke"),
        "fields": fields, "rules": d.get("rules", []),
        "repeat": d.get("repeat"), "sheet_counter": d.get("sheet_counter"),
        "definition_path": os.path.relpath(path, REPO) if path else None,
    }


def export_forms():
    forms = [app_form(fk.load(path), path) for _fid, path in sorted(latest_definitions().items())]
    return {"generated_by": "tools/formkit/export_app.py", "font": font_table(), "forms": forms}


# ---------------------------------------------------------------- 試験ベクトル
def issue_kind(text: str) -> str:
    t = re.sub(r"^(year|month|day): ", "", text)
    for k in ("判定保留", "許容値外", "行数超過", "1行の欄に改行", "1行の文字数超過", "フォントに無い字", "欄の高さ超過",
              "欄幅超過", "印字された選択肢に無い値", "日付を"):
        if t.startswith(k):
            return k
    return "その他:" + t[:20]


def candidate_values(f, dummy):
    vals = {"", "○", "×", "／", "△", "③", "㉑", "3", "0", "999", "1000", "あ", "A\nB", "🙂", "試験 太郎",
            "2026年11月13日", "R8.11.13", "2026-11-13", "R7年12月", "来週", "12", "12.5", "DC 24V"}
    for a in (f.get("allowed") or []) + (f.get("allowed_pending") or []):
        vals.add(a)
    if dummy not in (None, ""):
        vals.add(str(dummy))
    cap = fk.fcap(f)
    for n in {cap.get("max_chars_per_line"), cap.get("max_chars")} - {None}:
        vals |= {"あ" * n, "あ" * (n + 1)}
    r = f.get("rect")
    if r:
        n = int((r[2] - r[0]) // fk.fsize(f))
        vals |= {"あ" * max(n - 1, 1), "あ" * n, "あ" * (n + 1), "1" * (2 * n + 1)}
    if (cap.get("max_lines") or 0) > 1 or fk.is_multiline(f):
        ml = cap.get("max_lines") or 3
        vals |= {"\n".join(["い"] * ml), "\n".join(["い"] * (ml + 1))}
    return sorted(vals)


def export_vectors(forms_dir_data):
    lat = latest_definitions()
    dummy_dir = os.path.join(REPO, "forms", "data", "test")
    allvals = []
    plan = []
    for fid, path in sorted(lat.items()):
        d = fk.load(path)
        dp = os.path.join(dummy_dir, f"{fid}.dummy.json")
        dummy = fk.load(dp) if os.path.exists(dp) else {}
        for f in d["fields"]:
            vs = candidate_values(f, dummy.get(f["id"]))
            plan.append((fid, d, f, vs))
            allvals += vs
    ef = fk.EmbeddedFont(PdfWriter(), fk.DEFAULT_TTF, "".join(allvals))
    value_cases = []
    for fid, d, f, vs in plan:
        lay = fk.field_layout(d, f)
        for v in vs:
            _specs, issues = fk.plan_field(f, lay, v, v, ef, f["id"])
            value_cases.append({"form": fid, "field": f["id"], "value": v, "kinds": sorted({issue_kind(i) for i in issues})})
    rule_cases = []
    for fid, path in sorted(lat.items()):
        d = fk.load(path)
        dp = os.path.join(dummy_dir, f"{fid}.dummy.json")
        dummy = {k: str(v) for k, v in (fk.load(dp) if os.path.exists(dp) else {}).items() if not k.startswith("$")}
        sets = [("dummy", dummy), ("empty", {})]
        judges = [f["id"] for f in d["fields"] if f.get("judgment")]
        for j in judges[:3]:
            sets += [(f"{j}=×", dict(dummy, **{j: "×"})), (f"{j}=2", dict(dummy, **{j: "2"}))]
        for r in d.get("rules", []):
            if r["kind"] == "sum_equals":
                kinds = r["of"]
                sets += [(f"{r['id']} ok", dict(dummy, **{kinds[0]: "③", r["field"]: "3"})),
                         (f"{r['id']} ng", dict(dummy, **{kinds[0]: "③", r["field"]: "2"})),
                         (f"{r['id']} ○", dict(dummy, **{kinds[0]: "②", r["field"]: "○"}))]
                break
        for r in d.get("rules", []):
            if r["kind"] == "sum_of":
                rows = {k: v for k, v in dummy.items() if not k.startswith("total_")}
                sets += [(f"{r['id']} 計算", rows), (f"{r['id']} 食い違い", dict(dummy, **{r["field"]: "999"})),
                         (f"{r['id']} 数でない", dict(rows, **{r["of"][1]: "十"})), (f"{r['id']} 全部空欄", {})]
                break
        for r in d.get("rules", []):
            if r["kind"] == "unconfirmed_if":
                sets += [(f"{r['id']} 未確認", dict(dummy, **{r["marker_field"]: "客先都合により未確認", r["field"]: ""})),
                         (f"{r['id']} 矛盾", dict(dummy, **{r["marker_field"]: "未確認", r["field"]: "○"}))]
                break
        for name, vals in sets:
            ev = fk.evaluate_rules(d, vals)
            rule_cases.append({"form": fid, "case": name, "values": vals, "judgments": ev["judgments"],
                               "rule_fields": sorted(i["field"] or "" for i in ev["rule_issues"]),
                               "computed": fk.computed_values(d, vals)[0]})
    # 点検者台帳：形の確かめと、台帳を当てた結果（選べる値・台帳から入る値・違いの記録・点検者名の値の確かめ）
    led = fk.load(os.path.join(dummy_dir, "INSPECTORS.dummy.json"))
    bad = json.loads(json.dumps(led)); bad["inspectors"].append(dict(led["inspectors"][0], id="I009"))
    bad2 = json.loads(json.dumps(led)); bad2["inspectors"][1]["qualifications"]["g_k9"] = {}; bad2["company"]["fax"] = "0"
    ledger_valid = [{"case": n, "ledger": l, "n_errors": len(fk.validate_ledger(l))} for n, l in (("dummy", led), ("同姓同名", bad), ("知らない項目", bad2))]
    ledger_cases = []
    for fid, path in sorted(lat.items()):
        d = fk.load(path)
        if not any(f.get("allowed_from") or f.get("from_ledger") for f in d["fields"]):
            continue
        dp = os.path.join(dummy_dir, f"{fid}.dummy.json")
        dummy = {k: v for k, v in (fk.load(dp) if os.path.exists(dp) else {}).items() if not k.startswith("$")}
        names = [f["id"] for f in d["fields"] if f.get("allowed_from")]
        sets = [("dummy", dummy), ("empty", {}), ("花子", {n: "試験 花子" for n in names}), ("退職", {n: "退職 次郎" for n in names}),
                ("違う値", dict({n: "試験 太郎" for n in names}, **{f["id"]: "別の値" for f in d["fields"] if f.get("from_ledger")}))]
        for name, vals in sets:
            for use in (True, False):
                d2, v2, info = fk.apply_ledgers(d, vals, {"inspectors": led} if use else None)
                f2 = {f["id"]: f for f in d2["fields"]}
                kinds = {n: sorted({issue_kind(i) for i in fk.plan_field(f2[n], fk.field_layout(d2, f2[n]), str(v2.get(n, "")),
                                                                         v2.get(n, ""), ef, n)[1]}) for n in names}
                ledger_cases.append({"form": fid, "case": name, "ledger": use, "values": vals,
                                     "allowed": {n: f2[n]["allowed"] for n in names}, "data": v2, "info": info, "name_kinds": kinds})
    return {"value_cases": value_cases, "rule_cases": rule_cases, "ledger_valid": ledger_valid, "ledger_cases": ledger_cases,
            "ledger": led}


def main():
    os.makedirs(os.path.join(APP, "data"), exist_ok=True)
    os.makedirs(os.path.join(APP, "test"), exist_ok=True)
    forms = export_forms()
    with open(os.path.join(APP, "data", "forms.json"), "w", encoding="utf-8") as fh:
        json.dump(forms, fh, ensure_ascii=False, separators=(",", ":"))
    vec = export_vectors(forms)
    with open(os.path.join(APP, "test", "vectors.json"), "w", encoding="utf-8") as fh:
        json.dump(vec, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"forms {len(forms['forms'])}  value_cases {len(vec['value_cases'])}  rule_cases {len(vec['rule_cases'])}")


if __name__ == "__main__":
    main()
