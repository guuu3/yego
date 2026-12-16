#!/usr/bin/env python3
"""アプリの PDF 生成（app/pdf.js）が formkit（package.py）と同じ PDF を作るかの突き合わせ。

同じ定義・同じ値から両方で PDF を作り、次を比べる：
  欄（名前・矩形・種類・フラグ・値・選択肢・最大字数・揃え）／欄の外観の描画命令（数値は ±0.0015pt）／
  設備リンク（矩形・行き先・最前面）／ページの固定文字（字・位置・大きさ）と罫線／入れなかった値の欄 ID／
  枚数表示／画像にしたときの差（pdftoppm）
試験の物件は全て架空（ダミーデータと、許容外・長すぎる値などを仕込んだもの）。

使い方: python3 tools/formkit/app_pdf_check.py [--keep <出力フォルダ>]
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(__file__))
import formkit as fk  # noqa: E402
import package  # noqa: E402
from export_app import app_form, candidate_values  # noqa: E402
from selftest import latest_definitions  # noqa: E402
from pypdf import PdfReader  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NUM = re.compile(r"^-?\d+(\.\d+)?$")


def load_spec_paths(spec_path):
    spec = fk.load(spec_path)
    base = os.path.dirname(os.path.abspath(spec_path))
    out = copy.deepcopy(spec)
    for s in out["sheets"]:
        s["definition"] = fk.load(os.path.join(base, s["definition"]))
        if not isinstance(s.get("data"), dict):
            s["data"] = fk.load(os.path.join(base, s["data"]))
    return out


def dummy(fid):
    p = os.path.join(REPO, "forms", "data", "test", f"{fid}.dummy.json")
    return {k: v for k, v in (fk.load(p) if os.path.exists(p) else {}).items() if not k.startswith("$")}


def cases():
    yield "TEST-PKG", load_spec_paths(os.path.join(REPO, "forms", "packages", "test", "TEST-PKG.json"))
    # 保留（暫定の表示値）・座標未確定・lock・未解決リンクの道
    sp = load_spec_paths(os.path.join(REPO, "forms", "packages", "test", "TEST-PKG.json"))
    a4 = sp["sheets"][0]["definition"]
    for f in a4["fields"]:
        if f["id"] == "judge_1":
            f["allowed_pending"] = ["◎"]
        if f["id"] == "area":
            f["coord_status"] = "未確定"
        if f["id"] == "name":
            f["lock"] = True
    sp["sheets"][0]["data"] = dict(sp["sheets"][0]["data"], judge_1="◎", remarks="1行目\n2行目\n3行目")
    sp["links"].append({"from": "cover", "field": "equip_1", "to_equipment": "自動火災報知設備"})
    sp["links"].append({"from": "nosheet", "field": "equip_1", "to_equipment": "消火器具"})
    yield "TEST-HOLD", sp
    lat = sorted(latest_definitions().items())
    sheets = []
    for fid, path in lat:
        d = fk.load(path)
        sheets.append({"key": fid.lower(), "definition": d, "data": dummy(fid), "equipment": d.get("equipment"),
                       "series": "kanri" if fid == "SHOKAKI-KANRI" else None})
        if fid == "SHOKAKI-KANRI":
            sheets.append({"key": "kanri2", "definition": d, "data": {}, "equipment": d.get("equipment"), "series": "kanri"})
    led = fk.load(os.path.join(REPO, "forms", "data", "test", "INSPECTORS.dummy.json"))
    # 様式第1 の設備リストから行ごとのリンク（消火器具は作成、屋内消火栓設備はパッケージに無いので未解決）
    yield "ALL-DUMMY", {"package_id": "APP-PDF-ALL", "sheets": sheets, "ledgers": {"inspectors": led},
                        "links": [{"from": "bekki-1", "field": "equipment_rows", "by_row": True}]}
    # 台帳から埋める：点検者名だけ渡し、一覧表・所属会社は台帳から（台帳なしは保留になる）
    lsheets = []
    for fid in ("BEKKI-3", "KOKUJI-01-1", "KOKUJI-11-1"):
        d = fk.load(dict(lat)[fid])
        names = {f["id"]: "試験 花子" for f in d["fields"] if f.get("allowed_from")}
        lsheets.append({"key": fid.lower(), "definition": d, "data": names, "equipment": None, "series": None})
    yield "LEDGER", {"package_id": "APP-PDF-LEDGER", "sheets": lsheets, "links": [], "ledgers": {"inspectors": led}}
    yield "NO-LEDGER", {"package_id": "APP-PDF-NOLEDGER", "sheets": copy.deepcopy(lsheets), "links": []}
    # 記号を図形で描く型（symbol_marks、3(c)）：○・／・× と個数（文字のまま）を混ぜる。形は試験用の値
    mk = {"○": {"kind": "circle", "size": 0.7, "line_width": 0.5}, "／": {"kind": "slash", "inset": 0.1, "line_width": 0.5},
          "×": {"kind": "cross", "inset": 0.15, "line_width": 0.4}}
    msheets = []
    for fid in ("KOKUJI-01-1", "KOKUJI-11-2", "BEKKI-2"):
        d = fk.load(dict(lat)[fid])
        d["symbol_marks"] = {"coord_status": "確定", "source": "app_pdf_check", "marks": mk}
        data = dummy(fid)
        sym = [f for f in d["fields"] if f["input_type"] == "記号"]
        for i, f in enumerate(sym):
            al = [v for v in (f.get("allowed") or []) if v in mk] or list(f.get("allowed") or [])
            if al:
                data[f["id"]] = al[i % len(al)]
        msheets.append({"key": fid.lower(), "definition": d, "data": data, "equipment": None, "series": None})
    yield "MARKS", {"package_id": "APP-PDF-MARKS", "sheets": msheets, "links": [], "ledgers": {"inspectors": led}}
    # 値を仕込んだもの：欄ごとに試験ベクトルの候補（許容外・長すぎる・改行・丸数字・日付の書き方 など）を順に入れる
    for shift in (1, 2, 3):
        sh = []
        for fid, path in lat:
            d = fk.load(path)
            data = dummy(fid)
            for i, f in enumerate(d["fields"]):
                vs = candidate_values(f, data.get(f["id"]))
                data[f["id"]] = vs[(i * 7 + shift * 3) % len(vs)]
            if shift == 3:   # 日付を dict で渡す形
                for f in d["fields"]:
                    if f.get("parts"):
                        data[f["id"]] = {"year": "8", "month": "12", "day": "16"}
            sh.append({"key": fid.lower(), "definition": d, "data": data, "equipment": d.get("equipment"), "series": None})
        yield f"BAD-{shift}", {"package_id": f"APP-PDF-BAD{shift}", "sheets": sh, "links": [],
                               "ledgers": {"inspectors": led} if shift != 2 else {}}


def to_js(spec):
    return {"package_id": spec.get("package_id"), "links": spec.get("links", []), "ledgers": spec.get("ledgers") or {},
            "sheets": [{"key": s["key"], "form": app_form(s["definition"]), "data": s.get("data") or {},
                        "equipment": s.get("equipment"), "series": s.get("series")} for s in spec["sheets"]]}


def widgets(pdf):
    r = PdfReader(pdf)
    out, links = {}, []
    for pno, page in enumerate(r.pages):
        annots = [a.get_object() for a in (page.get("/Annots") or [])]
        for i, a in enumerate(annots):
            if a.get("/Subtype") == "/Widget":
                ap = a["/AP"]["/N"].get_object().get_data().decode("latin-1")
                out[str(a["/T"])] = {
                    "page": pno, "rect": [float(v) for v in a["/Rect"]], "FT": str(a.get("/FT")), "Ff": int(a.get("/Ff", 0)),
                    "Q": int(a.get("/Q", 0)), "V": str(a.get("/V", "")), "TU": str(a.get("/TU", "")), "DA": str(a.get("/DA")),
                    "Opt": [str(o) for o in a.get("/Opt", [])], "MaxLen": a.get("/MaxLen"), "ap": ap}
            elif a.get("/Subtype") == "/Link":
                dest = a["/Dest"][0].get_object()
                to = next(k for k, p in enumerate(r.pages) if p.get_object() == dest)
                links.append({"page": pno, "rect": [round(float(v), 3) for v in a["/Rect"]], "to": to, "last": i == len(annots) - 1})
    return out, links, len(r.pages)


def same_ops(a, b, tol=0.0015):
    ta, tb = a.split(), b.split()
    if len(ta) != len(tb):
        return False, f"命令の数 {len(ta)} ≠ {len(tb)}"
    for x, y in zip(ta, tb):
        if NUM.match(x) and NUM.match(y):
            if abs(float(x) - float(y)) > tol:
                return False, f"{x} ≠ {y}"
        elif x != y:
            return False, f"{x} ≠ {y}"
    return True, ""


def static_layer(pdf):
    import pdfplumber
    out = []
    with pdfplumber.open(pdf) as doc:
        for p in doc.pages:
            chars = sorted((c["text"], round(c["matrix"][4], 2), round(c["matrix"][5], 2), round(c["size"], 2)) for c in p.chars)
            lines = sorted((round(l["x0"], 2), round(l["top"], 2), round(l["x1"], 2), round(l["bottom"], 2)) for l in p.lines + p.rects)
            out.append((chars, lines))
    return out


def render_diff(a, b, tmp):
    from PIL import Image, ImageChops
    res = []
    for name, src in (("py", a), ("js", b)):
        err = subprocess.run(["pdftoppm", "-r", "60", "-gray", src, os.path.join(tmp, name)], capture_output=True, text=True).stderr
        res.append(err.strip())
    pages = sorted(f for f in os.listdir(tmp) if f.startswith("py-"))
    worst = 0.0
    for f in pages:
        ia, ib = Image.open(os.path.join(tmp, f)), Image.open(os.path.join(tmp, "js" + f[2:]))
        diff = ImageChops.difference(ia, ib).point(lambda v: 255 if v > 64 else 0)
        n = diff.histogram()[255]
        worst = max(worst, n / (ia.size[0] * ia.size[1]))
    return worst, res


def check(name, spec, outdir):
    py_pdf, js_pdf = os.path.join(outdir, f"{name}.py.pdf"), os.path.join(outdir, f"{name}.js.pdf")
    py_rep = package.assemble(copy.deepcopy(spec), py_pdf)
    inp = os.path.join(outdir, f"{name}.in.json")
    with open(inp, "w", encoding="utf-8") as fh:
        json.dump(to_js(spec), fh, ensure_ascii=False)
    rep_path = os.path.join(outdir, f"{name}.js.json")
    run = subprocess.run(["node", os.path.join(REPO, "app", "test", "pdf_build.mjs"), inp, js_pdf, rep_path], capture_output=True, text=True)
    if run.returncode:
        return [f"JS の生成が失敗: {run.stderr[-800:]}"], {}
    js_rep = json.load(open(rep_path, encoding="utf-8"))
    probs = []
    wp, lp, np_ = widgets(py_pdf)
    wj, lj, nj = widgets(js_pdf)
    if np_ != nj:
        probs.append(f"ページ数 {np_} ≠ {nj}")
    if set(wp) != set(wj):
        probs.append(f"欄名の差 py のみ {sorted(set(wp) - set(wj))[:5]} js のみ {sorted(set(wj) - set(wp))[:5]}")
    ap_same = 0
    for k in sorted(set(wp) & set(wj)):
        a, b = wp[k], wj[k]
        for key in ("page", "FT", "Ff", "Q", "V", "TU", "DA", "Opt", "MaxLen"):
            if a[key] != b[key]:
                probs.append(f"{k} {key}: {a[key]!r} ≠ {b[key]!r}")
        if any(abs(x - y) > 0.001 for x, y in zip(a["rect"], b["rect"])):
            probs.append(f"{k} Rect: {a['rect']} ≠ {b['rect']}")
        ok, why = same_ops(a["ap"], b["ap"])
        if ok:
            ap_same += 1
        else:
            probs.append(f"{k} 外観: {why}")
    if lp != lj:
        probs.append(f"リンク {lp} ≠ {lj}")
    sp, sj = static_layer(py_pdf), static_layer(js_pdf)
    for i, ((cp, lnp), (cj, lnj)) in enumerate(zip(sp, sj)):
        if cp != cj:
            d1 = [c for c in cp if c not in cj][:3]
            d2 = [c for c in cj if c not in cp][:3]
            probs.append(f"p{i + 1} 固定文字の差 {len(cp)}/{len(cj)} py のみ {d1} js のみ {d2}")
        if lnp != lnj:
            probs.append(f"p{i + 1} 罫線の差 {len(lnp)}/{len(lnj)}")
    for a, b in zip(py_rep["sheets"], js_rep["sheets"]):
        ia = sorted(x["id"] for x in a["value_issues"])
        ib = sorted(x["id"] for x in b["value_issues"])
        if ia != ib:
            probs.append(f"{a['key']} 入れなかった値 py {ia[:6]} js {ib[:6]}")
        ha, hb = sorted(x["id"] for x in a["holds"]), sorted(x["id"] for x in b["holds"])
        if ha != hb or a["ledger_filled"] != b["ledger_filled"] or a["ledger_differs"] != b["ledger_differs"]:
            probs.append(f"{a['key']} 保留・台帳 py {ha[:4]} {a['ledger_filled']} {a['ledger_differs'][:3]} js {hb[:4]} {b['ledger_filled']} {b['ledger_differs'][:3]}")
        if (a["fields_created"], a["fields_skipped"]) != (b["fields_created"], b["fields_skipped"]):
            probs.append(f"{a['key']} 欄の数 {a['fields_created']},{a['fields_skipped']} ≠ {b['fields_created']},{b['fields_skipped']}")
    if py_rep["counters"] != js_rep["counters"]:
        probs.append(f"枚数表示 {py_rep['counters']} ≠ {js_rep['counters']}")
    strip = lambda ls: [{k: v for k, v in x.items()} for x in ls]
    if strip(py_rep["links"]) != strip(js_rep["links"]):
        probs.append(f"リンクの記録 {py_rep['links']} ≠ {js_rep['links']}")
    with tempfile.TemporaryDirectory() as tmp:
        worst, errs = render_diff(py_pdf, js_pdf, tmp)
    if worst > 0.001:
        probs.append(f"画像の差 {worst:.4%}")
    extra = sorted(set(errs[1].splitlines()) - set(errs[0].splitlines()))
    if extra:   # formkit の PDF にも出る警告（編集用の非埋め込みフォント）は除く
        probs.append(f"pdftoppm の警告（js のみ）: {extra[:3]}")
    stats = {"pages": nj, "fields": len(wj), "ap_same": ap_same, "value_issues": sum(len(s["value_issues"]) for s in js_rep["sheets"]),
             "holds": sum(len(s["holds"]) for s in js_rep["sheets"]), "links": len(lj), "render_diff": worst,
             "bytes_py": os.path.getsize(py_pdf), "bytes_js": os.path.getsize(js_pdf), "ms_js": js_rep.get("ms")}
    return probs, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep")
    a = ap.parse_args()
    outdir = a.keep or tempfile.mkdtemp(prefix="yego-apppdf-")
    os.makedirs(outdir, exist_ok=True)
    total_fail = 0
    for name, spec in cases():
        probs, st = check(name, spec, outdir)
        print(f"[{'PASS' if not probs else 'FAIL'}] {name} {json.dumps(st, ensure_ascii=False)}")
        for p in probs[:15]:
            print("    -", p)
        if len(probs) > 15:
            print(f"    … ほか {len(probs) - 15} 件")
        total_fail += bool(probs)
    print(f"出力: {outdir}")
    sys.exit(1 if total_fail else 0)


if __name__ == "__main__":
    main()
